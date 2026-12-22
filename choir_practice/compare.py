"""Quality comparison harness: run two providers on the same song, write a side-by-side report.

    python -m choir_practice.compare SONG.wav mock htdemucs --out OUTDIR [--reference TRUTH_DIR]

Each provider runs in its own child process so its peak memory is measured on its own.
Measured: wall time, peak memory (resource.getrusage), stems written, how well the stems add up
to the input song (dB), and, only if reference stems exist, SDR per stem (dB, higher is better).
Not measured: how the result SOUNDS. Numbers say nothing about musical quality.
Online providers are never called from here ("not run").
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from .audio import SR, WavReader, to_stereo
from .cloud import CLOUD_CLASSES
from .config import Settings
from .guard import separate_song

CAP_DB = 100.0


def _db(num: float, den: float) -> float:
    if den <= 0:
        return CAP_DB
    if num <= 0:
        return -CAP_DB
    return min(CAP_DB, 10 * math.log10(num / den))


def sdr(ref_path, est_path) -> float:
    """Signal-to-distortion ratio of an estimate against its reference, in dB (streamed)."""
    num = den = 0.0
    with WavReader(ref_path) as a, WavReader(est_path) as b:
        n = min(a.frames, b.frames)
        for pos in range(0, n, SR * 10):
            c = min(SR * 10, n - pos)
            x = to_stereo(a.read(pos, c)).astype(np.float64)
            y = to_stereo(b.read(pos, c)).astype(np.float64)
            num += float((x * x).sum())
            den += float(((x - y) ** 2).sum())
    return _db(num, den)


def sum_residual_db(song, stems: dict) -> float:
    """How well do the stems add back up to the song? (dB, higher is closer)"""
    readers = {k: WavReader(v) for k, v in stems.items()}
    num = den = 0.0
    try:
        with WavReader(song) as s:
            n = min([s.frames] + [r.frames for r in readers.values()])
            for pos in range(0, n, SR * 10):
                c = min(SR * 10, n - pos)
                x = to_stereo(s.read(pos, c)).astype(np.float64)
                tot = sum(to_stereo(r.read(pos, c)).astype(np.float64) for r in readers.values())
                num += float((x * x).sum())
                den += float(((x - tot) ** 2).sum())
    finally:
        for r in readers.values():
            r.close()
    return _db(num, den)


def peak_mb() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return r / (1024 * 1024) if sys.platform == "darwin" else r / 1024


def _child(provider: str, song: str, out: str) -> None:
    settings = Settings.load()
    t0 = time.time()
    try:
        res = separate_song(Path(song), Path(out), provider, settings, consent=False)
        info = {"ok": True, "stems": {k: str(v) for k, v in res.stems.items()}}
    except Exception as e:  # report, do not crash the harness
        info = {"ok": False, "error": str(e)}
    info.update(seconds=round(time.time() - t0, 2), peak_mb=round(peak_mb(), 1))
    print("RESULT " + json.dumps(info))


def run_provider(provider: str, song: Path, out: Path, reference: Path | None) -> dict:
    if provider in CLOUD_CLASSES:
        return {"provider": provider, "ok": False, "error": "not run (online providers are never called by the harness)"}
    out.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([sys.executable, "-m", "choir_practice.compare", "--child", provider, str(song), str(out)],
                       capture_output=True, text=True)
    line = next((l for l in p.stdout.splitlines() if l.startswith("RESULT ")), None)
    if line is None:
        return {"provider": provider, "ok": False, "error": (p.stderr or "no result").strip()[-300:]}
    info = json.loads(line[7:])
    info["provider"] = provider
    if info["ok"]:
        stems = {k: Path(v) for k, v in info["stems"].items()}
        info["sum_db"] = round(sum_residual_db(song, stems), 1)
        if reference:
            info["sdr"] = {k: round(sdr(reference / f"{k}.wav", v), 1)
                           for k, v in stems.items() if (reference / f"{k}.wav").is_file()}
    return info


def report(song: Path, a: dict, b: dict, reference: Path | None) -> str:
    with WavReader(song) as r:
        length = r.seconds

    def cell(d, key, fmt="{}"):
        if not d.get("ok"):
            return "not run"
        v = d.get(key)
        return fmt.format(v) if v is not None else "n/a"

    def sdr_cell(d):
        if not d.get("ok"):
            return "not run"
        if not reference:
            return "no reference stems given"
        s = d.get("sdr") or {}
        return ", ".join(f"{k} {v:.1f}" for k, v in s.items()) or "no matching stems"

    rows = [
        ("Where it runs", lambda d: "online" if d["provider"] in CLOUD_CLASSES else "this Mac"),
        ("Worked", lambda d: "yes" if d.get("ok") else "no: " + d.get("error", "")[:120]),
        ("Wall time (s)", lambda d: cell(d, "seconds")),
        ("Peak memory (MB)", lambda d: cell(d, "peak_mb")),
        ("Stems written", lambda d: ", ".join(d["stems"]) if d.get("ok") else "not run"),
        ("Stems add back up to song (dB, higher = closer)", lambda d: cell(d, "sum_db")),
        ("SDR per stem vs reference (dB, higher = closer)", sdr_cell),
    ]
    out = [f"# Splitter comparison", "",
           f"Song length: {length:.1f} s. Machine: {platform.platform()} ({platform.machine()}).",
           "Measured numbers only. How it SOUNDS was not judged.", "",
           f"| Measure | {a['provider']} | {b['provider']} |", "|---|---|---|"]
    for name, fn in rows:
        out.append(f"| {name} | {fn(a)} | {fn(b)} |")
    out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="choir_practice.compare")
    ap.add_argument("--child", nargs=3, metavar=("PROVIDER", "SONG", "OUT"))
    ap.add_argument("song", nargs="?")
    ap.add_argument("a", nargs="?")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--out", default="compare_out")
    ap.add_argument("--reference")
    args = ap.parse_args(argv)
    if args.child:
        _child(*args.child)
        return 0
    if not (args.song and args.a and args.b):
        ap.error("need SONG PROVIDER_A PROVIDER_B")
    out = Path(args.out)
    ref = Path(args.reference) if args.reference else None
    song = Path(args.song)
    ra = run_provider(args.a, song, out / args.a, ref)
    rb = run_provider(args.b, song, out / args.b, ref)
    text = report(song, ra, rb, ref)
    (out / "compare_report.md").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
