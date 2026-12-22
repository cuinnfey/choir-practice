import hashlib
import io
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path

from util import SR  # noqa: F401  (puts the repo on sys.path)
from choir_practice import updater
from choir_practice.audio import ChoirError

DMG = "ChoirPractice-0.1.2-arm64.dmg"
BLOB = b"pretend disk image " * 5000
SHA = hashlib.sha256(BLOB).hexdigest()


class Resp(io.BytesIO):
    def __init__(self, data, headers=None, fail_after=None):
        super().__init__(data)
        self.headers = headers if headers is not None else {"Content-Length": str(len(data))}
        self.fail_after = fail_after

    def read(self, n=-1):
        if self.fail_after is not None and self.tell() >= self.fail_after:
            raise urllib.error.URLError("connection lost")
        return super().read(n if self.fail_after is None else min(n, 1000))


def release(tag="v0.1.2", assets=(DMG, "SHA256SUMS.txt"), **extra):
    r = {"tag_name": tag, "assets": [{"name": a, "browser_download_url": "https://github.com/x/y/" + a} for a in assets]}
    r.update(extra)
    return json.dumps(r).encode()


def opener_for(routes):
    def op(req, timeout=0):
        url = req.full_url if hasattr(req, "full_url") else req
        for k, v in routes.items():
            if url.endswith(k):
                if isinstance(v, Exception):
                    raise v
                return v() if callable(v) else Resp(v)
        raise urllib.error.URLError("no route " + url)
    return op


class Versions(unittest.TestCase):
    def test_compare(self):
        n = updater.is_newer
        self.assertTrue(n("v0.1.2", "0.1.1"))
        self.assertTrue(n("0.2.0", "0.1.9"))
        self.assertTrue(n("0.10.0", "0.9.0"))        # numbers, not text
        self.assertTrue(n("1.0", "0.9.9"))
        self.assertFalse(n("0.1.1", "0.1.1"))
        self.assertFalse(n("0.1.0", "0.1.1"))
        self.assertTrue(n("0.1.2-test", "0.1.1-test"))
        self.assertTrue(n("0.1.2", "0.1.2-test"))     # a real release beats its test build
        self.assertFalse(n("0.1.2-test", "0.1.2"))
        with self.assertRaises(ValueError):
            n("latest", "0.1.1")


