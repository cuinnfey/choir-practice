"""Private benchmark for the main-voice step. Usage (one phase per process, so peak memory is per phase):

  .venv/bin/python scripts/harmony_bench.py demucs <song file> <work dir> <label>
  .venv/bin/python scripts/harmony_bench.py voices <song file> <work dir> <label> [cpu|mps]
  .venv/bin/python scripts/harmony_bench.py mixes  <song file> <work dir> <label>

Writes only into <work dir> (outside the repo) and prints one JSON line. `label` is a neutral name
such as "songA". Nothing here names a song.
"""
import json
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from choir_practice.audio import WavReader, import_audio  # noqa: E402
from choir_practice.config import Settings  # noqa: E402


def peak_gb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9   # macOS reports bytes


def main(phase, song, work, label, device=None):
    work = Path(work)
    d = work / label
    d.mkdir(parents=True, exist_ok=True)
    res = {"phase": phase, "label": label}
    if phase == "demucs":
        from choir_practice.separators import HtdemucsSeparator
        wav = import_audio(song, d / "src")
        t = time.time()
        stems = HtdemucsSeparator(allow_download=False).separate(wav, d / "stems")
        res.update(seconds=round(time.time() - t, 1), song_seconds=round(WavReader(wav).seconds, 1),
                   peak_gb=round(peak_gb(), 2), files={k: p.stat().st_size for k, p in stems.items()})
    elif phase == "voices":
        from choir_practice.harmony import split_voices
        r = split_voices(d / "stems" / "vocals.wav", d / "stems", Settings.load().home, device=device)
        res.update(seconds=round(r["seconds"], 1), device=r["device"], peak_gb=round(peak_gb(), 2),
                   rel_error=r["rel_error"], max_abs=r["max_abs"],
                   files={k: Path(r[k]).stat().st_size for k in ("main", "backing")})
    elif phase == "mixes":
        from choir_practice.export import export_mix, preset
        out = work / "harmony"
        out.mkdir(exist_ok=True)
        import shutil
        for n in ("main_voice", "backing_voices"):
            shutil.copyfile(d / "stems" / f"{n}.wav", out / f"{label}_{n}.wav")
        shutil.copyfile(d / "stems" / "vocals.wav", out / f"{label}_vocals_original.wav")
        stems = {n: str(d / "stems" / f"{n}.wav") for n in ("drums", "bass", "other", "main_voice", "backing_voices")}
        for key, nm in (("main_only", "main voice only"), ("backing_only", "backing voices only"),
                        ("main_louder", "singers louder, backing quieter")):
            export_mix(stems, preset(key, list(stems)), out / f"{label}_mix_{nm}.wav", scratch=d)
        res["files"] = sorted(p.name for p in out.glob(label + "_*"))
    print(json.dumps(res))
    (d / f"metrics_{phase}.json").write_text(json.dumps(res))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(*a)
