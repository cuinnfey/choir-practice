"""Measure time, peak memory and disk of the mock pipeline on a synthetic song.

    python3 scripts/measure_memory.py [SECONDS]      (default 240 = a 4-minute song)

Peak memory is the process's maximum resident size (resource.getrusage), which only goes up, so
each line is "the peak so far". Scratch audio is written to a temporary folder and removed.
"""
import json
import platform
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from choir_practice.audio import SR  # noqa: E402
from choir_practice.export import export_mix, preset  # noqa: E402
from choir_practice.separators import MockSeparator  # noqa: E402
from choir_practice.synth import STEMS, make_demo_song  # noqa: E402


def mb():
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)


def du(p):
    p = Path(p)
    if p.is_file():
        return round(p.stat().st_size / 1e6, 1)
    return round(sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file()) / 1e6, 1)


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 240.0
    tmp = Path(tempfile.mkdtemp(prefix="choir_mem_"))
    rows = [("python + numpy loaded", 0.0, mb(), None)]
    try:
        t = time.time()
        song = make_demo_song(tmp, seconds=secs)
        rows.append(("make synthetic song + true parts", time.time() - t, mb(), du(tmp)))
        t = time.time()
        stems = MockSeparator().separate(song, tmp / "stems")
        rows.append(("mock split into 4 stems", time.time() - t, mb(), du(tmp / "stems")))
        paths = {k: str(v) for k, v in stems.items()}
        t = time.time()
        export_mix(paths, preset("backing", STEMS), tmp / "a.wav")
        rows.append(("export backing track, whole song", time.time() - t, mb(), du(tmp / "a.wav")))
        t = time.time()
        export_mix(paths, preset("backing", STEMS), tmp / "b.wav", semitones=2, tempo=0.8)
        rows.append(("export backing, +2 steps, 80% speed, whole song", time.time() - t, mb(), du(tmp / "b.wav")))
        t = time.time()
        export_mix(paths, preset("singers_forward", STEMS), tmp / "c.wav", start_s=30, end_s=60,
                   semitones=-3, tempo=0.6)
        rows.append(("export a 30 s loop, -3 steps, 60% speed", time.time() - t, mb(), du(tmp / "c.wav")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = {"machine": platform.platform(), "python": sys.version.split()[0], "numpy": np.__version__,
           "song_seconds": secs,
           "rows": [{"step": s, "seconds": round(x, 1), "peak_mb_so_far": m, "disk_mb": d} for s, x, m, d in rows]}
    print(json.dumps(out, indent=2))


main()