class Urls(unittest.TestCase):
    def test_allowed(self):
        self.assertTrue(updater.url_allowed("http://127.0.0.1:5000/x"))
        self.assertFalse(updater.url_allowed("http://example.com/x"))
        self.assertFalse(updater.url_allowed("http://api.github.com/x"))
        self.assertTrue(updater.url_allowed("https://api.github.com/repos/a/b/releases/latest"))
        self.assertFalse(updater.url_allowed("https://github.com/x", assets=False))
        self.assertTrue(updater.url_allowed("https://github.com/x/y/z.dmg", assets=True))
        self.assertTrue(updater.url_allowed("https://objects.githubusercontent.com/z", assets=True))
        self.assertFalse(updater.url_allowed("https://evilgithub.com/z", assets=True))

    def test_env_override_only_for_local_or_github(self):
        old = os.environ.get("CHOIR_UPDATE_URL")
        try:
            os.environ["CHOIR_UPDATE_URL"] = "http://127.0.0.1:9/r"
            self.assertEqual(updater.releases_url(), "http://127.0.0.1:9/r")
            os.environ["CHOIR_UPDATE_URL"] = "https://evil.example/r"
            self.assertEqual(updater.releases_url(), updater.RELEASES_URL)
        finally:
            os.environ.pop("CHOIR_UPDATE_URL", None)
            if old:
                os.environ["CHOIR_UPDATE_URL"] = old


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_upd_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_newer_older_same(self):
        op = lambda tag: opener_for({"releases/latest": release(tag)})
        self.assertTrue(updater.check("0.1.1", op("v0.1.2"))["available"])
        self.assertFalse(updater.check("0.1.2", op("v0.1.2"))["available"])
        self.assertFalse(updater.check("0.1.3", op("v0.1.2"))["available"])

    def test_release_without_files_is_not_offered(self):
        op = opener_for({"releases/latest": release(assets=(DMG,))})
        self.assertFalse(updater.check("0.1.1", op)["available"])

    def test_garbage_tag_is_not_an_update(self):
        op = opener_for({"releases/latest": release("nightly")})
        self.assertFalse(updater.check("0.1.1", op)["available"])

    def test_offline_gives_plain_message(self):
        op = opener_for({"releases/latest": urllib.error.URLError("down")})
        with self.assertRaises(ChoirError) as c:
            updater.check("0.1.1", op)
        self.assertEqual(str(c.exception), updater.OFFLINE)

    def test_bad_json_gives_plain_message(self):
        with self.assertRaises(ChoirError):
            updater.check("0.1.1", opener_for({"releases/latest": b"<html>"}))

    def test_auto_check_at_most_once_a_day(self):
        sf = self.tmp / "c.json"
        calls = []

        def op(req, timeout=0):
            calls.append(1)
            return Resp(release("v0.1.2"))
        t = [1000.0]
        now = lambda: t[0]
        self.assertTrue(updater.check("0.1.1", op, now, sf, auto=True)["available"])
        self.assertTrue(updater.check("0.1.1", op, now, sf, auto=True)["skipped"])
        t[0] += 3600 * 23
        self.assertTrue(updater.check("0.1.1", op, now, sf, auto=True).get("skipped"))
        t[0] += 3600 * 2
        self.assertTrue(updater.check("0.1.1", op, now, sf, auto=True)["available"])
        self.assertEqual(len(calls), 2)
        updater.check("0.1.1", op, now, sf, auto=False)    # the button always checks
        self.assertEqual(len(calls), 3)

    def test_failed_auto_check_does_not_use_up_the_day(self):
        sf = self.tmp / "c.json"
        with self.assertRaises(ChoirError):
            updater.check("0.1.1", opener_for({}), lambda: 5.0, sf, auto=True)
        self.assertFalse(sf.exists())


class Hash(unittest.TestCase):
    def test_sha_for(self):
        t = f"{'a' * 64}  other.dmg\n{SHA}  {DMG}\n"
        self.assertEqual(updater.sha_for(t, DMG), SHA)
        with self.assertRaises(ChoirError):
            updater.sha_for(t, "missing.dmg")
        with self.assertRaises(ChoirError):
            updater.sha_for("nothex  " + DMG, DMG)


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_upd_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.url = "https://github.com/x/y/" + DMG

    def test_ok_returns_hash(self):
        d = self.tmp / "a.dmg"
        self.assertEqual(updater.download(self.url, d, lambda f, m="": None, opener_for({DMG: BLOB})), SHA)
        self.assertEqual(d.read_bytes(), BLOB)

    def test_connection_lost_leaves_nothing(self):
        d = self.tmp / "a.dmg"
        op = opener_for({DMG: lambda: Resp(BLOB, fail_after=5000)})
        with self.assertRaises(ChoirError) as c:
            updater.download(self.url, d, lambda f, m="": None, op)
        self.assertEqual(str(c.exception), updater.STOPPED)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_short_download_leaves_nothing(self):
        d = self.tmp / "a.dmg"
        op = opener_for({DMG: lambda: Resp(BLOB[:100], headers={"Content-Length": str(len(BLOB))})})
        with self.assertRaises(ChoirError):
            updater.download(self.url, d, lambda f, m="": None, op)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_cancel_leaves_nothing(self):
        class Stop(ChoirError):
            pass

        def prog(f, m=""):
            raise Stop("cancelled")
        d = self.tmp / "a.dmg"
        with self.assertRaises(Stop):
            updater.download(self.url, d, prog, opener_for({DMG: BLOB}))
        self.assertEqual(os.listdir(self.tmp), [])

    def test_wrong_host_refused(self):
        with self.assertRaises(ChoirError):
            updater.download("https://example.com/a.dmg", self.tmp / "a.dmg", lambda f, m="": None, opener_for({}))


