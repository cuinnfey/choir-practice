"""Optional second step: split the singers' stem into MAIN voice and BACKING voices.

Input is the 'vocals' stem that HTDemucs (or an online provider) already made. The karaoke
BS-RoFormer model returns the main voice. Backing voices = vocals minus main voice, chunk by chunk
with the same cross-fades, so main + backing equals the vocals stem by construction. `check_sum`
then reads the three files back and measures the leftover (only 16-bit rounding should remain).

The model downloads once on first use (harmony_download.py), is never bundled, and runs in
chunks so memory stays low. The CPU is the default; the Apple GPU (MPS) only when CHOIR_VOICE_DEVICE=mps.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np

from .audio import SR, ChoirError, OverlapAdd, WavReader, WavWriter, to_stereo
from .harmony_download import CKPT, YAML, download_karaoke, is_downloaded, model_dir
from .separators import DISK_GATE_GB, MIN_FREE_MEM_GB, check_disk_gate, check_memory_gate

MAIN, BACKING = "main_voice", "backing_voices"
CHUNK_S, OVERLAP_S = 4.0, 2.0   # 12 s pieces held 4.2 GB on the Apple GPU, 4 s pieces 2.0 GB (see report)
SUM_TOLERANCE = 0.01      # main + backing may differ from the vocals by at most 1% (-40 dB) of its level
STEP2 = "Step 2 of 2: splitting the main voice from the backing voices"
CPU_SECONDS_PER_SECOND = 0.9    # measured: 0.8 to 0.9 times the song's length on the CPU only (Apple silicon, 16 GB)
SILENT_ABS_RMS = 1e-4     # a leftover this small (about -80 dB) is rounding, even when the stem itself is nearly silent
QUIET_MAIN_DB = -35.0     # main voice more than this far below the singers' part ...
QUIET_MAIN_SHARE = 0.5    # ... for more than this share of the song (counting only seconds with singing) = not found
QUIET_VOCALS_RMS = 10 ** (-60 / 20)   # a second quieter than -60 dBFS is not counted as singing
NO_MAIN_NOTE = "The main voice could not be found in this song. Use the backing voices as the singers."
ENGINE_MISSING = ("The main-voice splitting engine is not installed. This needs the 'torch' package "
                  "(several GB, the same one the song splitter uses). Ask the project owner to set it up.")


def load_config(path: Path) -> dict:
    """The model's yaml. SafeLoader plus one rule: the file writes lists as '!!python/tuple'."""
    import yaml

    class L(yaml.SafeLoader):
        pass
    L.add_constructor("tag:yaml.org,2002:python/tuple", lambda ld, node: ld.construct_sequence(node))
    with open(path) as f:
        return yaml.load(f, L)["model"]


def load_model(folder: Path, device: str):
    """Build the network and load the weights. torch.load(weights_only=True) refuses pickled code;
    strict=True proves every weight matched. Any failure is a plain message (the SHA-256 check
    in the download is the second guard)."""
    try:
        import torch
        from .roformer import BSRoformer
    except ImportError as e:
        raise ChoirError(ENGINE_MISSING) from e
    try:
        cfg = load_config(folder / YAML)
        model = BSRoformer(freqs_per_bands=cfg["freqs_per_bands"],
                           **{k: v for k, v in cfg.items() if k != "freqs_per_bands"})
        sd = torch.load(folder / CKPT, map_location="cpu", weights_only=True)
        model.load_state_dict(sd, strict=True)
    except Exception as e:
        raise ChoirError("The main-voice model file could not be loaded. Please delete the folder "
                         f"{folder} and try again, so it is downloaded fresh.") from e
    return model.eval().to(device)


