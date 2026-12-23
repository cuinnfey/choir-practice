"""Fixes for the independent review of v0.1.3 (docs/results/review_v013.md): M1, M2, S1 to S4, S6, S7, N3.
Fake servers, fake models, no real network."""
import http.server
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from util import SR  # noqa: F401  (puts the repo on sys.path)
from test_harmony import seventy_percent, tone, write_wav
import test_v013_default_split as base
from test_v013_default_split import FOUR, fake_step1
from choir_practice import harmony, model_download as md, separators, server
from choir_practice.audio import ChoirError

HTML = (Path(server.__file__).parent / "static" / "index.html").read_text()


class Resp:
    def __init__(self, data, final):
        import io
        self.b, self.final = io.BytesIO(data), final

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self, n):
        return self.b.read(n)

    def geturl(self):
        return self.final


class S2Hosts(unittest.TestCase):
    def test_allowed_and_refused_addresses(self):
        ok = ["https://huggingface.co/a/b", "https://us.aws.cdn.hf.co/xet-bridge-us/x?y=1", "https://cdn-lfs.huggingface.co/z"]
        bad = ["http://huggingface.co/a", "https://evil.example.com/a", "https://huggingface.co.evil.com/a",
               "https://nothf.co/a", "ftp://huggingface.co/a", "https://127.0.0.1/a", "file:///etc/passwd"]
        for u in ok:
            self.assertTrue(md.host_ok(u), u)
        for u in bad:
            self.assertFalse(md.host_ok(u), u)

    def fetch(self, url, final):
        d = Path(tempfile.mkdtemp(prefix="choir_s2_"))
        self.addCleanup(shutil.rmtree, d, True)
        dest = d / "f.bin"
        data = b"abc"
        import hashlib
        sha = hashlib.sha256(data).hexdigest()
        md._fetch(url, dest, 3, sha, 0, 1, None, lambda u, timeout=30: Resp(data, final))
        return dest

    def test_redirect_to_the_real_cdn_is_accepted(self):
        d = self.fetch("https://huggingface.co/x/resolve/r/f", "https://us.aws.cdn.hf.co/xet-bridge-us/a/b")
        self.assertTrue(d.is_file())

    def test_redirect_to_http_or_another_host_is_refused(self):
        for final in ("http://us.aws.cdn.hf.co/a", "https://evil.example.com/a"):
            with self.assertRaises(ChoirError) as c:
                self.fetch("https://huggingface.co/x/resolve/r/f", final)
            self.assertIn("will not download", str(c.exception))
        with self.assertRaises(ChoirError):
            self.fetch("http://huggingface.co/x", "http://huggingface.co/x")

    def test_a_real_redirecting_server_is_stopped_at_the_hop(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                if self.path == "/start":
                    self.send_response(302)
                    self.send_header("Location", "http://localhost:%d/other" % self.server.server_port)
                    self.end_headers()
                else:
                    self.send_response(200); self.end_headers(); self.wfile.write(b"abc")

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        port = srv.server_port
        only_127 = lambda u: u.startswith("http://127.0.0.1")        # the stand-in for 'the allowed hosts'
        with mock.patch.object(md, "host_ok", only_127):
            with self.assertRaises(ChoirError):
                md.safe_open(f"http://127.0.0.1:{port}/start")
        self.assertEqual(hits, ["/start"])       # the second hop was never requested
        with self.assertRaises(ChoirError):
            md.safe_open(f"http://127.0.0.1:{port}/start")      # plain http is refused outright by the real rule


class S1S7Messages(unittest.TestCase):
    def test_no_helper_text_in_the_memory_note(self):
        with mock.patch.object(separators, "available_memory_gb", return_value=0.5), \
                mock.patch("sys.stderr"):
            with self.assertRaises(ChoirError) as c:
                separators.check_memory_gate(2.5)
        self.assertNotIn("helper", str(c.exception).lower())
        self.assertNotIn("GB", str(c.exception))

    def test_disk_wording(self):
        with mock.patch.object(separators, "free_gb", return_value=12.0), self.assertRaises(ChoirError) as c:
            separators.check_disk_gate(25)
        self.assertEqual(str(c.exception), "There is not enough free space to set up the splitting engine "
                         "(12 GB free, 25 GB needed). Please free some space and try again.")

    def test_page_estimate_leaves_out_the_download(self):
        self.assertIn("lastDl", HTML)
        self.assertIn("1.3 times", HTML)


class QuietAndSilent(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_s3_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.voc = self.tmp / "vocals.wav"

    def split(self, x, fn):
        write_wav(self.voc, x)
        return harmony.split_voices(self.voc, self.tmp, self.tmp / "home", apply_fn=fn, chunk_s=4.0, overlap_s=2.0)

    def test_s3_a_main_voice_far_below_the_singers_is_flagged_but_kept(self):
        r = self.split(tone(9.3), lambda x: x * 0.004)         # -48 dB, like the known song B case
        self.assertTrue(r["main_quiet"])
        self.assertTrue(r["main"].is_file() and r["backing"].is_file())

    def test_s3_a_normal_split_is_not_flagged(self):
        self.assertFalse(self.split(tone(9.3), seventy_percent)["main_quiet"])

    def test_s3_silence_is_not_flagged(self):
        self.assertFalse(self.split(np.zeros((int(SR * 5), 2), np.float32), seventy_percent)["main_quiet"])

    def test_s4_a_near_silent_stem_passes_by_the_absolute_floor(self):
        t = tone(9.3)
        x = (t / np.abs(t).max() * 1.5e-4).astype(np.float32)    # about 5 steps of 16 bits: rounding is more than 1% of it
        with mock.patch.object(harmony, "SILENT_ABS_RMS", 0.0):
            with self.assertRaises(ChoirError):
                self.split(x, seventy_percent)
        r = self.split(x, seventy_percent)
        self.assertLess(r["abs_rms"], 1e-4)

    def test_s4_a_loud_wrong_sum_still_fails(self):
        bad = {"rel_error": 0.5, "abs_rms": 0.3, "max_abs": 1.0, "main_quiet": False}
        write_wav(self.voc, tone(9.3))
        with mock.patch.object(harmony, "check_sum", return_value=bad), self.assertRaises(ChoirError):
            harmony.split_voices(self.voc, self.tmp, self.tmp / "home", apply_fn=seventy_percent,
                                 chunk_s=4.0, overlap_s=2.0)


class ServerFixes(base.DefaultSplit):
    """Same fakes as the v0.1.3 tests (these are run again here for the new cases only)."""

    def test_m1_a_failed_step_2_can_be_retried_and_no_thanks_sticks(self):
        self.engine(gate=ChoirError("Your Mac is too busy to split a song right now."))
        self.run_upload()
        self.assertTrue(self.app.state()["voices"]["ask"])
        self.assertIn("press 'Yes, split them'", self.app.state()["song"]["notice"])
        self.assertNotIn("voice_asked", self.app.meta())
        for p in mock.patch.object(harmony, "check_memory_gate", return_value=None), :
            p.start(); self.addCleanup(p.stop)
        self.app.split_voices()
        for _ in range(200):
            if self.app.job.snapshot()["state"] != "running":
                break
            time.sleep(0.05)
        m = self.app.meta()
        self.assertIn("main_voice", m["stems"])
        self.assertEqual(self.app.state()["song"]["notice"], "")        # the old failure note is gone
        self.assertFalse(self.app.state()["voices"]["ask"])

    def test_m1_no_thanks_sticks_after_a_failure(self):
        self.engine(gate=ChoirError("Your Mac is too busy"))
        self.run_upload()
        self.app.voices_declined()
        self.assertFalse(self.app.state()["voices"]["ask"])

    def test_n3_unreadable_meta_does_not_raise(self):
        self.app.proj.mkdir(parents=True, exist_ok=True)
        (self.app.proj / "meta.json").write_text("{not json")
        self.app._note_voices("x")        # no exception

    def test_s3_quiet_main_gets_a_note_and_the_page_hides_the_presets(self):
        self.engine(apply=lambda x: x * 0.004)
        self.run_upload()
        s = self.app.state()
        self.assertIn(harmony.NO_MAIN_NOTE, s["song"]["notice"])
        self.assertTrue(s["song"]["voice_main_quiet"])
        self.assertIn("main_voice", s["song"]["stems"])
        self.assertIn("voice_main_quiet", HTML)

    def test_m2_downloads_come_before_step_1_with_one_message_and_a_low_disk_blocks(self):
        order = []
        self.engine(downloaded=False)
        for p in (mock.patch.object(server.HtdemucsSeparator, "weights_cached", return_value=False),):
            p.start(); self.addCleanup(p.stop)

        def dl_h(root, prog=None, opener=None):
            order.append("htdemucs"); prog(0.5, "x"); prog(1.0, "x")

        def dl_k(home, prog=None, opener=None):
            order.append("karaoke"); prog(1.0, "x")

        def step1(*a, **k):
            order.append("step1")
            return fake_step1(*a, **k)
        with mock.patch.object(server, "download_htdemucs", dl_h), \
                mock.patch.object(server.harmony_download, "download_karaoke", dl_k), \
                mock.patch.object(server, "separate_song", step1):
            j = self.run_upload()
        self.assertEqual(j["state"], "done", j)
        self.assertEqual(order, ["htdemucs", "karaoke", "step1"])
        self.assertEqual(self.msgs[0], "First time only: getting the song-splitting models (about 284 MB)...")
        # a low disk blocks before anything is done, with the plain wording
        order.clear()
        low = ChoirError("There is not enough free space to set up the splitting engine (9 GB free, 25 GB needed). "
                         "Please free some space and try again.")
        with mock.patch.object(server, "check_disk_gate", side_effect=low), \
                mock.patch.object(server, "download_htdemucs", dl_h), \
                mock.patch.object(server, "separate_song", step1):
            j = self.run_upload()
        self.assertEqual(j["state"], "error")
        self.assertIn("free some space and try again", j["error"])
        self.assertEqual(order, [])

    def test_m2_first_model_failing_blocks_second_failing_does_not(self):
        self.engine(downloaded=False)
        with mock.patch.object(server.HtdemucsSeparator, "weights_cached", return_value=False), \
                mock.patch.object(server, "download_htdemucs", side_effect=ChoirError("offline")), \
                mock.patch.object(server.harmony_download, "download_karaoke") as k:
            j = self.run_upload()
        self.assertEqual(j["state"], "error")
        k.assert_not_called()
        self.assertIsNone(self.app.meta())

    def test_m2_second_model_failing_keeps_the_song(self):
        self.engine(downloaded=False)
        with mock.patch.object(server.harmony_download, "download_karaoke", side_effect=ChoirError("offline")):
            j = self.run_upload()
        self.assertEqual(j["state"], "done", j)
        self.assertEqual(self.app.meta()["stems"], FOUR)
        self.assertTrue(self.app.state()["voices"]["ask"])
        self.assertIn("offline", self.app.state()["song"]["notice"])

    def test_m2_low_disk_with_only_the_second_model_missing_keeps_the_song(self):
        self.engine(downloaded=False)
        low = ChoirError("There is not enough free space to set up the splitting engine (9 GB free, 25 GB needed). "
                         "Please free some space and try again.")
        with mock.patch.object(server, "check_disk_gate", side_effect=low):
            j = self.run_upload()
        self.assertEqual(j["state"], "done", j)
        self.assertEqual(self.app.meta()["stems"], FOUR)
        self.assertIn("not enough free space", self.app.state()["song"]["notice"])


for _n in [n for n in dir(base.DefaultSplit) if n.startswith("test_")]:
    setattr(ServerFixes, _n, None)       # do not run the old tests twice


if __name__ == "__main__":
    unittest.main()
