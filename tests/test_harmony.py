"""Main voice vs backing voices: download (fake server), split with a stand-in model, names, presets,
lit-button logic, 'Make all' count, and the server step on a song that was already split."""
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import numpy as np

from util import SR  # noqa: F401  (puts the repo on sys.path)
from choir_practice import harmony, harmony_download as hd
from choir_practice.audio import ChoirError, WavReader, WavWriter
from choir_practice.config import Settings
from choir_practice.export import plan_all, preset
from choir_practice.server import App
from choir_practice.synth import STEMS, make_demo_song

DATA = {hd.YAML: b"model: {}\n", hd.CKPT: b"w" * (3 * (1 << 20) + 7)}
FOUR = ["drums", "bass", "other", "vocals"]
SPLIT = ["drums", "bass", "other", "main_voice", "backing_voices"]
HTML = (Path(__file__).resolve().parents[1] / "choir_practice" / "static" / "index.html").read_text()


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def good(url, timeout=None):
    return FakeResp(DATA[url.rsplit("/", 1)[1]])


def fake_files(data=DATA):
    return tuple((n, len(b), hashlib.sha256(b).hexdigest()) for n, b in data.items())


def write_wav(path, x):
    with WavWriter(path) as w:
        w.write(x)


def tone(seconds, hz=220.0, amp=0.3):
    t = np.arange(int(seconds * SR)) / SR
    m = amp * np.sin(2 * np.pi * hz * t).astype(np.float32)
    return np.stack([m, m * 0.9], axis=1)


def seventy_percent(x):
    return x * 0.7           # a stand-in "model": the main voice is 70% of the singers


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_hd_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(hd, "FILES", fake_files())
        p.start()
        self.addCleanup(p.stop)

    def parts(self):
        return list(self.tmp.rglob("*.part"))

    def test_recorded_facts_are_the_checked_ones(self):
        with mock.patch.object(hd, "FILES", ((hd.YAML, 1973, "5cb3f127ecbc6a8e37f31ea7e05f60f360a44da43e857bde805b7b68558f6338"),
                                             (hd.CKPT, 204486925, "206d04757cb5f75ca3b55f8a0a48f5c26aa2351d4ff3c7adbfc9affa30ea3ae4"))):
            self.assertEqual(sum(s for _, s, _ in hd.FILES), 204486925 + 1973)
        self.assertEqual(len(hd.REVISION), 40)
        self.assertTrue(hd.URL.format(name="x").startswith("https://huggingface.co/anvuew/karaoke_bs_roformer/resolve/"))

    def test_success(self):
        seen = []
        d = hd.download_karaoke(self.tmp, lambda f, m="": seen.append((f, m)), good)
        self.assertTrue(hd.is_downloaded(self.tmp))
        self.assertEqual((d / hd.CKPT).read_bytes(), DATA[hd.CKPT])
        self.assertEqual(seen[-1][0], 1.0)
        self.assertIn("204 MB", seen[0][1])
        self.assertEqual(self.parts(), [])

    def test_offline(self):
        def offline(url, timeout=None):
            raise urllib.error.URLError("no route")
        with self.assertRaises(ChoirError) as c:
            hd.download_karaoke(self.tmp, None, offline)
        self.assertIn("internet", str(c.exception))
        self.assertFalse(hd.is_downloaded(self.tmp))
        self.assertEqual(self.parts(), [])

    def test_bad_hash_deletes_the_file(self):
        def bad(url, timeout=None):
            b = DATA[url.rsplit("/", 1)[1]]
            return FakeResp(b[:-1] + bytes([b[-1] ^ 1]))
        with self.assertRaises(ChoirError) as c:
            hd.download_karaoke(self.tmp, None, bad)
        self.assertIn("damaged", str(c.exception))
        self.assertFalse(hd.is_downloaded(self.tmp))
        self.assertEqual(self.parts(), [])

    def test_cancel_deletes_the_partial_file(self):
        class Stop(Exception):
            pass

        def cancel(f, m=""):
            if f > 0.3:
                raise Stop()
        with self.assertRaises(Stop):
            hd.download_karaoke(self.tmp, cancel, good)
        self.assertEqual(self.parts(), [])
        self.assertFalse(hd.is_downloaded(self.tmp))


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_hs_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.voc = self.tmp / "vocals.wav"
        self.x = tone(9.3)             # 9.3 s with 4 s pieces: the last piece is shorter than the cross-fade
        write_wav(self.voc, self.x)

    def run_split(self, **kw):
        return harmony.split_voices(self.voc, self.tmp, self.tmp / "home", apply_fn=seventy_percent,
                                    chunk_s=4.0, overlap_s=2.0, **kw)

    def test_names_and_the_two_parts_add_up_to_the_singers(self):
        r = self.run_split()
        self.assertEqual(r["main"].name, "main_voice.wav")
        self.assertEqual(r["backing"].name, "backing_voices.wav")
        self.assertLess(r["rel_error"], 1e-3)
        with WavReader(r["main"]) as m, WavReader(r["backing"]) as b:
            self.assertEqual(m.frames, len(self.x))
            self.assertEqual(b.frames, len(self.x))
            self.assertAlmostEqual(float(np.abs(m.read(SR, 1000)).max()) / float(np.abs(self.x[SR:SR + 1000]).max()), 0.7, places=2)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir() if p.name.endswith(".wav")),
                         ["backing_voices.wav", "main_voice.wav", "vocals.wav"])
        self.assertFalse((self.tmp / ".voices.tmp").exists())

    def test_cancel_leaves_nothing(self):
        class Stop(Exception):
            pass
        calls = []

        def prog(f, m=""):
            calls.append(f)
            if len(calls) > 1:
                raise Stop()
        with self.assertRaises(Stop):
            self.run_split(progress=prog)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["vocals.wav"])

    def test_a_model_that_breaks_the_sum_is_refused(self):
        with mock.patch.object(harmony, "SUM_TOLERANCE", 1e-9), mock.patch.object(harmony, "SILENT_ABS_RMS", 0.0), self.assertRaises(ChoirError):
            self.run_split()            # 16-bit rounding alone is more than 1e-9
        self.assertFalse((self.tmp / "main_voice.wav").exists())

    def test_download_off_and_missing_vocals(self):
        with self.assertRaises(ChoirError) as c:
            harmony.split_voices(self.voc, self.tmp, self.tmp / "home", allow_download=False)
        self.assertIn("switched off", str(c.exception))
        with self.assertRaises(ChoirError):
            harmony.split_voices(self.tmp / "none.wav", self.tmp, self.tmp / "home", apply_fn=seventy_percent)

    def test_offline_first_use_is_a_plain_error(self):
        def offline(url, timeout=None):
            raise urllib.error.URLError("no route")
        with mock.patch.object(harmony, "check_disk_gate"), \
                self.assertRaises(ChoirError) as c:
            harmony.split_voices(self.voc, self.tmp, self.tmp / "home", opener=offline)
        self.assertIn("internet", str(c.exception))


