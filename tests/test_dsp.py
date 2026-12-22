import tempfile
import unittest
from pathlib import Path

import numpy as np

from util import cents, dominant_hz
from choir_practice.audio import SR, WavReader, WavWriter
from choir_practice.dsp import soft_limit, transform_block, transform_file
from choir_practice.synth import sine


class PitchAndTempo(unittest.TestCase):
    def test_transpose_up_two_steps(self):
        y = transform_block(sine(440, 4), 2, 1.0)
        self.assertEqual(len(y), 4 * SR)
        self.assertLess(abs(cents(dominant_hz(y), 440 * 2 ** (2 / 12))), 10)

    def test_transpose_down_five_steps(self):
        y = transform_block(sine(440, 4), -5, 1.0)
        self.assertLess(abs(cents(dominant_hz(y), 440 * 2 ** (-5 / 12))), 10)

    def test_slower_keeps_pitch_and_doubles_length(self):
        y = transform_block(sine(440, 3), 0, 0.5)
        self.assertAlmostEqual(len(y) / SR, 6.0, delta=0.06)
        self.assertLess(abs(cents(dominant_hz(y), 440)), 10)

    def test_faster_length(self):
        y = transform_block(sine(440, 4), 0, 1.25)
        self.assertAlmostEqual(len(y) / SR, 3.2, delta=0.04)

    def test_both_together(self):
        y = transform_block(sine(440, 4), 3, 0.8)
        self.assertAlmostEqual(len(y) / SR, 5.0, delta=0.06)
        self.assertLess(abs(cents(dominant_hz(y), 440 * 2 ** (3 / 12))), 10)

    def test_chunked_file_has_right_length_pitch_and_no_dropout_at_seams(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "a.wav", Path(d) / "b.wav"
            with WavWriter(src) as w:
                w.write(sine(440, 25))
            with WavReader(src) as r, WavWriter(dst) as w:
                transform_file(r, w, 2, 0.8, chunk_s=10, overlap_s=1)
            with WavReader(dst) as r:
                y = r.read(0, r.frames)
            self.assertAlmostEqual(len(y) / SR, 25 / 0.8, delta=0.1)
            self.assertLess(abs(cents(dominant_hz(y, 3, 3), 440 * 2 ** (2 / 12))), 10)
            # seams sit near 10/0.8 = 12.5 s and 25 s: loudness must not dip there
            def rms(t):
                s = y[int(t * SR): int((t + 0.2) * SR)]
                return float(np.sqrt((s ** 2).mean()))
            base = rms(6.0)
            for seam in (12.5, 25.0):
                for t in np.arange(seam - 1.0, seam + 0.6, 0.2):
                    self.assertGreater(rms(t), 0.8 * base, f"dip near {t:.1f}s")


class Headroom(unittest.TestCase):
    def test_soft_limit_leaves_quiet_samples_alone_and_stays_under_ceiling(self):
        x = np.array([[0.0], [0.5], [-0.85], [0.9], [-1.0], [3.0]], np.float32)
        y = soft_limit(x)
        np.testing.assert_array_equal(y[:3], x[:3])
        self.assertLessEqual(float(np.abs(y).max()), 0.97 + 1e-6)  # float32 rounds 0.97 up a hair
        self.assertTrue(np.all(np.sign(y) == np.sign(x)))
        self.assertLessEqual(abs(float(y[3, 0])), 0.9)  # never louder than it came in

    def test_loud_file_stays_under_full_scale_after_key_and_tempo_change(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "a.wav", Path(d) / "b.wav"
            x = np.clip(sine(220, 6) * 1.8, -1, 1)  # a hot, clipped-looking source
            with WavWriter(src) as w:
                w.write(x)
            with WavReader(src) as r, WavWriter(dst) as w:
                transform_file(r, w, -2, 0.85, chunk_s=3, overlap_s=1)
            with WavReader(dst) as r:
                y = r.read(0, r.frames)
            self.assertLessEqual(float(np.abs(y).max()), 0.9705)
            self.assertEqual(int((np.abs(y) >= 0.999).sum()), 0)


if __name__ == "__main__":
    unittest.main()
