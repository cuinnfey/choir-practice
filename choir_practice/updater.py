"""In-app updater. The engine finds, downloads and checks a new version and puts a ready copy of the app
next to the installed one. The window program (packaging/ChoirPractice.swift) then swaps the two and restarts.

Network use: ONE read of the public GitHub release list (no sign-in), and, only after the teacher
presses Update, the download of that release's .dmg and SHA256SUMS.txt. Nothing is sent about the teacher or her songs.

Test-only setting: the environment variable CHOIR_UPDATE_URL replaces the release-list address. It is accepted
only for http://127.0.0.1:<port>/... (a fake server on the same Mac) or an https GitHub address, and is
used for the tests in docs/results/updater_report.md. The app never sets it itself.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import plistlib
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .audio import ChoirError

RELEASES_URL = "https://api.github.com/repos/cuinnfey/choir-practice/releases/latest"
RELEASES_PAGE = "https://github.com/cuinnfey/choir-practice/releases/latest"
BUNDLE_ID = "app.choirpractice.mac"
APP_NAME = "Choir Practice.app"
DMG_RE = re.compile(r"^ChoirPractice-[\w.\-]+-arm64\.dmg$")
SUMS_NAME = "SHA256SUMS.txt"
ONE_DAY = 24 * 3600
MIN_FREE = 1_500_000_000
CHUNK = 1 << 20
NETWORK_ERRORS = (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError)

OFFLINE = "I could not reach the update page. Please check the internet and try again."
BAD_DOWNLOAD = ("The new version I downloaded did not match its checksum, so I threw it away. "
                "Nothing was changed. Please try again later.")
DRAG_FIRST = "Please drag Choir Practice into the Applications folder first."
STOPPED = "The download stopped. Nothing was changed. Please try again."


# ---- versions
_V = re.compile(r"^[vV]?(\d+(?:\.\d+)*)(?:-(.+))?$")


def parse_version(s: str):
    """'v0.1.2' -> ((0,1,2), ''), '0.1.2-test' -> ((0,1,2), 'test'). Raises ValueError if it is not a version."""
    m = _V.match((s or "").strip())
    if not m:
        raise ValueError(f"not a version: {s!r}")
    nums = [int(x) for x in m.group(1).split(".")]
    nums += [0] * (3 - len(nums))
    return tuple(nums), m.group(2) or ""


def is_newer(new: str, current: str) -> bool:
    """True if `new` is a later version than `current`. A plain 0.1.2 is later than 0.1.2-test."""
    (a, ap), (b, bp) = parse_version(new), parse_version(current)
    if a != b:
        return a > b
    return ap == "" and bp != ""


# ---- where the app is, and what the test hook may point at
def url_allowed(url: str, assets: bool = False) -> bool:
    u = urlparse(url)
    if u.scheme == "http":
        return u.hostname == "127.0.0.1"          # the fake server used by the tests
    if u.scheme != "https":
        return False
    h = u.hostname or ""
    ok = ("github.com", "githubusercontent.com") if assets else ("api.github.com",)
    return any(h == d or h.endswith("." + d) for d in ok)


def _final_url_ok(first: str, final: str, assets: bool) -> bool:
    """A redirect must land on an allowed address, and an https address never ends on plain http."""
    if urlparse(first).scheme == "https" and urlparse(final).scheme != "https":
        return False
    return url_allowed(final, assets)


def releases_url() -> str:
    env = os.environ.get("CHOIR_UPDATE_URL", "").strip()
    return env if env and url_allowed(env) else RELEASES_URL


def _get(url, opener, timeout=15, assets=False):
    """Open url. The address, and the address after any redirects, must be on the allow-list (https only for GitHub)."""
    if not url_allowed(url, assets):
        raise ChoirError(BAD_DOWNLOAD)
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(url, headers={"User-Agent": "ChoirPractice-updater",
                                               "Accept": "application/vnd.github+json"})
    r = opener(req, timeout=timeout)
    final = getattr(r, "geturl", lambda: url)()
    if not _final_url_ok(url, final, assets):
        r.close()
        raise ChoirError(BAD_DOWNLOAD)
    return r


# ---- 1. check
def check(current: str, opener=None, now=time.time, state_file: Path | None = None, auto=False) -> dict:
    """Ask GitHub for the newest release. `auto=True` is the quiet start-up check: at most one a day."""
    if auto and state_file and state_file.is_file():
        try:
            if 0 <= now() - float(json.loads(state_file.read_text()).get("last", 0)) < ONE_DAY:   # a time in the future is expired
                return {"skipped": True, "available": False}
        except (ValueError, OSError):
            pass
    try:
        with _get(releases_url(), opener) as r:
            rel = json.loads(r.read(2_000_000))
    except NETWORK_ERRORS + (ValueError,) as e:
        raise ChoirError(OFFLINE) from e
    if state_file:
        try:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            state_file.write_text(json.dumps({"last": now()}))
        except OSError:
            pass
    tag = str(rel.get("tag_name", ""))
    try:
        newer = is_newer(tag, current) and not rel.get("draft") and not rel.get("prerelease")
    except ValueError:
        newer = False
    out = {"available": bool(newer), "version": tag.lstrip("vV"), "current": current}
    if newer:
        assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets", [])}
        want = f"ChoirPractice-{out['version']}-arm64.dmg"      # the dmg of THIS version, not any dmg that is attached
        dmg = want if want in assets and DMG_RE.match(want) else None
        if not dmg or SUMS_NAME not in assets:
            out["available"] = False      # a release without the files we need is not offered
            out["files_missing"] = True   # the page says so, instead of "you have the newest version"
        else:
            out.update(dmg_name=dmg, dmg_url=assets[dmg], sums_url=assets[SUMS_NAME])
    return out


# ---- 2. download, verify, stage
def sha_for(sums_text: str, name: str) -> str:
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            return parts[0].lower()
    raise ChoirError(BAD_DOWNLOAD)


def check_can_install(app_path: Path):
    """Plain refusal, before anything is downloaded, if the app cannot be replaced where it is."""
    parent = app_path.parent
    where = str(app_path)
    if "/AppTranslocation/" in where or where.startswith("/Volumes/") or \
            app_path.is_relative_to(Path.home() / "Downloads"):
        raise ChoirError(DRAG_FIRST)
    if not os.access(parent, os.W_OK):
        raise ChoirError(f"I cannot change Choir Practice where it is now ({parent}). Please get the new version "
                         f"from {RELEASES_PAGE} and drag it over the old one yourself.")


def download(url: str, dest: Path, progress, opener=None, base=0.0, span=1.0, expect_size=None) -> str:
    """Download to dest, return its SHA-256. A stopped, cancelled or failed download leaves no file."""
    if not url_allowed(url, assets=True):
        raise ChoirError(BAD_DOWNLOAD)
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        try:
            with _get(url, opener, timeout=30, assets=True) as r, open(part, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0) or expect_size or 0
                while True:
                    block = r.read(CHUNK)
                    if not block:
                        break
                    f.write(block)
                    h.update(block)
                    got += len(block)
                    progress(base + span * (min(got / total, 1.0) if total else 0.0), "Downloading the new version")
            if total and got != total:
                raise ChoirError(STOPPED)
        except NETWORK_ERRORS as e:
            raise ChoirError(STOPPED) from e
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)
    return h.hexdigest()


def _run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def stage(info: dict, app_path: Path, work: Path, progress, opener=None, run=_run) -> dict:
    """Download the dmg, check its SHA-256 against the release's SHA256SUMS.txt, mount it, copy the new app
    next to the installed one under a temporary name, check its signature, unmount. The installed app is not touched."""
    app_path = Path(app_path)
    check_can_install(app_path)
    free = shutil.disk_usage(str(work.parent if work.parent.exists() else Path.home())).free
    if free < MIN_FREE:
        raise ChoirError("There is not enough free space on this Mac to update. Please free some space first.")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    staged = app_path.parent / f".{app_path.stem}.update.app"
    mnt = work / "mnt"
    mounted = False
    try:
        progress(0.0, "Getting the checksum")
        try:
            with _get(info["sums_url"], opener, assets=True) as r:
                sums = r.read(1_000_000).decode("utf-8", "replace")
        except NETWORK_ERRORS as e:
            raise ChoirError(OFFLINE) from e
        want = sha_for(sums, info["dmg_name"])
        dmg = work / info["dmg_name"]
        got = download(info["dmg_url"], dmg, progress, opener, base=0.02, span=0.78)
        if got != want:
            raise ChoirError(BAD_DOWNLOAD)
        progress(0.82, "Checking the new version")
        mnt.mkdir()
        r = run(["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mnt), str(dmg)], 120)
        if r.returncode != 0:
            raise ChoirError("I could not open the new version. Nothing was changed.")
        mounted = True
        src = mnt / APP_NAME
        if not src.is_dir():
            raise ChoirError("The new version did not contain the app. Nothing was changed.")
        progress(0.88, "Copying the new version")
        shutil.rmtree(staged, ignore_errors=True)
        r = run(["/usr/bin/ditto", str(src), str(staged)], 600)
        if r.returncode != 0:
            raise ChoirError("I could not copy the new version. Nothing was changed.")
        progress(0.96, "Checking the new version")
        r = run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(staged)], 120)
        if r.returncode != 0:
            raise ChoirError("The new version did not pass its safety check, so I did not use it. Nothing was changed.")
        with open(staged / "Contents" / "Info.plist", "rb") as f:
            plist = plistlib.load(f)
        if plist.get("CFBundleIdentifier") != BUNDLE_ID or plist.get("CFBundleShortVersionString") != info["version"]:
            raise ChoirError("The new version is not the one I expected, so I did not use it. Nothing was changed.")
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    finally:
        if mounted:
            for _ in range(5):
                if run(["/usr/bin/hdiutil", "detach", str(mnt)], 60).returncode == 0:
                    break
                time.sleep(1)
            else:
                run(["/usr/bin/hdiutil", "detach", "-force", str(mnt)], 60)
        shutil.rmtree(work, ignore_errors=True)
    progress(1.0, "Ready to restart")
    return {"staged": str(staged), "installed": str(app_path), "version": info["version"]}


# ---- "the new app started" marker, rollback notice and the old-app backup
def log_dir() -> Path:
    return Path.home() / "Library" / "Logs" / "Choir Practice"      # the swap script (update_swap.sh) uses the same folder


def mark_started(version: str, now=time.time):
    """Called once the new app's page has loaded and answered. update_swap.sh waits for this file."""
    d = log_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / "started").write_text(json.dumps({"version": version, "time": now()}))


def backup_path(app_path: Path) -> Path:
    return app_path.parent / f".{app_path.stem}.previous.app"


def cleanup_backup(app_path: Path, now=time.time) -> bool:
    """Delete the kept old app once a start was marked after the swap, or when it is a day old. True if deleted."""
    bak = backup_path(app_path)
    if not bak.exists():
        return False
    try:
        made = bak.stat().st_mtime          # update_swap.sh touches it at the swap
        try:
            marked = float(json.loads((log_dir() / "started").read_text()).get("time", 0))
        except (OSError, ValueError, AttributeError):
            marked = 0.0
        if marked < made and now() - made < ONE_DAY:
            return False
        shutil.rmtree(bak)
        return True
    except OSError:
        return False


def read_notice() -> str:
    try:
        return (log_dir() / "rollback_notice.txt").read_text().strip()
    except OSError:
        return ""


def clear_notice():
    (log_dir() / "rollback_notice.txt").unlink(missing_ok=True)
