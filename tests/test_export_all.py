"""'Make all practice tracks': names, count, no overwrite, cancel cleanup, disk full, and one run through the engine."""
import errno
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from util import SR  # noqa: F401  (puts the repo on sys.path)
from choir_practice import export as exp
from choir_practice.audio import ChoirError
from choir_practice.config import Settings
from choir_practice.export import export_all, plan_all
from choir_practice.server import App, Cancelled
from choir_practice.separators import MockSeparator
from choir_practice.synth import STEMS, make_demo_song

EIGHT = ["Song - Without the singers.wav", "Song - Singers louder.wav", "Song - Only the singers.wav",
         "Song - Everything.wav", "Song - Part - Singers.wav", "Song - Part - Drums.wav",
         "Song - Part - Bass.wav", "Song - Part - Other instruments.wav"]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="choir_all_"))
        song = make_demo_song(cls.tmp, seconds=6.0)
        cls.stems = {k: str(v) for k, v in MockSeparator().separate(song, cls.tmp / "stems").items()}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="choir_allout_"))
        self.addCleanup(shutil.rmtree, self.out, True)

    def names(self, d):
        return sorted(p.name for p in d.iterdir())


class ExportAll(Base):
    def test_plan_has_four_presets_and_four_parts(self):
        self.assertEqual(len(plan_all(list(STEMS))), 8)
        self.assertEqual(len(plan_all(["drums", "bass"])), 3)   # no singers: only "Everything" plus 2 parts

    def test_names_and_count_and_folder(self):
        r = export_all(self.stems, "Song", self.out, scratch=self.out)
        d = self.out / "Song"
        self.assertEqual(r["folder"], str(d))
        self.assertEqual(r["count"], 8)
        self.assertEqual(self.names(d), sorted(EIGHT))

    def test_unchanged_settings_give_the_whole_song(self):
        from choir_practice.audio import WavReader
        export_all(self.stems, "Song", self.out, scratch=self.out)
        with WavReader(self.out / "Song" / "Song - Everything.wav") as r, WavReader(self.stems["vocals"]) as v:
            self.assertLessEqual(abs(r.frames - v.frames), 1)

    def test_key_and_speed_only_when_changed_and_named(self):
        export_all(self.stems, "Song", self.out, semitones=2, tempo=0.8, scratch=self.out)
        n = self.names(self.out / "Song")
        self.assertIn("Song - Everything - 80% speed - +2 steps.wav", n)
        self.assertEqual(len(n), 8)

    def test_never_overwrites(self):
        export_all(self.stems, "Song", self.out, scratch=self.out)
        d = self.out / "Song"
        before = {p.name: p.stat().st_mtime_ns for p in d.iterdir()}
        r = export_all(self.stems, "Song", self.out, scratch=self.out)
        self.assertEqual(r["count"], 8)
        self.assertEqual(len(list(d.iterdir())), 16)
        self.assertIn("Song - Everything (2).wav", self.names(d))
        for p in d.iterdir():
            if p.name in before:
                self.assertEqual(p.stat().st_mtime_ns, before[p.name])

    def test_song_name_is_made_safe(self):
        export_all(self.stems, "A/B: song", self.out, scratch=self.out)
        self.assertEqual(len(list(self.out.iterdir())), 1)
        self.assertNotIn("/", self.names(self.out)[0])

    def test_progress_says_which_file(self):
        msgs = []
        export_all(self.stems, "Song", self.out, scratch=self.out, progress=lambda f, m="": msgs.append((f, m)))
        self.assertIn("Saving 1 of 8", [m for _, m in msgs])
        self.assertIn("Saving 8 of 8", [m for _, m in msgs])
        fr = [f for f, _ in msgs]
        self.assertEqual(fr, sorted(fr))
        self.assertLessEqual(max(fr), 1.0)

    def test_cancel_deletes_the_file_being_written_and_keeps_finished_ones(self):
        seen = {"n": 0}

        def prog(f, m=""):
            if m == "Saving 3 of 8" and f > 2 / 8 + 0.01:     # in the middle of file 3
                raise Cancelled("stop")
        with self.assertRaises(Cancelled) as c:
            export_all(self.stems, "Song", self.out, scratch=self.out, progress=prog)
        d = self.out / "Song"
        self.assertEqual(self.names(d), sorted(EIGHT[:2]))
        self.assertEqual(len(c.exception.saved), 2)
        self.assertEqual([p.name for p in self.out.iterdir()], ["Song"])   # no scratch left

    def test_cancel_before_the_first_file(self):
        def prog(f, m=""):
            raise Cancelled("stop")
        with self.assertRaises(Cancelled):
            export_all(self.stems, "Song", self.out, scratch=self.out, progress=prog)
        self.assertEqual(self.names(self.out / "Song"), [])

    def test_disk_full_deletes_partial_file_and_says_so(self):
        real = exp.mix_blocks
        calls = {"n": 0}

        def failing(*a, **k):
            calls["n"] += 1
            for i, blk in enumerate(real(*a, **k)):
                if calls["n"] == 3:
                    raise OSError(errno.ENOSPC, "No space left on device")
                yield blk
        with mock.patch.object(exp, "mix_blocks", failing):
            with self.assertRaises(OSError):
                export_all(self.stems, "Song", self.out, scratch=self.out)
        self.assertEqual(self.names(self.out / "Song"), sorted(EIGHT[:2]))


