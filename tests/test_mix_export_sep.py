import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from util import cents, dominant_hz
from choir_practice.audio import SR, ChoirError, WavReader, WavWriter
from choir_practice.compare import sdr, sum_residual_db
from choir_practice.export import export_mix, preset, unique_path
from choir_practice.mixer import StemSetting, effective_gains
from choir_practice.separators import (HtdemucsSeparator, MockSeparator, RoformerSeparator,
                                       check_disk_gate)
from choir_practice.synth import STEMS, make_demo_song, sine


def read_all(p):
    with WavReader(p) as r:
        return r.read(0, r.frames)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="choir_test_"))
        cls.song = make_demo_song(cls.tmp, seconds=20.0)
        cls.truth = cls.tmp / "demo_song.truth"
        cls.stems = MockSeparator().separate(cls.song, cls.tmp / "stems")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)


class MixerTests(unittest.TestCase):
    def test_gains(self):
        s = {"a": StemSetting(), "b": StemSetting(volume=0.5), "c": StemSetting(mute=True)}
        self.assertEqual(effective_gains(s), {"a": 1.0, "b": 0.5, "c": 0.0})
        s["b"].solo = True
        self.assertEqual(effective_gains(s), {"a": 0.0, "b": 0.5, "c": 0.0})
        s["b"].mute = True  # soloed and muted: silent
        self.assertEqual(sum(effective_gains(s).values()), 0.0)


class Mock(Base):
    def test_stems_add_up_to_song(self):
        self.assertEqual(set(self.stems), set(STEMS))
        self.assertGreater(sum_residual_db(self.song, self.stems), 60)

    def test_mock_refuses_real_song(self):
        real = self.tmp / "other.wav"
        with WavWriter(real) as w:
            w.write(sine(440, 1))
        with self.assertRaises(ChoirError) as c:
            MockSeparator().separate(real, self.tmp / "x")
        self.assertIn("demo song", str(c.exception))

    def test_sdr_measures_difference(self):
        self.assertGreater(sdr(self.truth / "vocals.wav", self.stems["vocals"]), 60)
        self.assertLess(sdr(self.truth / "vocals.wav", self.stems["bass"]), 5)

    def test_roformer_is_a_slot(self):
        with self.assertRaises(ChoirError):
            RoformerSeparator().separate(self.song, self.tmp / "y")


class Export(Base):
    def paths(self):  # noqa
        return {k: str(v) for k, v in self.stems.items()}

    def test_backing_track_is_the_other_three_parts(self):
        out = self.tmp / "backing.wav"
        export_mix(self.paths(), preset("backing", STEMS), out)
        expect = sum(read_all(self.truth / f"{n}.wav") for n in ("drums", "bass", "other"))
        got = read_all(out)
        self.assertEqual(got.shape, expect.shape)
        self.assertLess(float(np.abs(got - expect).max()), 2e-3)

    def test_solo_singers(self):
        out = self.tmp / "solo.wav"
        export_mix(self.paths(), preset("only_singers", STEMS), out)
        self.assertLess(float(np.abs(read_all(out) - read_all(self.truth / "vocals.wav")).max()), 2e-3)

    def test_loop_section_length(self):
        out = self.tmp / "loop.wav"
        export_mix(self.paths(), preset("everything", STEMS), out, start_s=4.0, end_s=9.5)
        self.assertEqual(len(read_all(out)), int(5.5 * SR))

    def test_slow_and_transposed_export(self):
        out = self.tmp / "slow.wav"
        export_mix(self.paths(), preset("only_singers", STEMS), out, start_s=2.0, end_s=6.0,
                   semitones=2, tempo=0.5)
        self.assertAlmostEqual(len(read_all(out)) / SR, 8.0, delta=0.08)

    def test_exact_pitch_through_the_whole_pipeline(self):
        # a pure 440 Hz 'stem' goes through mix + loop + transpose + slow-down
        d = self.tmp / "pure"
        with WavWriter(d / "tone.wav") as w:
            w.write(sine(440, 12))
        out = d / "o.wav"
        export_mix({"tone": str(d / "tone.wav")}, {"tone": StemSetting()}, out, start_s=1, end_s=9,
                   semitones=-2, tempo=0.75)
        y = read_all(out)
        self.assertAlmostEqual(len(y) / SR, 8 / 0.75, delta=0.1)
        self.assertLess(abs(cents(dominant_hz(y, 1, 3), 440 * 2 ** (-2 / 12))), 10)

    def test_loud_settings_do_not_clip(self):
        s = {n: StemSetting(volume=2.0) for n in STEMS}
        out = self.tmp / "loud.wav"
        export_mix(self.paths(), s, out)
        self.assertLessEqual(float(np.abs(read_all(out)).max()), 1.0)

    def test_plain_errors(self):
        p = self.paths()
        s = preset("everything", STEMS)
        cases = [dict(start_s=5, end_s=2), dict(start_s=0, end_s=999), dict(semitones=40), dict(tempo=5),
                 dict(start_s=1, end_s=1.1)]
        for kw in cases:
            with self.assertRaises(ChoirError, msg=str(kw)):
                export_mix(p, s, self.tmp / "e.wav", **kw)
        for n in s:
            s[n].mute = True
        with self.assertRaises(ChoirError):
            export_mix(p, s, self.tmp / "e.wav")
        with self.assertRaises(ChoirError):
            export_mix({}, {}, self.tmp / "e.wav")

    def test_never_overwrites(self):
        (self.tmp / "a.wav").write_bytes(b"x")
        self.assertEqual(unique_path(self.tmp, "a", ".wav").name, "a (2).wav")

    @unittest.skipUnless(shutil.which("afconvert"), "afconvert (macOS) not available")
    def test_m4a(self):
        out = self.tmp / "o.m4a"
        export_mix(self.paths(), preset("everything", STEMS), out, start_s=0, end_s=3, fmt="m4a")
        self.assertGreater(out.stat().st_size, 1000)

    def test_scratch_is_cleaned(self):
        scratch = self.tmp / "scr"
        scratch.mkdir()
        export_mix(self.paths(), preset("everything", STEMS), self.tmp / "z.wav", end_s=3,
                   semitones=1, scratch=scratch)
        self.assertEqual(list(scratch.iterdir()), [])


