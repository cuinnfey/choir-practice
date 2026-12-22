"""Fixes from the independent review (docs/results/independent_review.md): C1 to C6 and C10."""
import errno
import http.client
import json
import shutil
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from util import sys as _s  # noqa: F401
from choir_practice import export as export_mod
from choir_practice.audio import ChoirError, run_converter
from choir_practice.config import Settings
from choir_practice.mixer import StemSetting
from choir_practice.server import DISK_FULL, App, Cancelled, make_handler
from choir_practice.synth import make_demo_song

X = {"X-Choir": "1"}


class ExportCleanupTests(unittest.TestCase):
    """C1: no half-written file is left behind."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_c1_"))
        song = make_demo_song(self.tmp / "s", seconds=4.0, name="s")
        self.stems = {"vocals": str(song)}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cancel_mid_export_removes_the_partial_wav(self):
        out = self.tmp / "out" / "mix.wav"
        calls = []

        def prog(f, msg=""):
            calls.append(f)
            if f > 0.12:   # after the file has been opened for writing
                raise Cancelled("Stopped. Nothing was saved.")
        with self.assertRaises(Cancelled):
            export_mod.export_mix(self.stems, {"vocals": StemSetting()}, out, progress=prog, scratch=self.tmp)
        self.assertFalse(out.exists())

    def test_disk_full_mid_export_removes_the_partial_file(self):
        out = self.tmp / "out" / "mix.wav"

        def prog(f, msg=""):
            if f > 0.12:
                raise OSError(errno.ENOSPC, "No space left on device")
        with self.assertRaises(OSError):
            export_mod.export_mix(self.stems, {"vocals": StemSetting()}, out, progress=prog, scratch=self.tmp)
        self.assertFalse(out.exists())

    def test_good_export_keeps_its_file(self):
        out = self.tmp / "out" / "mix.wav"
        export_mod.export_mix(self.stems, {"vocals": StemSetting()}, out, scratch=self.tmp)
        self.assertTrue(out.is_file())


class ConverterTests(unittest.TestCase):
    """C2: the converter can be stopped and cannot run for ever."""

    def test_stop_kills_the_program(self):
        t = time.time()
        code = run_converter(["/bin/sleep", "30"], should_stop=lambda: True)
        self.assertEqual(code, -1)
        self.assertLess(time.time() - t, 5)

    def test_timeout_gives_a_plain_error(self):
        t = time.time()
        with self.assertRaises(ChoirError) as c:
            run_converter(["/bin/sleep", "30"], timeout=0.6)
        self.assertIn("too long", str(c.exception))
        self.assertLess(time.time() - t, 5)

    def test_exit_code_is_returned(self):
        self.assertEqual(run_converter(["/usr/bin/true"]), 0)
        self.assertNotEqual(run_converter(["/usr/bin/false"]), 0)


class ServerFixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_fix_"))
        self.app = App(Settings(home=self.tmp / "home"))
        self.app.settings.home.mkdir(parents=True)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close(), shutil.rmtree(self.tmp, ignore_errors=True)))

    def req(self, method, path, body=None, raw=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = dict(headers or X)
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
        c.request(method, path, data, h)
        r = c.getresponse()
        return r.status, json.loads(r.read() or b"{}")

    def wait_job(self):
        for _ in range(300):
            s = self.req("GET", "/api/state")[1]
            if s["job"]["state"] != "running":
                return s
            time.sleep(0.2)
        self.fail("job did not finish")

    def open_demo(self):
        self.assertEqual(self.req("POST", "/api/demo", {})[0], 200)
        self.assertEqual(self.wait_job()["job"]["state"], "done")

    def test_c3_short_upload_is_refused(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.putrequest("POST", "/api/upload?name=a.wav&provider=mock")
        c.putheader("X-Choir", "1")
        c.putheader("Content-Length", "50000")
        c.endheaders()
        c.send(b"RIFF" + b"\0" * 2000)   # then the connection drops
        c.sock.shutdown(1)
        r = c.getresponse()
        self.assertEqual(r.status, 400)
        self.assertIn("did not arrive completely", json.loads(r.read())["error"])
        self.assertEqual(self.req("GET", "/api/state")[1]["job"]["state"], "idle")

    def test_c3_tiny_file_is_refused(self):
        st, j = self.req("POST", "/api/upload?name=a.wav&provider=mock", raw=b"RIFF1234")
        self.assertEqual(st, 400)
        self.assertIn("too small", j["error"])

    def test_c4_upload_while_busy_leaves_the_running_jobs_file(self):
        up = self.app.settings.home / "uploads"
        up.mkdir()
        keep = up / "running.wav"
        keep.write_bytes(b"x" * 10)
        with mock.patch.object(self.app.job, "running", return_value=True):
            st, j = self.req("POST", "/api/upload?name=a.wav&provider=mock", raw=b"x" * 5000)
        self.assertEqual(st, 400)
        self.assertIn("still busy", j["error"])
        self.assertTrue(keep.is_file())

    def test_c5_a_bad_file_keeps_the_open_song(self):
        self.open_demo()
        before = self.req("GET", "/api/state")[1]["song"]
        st, _ = self.req("POST", "/api/upload?name=bad.mp3&provider=mock", raw=b"this is not a song " * 200)
        self.assertEqual(st, 200)
        s = self.wait_job()
        self.assertEqual(s["job"]["state"], "error")
        self.assertEqual(s["song"], before)
        self.assertTrue((self.app.proj / "stems" / "vocals.wav").is_file())
        self.assertFalse(self.app.proj.with_name("project.new").exists())

    def test_c5_a_good_song_replaces_the_open_one(self):
        self.open_demo()
        self.open_demo()   # second open swaps the folder
        self.assertTrue((self.app.proj / "meta.json").is_file())
        self.assertFalse(self.app.proj.with_name("project.new").exists())
        self.assertFalse(self.app.proj.with_name("project.old").exists())

    def test_c6_disk_full_gives_a_plain_message(self):
        with mock.patch("choir_practice.server.make_demo_song", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(self.req("POST", "/api/demo", {})[0], 200)
            s = self.wait_job()
        self.assertEqual(s["job"]["state"], "error")
        self.assertEqual(s["job"]["error"], DISK_FULL)
        self.assertIn("ran out of space", DISK_FULL)

    def test_c10_non_object_json_body(self):
        for body in ([], "text", 5, None):
            st, j = self.req("POST", "/api/preview", raw=json.dumps(body).encode())
            self.assertEqual(st, 400, body)
            self.assertIn("did not understand", j["error"])


if __name__ == "__main__":
    unittest.main()
