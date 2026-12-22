"""Tempo and pitch changes, written with NumPy only (a phase vocoder).

Library choice: no audio library (librosa, rubberband, sox, ffmpeg) is installed on the
target Mac, and each is a large or non-Python install. NumPy is tiny and already the one
dependency we need, so a plain phase vocoder is used. Known limits (shortcuts):
  * Sharp attacks (drums) get slightly soft. Fine for practice, not for mastering.
  * Pitch shift = tempo stretch + linear-interpolation resampling. Good within about
    +/-6 semitones. Upgrade path: swap in Rubber Band (`rubberband` CLI) for studio quality.
"""
from __future__ import annotations

import numpy as np

from .audio import OverlapAdd, SR, WavReader, WavWriter

N_FFT = 2048
HOP = 512


def _stft(x: np.ndarray) -> np.ndarray:
    win = np.hanning(N_FFT + 1)[:-1].astype(np.float32)
    pad = np.pad(x, (N_FFT // 2, N_FFT // 2), mode="reflect")
    n_frames = 1 + (len(pad) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n_frames)[:, None]
    return np.fft.rfft(pad[idx] * win, axis=1)  # (frames, bins)


def _istft(D: np.ndarray, length: int) -> np.ndarray:
    win = np.hanning(N_FFT + 1)[:-1].astype(np.float32)
    frames = np.fft.irfft(D, n=N_FFT, axis=1) * win
    n = HOP * (len(frames) - 1) + N_FFT
    y = np.zeros(n, np.float32)
    norm = np.zeros(n, np.float32)
    for i, f in enumerate(frames):
        y[i * HOP:i * HOP + N_FFT] += f
        norm[i * HOP:i * HOP + N_FFT] += win * win
    y /= np.maximum(norm, 1e-6)
    y = y[N_FFT // 2:]
    if len(y) < length:
        y = np.pad(y, (0, length - len(y)))
    return y[:length]


def _stretch_channel(x: np.ndarray, speed: float) -> np.ndarray:
    """Change speed by `speed` (2.0 = twice as fast, half as long) keeping pitch."""
    out_len = int(round(len(x) / speed))
    if out_len < 1 or len(x) < N_FFT:
        return np.zeros(max(out_len, 0), np.float32)
    D = _stft(x)
    D = np.concatenate([D, np.zeros((2, D.shape[1]), D.dtype)])
    steps = np.arange(0, D.shape[0] - 2, speed)
    omega = 2 * np.pi * HOP * np.arange(D.shape[1]) / N_FFT
    phase = np.angle(D[0])
    out = np.empty((len(steps), D.shape[1]), np.complex64)
    for k, t in enumerate(steps):
        i = int(t)
        a = t - i
        c0, c1 = D[i], D[i + 1]
        mag = (1 - a) * np.abs(c0) + a * np.abs(c1)
        out[k] = mag * np.exp(1j * phase)
        d = np.angle(c1) - np.angle(c0) - omega
        d -= 2 * np.pi * np.round(d / (2 * np.pi))
        phase = phase + omega + d
    return _istft(out, out_len)


def stretch(x: np.ndarray, speed: float) -> np.ndarray:
    """x is (frames, channels). Returns the same material `speed` times faster, same pitch."""
    cols = [_stretch_channel(x[:, c], speed) for c in range(x.shape[1])]
    n = min(len(c) for c in cols)
    return np.stack([c[:n] for c in cols], axis=1).astype(np.float32)


def transform_block(x: np.ndarray, semitones: float, tempo: float) -> np.ndarray:
    """Pitch shift by `semitones` and play at `tempo` (1.0 normal, 0.5 half speed)."""
    f = 2.0 ** (semitones / 12.0)
    y = stretch(x, tempo / f)  # length n*f/tempo
    n_out = int(round(len(x) / tempo))
    if abs(f - 1.0) < 1e-9:
        return y[:n_out]
    pos = np.arange(n_out) * f  # np.interp holds the last value if pos runs past the end
    base = np.arange(len(y))
    out = np.stack([np.interp(pos, base, y[:, c]) for c in range(y.shape[1])], axis=1)
    return out.astype(np.float32)


LIMIT_CEILING = 0.97  # same headroom as the plain mix (export.HEADROOM)
LIMIT_KNEE = 0.85     # samples below this are not touched at all


def soft_limit(x: np.ndarray, knee: float = LIMIT_KNEE, ceiling: float = LIMIT_CEILING) -> np.ndarray:
    """Gentle limiter: leaves everything under `knee` alone and bends louder samples smoothly
    toward `ceiling` (tanh curve), so the output never reaches `ceiling`. Stateless, so it works
    on any block. Why not one gain trim for the whole file: the phase vocoder makes a few rare
    overshoots, and a trim would turn the whole song down for them."""
    a = np.abs(x)
    if not (a > knee).any():
        return x
    room = ceiling - knee
    bent = knee + room * np.tanh((a - knee) / room)
    return np.where(a > knee, np.sign(x) * bent, x).astype(np.float32)


class _LimitedWriter:
    """Passes blocks to a WavWriter through `soft_limit`."""

    def __init__(self, writer):
        self._w = writer
        self.channels = writer.channels

    def write(self, block: np.ndarray) -> None:
        self._w.write(soft_limit(block))


SEAM_SEARCH = 1024  # samples (about 23 ms) searched each way to line up the waves at a seam


def _best_shift(tail: np.ndarray, y: np.ndarray) -> int:
    """How many samples to move the next chunk so its waves line up with the previous chunk's
    tail. Without this, two chunks that are slightly out of phase cancel each other mid-fade.
    shortcut: shifts a chunk by up to ~23 ms, so timing can wobble that much at a seam."""
    n = len(tail)
    if n < 2048 or len(y) < n:
        return 0
    L = SEAM_SEARCH
    ref = tail.mean(axis=1)
    yp = np.concatenate([np.zeros((L, y.shape[1]), np.float32), y[: n + L]]).mean(axis=1)
    if len(yp) < n + 2 * L:
        yp = np.pad(yp, (0, n + 2 * L - len(yp)))
    c = np.correlate(yp[: n + 2 * L], ref, "valid")  # index k <-> shift L - k
    return int(L - np.argmax(c))


def transform_file(src: WavReader, writer: WavWriter, semitones: float, tempo: float,
                   chunk_s: float = 20.0, overlap_s: float = 1.0, progress=None) -> None:
    """Transform a whole file in chunks so memory stays small (about one chunk)."""
    n = src.frames
    chunk = int(chunk_s * SR)
    ov = int(overlap_s * SR)
    ov_out = int(round(ov / tempo))
    total_out = int(round(n / tempo))
    oa = OverlapAdd(_LimitedWriter(writer))
    starts = list(range(0, max(n, 1), chunk))
    for i, s in enumerate(starts):
        last = i == len(starts) - 1
        x = src.read(s, chunk + (0 if last else ov))
        y = transform_block(x, semitones, tempo)
        off = int(round(s / tempo))
        if i > 0:
            off += _best_shift(oa.buf[:ov_out], y)
        oa.add(y, off, fade_in=0 if i == 0 else ov_out, fade_out=0 if last else ov_out)
        if not last:
            oa.flush_to(int(round(starts[i + 1] / tempo)))
        if progress:
            progress((i + 1) / len(starts))
    oa.finish(total_out)