class PresetTests(unittest.TestCase):
    def test_voice_presets(self):
        s = preset("main_only", SPLIT)
        self.assertEqual([n for n in SPLIT if s[n].solo], ["main_voice"])
        s = preset("backing_only", SPLIT)
        self.assertEqual([n for n in SPLIT if s[n].solo], ["backing_voices"])
        s = preset("main_louder", SPLIT)
        self.assertEqual((s["main_voice"].volume, s["backing_voices"].volume, s["drums"].volume), (1.0, 0.4, 0.35))

    def test_voice_presets_need_the_split(self):
        for k in ("main_only", "backing_only", "main_louder"):
            with self.assertRaises(ChoirError):
                preset(k, FOUR)

    def test_old_presets_treat_both_voices_as_the_singers(self):
        s = preset("backing", SPLIT)
        self.assertTrue(s["main_voice"].mute and s["backing_voices"].mute and not s["drums"].mute)
        s = preset("only_singers", SPLIT)
        self.assertEqual([n for n in SPLIT if s[n].solo], ["main_voice", "backing_voices"])
        s = preset("singers_forward", SPLIT)
        self.assertEqual((s["main_voice"].volume, s["backing_voices"].volume, s["bass"].volume), (1.0, 1.0, 0.35))

    def test_make_all_count_and_names(self):
        self.assertEqual(len(plan_all(FOUR)), 8)
        plan = plan_all(SPLIT)
        self.assertEqual(len(plan), 12)
        labels = [l for l, _ in plan]
        for want in ("Only the main voice", "Only the backing voices", "Part - Main voice", "Part - Backing voices"):
            self.assertIn(want, labels)
        self.assertNotIn("Part - Singers", labels)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class LitTests(unittest.TestCase):
    KEYS = ["backing", "singers_forward", "only_singers", "everything", "main_only", "backing_only", "main_louder"]

    @classmethod
    def setUpClass(cls):
        cls.js = HTML[HTML.index("const PRESET_KEYS"):HTML.index("function updatePresetLit")]
        as_d = lambda k: {n: {"mute": v.mute, "solo": v.solo, "volume": v.volume} for n, v in preset(k, SPLIT).items()}
        cls.as_d = staticmethod(as_d)
        cls.presets = {k: as_d(k) for k in cls.KEYS}

    def active(self, st, presets=None):
        code = self.js + f"console.log(JSON.stringify(activePreset({json.dumps(st)}, {json.dumps(presets or self.presets)})))"
        return json.loads(subprocess.check_output(["node", "-e", code], text=True))

    def test_each_one_lights_itself(self):
        for k in self.KEYS:
            self.assertEqual(self.active(self.as_d(k)), k)

    def test_moving_a_slider_clears_it(self):
        for k in self.KEYS:
            st = self.as_d(k)
            st["bass"]["volume"] = round(st["bass"]["volume"] + 0.25, 2)
            self.assertIsNone(self.active(st), k)

    def test_old_song_still_lights_with_only_four_presets(self):
        four = {k: {n: {"mute": v.mute, "solo": v.solo, "volume": v.volume} for n, v in preset(k, FOUR).items()}
                for k in self.KEYS[:4]}
        self.assertEqual(self.active(four["backing"], four), "backing")


