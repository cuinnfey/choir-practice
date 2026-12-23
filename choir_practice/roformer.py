"""A small BS-RoFormer (band-split RoPE transformer) for INFERENCE ONLY, written to load the
'karaoke_bs_roformer_anvuew' weights.

Architecture follows the MIT-licensed `BS-RoFormer` package by Phil Wang (lucidrains,
https://github.com/lucidrains/BS-RoFormer), as used by ZFTurbo's Music-Source-Separation-Training
(MIT). This file is a short re-write in plain PyTorch (about 150 lines, no extra packages) so the
app needs no new dependency: the real package pulls in librosa, numba and scikit-learn.
Parameter names match the checkpoint, so `load_state_dict(strict=True)` proves the layout is right.
"""
from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn

# Used by the karaoke checkpoint (read from its yaml: stereo, dim 256, depth 12, 8 heads of 64).
DEFAULT_CONFIG = dict(dim=256, depth=12, heads=8, dim_head=64, mlp_expansion_factor=4,
                      stft_n_fft=2048, stft_hop_length=512, stft_win_length=2048,
                      mask_estimator_depth=2)


class RMSNorm(nn.Module):
    def __init__(self, dim):
        super().__init__()
        self.scale = dim ** 0.5
        self.gamma = nn.Parameter(torch.ones(dim))

    def forward(self, x):
        return F.normalize(x, dim=-1) * self.scale * self.gamma


