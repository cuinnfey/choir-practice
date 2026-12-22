"""Real HTDemucs on a 30 s synthetic clip. Skipped unless you ask for it:

    CHOIR_RUN_REAL=1 .venv/bin/python -m unittest tests.test_real_htdemucs

Needs the weights already downloaded (it never downloads) and about 2 GB of free memory.
Checks numbers only: stems add back up to the input, and the stem files are the right length.
It does not and cannot judge how the result sounds.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from util import sys as _s  # noqa: F401
from choir_practice.audio import WavReader
from choir_practice.compare import sum_residual_db
from choir_practice.separators import HtdemucsSeparator
from choir_practice.synth import make_demo_song

TOLERANCE_DB = 30.0  # stems must add back to the song within this (higher = closer)


@unittest.skipUnless(os.environ.get("CHOIR_RUN_REAL") == "1", "set CHOIR_RUN_REAL=1 to run the real model")
class RealModel(unittest.TestCase):
    def test_30s_clip_stems_sum_back(self):
        tmp = Path(tempfile.mkdtemp(prefix="choir_real_"))
        try:
            song = make_demo_song(tmp, seconds=30.0)
            sep = HtdemucsSeparator(allow_download=False)
            self.assertTrue(sep.weights_cached(), "weights are not downloaded; this test never downloads")
            stems = sep.separate(song, tmp / "stems")
            self.assertEqual(set(stems), {"drums", "bass", "other", "vocals"})
            with WavReader(song) as r:
                n = r.frames
            for p in stems.values():
                with WavReader(p) as r:
                    self.assertEqual(r.frames, n)
            self.assertGreater(sum_residual_db(song, stems), TOLERANCE_DB)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
