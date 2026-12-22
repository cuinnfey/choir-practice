"""Fixes for the independent review of v0.1.2 (docs/results/review_v012.md): M2, S2 to S9, N1 to N3, N6, N9, N10."""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from util import SR  # noqa: F401  (puts the repo on sys.path)
from choir_practice import updater
from choir_practice.audio import ChoirError
from choir_practice.export import _safe, fit_name
from test_updater import DMG, Resp, opener_for, release

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "choir_practice" / "static" / "index.html").read_text()
SWAP = (ROOT / "packaging" / "update_swap.sh").read_text()


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="choir_fix_")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        p = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        p.start()
        self.addCleanup(p.stop)


class Redirects(Tmp):          # S2
    def test_redirect_to_other_host_is_refused(self):
        def op(req, timeout=0):
            r = Resp(b"x")
            r.geturl = lambda: "https://evil.example/x"
            return r
        with self.assertRaises(ChoirError):
            updater._get("https://github.com/a/b.dmg", op, assets=True)

    def test_https_never_ends_on_http(self):
        def op(req, timeout=0):
            r = Resp(b"x")
            r.geturl = lambda: "http://127.0.0.1:9/x"
            return r
        with self.assertRaises(ChoirError):
            updater._get("https://github.com/a/b.dmg", op, assets=True)

    def test_redirect_to_github_cdn_is_fine(self):
        def op(req, timeout=0):
            r = Resp(b"x")
            r.geturl = lambda: "https://release-assets.githubusercontent.com/x"
            return r
        self.assertEqual(updater._get("https://github.com/a/b.dmg", op, assets=True).read(), b"x")

    def test_sums_url_is_checked(self):
        info = {"sums_url": "https://evil.example/SHA256SUMS.txt", "dmg_name": DMG, "dmg_url": "https://github.com/x/" + DMG,
                "version": "0.1.2"}
        app = self.tmp / "Choir Practice.app"
        app.mkdir()
        with self.assertRaises(ChoirError):
            updater.stage(info, app, self.tmp / "work", lambda *a: None, opener_for({}))


class Small(Tmp):
    def test_future_check_time_counts_as_expired(self):      # S4
        sf = self.tmp / "c.json"
        sf.write_text(json.dumps({"last": 10_000_000.0}))
        calls = []

        def op(req, timeout=0):
            calls.append(1)
            return Resp(release("v0.1.2"))
        out = updater.check("0.1.1", op, lambda: 1000.0, sf, auto=True)
        self.assertTrue(out["available"])
        self.assertEqual(len(calls), 1)

    def test_capital_v_tag(self):                              # N1
        self.assertTrue(updater.check("0.1.1", opener_for({"releases/latest": release("V0.1.2")}))["available"])

    def test_dmg_of_this_version_is_picked(self):              # N2
        old = "ChoirPractice-0.1.1-arm64.dmg"
        op = opener_for({"releases/latest": release(assets=(old, DMG, "SHA256SUMS.txt"))})
        self.assertEqual(updater.check("0.1.0", op)["dmg_name"], DMG)

    def test_only_an_old_dmg_is_not_offered(self):             # N2 / N3
        op = opener_for({"releases/latest": release(assets=("ChoirPractice-0.1.1-arm64.dmg", "SHA256SUMS.txt"))})
        out = updater.check("0.1.0", op)
        self.assertFalse(out["available"])
        self.assertTrue(out["files_missing"])

    def test_missing_files_are_reported(self):                 # N3
        out = updater.check("0.1.1", opener_for({"releases/latest": release(assets=(DMG,))}))
        self.assertTrue(out["files_missing"])
        self.assertIn("files yet", HTML)

    def test_run_from_dmg_downloads_or_translocated(self):     # N6
        for p in ("/Volumes/Choir Practice/Choir Practice.app",
                  "/private/var/folders/x/AppTranslocation/ABC/d/Choir Practice.app",
                  str(self.home / "Downloads" / "Choir Practice.app")):
            with self.assertRaises(ChoirError) as c:
                updater.check_can_install(Path(p))
            self.assertEqual(str(c.exception), "Please drag Choir Practice into the Applications folder first.")

    def test_times_like_1_75_are_refused(self):                # N9
        self.assertIn("+m[2]>59", HTML)
        js = HTML[HTML.index("function parse(t)"):HTML.index("let upAbort")]
        if shutil.which("node"):
            out = subprocess.check_output(["node", "-e", js + "console.log(JSON.stringify([parse('1:75'),parse('1:30'),parse('2:59.5')]))"], text=True)
            self.assertEqual(json.loads(out.replace("null", "-1")), [-1, 90, 179.5])

    def test_too_short_says_half_a_second(self):
        from choir_practice.export import _validate
        with self.assertRaises(ChoirError) as c:
            _validate(100, 1, 1.2, 0, 1)
        self.assertIn("half a second", str(c.exception))

    def test_lit_button_keeps_full_opacity_when_disabled(self):   # N10
        self.assertIn("button[data-preset].lit:disabled { opacity:1; }", HTML)

    def test_focus_is_kept_after_redraw(self):                 # S9
        self.assertIn("nb.focus()", HTML)