class Rotary(nn.Module):
    """Rotary position embedding on interleaved pairs; `freqs` is read from the checkpoint."""

    def __init__(self, dim):
        super().__init__()
        self.freqs = nn.Parameter(torch.zeros(dim // 2), requires_grad=False)

    def forward(self, t):                                   # t: (..., n, d)
        n = t.shape[-2]
        ang = torch.arange(n, device=t.device, dtype=torch.float32)[:, None] * self.freqs.float()
        ang = ang.repeat_interleave(2, dim=-1)              # (n, d)
        x = t.float().unflatten(-1, (-1, 2))
        rot = torch.stack((-x[..., 1], x[..., 0]), dim=-1).flatten(-2)
        return (t.float() * ang.cos() + rot * ang.sin()).to(t.dtype)


class Attention(nn.Module):
    def __init__(self, dim, heads, dim_head):
        super().__init__()
        self.heads = heads
        inner = heads * dim_head
        self.rotary_embed = Rotary(dim_head)
        self.norm = RMSNorm(dim)
        self.to_qkv = nn.Linear(dim, inner * 3, bias=False)
        self.to_gates = nn.Linear(dim, heads)
        self.to_out = nn.Sequential(nn.Linear(inner, dim, bias=False), nn.Dropout(0.0))

    def forward(self, x):
        x = self.norm(x)
        b, n, _ = x.shape
        q, k, v = self.to_qkv(x).view(b, n, 3, self.heads, -1).permute(2, 0, 3, 1, 4)
        q, k = self.rotary_embed(q), self.rotary_embed(k)
        out = F.scaled_dot_product_attention(q, k, v)        # (b, h, n, d)
        gates = self.to_gates(x).permute(0, 2, 1).unsqueeze(-1).sigmoid()
        out = (out * gates).permute(0, 2, 1, 3).reshape(b, n, -1)
        return self.to_out(out)


class FeedForward(nn.Module):
    def __init__(self, dim, mult=4):
        super().__init__()
        self.net = nn.Sequential(RMSNorm(dim), nn.Linear(dim, dim * mult), nn.GELU(), nn.Dropout(0.0),
                                 nn.Linear(dim * mult, dim), nn.Dropout(0.0))

    def forward(self, x):
        return self.net(x)


class Transformer(nn.Module):
    def __init__(self, dim, heads, dim_head, mult):
        super().__init__()
        self.layers = nn.ModuleList([nn.ModuleList([Attention(dim, heads, dim_head),
                                                    FeedForward(dim, mult)])])

    def forward(self, x):
        for attn, ff in self.layers:
            x = attn(x) + x
            x = ff(x) + x
        return x


class BandSplit(nn.Module):
    def __init__(self, dim, dims_in):
        super().__init__()
        self.dims_in = tuple(dims_in)
        self.to_features = nn.ModuleList([nn.Sequential(RMSNorm(d), nn.Linear(d, dim)) for d in dims_in])

    def forward(self, x):                                   # (b, t, sum(dims_in))
        parts = x.split(self.dims_in, dim=-1)
        return torch.stack([m(p) for m, p in zip(self.to_features, parts)], dim=2)  # (b, t, bands, dim)


class MaskEstimator(nn.Module):
    def __init__(self, dim, dims_in, depth, mult):
        super().__init__()
        self.dims_in = tuple(dims_in)
        self.to_freqs = nn.ModuleList()
        for d in dims_in:
            hidden = dim * mult
            layers = []
            for i in range(depth):
                layers.append(nn.Linear(dim if i == 0 else hidden, hidden if i < depth - 1 else d * 2))
                if i < depth - 1:
                    layers.append(nn.Tanh())
            self.to_freqs.append(nn.Sequential(nn.Sequential(*layers), nn.GLU(dim=-1)))

    def forward(self, x):                                   # (b, t, bands, dim)
        return torch.cat([m(x[:, :, i]) for i, m in enumerate(self.to_freqs)], dim=-1)


class BSRoformer(nn.Module):
    """Stereo, one output stem. forward(audio (b, 2, samples)) -> (b, 2, samples)."""

    def __init__(self, freqs_per_bands, dim=256, depth=12, heads=8, dim_head=64,
                 mlp_expansion_factor=4, stft_n_fft=2048, stft_hop_length=512,
                 stft_win_length=2048, mask_estimator_depth=2, **_ignored):
        super().__init__()
        self.n_fft, self.hop, self.win = stft_n_fft, stft_hop_length, stft_win_length
        dims_in = [2 * f * 2 for f in freqs_per_bands]       # complex (2) x stereo (2) x freqs
        self.layers = nn.ModuleList([
            nn.ModuleList([Transformer(dim, heads, dim_head, mlp_expansion_factor),
                           Transformer(dim, heads, dim_head, mlp_expansion_factor)])
            for _ in range(depth)])
        self.final_norm = RMSNorm(dim)
        self.band_split = BandSplit(dim, dims_in)
        self.mask_estimators = nn.ModuleList([MaskEstimator(dim, dims_in, mask_estimator_depth,
                                                            mlp_expansion_factor)])
        self.register_buffer("window", torch.hann_window(stft_win_length), persistent=False)

    def forward(self, audio):
        b, ch, n = audio.shape
        spec = torch.stft(audio.reshape(b * ch, n), self.n_fft, self.hop, self.win, self.window,
                          return_complex=True)               # (b*ch, f, t)
        sr = torch.view_as_real(spec)                        # (b*ch, f, t, 2)
        sr = sr.view(b, ch, *sr.shape[1:]).permute(0, 2, 1, 3, 4)   # (b, f, ch, t, 2)
        f, t = sr.shape[1], sr.shape[3]
        x = sr.permute(0, 3, 1, 2, 4).reshape(b, t, f * ch * 2)    # (b, t, (f ch c))
        x = self.band_split(x)                               # (b, t, bands, dim)
        for time_tr, freq_tr in self.layers:
            bb, tt, ff, d = x.shape
            x = time_tr(x.permute(0, 2, 1, 3).reshape(bb * ff, tt, d)).view(bb, ff, tt, d).permute(0, 2, 1, 3)
            x = freq_tr(x.reshape(bb * tt, ff, d)).view(bb, tt, ff, d)
        x = self.final_norm(x)
        mask = self.mask_estimators[0](x).view(b, t, f, ch, 2).permute(0, 2, 3, 1, 4)  # (b,f,ch,t,2)
        masked = torch.view_as_complex(sr.contiguous()) * torch.view_as_complex(mask.contiguous())
        masked = masked.permute(0, 2, 1, 3).reshape(b * ch, f, t)
        out = torch.istft(masked, self.n_fft, self.hop, self.win, self.window, length=n)
        return out.view(b, ch, n)
