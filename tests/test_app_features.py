"""Features added for the packaged Mac app: Cancel, friendly memory message, folder guard, welcome flag."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from util import sys as _s  # noqa: F401
from choir_practice import separators
from choir_practice.audio import ChoirError
from choir_practice.config import Settings
from choir_practice.server import App, Job


class AppFeatureTests(unittest.TestCase):
    def test_cancel_stops_job_at_next_progress_call(self):
        job = Job()
        started = threading.Event()

        def work(prog):
            started.set()
            for i in range(100):
                time.sleep(0.02)
                prog(i / 100, "working")

        job.start("open", work)
        started.wait(2)
        job.cancel()
        for _ in range(100):
            if job.snapshot()["state"] != "running":
                break
            time.sleep(0.05)
        d = job.snapshot()
        self.assertEqual(d["state"], "cancelled")
        self.assertIn("Nothing was saved", d["error"])
        job.start("open", lambda prog: None)  # a new job can start after a cancel

    def test_memory_gate_message_is_plain(self):
        with mock.patch.object(separators, "available_memory_gb", return_value=1.2):
            with self.assertRaises(ChoirError) as cm:
                separators.check_memory_gate(separators.MIN_FREE_MEM_GB)
        self.assertIn("close other apps", str(cm.exception))
        self.assertIn("then try again", str(cm.exception))
        self.assertEqual(separators.MIN_FREE_MEM_GB, 2.0)

    def test_memory_gate_passes_when_enough_or_unknown(self):
        with mock.patch.object(separators, "available_memory_gb", return_value=2.5):
            separators.check_memory_gate(2.0)
        with mock.patch.object(separators, "available_memory_gb", return_value=None):
            separators.check_memory_gate(2.0)

    def test_open_folder_refuses_outside_home(self):
        app = App(Settings(home=Path(tempfile.mkdtemp())))
        with self.assertRaises(ChoirError):
            app.open_folder("/System/Library")

    def test_welcome_shows_once(self):
        home = Path(tempfile.mkdtemp())
        app = App(Settings(home=home))
        self.assertTrue(app.state()["first_run"])
        app.welcomed()
        self.assertFalse(app.state()["first_run"])


if __name__ == "__main__":
    unittest.main()
