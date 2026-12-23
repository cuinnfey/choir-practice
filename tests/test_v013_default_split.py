"""v0.1.3: every new song runs both steps (band/singers, then main voice/backing voices); step 2 can fail
without costing the song; an old song gets a one-time question. Fake splitters and a fake model, no network."""
import json
import shutil
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from util import SR  # noqa: F401  (puts the repo on sys.path)
from choir_practice import harmony, server
from choir_practice.audio import ChoirError
from choir_practice.config import Settings
from choir_practice.guard import SeparationResult
from choir_practice.server import App
from choir_practice.synth import make_demo_song

FOUR = ["drums", "bass", "other", "vocals"]
TRUTH = [None]     # folder with the demo song's known parts, set per test


def fake_step1(song, out_dir, provider, settings, consent=False, progress=None, **kw):
    truth = TRUTH[0]
    out_dir.mkdir(parents=True, exist_ok=True)
    stems = {}
    for i, n in enumerate(FOUR):
        shutil.copyfile(truth / f"{n}.wav", out_dir / f"{n}.wav")
        stems[n] = out_dir / f"{n}.wav"
        if progress:
            progress((i + 1) / 4, f"Splitting: part {i + 1} of 4")
    return SeparationResult(stems, "htdemucs")


class DefaultSplit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_v13_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = App(Settings(home=self.tmp / "home"))
        self.app.settings.home.mkdir(parents=True)
        self.song = make_demo_song(self.tmp / "up", seconds=20.0, name="upload")
        TRUTH[0] = self.song.parent / "upload.truth"
        self.msgs = []
        orig = self.app.job.start

        def start(kind, fn):          # record every message the page would see
            def wrapped(prog):
                return fn(lambda f, m="": (self.msgs.append(m), prog(f, m)))
            orig(kind, wrapped)
        self.app.job.start = start
        p = mock.patch.object(server, "separate_song", fake_step1)
        p.start()
        self.addCleanup(p.stop)

    def engine(self, apply=None, device="test", downloaded=True, gate=None):
        ps = [mock.patch.object(harmony, "is_downloaded", return_value=downloaded),
              mock.patch.object(harmony, "check_memory_gate", side_effect=gate),
              mock.patch.object(harmony, "check_disk_gate"),
              mock.patch.object(server, "is_downloaded", return_value=downloaded),
              mock.patch.object(server, "check_disk_gate"),
              mock.patch.object(server.HtdemucsSeparator, "weights_cached", return_value=True),
              mock.patch.object(harmony, "make_apply", return_value=(apply or (lambda x: x * 0.7), {"device": device}))]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)

    def run_upload(self):
        self.app.open_upload(self.song, "Upload.wav", "htdemucs", False)
        for _ in range(400):
            j = self.app.job.snapshot()
            if j["state"] != "running":
                return j
            time.sleep(0.05)
        self.fail("job did not finish")

    def test_both_steps_run_with_plain_messages(self):
        self.engine()
        j = self.run_upload()
        self.assertEqual(j["state"], "done", j)
        m = self.app.meta()
        self.assertEqual(m["stems"], ["drums", "bass", "other", "main_voice", "backing_voices"])
        self.assertIn(server.STEP1, self.msgs)
        self.assertIn(harmony.STEP2, self.msgs)
        self.assertLess(self.msgs.index(server.STEP1), self.msgs.index(harmony.STEP2))
        self.assertFalse(self.app.state()["voices"]["ask"])
        self.assertEqual(m["notice"], "")

    def test_progress_never_goes_backwards(self):
        self.engine()
        seen = []
        orig = self.app.job.start

        def start(kind, fn):
            orig(kind, lambda prog: fn(lambda f, m="": (seen.append(f), prog(f, m))))
        self.app.job.start = start
        self.run_upload()
        self.assertEqual(seen, sorted(seen))

    def test_second_model_offline_keeps_the_song(self):
        self.engine(downloaded=False)
        with mock.patch.object(server.harmony_download, "download_karaoke",
                               side_effect=ChoirError("I could not reach the internet.")):
            j = self.run_upload()
        self.assertEqual(j["state"], "done")
        m = self.app.meta()
        self.assertEqual(m["stems"], FOUR)
        note = self.app.state()["song"]["notice"]
        self.assertIn("press 'Yes, split them'", note)
        self.assertNotIn("next song", note)
        self.assertIn("internet", note)
        self.assertTrue(self.app.state()["voices"]["ask"])       # M1: the question offers the retry
        self.assertFalse(list((self.app.proj / "stems").glob(".voices*")))

    def test_cancel_in_step_2_keeps_the_song(self):
        def apply(x):
            self.app.job.cancel()
            return x * 0.7
        self.engine(apply=apply)
        j = self.run_upload()
        self.assertEqual(j["state"], "done")
        m = self.app.meta()
        self.assertEqual(m["stems"], FOUR)
        self.assertIn("You stopped step 2", self.app.state()["song"]["notice"])
        self.assertTrue(self.app.state()["voices"]["ask"])
        self.assertFalse((self.app.proj / "stems" / "main_voice.wav").exists())

    def test_short_memory_refuses_politely(self):
        self.engine(gate=ChoirError("Your Mac is too busy to split a song right now."))
        j = self.run_upload()
        self.assertEqual(j["state"], "done")
        self.assertIn("too busy", self.app.state()["song"]["notice"])
        self.assertTrue(self.app.state()["voices"]["ask"])

    def test_a_crash_in_step_2_is_a_plain_note(self):
        def boom(x):
            raise MemoryError()
        self.engine(apply=boom)
        with mock.patch("traceback.print_exc"):
            j = self.run_upload()
        self.assertEqual(j["state"], "done")
        self.assertIn("something went wrong", self.app.state()["song"]["notice"])
        self.assertEqual(self.app.meta()["stems"], FOUR)

    def test_cpu_is_the_default_and_says_how_long(self):
        self.engine(device="cpu")
        self.run_upload()
        self.assertFalse([m for m in self.msgs if "short of free memory" in m or "slower processor" in m])
        self.assertIn("about 4 minutes", harmony._msg({"device": "cpu", "why": "default"}, 241))
        self.assertEqual(harmony._msg({"device": "mps"}, 241), harmony.STEP2)
        self.assertNotIn("short of free memory", harmony._msg({"device": "cpu", "why": "default"}, 60))
        self.assertIn("no usable Apple graphics chip", harmony._msg({"device": "cpu", "why": "nogpu"}, 60))
        self.assertEqual(server.ETA_CPU, 1.3)

    def test_device_choice(self):
        pick = harmony.pick_device
        self.assertEqual(pick(True), ("cpu", "default"))          # the GPU is never chosen on its own
        self.assertEqual(pick(False), ("cpu", "default"))
        self.assertEqual(pick(True, "mps"), ("mps", ""))          # CHOIR_VOICE_DEVICE=mps
        self.assertEqual(pick(False, "mps"), ("cpu", "nogpu"))
        self.assertEqual(pick(True, "cpu"), ("cpu", "forced"))

    def test_old_song_gets_a_one_time_question(self):
        self.engine()
        stems = self.app.proj / "stems"
        stems.mkdir(parents=True)
        truth = self.song.parent / "upload.truth"
        for n in FOUR:
            shutil.copyfile(truth / f"{n}.wav", stems / f"{n}.wav")
        (self.app.proj / "meta.json").write_text(json.dumps(
            {"name": "Old", "seconds": 6.0, "stems": FOUR, "sections": [], "notice": "", "provider": "htdemucs"}))
        self.assertTrue(self.app.state()["voices"]["ask"])
        self.app.voices_declined()
        v = self.app.state()["voices"]
        self.assertFalse(v["ask"])
        self.assertTrue(v["available"])        # the code path stays for a later upgrade
        self.app.split_voices()
        for _ in range(200):
            if self.app.job.snapshot()["state"] != "running":
                break
            time.sleep(0.05)
        self.assertIn("main_voice", self.app.meta()["stems"])

    def test_page_has_no_tick_box_or_later_button(self):
        html = (Path(server.__file__).parent / "static" / "index.html").read_text()
        for gone in ("wantvoices", "splitvoices", "Also split the main voice"):
            self.assertNotIn(gone, html)
        self.assertIn("Split the main voice from the backing voices for this song?", html)


if __name__ == "__main__":
    unittest.main()