class ThroughTheEngine(Base):
    """One run through App (the same code the window's button calls), with Home pointed at a temp folder."""

    def make_app(self):
        home = self.out / "home"
        proj = home / ".choir" / "project"
        (proj / "stems").mkdir(parents=True)
        for k, p in self.stems.items():
            shutil.copy(p, proj / "stems" / f"{k}.wav")
        (proj / "meta.json").write_text(json.dumps({"name": "Song", "seconds": 6.0, "stems": list(self.stems),
                                                    "sections": [], "notice": ""}))
        return App(Settings(home=home / ".choir")), home

    def wait(self, app):
        t = time.time()
        while app.job.running() and time.time() - t < 120:
            time.sleep(0.05)
        return app.job.snapshot()

    def test_button_writes_eight_files(self):
        app, home = self.make_app()
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            app.export_everything({"start": 0, "end": None, "semitones": 0, "tempo": 1, "format": "wav"})
            j = self.wait(app)
        self.assertEqual(j["state"], "done", j)
        self.assertEqual(j["result"]["count"], 8)
        d = home / "Music" / "Choir Practice" / "Song"
        self.assertEqual(self.names(d), sorted(EIGHT))

    def test_cancel_through_the_engine_gives_a_plain_message(self):
        app, home = self.make_app()
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            real, n = exp.export_mix, {"n": 0}

            def cancel_during_third(*a, **k):
                n["n"] += 1
                if n["n"] == 3:
                    app.job.cancel()          # Cancel pressed while file 3 is being made
                return real(*a, **k)
            with mock.patch.object(exp, "export_mix", cancel_during_third):
                app.export_everything({"format": "wav"})
                j = self.wait(app)
        self.assertEqual(j["state"], "cancelled", j)
        self.assertIn("Stopped. The file being made was deleted.", j["error"])
        d = home / "Music" / "Choir Practice" / "Song"
        self.assertEqual(len(list(d.glob("*.wav"))), 2)
        self.assertIn("2 finished files were kept", j["error"])
        self.assertFalse(list(d.glob("*.part")))

    def test_single_save_has_no_stray_word_in_its_name(self):
        app, home = self.make_app()
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            app.export({"label": "Everything", "format": "wav", "section_name": ""})
            j = self.wait(app)
        self.assertEqual(Path(j["result"]["path"]).name, "Song - Everything.wav")

    def test_no_song_open_is_a_plain_error(self):
        app = App(Settings(home=self.out / "h"))
        with mock.patch.dict(os.environ, {"HOME": str(self.out)}):
            with self.assertRaises(ChoirError):
                app.export_everything({})


if __name__ == "__main__":
    unittest.main()
