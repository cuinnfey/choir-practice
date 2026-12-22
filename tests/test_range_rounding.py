"""Whole-song range: the default end must equal the song, never be past it (v0.1.2 fix)."""
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from util import SR  # noqa: F401  (also puts the repo on sys.path)
from choir_practice.audio import ChoirError, WavReader, WavWriter
from choir_practice.export import _validate, clock, export_mix
from choir_practice.mixer import StemSetting

LENGTHS = [59.4, 59.6, 60.0, 149.0, 149.4, 149.5, 149.6, 149.9, 150.0, 3599.6]


def frames_of(sec):
    return int(round(sec * SR))


def make_stem(path, sec):
    n, done = frames_of(sec), 0
    with WavWriter(path) as w:
        while done < n:
            k = min(SR, n - done)
            t = (np.arange(k) + done) / SR
            w.write(np.stack([0.3 * np.sin(2 * np.pi * 220 * t)] * 2, axis=1))
            done += k


class RangeLogic(unittest.TestCase):
    def test_default_end_is_the_song_for_every_length(self):
        for sec in LENGTHS:
            total = frames_of(sec) / SR
            self.assertEqual(_validate(total, 0.0, None, 0, 1.0), total, sec)

    def test_end_shown_rounded_up_is_clamped_not_rejected(self):
        for sec in LENGTHS:
            total = frames_of(sec) / SR
            shown_up = float(int(total) + 1)          # what the old display rounded to
            end = _validate(total, 0.0, shown_up, 0, 1.0)
            self.assertLessEqual(end, total, sec)
            self.assertEqual(end, total, sec)

    def test_end_within_one_sample_is_accepted(self):
        total = frames_of(149.6) / SR
        self.assertEqual(_validate(total, 0.0, total + 1.0 / SR, 0, 1.0), total)

    def test_display_never_later_than_the_song(self):
        for sec in LENGTHS:
            shown = clock(sec)
            m, s = shown.split(":")
            self.assertLessEqual(int(m) * 60 + int(s), sec, sec)
        self.assertEqual(clock(149.9), "2:29")
        self.assertEqual(clock(3599.6), "59:59")

    def test_far_past_the_end_gets_a_plain_message(self):
        total = frames_of(149.0) / SR
        with self.assertRaises(ChoirError) as c:
            _validate(total, 0.0, 200.0, 0, 1.0)
        self.assertEqual(str(c.exception), "That is after the end of the song. The song is 2:29.")

    def test_loop_start_after_the_end_gets_the_same_message(self):
        total = frames_of(149.0) / SR
        with self.assertRaises(ChoirError) as c:
            _validate(total, 160.0, 170.0, 0, 1.0)
        self.assertIn("after the end of the song", str(c.exception))

    def test_start_must_stay_before_end(self):
        with self.assertRaises(ChoirError):
            _validate(100.0, 50.0, 40.0, 0, 1.0)


class WholeSongExport(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_rng_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def length(self, p):
        with WavReader(p) as r:
            return r.frames

    def test_whole_song_export_length_equals_song_length(self):
        for sec in [59.4, 59.6, 149.5, 149.9]:
            stem = self.tmp / f"s{sec}.wav"
            make_stem(stem, sec)
            n = self.length(stem)
            out = self.tmp / f"o{sec}.wav"
            export_mix({"vocals": str(stem)}, {"vocals": StemSetting()}, out)
            self.assertLessEqual(abs(self.length(out) - n), 1, sec)

    def test_rounded_up_end_exports_whole_song(self):
        stem = self.tmp / "s.wav"
        make_stem(stem, 149.6)
        out = self.tmp / "o.wav"
        export_mix({"vocals": str(stem)}, {"vocals": StemSetting()}, out, start_s=0.0, end_s=150.0)
        self.assertLessEqual(abs(self.length(out) - self.length(stem)), 1)

    def test_tempo_and_key_whole_song_length(self):
        stem = self.tmp / "s.wav"
        make_stem(stem, 59.6)
        n = self.length(stem)
        for tempo, semis in [(0.5, 0), (0.85, -2), (1.0, 2)]:
            out = self.tmp / f"o{tempo}_{semis}.wav"
            export_mix({"vocals": str(stem)}, {"vocals": StemSetting()}, out,
                       semitones=semis, tempo=tempo)
            self.assertAlmostEqual(self.length(out) / SR, n / SR / tempo, delta=0.08, msg=(tempo, semis))


if __name__ == "__main__":
    unittest.main()
