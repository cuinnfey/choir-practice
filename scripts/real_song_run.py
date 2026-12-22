"""Run the real HTDemucs path on one song and record numbers. Private testing only.

    .venv/bin/python scripts/real_song_run.py split SONG_FILE OUT_DIR LABEL
    .venv/bin/python scripts/real_song_run.py mix   OUT_DIR LABEL

`split`: converts the song to WAV with the app's own import (macOS afconvert), splits it with
the app's default HTDemucs settings (60 s chunks, 2 s cross-fade, 3 GB free-memory gate), and
checks the stems add back to the input. `mix`: makes the two exports, a loop, a -2 step shift
and a 0.85x tempo from the stems, and checks each file's length and sample rate.
Everything is written under OUT_DIR (keep it outside git). Prints one JSON line.
Only LABEL (for example "song_a") goes in the JSON, never the file name.
"""
import json
import os
import resource
import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from choir_practice.audio import SR, WavReader, import_audio  # noqa: E402
from choir_practice.compare import sum_residual_db  # noqa: E402
from choir_practice.export import export_mix, preset  # noqa: E402
from choir_practice.separators import HtdemucsSeparator, available_memory_gb  # noqa: E402

STEMS = ["drums", "bass", "other", "vocals"]
TOLERANCE_DB = 30.0  # the app's own add-back limit (tests/test_real_htdemucs.py)


def peak_mb():
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1024 * 1024), 1)  # macOS reports bytes


def du_mb(paths):
    return round(sum(Path(p).stat().st_size for p in paths) / 1e6, 1)


def split(song, out_dir, label):
    out = Path(out_dir) / label
    out.mkdir(parents=True, exist_ok=True)
    link = out / f"{label}.mp3"
    if not link.exists():
        link.symlink_to(song)  # so the converted WAV is named by the label
    res = {"label": label, "free_mem_gb_before": round(available_memory_gb() or -1, 1), "error": None}
    try:
        t = time.time()
        wav = import_audio(link, out)
        res["convert_s"] = round(time.time() - t, 1)
        with WavReader(wav) as r:
            res["song_s"] = round(r.frames / SR, 1)
        sep = HtdemucsSeparator(allow_download=False)
        res["chunk_s"], res["overlap_s"], res["mem_gate_gb"] = sep.chunk_s, sep.overlap_s, sep.min_free_mem_gb
        t = time.time()
        stems = sep.separate(wav, out / "stems")
        res["split_s"] = round(time.time() - t, 1)
        res["peak_mb"] = peak_mb()
        res["stems_mb"] = du_mb(stems.values())
        res["wav_mb"] = du_mb([wav])
        res["add_back_db"] = round(sum_residual_db(wav, stems), 1)
        res["add_back_ok"] = res["add_back_db"] > TOLERANCE_DB
    except Exception as e:  # record, do not hide
        res["error"] = f"{type(e).__name__}: {e}"
        res["peak_mb"] = peak_mb()
    return res


def check_wav(p):
    with wave.open(str(p)) as w:
        return {"seconds": round(w.getnframes() / w.getframerate(), 2), "sample_rate": w.getframerate(),
                "channels": w.getnchannels(), "mb": round(Path(p).stat().st_size / 1e6, 1)}


def mix(out_dir, label):
    out = Path(out_dir) / label
    stems = {s: str(out / "stems" / f"{s}.wav") for s in STEMS}
    exp = out / "exports"
    exp.mkdir(exist_ok=True)
    jobs = {
        "accompaniment_only": (preset("backing", STEMS), {}),
        "vocals_forward": (preset("singers_forward", STEMS), {}),
        "loop_20s": (preset("everything", STEMS), {"start_s": 60.0, "end_s": 80.0}),
        "transpose_minus2": (preset("everything", STEMS), {"semitones": -2.0}),
        "tempo_0.85x": (preset("everything", STEMS), {"tempo": 0.85}),
    }
    with WavReader(out / f"{label}.wav") as r:
        song_s = r.frames / SR
    res = {"label": label, "song_s": round(song_s, 1), "exports": {}}
    for name, (settings, kw) in jobs.items():
        p = exp / f"{name}.wav"
        e = {"error": None}
        try:
            t = time.time()
            export_mix(stems, settings, p, **kw)
            e["time_s"] = round(time.time() - t, 1)
            e.update(check_wav(p))
            want = {"loop_20s": 20.0, "tempo_0.85x": song_s / 0.85}.get(name, song_s)
            e["expected_seconds"] = round(want, 2)
            e["length_ok"] = abs(e["seconds"] - want) <= 0.5 and e["sample_rate"] == SR
        except Exception as ex:
            e["error"] = f"{type(ex).__name__}: {ex}"
        res["exports"][name] = e
    res["peak_mb"] = peak_mb()
    return res


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "split":
        print(json.dumps(split(sys.argv[2], sys.argv[3], sys.argv[4])))
    else:
        print(json.dumps(mix(sys.argv[2], sys.argv[3])))
