"""First-run model download, with a fake server (no network): success, offline, bad hash, cancel."""
import hashlib
import io
import shutil
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from util import sys as _s  # noqa: F401
from choir_practice import model_download as md
from choir_practice.audio import ChoirError
from choir_practice.separators import HtdemucsSeparator

DATA = {"htdemucs.yaml": b"models: ['955717e8']\n", "955717e8.safetensors": b"w" * (3 * md.CHUNK + 5)}


def fake_files():
    return tuple((n, len(b), hashlib.sha256(b).hexdigest()) for n, b in DATA.items())


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def good_opener(url, timeout=None):
    return FakeResp(DATA[url.rsplit("/", 1)[1]])


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_dl_"))
        self.files = mock.patch.object(md, "FILES", fake_files())
        self.files.start()

    def tearDown(self):
        self.files.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def leftovers(self):
        return [p for p in self.tmp.rglob("*.part")]

    def test_recorded_hashes_are_the_real_ones(self):
        self.files.stop()
        try:
            self.assertEqual(len(md.REVISION), 40)
            self.assertTrue(all(len(h) == 64 for _, _, h in md.FILES))
            self.assertTrue(md.URL.format(name="x").startswith("https://huggingface.co/adefossez/HTDemucs/"))
        finally:
            self.files.start()

    def test_success_writes_cache_layout_and_reports_progress(self):
        seen = []
        md.download_htdemucs(self.tmp, lambda f, m="": seen.append((f, m)), good_opener)
        snap = md.snapshot_dir(self.tmp)
        self.assertEqual((snap / "955717e8.safetensors").read_bytes(), DATA["955717e8.safetensors"])
        self.assertEqual((self.tmp / "models--adefossez--HTDemucs" / "refs" / "main").read_text(), md.REVISION)
        self.assertEqual(seen[-1][0], 1.0)
        self.assertEqual(seen[0][1], md.FIRST_RUN_MESSAGE)
        self.assertEqual(self.leftovers(), [])

    def test_offline_gives_friendly_error_and_keeps_nothing(self):
        def offline(url, timeout=None):
            raise urllib.error.URLError("no route")
        with self.assertRaises(ChoirError) as c:
            md.download_htdemucs(self.tmp, None, offline)
        self.assertEqual(str(c.exception), "I could not get the model. Please connect to the internet and try again.")
        self.assertEqual(self.leftovers(), [])

    def test_connection_dropped_midway(self):
        class Drops(FakeResp):
            def read(self, n=-1):
                raise ConnectionResetError("reset")
        with self.assertRaises(ChoirError) as c:
            md.download_htdemucs(self.tmp, None, lambda u, timeout=None: Drops(b"x"))
        self.assertIn("could not get the model", str(c.exception))
        self.assertEqual(self.leftovers(), [])

    def test_bad_hash_is_deleted(self):
        def bad(url, timeout=None):
            b = DATA[url.rsplit("/", 1)[1]]
            return FakeResp(b[:-1] + bytes([b[-1] ^ 1]))   # same size, one bit flipped
        with self.assertRaises(ChoirError) as c:
            md.download_htdemucs(self.tmp, None, bad)
        self.assertIn("damaged", str(c.exception))
        self.assertEqual(list(md.snapshot_dir(self.tmp).glob("*")), [])
        self.assertFalse((self.tmp / "models--adefossez--HTDemucs" / "refs" / "main").exists())

    def test_cancel_deletes_partial_file(self):
        class Stop(ChoirError):
            pass
        calls = []

        def prog(f, m=""):
            calls.append(f)
            if len(calls) == 3:
                raise Stop("cancelled")
        with self.assertRaises(Stop):
            md.download_htdemucs(self.tmp, prog, good_opener)
        self.assertEqual(self.leftovers(), [])
        self.assertFalse((self.tmp / "models--adefossez--HTDemucs" / "refs" / "main").exists())

    def test_second_call_does_not_use_the_network(self):
        md.download_htdemucs(self.tmp, None, good_opener)

        def boom(url, timeout=None):
            raise AssertionError("network used")
        md.download_htdemucs(self.tmp, None, boom)


class SeparatorUsesDownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_dl2_"))
        self.env = mock.patch.dict("os.environ", {"HF_HUB_CACHE": str(self.tmp)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_weights_trigger_download_before_split(self):
        sep = HtdemucsSeparator(allow_download=True, min_free_gb=0)
        with mock.patch("choir_practice.separators.download_htdemucs", side_effect=ChoirError("offline")) as d:
            with self.assertRaises(ChoirError):
                sep._prepare(None)
        d.assert_called_once()
        self.assertEqual(d.call_args[0][0], self.tmp)

    def test_download_switched_off(self):
        with self.assertRaises(ChoirError):
            HtdemucsSeparator(allow_download=False)._prepare(None)

    def test_cached_weights_skip_download(self):
        snap = md.snapshot_dir(self.tmp)
        snap.mkdir(parents=True)
        (snap / "955717e8.safetensors").write_bytes(b"x")
        sep = HtdemucsSeparator(allow_download=True)
        with mock.patch("choir_practice.separators.download_htdemucs") as d:
            try:
                sep._prepare(None)
            except Exception:
                pass   # the fake weights cannot load; only the download call matters here
        d.assert_not_called()


if __name__ == "__main__":
    unittest.main()