class Stage(unittest.TestCase):
    """stage() with a fake hdiutil/ditto/codesign, so no disk image is really mounted."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_upd_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.apps = self.tmp / "Apps"
        self.apps.mkdir()
        self.app = self.apps / "Choir Practice.app"
        self.app.mkdir()
        (self.app / "old.txt").write_text("old")
        self.work = self.tmp / "work"
        self.calls = []
        self.codesign_ok = True
        self.version = "0.1.2"
        self.info = {"version": "0.1.2", "dmg_name": DMG, "dmg_url": "https://github.com/x/y/" + DMG,
                     "sums_url": "https://github.com/x/y/SHA256SUMS.txt"}
        self.routes = {DMG: BLOB, "SHA256SUMS.txt": f"{SHA}  {DMG}\n".encode()}

    def run_fake(self, cmd, timeout=0):
        self.calls.append(cmd[0].rsplit("/", 1)[-1] + (" detach" if "detach" in cmd else ""))
        tool = cmd[0].rsplit("/", 1)[-1]
        if tool == "hdiutil" and cmd[1] == "attach":
            mnt = Path(cmd[cmd.index("-mountpoint") + 1])
            (mnt / "Choir Practice.app" / "Contents").mkdir(parents=True)
            with open(mnt / "Choir Practice.app" / "Contents" / "Info.plist", "wb") as f:
                plistlib.dump({"CFBundleIdentifier": updater.BUNDLE_ID, "CFBundleShortVersionString": self.version}, f)
        elif tool == "ditto":
            shutil.copytree(cmd[1], cmd[2])
        elif tool == "codesign":
            return subprocess.CompletedProcess(cmd, 0 if self.codesign_ok else 1, "", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def stage(self):
        return updater.stage(self.info, self.app, self.work, lambda f, m="": None,
                             opener_for(self.routes), self.run_fake)

    def staged_left(self):
        return [p.name for p in self.apps.iterdir() if p.name != "Choir Practice.app"]

    def test_good_update_is_staged_and_old_app_untouched(self):
        r = self.stage()
        self.assertEqual(Path(r["staged"]).parent, self.apps)
        self.assertTrue((Path(r["staged"]) / "Contents" / "Info.plist").is_file())
        self.assertEqual((self.app / "old.txt").read_text(), "old")
        self.assertFalse(self.work.exists())
        self.assertIn("hdiutil detach", self.calls)

    def test_checksum_mismatch_refused(self):
        self.routes[DMG] = BLOB + b"x"
        with self.assertRaises(ChoirError) as c:
            self.stage()
        self.assertEqual(str(c.exception), updater.BAD_DOWNLOAD)
        self.assertEqual(self.staged_left(), [])
        self.assertNotIn("hdiutil", self.calls)           # never mounted
        self.assertFalse(self.work.exists())

    def test_missing_checksum_entry_refused(self):
        self.routes["SHA256SUMS.txt"] = b"abc  other.dmg\n"
        with self.assertRaises(ChoirError):
            self.stage()
        self.assertEqual(self.staged_left(), [])

    def test_bad_signature_refused_and_unmounted(self):
        self.codesign_ok = False
        with self.assertRaises(ChoirError):
            self.stage()
        self.assertEqual(self.staged_left(), [])
        self.assertIn("hdiutil detach", self.calls)
        self.assertEqual((self.app / "old.txt").read_text(), "old")

    def test_wrong_version_inside_refused(self):
        self.version = "0.0.9"
        with self.assertRaises(ChoirError):
            self.stage()
        self.assertEqual(self.staged_left(), [])

    def test_download_stops_old_app_kept(self):
        self.routes[DMG] = lambda: Resp(BLOB, fail_after=3000)
        with self.assertRaises(ChoirError):
            self.stage()
        self.assertEqual(self.staged_left(), [])
        self.assertFalse(self.work.exists())
        self.assertEqual((self.app / "old.txt").read_text(), "old")

    def test_no_write_permission_is_plain(self):
        os.chmod(self.apps, 0o555)
        self.addCleanup(os.chmod, self.apps, 0o755)
        if os.access(self.apps, os.W_OK):
            self.skipTest("running as a user that can write anywhere")
        with self.assertRaises(ChoirError) as c:
            self.stage()
        self.assertIn("I cannot change Choir Practice where it is now", str(c.exception))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