def pick_device(mps_available: bool, forced: str | None = None) -> tuple[str, str]:
    """('mps' or 'cpu', why). The CPU is the default: measured in the built app (torch 2.10) the Apple GPU is
    only about 10% faster but peaks at about 4.1 GB instead of 1.4 GB. The GPU is used only when
    CHOIR_VOICE_DEVICE=mps is set (`forced`) and the GPU exists. `why` is '' for the GPU, else 'default',
    'forced' or 'nogpu'."""
    if forced == "cpu":
        return "cpu", "forced"
    if forced == "mps":
        return ("mps", "") if mps_available else ("cpu", "nogpu")
    return "cpu", "default"


def make_apply(folder: Path, device: str | None = None):
    """Returns (apply(chunk (n,2) float32) -> main (n,2), info dict). Falls back from MPS to CPU."""
    import torch
    why = ""
    if device:
        dev = device
    else:
        dev, why = pick_device(torch.backends.mps.is_available(),
                               os.environ.get("CHOIR_VOICE_DEVICE"))
    model = load_model(folder, dev)
    info = {"device": dev, "why": why}

    def apply(x: np.ndarray) -> np.ndarray:
        n0 = len(x)
        if n0 < 8192:                     # the model's STFT needs a little audio: pad a tiny last piece
            x = np.concatenate([x, np.zeros((8192 - n0, x.shape[1]), np.float32)])
        t = torch.from_numpy(np.ascontiguousarray(x.T))[None]
        try:
            with torch.no_grad():
                y = model(t.to(info["device"]))
        except RuntimeError:
            if info["device"] == "cpu":
                raise
            info["device"], info["why"] = "cpu", "gpufail"        # shortcut: one slow retry on the CPU if the GPU path fails
            model.to("cpu")
            with torch.no_grad():
                y = model(t)
        out = y[0].cpu().numpy().T.astype(np.float32)[:n0]
        if info["device"] == "mps":
            torch.mps.empty_cache()       # hand GPU memory back after every piece so it does not pile up
        return out

    return apply, info


def _msg(info: dict, seconds: float) -> str:
    """The progress message. On the CPU (the default) it says about how long step 2 takes."""
    if info.get("device") != "cpu":
        return STEP2
    mins = max(1, round(seconds * CPU_SECONDS_PER_SECOND / 60))
    why = info.get("why")
    reason = {"nogpu": "This Mac has no usable Apple graphics chip, so I use the processor",
              "gpufail": "The Apple graphics chip did not work here, so I use the processor"
              }.get(why)
    tail = f"about {mins} minute{'s' if mins != 1 else ''}"
    return f"{STEP2}: {tail}" if not reason else f"{STEP2}. {reason}: {tail}"


def check_sum(vocals: Path, main: Path, backing: Path) -> dict:
    """Read the three files back. rel_error = RMS(main + backing - vocals) / RMS(vocals); abs_rms is the
    same leftover without dividing. main_quiet: for most seconds that have singing, the main voice is
    more than 35 dB below the singers' part (the model found no lead voice)."""
    num = den = 0.0
    count = 0
    worst = 0.0
    sung = quiet = 0
    with WavReader(vocals) as rv, WavReader(main) as rm, WavReader(backing) as rb:
        if not (rv.frames == rm.frames == rb.frames):
            raise ChoirError("The two voice files do not match the singers' file in length.")
        for pos in range(0, rv.frames, SR * 20):
            a = to_stereo(rv.read(pos, SR * 20)).astype(np.float64)
            m = to_stereo(rm.read(pos, SR * 20)).astype(np.float64)
            d = m + to_stereo(rb.read(pos, SR * 20)).astype(np.float64) - a
            num += float((d * d).sum()); den += float((a * a).sum()); count += d.size
            worst = max(worst, float(np.abs(d).max()) if len(d) else 0.0)
            for s0 in range(0, len(a), SR):
                av, mv = a[s0:s0 + SR], m[s0:s0 + SR]
                ra = float(np.sqrt((av * av).mean()))
                if ra >= QUIET_VOCALS_RMS:
                    sung += 1
                    rmn = float(np.sqrt((mv * mv).mean()))
                    if rmn < ra * 10 ** (QUIET_MAIN_DB / 20):
                        quiet += 1
    return {"rel_error": (num / den) ** 0.5 if den > 0 else 0.0, "max_abs": worst,
            "abs_rms": (num / count) ** 0.5 if count else 0.0,
            "main_quiet": sung > 0 and quiet / sung > QUIET_MAIN_SHARE}


