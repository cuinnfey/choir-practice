import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from util import sys as _s  # noqa: F401
from choir_practice import compare
from choir_practice.audio import SR, ChoirError, WavReader
from choir_practice.config import Settings
from choir_practice.server import App, make_handler
from choir_practice.synth import make_demo_song

ROOT = Path(__file__).resolve().parents[1]


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="choir_srv_"))
        # exports must land inside the home folder, so the output folder is created there and removed after
        cls.out = Path.home() / f".choir-test-{os.getpid()}"
        cls.app = App(Settings(home=cls.tmp / "home"))
        cls.app.settings.home.mkdir(parents=True)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        shutil.rmtree(cls.out, ignore_errors=True)

    def req(self, method, path, body=None, headers=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = dict(headers or {})
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        c.request(method, path, data, h)
        r = c.getresponse()
        b = r.read()
        return r.status, b, r

    def wait_job(self):
        for _ in range(300):
            s = json.loads(self.req("GET", "/api/state")[1])
            if s["job"]["state"] != "running":
                return s
            time.sleep(0.2)
        self.fail("job did not finish")

    def test_security_and_full_flow(self):
        self.assertEqual(self.req("GET", "/")[0], 200)
        self.assertEqual(self.req("GET", "/", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/demo", {})[0], 403)  # no X-Choir header
        self.assertEqual(self.req("GET", "/preview/../../etc/passwd")[0], 404)
        X = {"X-Choir": "1"}
        # nothing open yet: plain error
        fresh = App(Settings(home=self.tmp / "fresh"))
        with self.assertRaises(ChoirError) as c:
            fresh.preview({})
        self.assertIn("open a song", str(c.exception))

        self.assertEqual(self.req("POST", "/api/demo", {}, X)[0], 200)
        s = self.wait_job()
        self.assertEqual(s["job"]["state"], "done", s["job"])
        self.assertEqual(s["song"]["stems"], ["vocals", "drums", "bass", "other"])
        self.assertFalse(s["cloud"]["enabled"])

        body = {"stems": {"vocals": {"mute": True}}, "start": 4, "end": 10, "semitones": 2, "tempo": 0.8,
                "label": "Without the singers", "section_name": "Part 1", "format": "wav", "folder": str(self.out)}
        self.assertEqual(self.req("POST", "/api/preview", body, X)[0], 200)
        s = self.wait_job()
        self.assertEqual(s["job"]["state"], "done", s["job"])
        url = s["job"]["result"]["url"]
        st, data, r = self.req("GET", url, headers={"Range": "bytes=0-99"})
        self.assertEqual((st, len(data)), (206, 100))
        self.assertEqual(self.req("GET", url)[0], 200)

        self.assertEqual(self.req("POST", "/api/export", body, X)[0], 200)
        s = self.wait_job()
        self.assertEqual(s["job"]["state"], "done", s["job"])
        saved = Path(s["job"]["result"]["path"])
        self.assertTrue(saved.is_file())
        self.assertIn("Without the singers", saved.name)
        self.assertIn("80% speed", saved.name)
        self.assertIn("+2 steps", saved.name)
        with WavReader(saved) as r:
            self.assertAlmostEqual(r.seconds, 6 / 0.8, delta=0.1)

    def test_export_outside_home_is_refused(self):
        X = {"X-Choir": "1"}
        self.req("POST", "/api/demo", {}, X)
        self.wait_job()
        st, b, _ = self.req("POST", "/api/export", {"folder": "/etc", "format": "wav"}, X)
        self.assertEqual(st, 400)
        self.assertIn("home folder", json.loads(b)["error"])

    def test_upload_of_real_song_without_engine_gives_clear_error(self):
        X = {"X-Choir": "1"}
        song = make_demo_song(self.tmp / "u", seconds=3.0, name="mine")
        shutil.rmtree(self.tmp / "u" / "mine.truth")  # now it is "a real song"
        st, _, _ = self.req("POST", "/api/upload?name=mine.wav&provider=mock", headers=X, raw=song.read_bytes())
        self.assertEqual(st, 200)
        s = self.wait_job()
        self.assertEqual(s["job"]["state"], "error")
        self.assertIn("demo song", s["job"]["error"])


class CompareTests(unittest.TestCase):
    def test_report_side_by_side_with_reference(self):
        tmp = Path(tempfile.mkdtemp(prefix="choir_cmp_"))
        try:
            song = make_demo_song(tmp, seconds=8.0)
            a = compare.run_provider("mock", song, tmp / "a", tmp / "demo_song.truth")
            b = compare.run_provider("replicate", song, tmp / "b", None)
            self.assertTrue(a["ok"], a)
            self.assertGreater(a["peak_mb"], 0)
            self.assertGreater(a["sum_db"], 60)
            self.assertIn("vocals", a["sdr"])
            self.assertIn("not run", b["error"])
            text = compare.report(song, a, b, tmp / "demo_song.truth")
            self.assertIn("| Peak memory (MB) |", text)
            self.assertIn("not run", text)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
