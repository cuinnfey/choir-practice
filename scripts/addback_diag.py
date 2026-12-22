"""Why do some songs fail the stems-add-back check? Splits a song with the app's HTDemucs
settings but keeps the raw float stems in memory (about 100 MB each), then measures the add-back
in dB four ways. Private testing; output is one JSON line with a label, never a file name.

    .venv/bin/python scripts/addback_diag.py SONG_WAV LABEL
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from choir_practice import separators  # noqa: E402
from choir_practice.audio import WavReader, to_stereo  # noqa: E402
from choir_practice.separators import HtdemucsSeparator  # noqa: E402


class MemWriter:
    """Stand-in for WavWriter that keeps float blocks."""
    channels = 2
    registry = []

    def __init__(self, path, *a, **k):
        self.blocks = []
        MemWriter.registry.append((Path(path).stem, self))

    def write(self, b):
        self.blocks.append(np.asarray(b, np.float32).copy())

    def close(self):
        pass


def db(x, y):
    return round(10 * np.log10(float((x ** 2).sum()) / max(float(((x - y) ** 2).sum()), 1e-20)), 1)


def main(wav, label):
    separators.WavWriter = MemWriter
    HtdemucsSeparator(allow_download=False).separate(wav, Path("/tmp/unused_diag"))
    stems = {n: np.concatenate(w.blocks) for n, w in MemWriter.registry}
    with WavReader(wav) as r:
        x = to_stereo(r.read(0, r.frames)).astype(np.float64)
    n = min(len(x), *[len(s) for s in stems.values()])
    x = x[:n]
    tot = sum(s[:n].astype(np.float64) for s in stems.values())
    clip = sum(np.clip(s[:n], -1, 1).astype(np.float64) for s in stems.values())
    q16 = sum((np.round(np.clip(s[:n], -1, 1) * 32767) / 32767).astype(np.float64) for s in stems.values())
    res = {
        "label": label,
        "song_samples_at_full_scale": int((np.abs(x) >= 0.9999).sum()),
        "stem_samples_over_1": {k: int((np.abs(s) > 1).sum()) for k, s in stems.items()},
        "stem_peak": {k: round(float(np.abs(s).max()), 3) for k, s in stems.items()},
        "addback_db_float_stems": db(x, tot),
        "addback_db_float_stems_clipped_to_1": db(x, clip),
        "addback_db_16bit_as_written_today": db(x, q16),
    }
    sr = 44100
    res["addback_db_per_10s"] = [db(x[i:i + 10 * sr], tot[i:i + 10 * sr]) for i in range(0, n, 10 * sr)
                                 if len(x[i:i + 10 * sr]) > sr]
    res["first_10s_per_second"] = [(db(x[i * sr:(i + 1) * sr], tot[i * sr:(i + 1) * sr]),
                                    round(float(np.sqrt((x[i * sr:(i + 1) * sr] ** 2).mean())), 4))
                                   for i in range(10) if len(x) > (i + 1) * sr]
    other_fix = {k: s[:n].astype(np.float64) for k, s in stems.items()}
    other_fix["other"] = other_fix["other"] + (x - tot)
    q = sum(np.round(np.clip(s, -1, 1) * 32767) / 32767 for s in other_fix.values())
    res["addback_db_residual_added_to_other_16bit"] = db(x, q)
    res["other_peak_after_residual"] = round(float(np.abs(other_fix["other"]).max()), 3)
    res["residual_rms_vs_song_rms_db"] = round(20 * np.log10(float(np.sqrt(((x - tot) ** 2).mean())) /
                                                            float(np.sqrt((x ** 2).mean()))), 1)
    seam = np.zeros(n, bool)
    for s in range(60 * sr, n, 60 * sr):
        seam[s - 2 * sr:s + 2 * sr] = True
    res["addback_db_at_60s_seams"] = db(x[seam], tot[seam])
    res["addback_db_away_from_seams"] = db(x[~seam], tot[~seam])
    print(json.dumps(res))


main(sys.argv[1], sys.argv[2])