class Names(unittest.TestCase):                                # S5, S6
    def test_dots_do_not_escape_or_hide(self):
        for bad in ("..", ".", "...", ".x", "../..", " .hidden", "..."):
            n = _safe(bad)
            self.assertFalse(n.startswith("."), bad)
            self.assertNotIn("/", n)
        self.assertEqual(_safe(".."), "song")
        self.assertEqual(_safe(".x"), "x")
        self.assertEqual(_safe("a.b"), "a.b")

    def test_long_ascii_name(self):
        n = fit_name("A" * 300, "Without the singers - 80% speed - +2 steps")
        self.assertTrue(n.startswith("A" * 80 + " - "))
        self.assertLess(len((n + ".wav").encode()), 200)

    def test_long_cjk_name(self):
        n = fit_name("歌" * 200, "Without the singers - 80% speed - +2 steps")
        self.assertLess(len((n + " (99).wav").encode()), 200)
        self.assertIn("Without the singers", n)

    def test_long_label_and_section_still_fit(self):
        n = fit_name("歌" * 200, " - ".join(["声" * 40, "部" * 30, "80% speed", "+2 steps"]))
        self.assertLess(len((n + " (99).wav").encode()), 200)
        n.encode().decode("utf-8")

    def test_short_name_unchanged(self):
        self.assertEqual(fit_name("Song", "Everything"), "Song - Everything")

    def test_name_can_really_be_written(self):
        with tempfile.TemporaryDirectory() as d:
            for song in ("歌" * 300, "A" * 300, "..", ".x"):
                p = Path(d) / (fit_name(song, "Part - Other instruments - 80% speed - +2 steps") + " (99).wav")
                p.write_bytes(b"x")
                self.assertEqual(p.parent, Path(d))
                self.assertFalse(p.name.startswith("."))


class Backup(Tmp):                                             # M2: marker, notice, backup clean-up
    def setUp(self):
        super().setUp()
        self.app = self.tmp / "Choir Practice.app"
        self.app.mkdir()
        self.bak = updater.backup_path(self.app)
        self.bak.mkdir()
        (self.bak / "f").write_text("old")

    def test_kept_without_marker_for_a_day(self):
        self.assertFalse(updater.cleanup_backup(self.app))
        self.assertTrue(self.bak.exists())

    def test_removed_after_marker(self):
        updater.mark_started("0.1.2", now=lambda: time.time() + 5)
        self.assertTrue(updater.cleanup_backup(self.app))
        self.assertFalse(self.bak.exists())

    def test_old_marker_does_not_count(self):
        updater.mark_started("0.1.0", now=lambda: time.time() - 500)
        self.assertFalse(updater.cleanup_backup(self.app))
        self.assertTrue(self.bak.exists())

    def test_removed_a_day_later_even_without_marker(self):
        self.assertTrue(updater.cleanup_backup(self.app, now=lambda: time.time() + 25 * 3600))
        self.assertFalse(self.bak.exists())

    def test_notice_is_read_once(self):
        d = updater.log_dir()
        d.mkdir(parents=True)
        (d / "rollback_notice.txt").write_text("The update did not work, so I put your old version back.\n")
        self.assertEqual(updater.read_notice(), "The update did not work, so I put your old version back.")
        updater.clear_notice()
        self.assertEqual(updater.read_notice(), "")

    def test_server_started_and_notice(self):
        from choir_practice.config import Settings
        from choir_practice.server import App
        env = {"CHOIR_APP_VERSION": "0.1.2", "CHOIR_APP_PATH": str(self.app), "CHOIR_HOME": str(self.tmp / "ch")}
        with mock.patch.dict(os.environ, env):
            app = App(Settings.load() if hasattr(Settings, "load") else Settings())
            self.assertTrue(self.bak.exists())          # nothing marked yet: kept
            d = updater.log_dir()
            d.mkdir(parents=True)
            (d / "rollback_notice.txt").write_text("hello")
            self.assertEqual(app.state()["notice"], "hello")
            time.sleep(0.01)
            app.started()
            self.assertEqual(json.loads((d / "started").read_text())["version"], "0.1.2")
            self.assertFalse(self.bak.exists())