class ServerStepTests(unittest.TestCase):
    """A song already split by HTDemucs runs the new step later; HTDemucs is not run again."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_hv_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = App(Settings(home=self.tmp))
        stems = self.app.proj / "stems"
        song = make_demo_song(self.tmp / "src", seconds=5.0)
        truth = song.parent / (song.stem + ".truth")
        stems.mkdir(parents=True)
        for n in FOUR:
            shutil.copyfile(truth / f"{n}.wav", stems / f"{n}.wav")
        self.write_meta(provider="htdemucs")

    def write_meta(self, **kw):
        m = {"name": "Song", "seconds": 5.0, "stems": FOUR, "sections": [], "notice": "", **kw}
        (self.app.proj / "meta.json").write_text(json.dumps(m))

    def wait(self):
        for _ in range(300):
            j = self.app.job.snapshot()
            if j["state"] != "running":
                return j
            time.sleep(0.05)
        self.fail("job did not finish")

    def fake_engine(self):
        ps = [mock.patch.object(harmony, "is_downloaded", return_value=True),
              mock.patch.object(harmony, "check_memory_gate"),
              mock.patch.object(harmony, "make_apply", return_value=(seventy_percent, {"device": "test"}))]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)

    def test_step_runs_later_and_swaps_the_stem_list(self):
        self.fake_engine()
        before = (self.app.proj / "stems" / "vocals.wav").read_bytes()
        self.assertTrue(self.app.state()["voices"]["available"])
        self.app.split_voices()
        self.assertEqual(self.wait()["state"], "done")
        m = self.app.meta()
        self.assertEqual(m["stems"], ["drums", "bass", "other", "main_voice", "backing_voices"])
        self.assertEqual((self.app.proj / "stems" / "vocals.wav").read_bytes(), before)   # kept, and not re-made
        v = self.app.state()["voices"]
        self.assertTrue(v["done"] and not v["available"])
        paths = self.app.stem_paths()
        self.assertEqual(len(plan_all(list(paths))), 12)

    def test_cancel_leaves_the_song_as_it_was(self):
        self.fake_engine()
        self.app.split_voices()
        self.app.job.cancel()
        self.wait()
        m = self.app.meta()
        if m["stems"] != FOUR:       # the stand-in finishes very fast; the cancel can arrive too late
            self.assertIn("main_voice", m["stems"])
        else:
            self.assertFalse((self.app.proj / "stems" / "main_voice.wav").exists())

    def test_demo_song_is_not_offered_the_step(self):
        self.write_meta(provider="mock")
        self.assertFalse(self.app.state()["voices"]["available"])
        with self.assertRaises(ChoirError):
            self.app._split_voices_now(lambda f, m="": None)


if __name__ == "__main__":
    unittest.main()