class Htdemucs(Base):
    def test_chunked_streaming_with_a_stand_in_model(self):
        # stand-in model: 'bass' = first half of the signal, 'rest' = the other half. They sum to input.
        def fake(chunk, mean, std):
            return np.stack([chunk * 0.5, chunk * 0.5])
        sep = HtdemucsSeparator(chunk_s=6, overlap_s=1, apply_fn=fake, sources=["a", "b"], min_free_mem_gb=0)
        calls = []
        out = sep.separate(self.song, self.tmp / "dm", progress=lambda f, m="": calls.append(f))
        self.assertGreater(sum_residual_db(self.song, out), 60)
        self.assertEqual(len(read_all(out["a"])), len(read_all(self.song)))
        self.assertAlmostEqual(calls[-1], 1.0)

    def test_last_piece_shorter_than_the_cross_fade(self):
        # 4 s pieces, 2 s cross-fade. Song lengths whose last piece is tiny, exactly the fade, just over it, or whole.
        def fake(chunk, mean, std):
            return np.stack([chunk * 0.5, chunk * 0.5])
        t = np.arange(SR * 30) / SR
        full = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        for extra in (0.0, 0.01, 0.5, 1.5, 2.0, 2.01, 3.0):
            n = int((12 + extra) * SR)
            src = self.tmp / "tail.wav"
            with WavWriter(src) as w:
                w.write(np.stack([full[:n], full[:n]], axis=1))
            sep = HtdemucsSeparator(chunk_s=4, overlap_s=2, apply_fn=fake, sources=["a", "b"], min_free_mem_gb=0)
            out = sep.separate(src, self.tmp / "tail_out")
            a, b, orig = read_all(out["a"]), read_all(out["b"]), read_all(src)
            self.assertEqual(len(a), len(orig), extra)
            self.assertLess(float(np.abs(a + b - orig).max()), 2e-4, f"extra={extra}")

    def test_disk_gate_refuses(self):
        with self.assertRaises(ChoirError) as c:
            check_disk_gate(min_free_gb=10 ** 9)
        self.assertIn("free", str(c.exception))

    def test_download_off_by_default(self):
        try:
            import demucs  # noqa: F401
            self.skipTest("demucs is installed here")
        except ImportError:
            pass
        with self.assertRaises(ChoirError) as c:
            HtdemucsSeparator().separate(self.song, self.tmp / "no")
        self.assertIn("not installed", str(c.exception))


if __name__ == "__main__":
    unittest.main()