def swap_env(tmp, open_makes_marker):
    """A copy of update_swap.sh whose /usr/bin/open is a stub that logs the launch (and, if asked, writes the started marker)."""
    stub = tmp / "open"
    mark = tmp / "home/Library/Logs/Choir Practice/started"
    body = '#!/bin/sh\necho "$@" >> "%s/opened.log"\n' % tmp
    if open_makes_marker:
        body += 'for a; do :; done\nmkdir -p "$(dirname "%s")"; [ -f "$a/NEW" ] && echo ok > "%s"\n' % (mark, mark)
    stub.write_text(body)
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    sc = tmp / "swap.sh"
    sc.write_text(SWAP.replace("/usr/bin/open", str(stub)))
    return sc


class SwapScript(Tmp):
    def run_swap(self, marker, wait="2"):
        apps = self.tmp / "Apps"
        apps.mkdir()
        old, new = apps / "Choir Practice.app", apps / ".Choir Practice.update.app"
        old.mkdir()
        (old / "OLD").write_text("1")
        new.mkdir()
        (new / "NEW").write_text("1")
        sc = swap_env(self.tmp, marker)
        env = dict(os.environ, HOME=str(self.home), CHOIR_SWAP_WAIT=wait)
        r = subprocess.run(["/bin/sh", str(sc), "999999", str(old), str(new)], env=env, capture_output=True, text=True, timeout=60)
        log = (self.home / "Library/Logs/Choir Practice/update.log").read_text()
        return apps, old, r, log

    def test_new_app_started_keeps_new_and_drops_backup(self):
        apps, old, r, log = self.run_swap(True)
        self.assertTrue((old / "NEW").exists())
        self.assertFalse((apps / ".Choir Practice.previous.app").exists())
        self.assertIn("new app started", log)

    def test_new_app_that_never_starts_is_rolled_back(self):      # M2
        apps, old, r, log = self.run_swap(False)
        self.assertTrue((old / "OLD").exists())
        self.assertFalse((old / "NEW").exists())
        self.assertEqual(sorted(p.name for p in apps.iterdir()), ["Choir Practice.app"])
        self.assertIn("putting the old version back", log)
        self.assertIn("old version put back", log)
        self.assertEqual((self.home / "Library/Logs/Choir Practice/rollback_notice.txt").read_text().strip(),
                         "The update did not work, so I put your old version back.")
        self.assertEqual(len((self.tmp / "opened.log").read_text().splitlines()), 2)   # new, then old again

    def test_backup_that_cannot_be_removed_stops_with_nothing_changed(self):   # S3
        apps = self.tmp / "Apps"
        apps.mkdir()
        old, new, bak = apps / "Choir Practice.app", apps / ".Choir Practice.update.app", apps / ".Choir Practice.previous.app"
        for d, f in ((old, "OLD"), (new, "NEW"), (bak, "KEEP")):
            d.mkdir()
            (d / f).write_text("1")
        subprocess.run(["/usr/bin/chflags", "uchg", str(bak / "KEEP")], check=True)
        self.addCleanup(subprocess.run, ["/usr/bin/chflags", "nouchg", str(bak / "KEEP")])
        sc = swap_env(self.tmp, False)
        env = dict(os.environ, HOME=str(self.home), CHOIR_SWAP_WAIT="1")
        r = subprocess.run(["/bin/sh", str(sc), "999999", str(old), str(new)], env=env, capture_output=True, text=True, timeout=60)
        log = (self.home / "Library/Logs/Choir Practice/update.log").read_text()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nothing changed", log)
        self.assertTrue((old / "OLD").exists())
        self.assertFalse((bak / "Choir Practice.app").exists())    # nothing nested inside the leftover folder


if __name__ == "__main__":
    unittest.main()
