"""Export a practice mix: pick stems, a time range, a key change and a speed, write a file."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Dict

from .audio import SR, ChoirError, WavReader, WavWriter, run_converter
from .dsp import transform_file
from .mixer import MAX_VOLUME, StemSetting, effective_gains, mix_blocks, peak_of_mix

MIN_TEMPO, MAX_TEMPO = 0.25, 2.0
MAX_SEMITONES = 12
HEADROOM = 0.97


def preset(name: str, stems) -> Dict[str, StemSetting]:
    """Plain-word presets for the teacher. `stems` is the list of stem names."""
    s = {n: StemSetting() for n in stems}
    voice = "vocals" if "vocals" in s else None
    if name == "backing":          # no singers
        if voice:
            s[voice].mute = True
    elif name == "singers_forward":  # singers loud, band quiet
        for n in s:
            s[n].volume = 1.0 if n == voice else 0.35
    elif name == "only_singers":
        if voice:
            s[voice].solo = True
    elif name != "everything":
        raise ChoirError("I do not know that preset.")
    return s


def clock(s: float) -> str:
    """m:ss, rounded DOWN, so a time shown is never later than the real time."""
    s = int(s + 1e-9)
    return f"{s // 60}:{s % 60:02d}"


# A time typed or shown as whole seconds can be up to 1 s past the real end (2:30 for a 2:29.6 song).
END_SLACK_S = 1.0


def _validate(total_s, start_s, end_s, semitones, tempo):
    """Return the end time to use. An end at, or slightly past, the song end becomes the song end."""
    if end_s is None:
        end_s = total_s
    if end_s > total_s + END_SLACK_S or start_s >= total_s + END_SLACK_S:
        raise ChoirError(f"That is after the end of the song. The song is {clock(total_s)}.")
    end_s = min(end_s, total_s)
    if start_s < 0 or start_s >= total_s or end_s <= start_s:
        raise ChoirError(
            f"The section must start before it ends, and stay inside the song "
            f"(0:00 to {clock(total_s)}).")
    if end_s - start_s < 0.5:
        raise ChoirError("That section is too short. Please pick at least a second.")
    if not -MAX_SEMITONES <= semitones <= MAX_SEMITONES:
        raise ChoirError(f"Key change must be between -{MAX_SEMITONES} and +{MAX_SEMITONES} steps.")
    if not MIN_TEMPO <= tempo <= MAX_TEMPO:
        raise ChoirError(f"Speed must be between {int(MIN_TEMPO * 100)}% and {int(MAX_TEMPO * 100)}%.")
    return end_s


def _safe(s: str) -> str:
    return re.sub(r"[^\w\-+%. ()]", "_", s).strip() or "song"


def unique_path(folder: Path, name: str, ext: str) -> Path:
    p = folder / f"{name}{ext}"
    i = 2
    while p.exists():
        p = folder / f"{name} ({i}){ext}"
        i += 1
    return p


def export_mix(stem_paths: Dict[str, str], settings: Dict[str, StemSetting], out_path: Path,
               start_s: float = 0.0, end_s: float | None = None, semitones: float = 0.0,
               tempo: float = 1.0, fmt: str = "wav", scratch: Path | None = None,
               progress=None) -> Path:
    """Render one practice file at exactly `out_path` (extension chosen by `fmt`)."""
    prog = progress or (lambda f, msg="": None)
    if not stem_paths:
        raise ChoirError("There are no parts to mix yet. Please open a song first.")
    if fmt not in ("wav", "m4a"):
        raise ChoirError("I can save WAV or M4A files.")
    for n, s in settings.items():
        if not 0 <= s.volume <= MAX_VOLUME:
            raise ChoirError(f"The volume for '{n}' is out of range.")
    frames = []
    for p in stem_paths.values():
        with WavReader(p) as r:
            frames.append(r.frames)
    total_frames = min(frames)
    total_s = total_frames / SR
    end_s = _validate(total_s, start_s, end_s, semitones, tempo)
    a, b = int(round(start_s * SR)), min(total_frames, int(round(end_s * SR)))
    gains = effective_gains(settings)
    if not any(g > 0 for g in gains.values()):
        raise ChoirError("Every part is muted, so the file would be silent. Turn one on.")

    prog(0.02, "Checking loudness")
    peak = peak_of_mix(stem_paths, gains, a, b)
    scale = min(1.0, HEADROOM / peak) if peak > 0 else 1.0
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    created_here = not out_path.exists()   # only a file this call made may be deleted again
    finished = False
    tmp_root = Path(tempfile.mkdtemp(prefix="choir_", dir=str(scratch) if scratch else None))
    wav_target = out_path if fmt == "wav" else tmp_root / "final.wav"
    try:
        need_fx = abs(semitones) > 1e-9 or abs(tempo - 1.0) > 1e-9
        mixed = tmp_root / "mix.wav" if need_fx else wav_target
        prog(0.1, "Mixing")
        with WavWriter(mixed) as w:
            nblocks = max(1, -(-(b - a) // (SR * 10)))
            for i, blk in enumerate(mix_blocks(stem_paths, gains, a, b, scale=scale)):
                w.write(blk)
                prog(0.1 + 0.3 * (i + 1) / nblocks, "Mixing")
        if need_fx:
            with WavReader(mixed) as src, WavWriter(wav_target) as w:
                transform_file(src, w, semitones, tempo,
                               progress=lambda f: prog(0.4 + 0.5 * f, "Changing key and speed"))
        if fmt == "m4a":
            if shutil.which("afconvert") is None:
                raise ChoirError("M4A needs the Mac converter, which I cannot find. Save as WAV instead.")
            code = run_converter(["afconvert", "-f", "m4af", "-d", "aac", str(wav_target), str(out_path)],
                                 timeout=600)
            if code != 0:
                raise ChoirError("I could not make the M4A file. Save as WAV instead.")
        prog(1.0, "Done")
        finished = True
        return out_path
    finally:
        if not finished and created_here:   # Cancel, a full disk or any error: no half-written file is left behind
            out_path.unlink(missing_ok=True)
        shutil.rmtree(tmp_root, ignore_errors=True)


def describe(label: str, semitones: float, tempo: float, section: str | None) -> str:
    bits = [label]
    if section:
        bits.append(section)
    if abs(tempo - 1) > 1e-9:
        bits.append(f"{round(tempo * 100)}% speed")
    if abs(semitones) > 1e-9:
        bits.append(f"{semitones:+g} steps")
    return " - ".join(bits)
