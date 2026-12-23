"""Separation providers: one small interface, several back ends.

A separator takes ONE song WAV and writes one WAV per stem into a folder, in segments so a
whole song's stems are never held in memory. Local providers run on this Mac. Online providers
are in `cloud.py` and are wrapped by the safety rules in `guard.py`.

  id             where        status in milestone 1
  mock           this Mac     runs (demo song only; returns the known parts)
  htdemucs       this Mac     written, NOT run, no weights downloaded (default for real songs)
  htdemucs_ft    this Mac     same adapter, different model name; NOT run (about 4x slower)
  roformer       this Mac     empty slot (not built)
  replicate      online       written, NOT called
  lalal          online       written, NOT called
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Callable, Dict, Optional

import numpy as np

from .audio import SR, ChoirError, OverlapAdd, WavReader, WavWriter, to_stereo
from .model_download import download_htdemucs
from .synth import STEMS, TRUTH_SUFFIX

Progress = Optional[Callable[[float, str], None]]

DISK_GATE_GB = 25.0       # owner's rule: need this much free before any model download
DATA_VOLUME = "/System/Volumes/Data"
# Memory gate, tuned for an 8 GB Mac. Measured in the built app (4-minute clip): step 1 (HTDemucs, CPU)
# peaks at 2.1 GB of memory footprint, step 2 on the CPU at 1.4 GB. "Free" here is what macOS reports as
# free or reclaimable. The gate is the peak plus some spare (the old 3.0 GB refused too often on an 8 GB
# Mac with a browser open; 2.0 GB was below the real peak). Step 2 on the Apple GPU needs more and is chosen
# only when much more is free (harmony.MPS_MIN_FREE_GB), else it runs on the CPU.
MIN_FREE_MEM_GB = 2.5


class Separator:
    id = "base"
    label = "Base"
    online = False

    def separate(self, song: Path, out_dir: Path, progress: Progress = None) -> Dict[str, Path]:
        raise NotImplementedError


class MockSeparator(Separator):
    """Returns the known parts of a synthetic song (`<song>.truth/`), copied in 10-second blocks.

    This proves the plumbing (progress, files, mixer, export). It does NOT separate anything:
    on a real recording it refuses with a clear message.
    """
    id = "mock"
    label = "Demo (practice song only)"

    def separate(self, song, out_dir, progress=None):
        song, out_dir = Path(song), Path(out_dir)
        truth = song.parent / (song.stem + TRUTH_SUFFIX)
        if not truth.is_dir():
            raise ChoirError(
                "The song-splitting engine is not installed yet, so I can only split the demo "
                "song. Use 'Try the demo song', or ask for the splitting engine to be set up.")
        out_dir.mkdir(parents=True, exist_ok=True)
        out = {}
        for i, stem in enumerate(STEMS):
            with WavReader(truth / f"{stem}.wav") as r, WavWriter(out_dir / f"{stem}.wav") as w:
                for blk in r.blocks(SR * 10):
                    w.write(blk)
            out[stem] = out_dir / f"{stem}.wav"
            if progress:
                progress((i + 1) / len(STEMS), f"Splitting: {stem}")
        return out


def free_gb(path: str = DATA_VOLUME) -> float:
    p = path if Path(path).exists() else str(Path.home())
    return shutil.disk_usage(p).free / 1e9


def available_memory_gb() -> float | None:
    """Memory the Mac reports as free, in GB: macOS `memory_pressure` free percentage times
    installed memory (the same idea as Activity Monitor). None if it cannot be read (then no
    check is made). It counts memory the system can take back from caches, so it reads higher
    than the raw 'Pages free' number in vm_stat."""
    import re
    import subprocess
    try:
        out = subprocess.run(["memory_pressure"], capture_output=True, text=True, timeout=10).stdout
        pct = int(re.search(r"free percentage:\s*(\d+)%", out).group(1))
        total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                   text=True, timeout=5).stdout)
        return pct / 100 * total / 1e9
    except Exception:
        return None


def check_memory_gate(min_gb: float) -> None:
    have = available_memory_gb()
    if have is not None and have < min_gb:
        print(f"memory gate: {have:.1f} GB free, {min_gb:.1f} GB needed", file=sys.stderr)   # for the helper, not the teacher
        raise ChoirError("Your Mac is too busy to split a song right now. "
                         "Please close other apps (like web browsers and Music), then try again.")


def check_disk_gate(min_free_gb: float = DISK_GATE_GB, path: str = DATA_VOLUME) -> None:
    have = free_gb(path)
    if have < min_free_gb:
        raise ChoirError(
            f"There is not enough free space to set up the splitting engine "
            f"({have:.0f} GB free, {min_free_gb:.0f} GB needed). Please free some space and try again.")


class HtdemucsSeparator(Separator):
    """HTDemucs (Hybrid Transformer Demucs, Meta/Facebook Research). The demucs code is MIT; the weights
    have no licence granted (see THIRD_PARTY_NOTICES.md). They are downloaded on first use.

    Written against the public `demucs` package API. The weights are downloaded once on first use. Works in chunks (default 60 s with 2 s cross-fade) and
    streams each stem to disk, so peak memory is about one chunk plus the model.
    `model_name` can be "htdemucs" (default) or "htdemucs_ft" (fine-tuned, about 4x slower).
    Output stems: drums, bass, other, vocals.

    `apply_fn` and `sources` exist so tests can plug in a stand-in model.
    """
    id = "htdemucs"
    label = "HTDemucs (on this Mac)"

    def __init__(self, model_name: str = "htdemucs", device: str | None = None,
                 chunk_s: float = 60.0, overlap_s: float = 2.0, allow_download: bool = False,
                 min_free_gb: float = DISK_GATE_GB, min_free_mem_gb: float = MIN_FREE_MEM_GB,
                 apply_fn=None, sources=None, opener=None):
        self._opener = opener
        self.model_name = model_name
        self.device = device
        self.chunk_s = chunk_s
        self.overlap_s = overlap_s
        self.allow_download = allow_download
        self.min_free_gb = min_free_gb
        self.min_free_mem_gb = min_free_mem_gb
        self._apply_fn = apply_fn
        self._sources = list(sources) if sources else None
        if model_name != "htdemucs":
            self.id = model_name
            self.label = f"{model_name} (on this Mac)"

    def cache_root(self) -> Path:
        import os
        return Path(os.environ.get("HF_HUB_CACHE") or
                    Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub")

    def weights_cached(self) -> bool:
        # demucs 4.1 keeps weights in the standard HuggingFace cache, repo adefossez/HTDemucs
        # (htdemucs_ft: adefossez/HTDemucs-ft). Folder name is models--<owner>--<repo>.
        root = self.cache_root()
        repo = "HTDemucs" if self.model_name == "htdemucs" else "HTDemucs-" + self.model_name.split("_", 1)[1]
        snaps = root / f"models--adefossez--{repo}" / "snapshots"
        return snaps.is_dir() and any(snaps.rglob("*.safetensors"))

    def _prepare(self, progress=None):
        if self._apply_fn is not None:
            return self._apply_fn, self._sources
        import os
        if not self.weights_cached():
            if not self.allow_download:
                raise ChoirError(
                    "The splitting model has not been downloaded, and downloading is switched off.")
            if self.model_name != "htdemucs":
                raise ChoirError(f"I can only download the 'htdemucs' model, not '{self.model_name}'.")
            check_disk_gate(self.min_free_gb)
            # the app's only network use: one download of the 80 MB weights, hash-checked
            download_htdemucs(self.cache_root(), progress, self._opener)
        os.environ.setdefault("HF_HUB_OFFLINE", "1")  # weights are here: never look at the network
        try:
            import torch
            from demucs.apply import apply_model
            from demucs.pretrained import get_model
        except ImportError as e:
            raise ChoirError(
                "The HTDemucs splitting engine is not installed. This needs the 'demucs' and "
                "'torch' packages (several GB). Ask the project owner to set it up.") from e
        # "hf://" = Hugging Face cache only. Plain get_model(name) silently falls back to a download
        # from the legacy Meta server when the cache is not found; this app must never do that.
        model = get_model("hf://" + self.model_name)
        model.eval()
        device = self.device or "cpu"  # shortcut: CPU only. MPS (Apple GPU) is untested; try it later

        def apply(chunk: np.ndarray, mean: float, std: float) -> np.ndarray:
            wav = torch.from_numpy(np.ascontiguousarray(chunk.T))      # (ch, n)
            wav = (wav - mean) / std
            with torch.no_grad():
                out = apply_model(model, wav[None], device=device, split=True,
                                  overlap=0.25, progress=False)[0]      # (stems, ch, n)
            out = out * std + mean
            return out.permute(0, 2, 1).cpu().numpy().astype(np.float32)  # (stems, n, ch)

        return apply, list(model.sources)

    def separate(self, song, out_dir, progress=None):
        check_memory_gate(self.min_free_mem_gb)
        apply, sources = self._prepare(progress)
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        with WavReader(song) as r:
            n = r.frames
            # pass 1: loudness statistics the model expects (mean/std of the mono mix), streamed
            s1 = s2 = 0.0
            cnt = 0
            for blk in r.blocks(SR * 30):
                m = to_stereo(blk).mean(axis=1).astype(np.float64)
                s1 += m.sum(); s2 += (m * m).sum(); cnt += len(m)
            mean = s1 / max(cnt, 1)
            std = float(np.sqrt(max(s2 / max(cnt, 1) - mean ** 2, 1e-10)))
            chunk, ov = int(self.chunk_s * SR), int(self.overlap_s * SR)
            writers = {s: WavWriter(out_dir / f"{s}.wav") for s in sources}
            oas = {s: OverlapAdd(writers[s]) for s in sources}
            try:
                starts = list(range(0, max(n, 1), chunk))
                if len(starts) > 1 and n - starts[-1] <= ov:
                    starts.pop()   # a last piece shorter than the cross-fade would not fade cleanly: fold it into the one before
                for i, s0 in enumerate(starts):
                    if progress:  # also lets the Cancel button stop us before each chunk
                        progress(i / len(starts), f"Splitting: part {i + 1} of {len(starts)}")
                    last = i == len(starts) - 1
                    x = to_stereo(r.read(s0, (n - s0) if last else chunk + ov))
                    y = apply(x, mean, std)
                    for k, name in enumerate(sources):
                        oas[name].add(y[k], s0, fade_in=0 if i == 0 else ov,
                                      fade_out=0 if last else ov)
                        if not last:
                            oas[name].flush_to(starts[i + 1])
                    if progress:
                        progress((i + 1) / len(starts), f"Splitting: part {i + 1} of {len(starts)}")
                for name in sources:
                    oas[name].finish(n)
            finally:
                for w in writers.values():
                    w.close()
        return {s: out_dir / f"{s}.wav" for s in sources}


class RoformerSeparator(Separator):
    """Slot for a RoFormer-class model (BS-RoFormer / Mel-RoFormer), typically run through the
    open-source `audio-separator` package. Not built in milestone 1: it needs the owner's
    approval to download weights, and a licence check of the chosen checkpoint."""
    id = "roformer"
    label = "RoFormer (not built yet)"

    def separate(self, song, out_dir, progress=None):
        raise ChoirError("The RoFormer splitter is not built yet.")


LOCAL_IDS = ("mock", "htdemucs", "htdemucs_ft", "roformer")


def make_local(provider_id: str, allow_download: bool = False) -> Separator:
    if provider_id == "mock":
        return MockSeparator()
    if provider_id in ("htdemucs", "htdemucs_ft"):
        return HtdemucsSeparator(provider_id, allow_download=allow_download)
    if provider_id == "roformer":
        return RoformerSeparator()
    raise ChoirError(f"I do not know the splitter '{provider_id}'.")