def split_voices(vocals: Path, out_dir: Path, home: Path, progress=None, allow_download: bool = True,
                 opener=None, apply_fn=None, device: str | None = None, chunk_s: float = CHUNK_S,
                 overlap_s: float = OVERLAP_S, min_free_gb: float = DISK_GATE_GB,
                 min_free_mem_gb: float = MIN_FREE_MEM_GB) -> dict:
    """Write main_voice.wav and backing_voices.wav into out_dir. `progress(fraction, message)` may raise
    to cancel; on any failure nothing is left in out_dir. `apply_fn(chunk) -> main` lets tests use a
    stand-in model. Returns {main, backing, device, seconds, rel_error, max_abs}."""
    vocals, out_dir = Path(vocals), Path(out_dir)
    t0 = time.time()
    if not vocals.is_file():
        raise ChoirError("This song has no singers' part to split. Please open the song again.")
    prog = progress or (lambda f, m="": None)
    info = {"device": "test"}
    base = 0.0
    if apply_fn is None:
        if not is_downloaded(home):
            if not allow_download:
                raise ChoirError("The main-voice model has not been downloaded, and downloading is switched off.")
            check_disk_gate(min_free_gb)
            download_karaoke(home, lambda f, m="": prog(0.3 * f, m), opener)
            base = 0.3
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        check_memory_gate(min_free_mem_gb)
        prog(base, STEP2)
        apply_fn, info = make_apply(model_dir(home), device)
    tmp = out_dir / ".voices.tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    main_p, back_p = tmp / f"{MAIN}.wav", tmp / f"{BACKING}.wav"
    try:
        with WavReader(vocals) as r, WavWriter(main_p) as wm, WavWriter(back_p) as wb:
            n = r.frames
            chunk, ov = int(chunk_s * SR), int(overlap_s * SR)
            oa_m, oa_b = OverlapAdd(wm), OverlapAdd(wb)
            starts = list(range(0, max(n, 1), chunk))
            if len(starts) > 1 and n - starts[-1] <= ov:
                starts.pop()      # a last piece shorter than the cross-fade would not fade out cleanly: fold it in
            for i, s0 in enumerate(starts):
                prog(base + (1 - base) * i / len(starts), _msg(info, n / SR))
                last = i == len(starts) - 1
                x = to_stereo(r.read(s0, (n - s0) if last else chunk + ov))
                y = apply_fn(x)[: len(x)]
                fi, fo = (0 if i == 0 else ov), (0 if last else ov)
                oa_m.add(y, s0, fi, fo)
                oa_b.add(x - y, s0, fi, fo)          # backing = what is left of the singers
                if not last:
                    oa_m.flush_to(starts[i + 1]); oa_b.flush_to(starts[i + 1])
            oa_m.finish(n); oa_b.finish(n)
        sums = check_sum(vocals, main_p, back_p)
        if sums["rel_error"] > SUM_TOLERANCE and sums["abs_rms"] >= SILENT_ABS_RMS:
            raise ChoirError("The two voice parts do not add up to the original singers' part, "
                             "so I did not keep them.")
        out_dir.mkdir(parents=True, exist_ok=True)
        os.replace(main_p, out_dir / f"{MAIN}.wav")
        os.replace(back_p, out_dir / f"{BACKING}.wav")
    finally:
        for p in (main_p, back_p):
            p.unlink(missing_ok=True)
        try:
            tmp.rmdir()
        except OSError:
            pass
    prog(1.0, STEP2)
    return {"main": out_dir / f"{MAIN}.wav", "backing": out_dir / f"{BACKING}.wav",
            "device": info["device"], "why": info.get("why", ""), "seconds": time.time() - t0, **sums}
