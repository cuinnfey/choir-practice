"""End-to-end test of the updater with a FAKE release server on 127.0.0.1. Touches neither GitHub nor the installed app.

  .venv/bin/python scripts/updater_e2e.py "build/stage/Choir Practice.app"     (or an app from a dmg)

What it does, in a temp folder:
  1. copies the app twice, as version 0.1.1-test (the "installed" one) and 0.1.2-test (goes into a dmg), ad-hoc signs both
  2. starts a fake release server (own PID, killed at the end) that serves /releases/latest, the dmg and SHA256SUMS.txt
  3. runs the installed copy with CHOIR_UPDATE_URL pointing at the fake server, CHOIR_UPDATE_TEST_AUTO=1 (the page checks and
     presses Update by itself), and HOME / CHOIR_HOME inside the temp folder
  4. scenario "good": waits for the swap, the restart and the removal of the backup; asks the new engine for its version
     scenario "badsum": the checksum file is wrong; the app must refuse and stay 0.1.1-test
Only processes it started, or whose command line is inside the temp folder, are stopped.
"""
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

SRC = Path(sys.argv[1]).resolve()
TMP = Path(tempfile.mkdtemp(prefix="choir_e2e_")).resolve()
APPS = TMP / "Apps"
HOME = TMP / "home"
NAME = "Choir Practice.app"
procs = []


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, **k)


def make_copy(dst: Path, version: str, broken=False):
    shutil.copytree(SRC, dst, symlinks=True)
    if broken:   # signed fine, but the program exits at once: a new version that will not start
        exe = dst / "Contents" / "MacOS" / "ChoirPractice"
        exe.write_text("#!/bin/sh\nexit 1\n")
        exe.chmod(0o755)
    p = dst / "Contents" / "Info.plist"
    d = plistlib.loads(p.read_bytes())
    d["CFBundleShortVersionString"] = d["CFBundleVersion"] = version
    p.write_bytes(plistlib.dumps(d))
    sh("/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(dst))


def version_of(app: Path):
    return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"]


def pids_under(path: Path):
    out = subprocess.run(["/usr/bin/pgrep", "-f", str(path)], capture_output=True, text=True).stdout.split()
    return [int(x) for x in out if int(x) != os.getpid()]


def wait(cond, secs, what):
    t = time.time()
    while time.time() - t < secs:
        if cond():
            return True
        time.sleep(0.5)
    print("TIMEOUT waiting for", what)
    return False


def engine_state(root: Path):
    for pid in pids_under(root):
        out = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-iTCP", "-sTCP:LISTEN"],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            if "127.0.0.1:" in line:
                port = line.split("127.0.0.1:")[1].split()[0].split("(")[0]
                try:
                    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=3))
                except OSError:
                    pass
    return None


def run_scenario(name: str, good_sum: bool, broken_new=False):
    shutil.rmtree(APPS, ignore_errors=True)
    shutil.rmtree(HOME, ignore_errors=True)
    APPS.mkdir(parents=True)
    HOME.mkdir(parents=True)
    installed = APPS / NAME
    make_copy(installed, "0.1.1-test")
    srv = TMP / "srv"
    shutil.rmtree(srv, ignore_errors=True)
    (srv / "dmgroot").mkdir(parents=True)
    make_copy(srv / "dmgroot" / NAME, "0.1.2-test", broken=broken_new)
    dmg = srv / "ChoirPractice-0.1.2-test-arm64.dmg"
    sh("/usr/bin/hdiutil", "create", "-quiet", "-volname", "Choir Practice", "-srcfolder", str(srv / "dmgroot"),
       "-format", "UDZO", str(dmg))
    import hashlib
    sha = hashlib.sha256(dmg.read_bytes()).hexdigest() if good_sum else "0" * 64
    (srv / "SHA256SUMS.txt").write_text(f"{sha}  {dmg.name}\n")
    srvp = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_release_server.py")), str(srv)],
                            stdout=subprocess.PIPE, text=True)
    procs.append(srvp.pid)
    print(f"[{name}] fake server pid {srvp.pid}")
    port = srvp.stdout.readline().strip()
    env = dict(os.environ, HOME=str(HOME), CHOIR_HOME=str(HOME / ".choir"), CHOIR_UPDATE_TEST_AUTO="1", CHOIR_SWAP_WAIT="20",
               CHOIR_UPDATE_URL=f"http://127.0.0.1:{port}/releases/latest")
    app = subprocess.Popen([str(installed / "Contents/MacOS/ChoirPractice")], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(app.pid)
    print(f"[{name}] started installed {version_of(installed)} pid {app.pid}")
    backup = APPS / ".Choir Practice.previous.app"
    res = {}
    if broken_new:
        res["old_quit"] = wait(lambda: app.poll() is not None, 90, "old app to quit")
        log = HOME / "Library/Logs/Choir Practice/update.log"
        res["rolled_back_logged"] = wait(lambda: log.exists() and "old version put back" in log.read_text(), 90, "rollback")
        res["old_running_again"] = wait(lambda: engine_state(APPS) is not None, 60, "old engine")
        st = engine_state(APPS)
        res["engine_reports"] = st and st["update"]["version"]
        res["installed_version"] = version_of(installed)
        res["leftover_hidden_files"] = sorted(p.name for p in APPS.iterdir() if p.name != NAME)
        notice = HOME / "Library/Logs/Choir Practice/rollback_notice.txt"
        res["notice_file"] = notice.read_text().strip() if notice.exists() else "consumed by the page"
        res["update_log"] = log.read_text().strip().splitlines() if log.exists() else None
    elif good_sum:
        res["old_quit"] = wait(lambda: app.poll() is not None, 90, "old app to quit")
        res["swapped_to"] = None
        wait(lambda: installed.is_dir() and version_of(installed) == "0.1.2-test", 30, "new app in place")
        res["swapped_to"] = version_of(installed) if installed.is_dir() else None
        res["backup_seen"] = backup.is_dir() or "update.log shows swap"
        res["new_running"] = wait(lambda: engine_state(APPS) is not None, 90, "new engine")
        st = engine_state(APPS)
        res["new_engine_reports"] = st and st["update"]["version"]
        res["backup_removed"] = wait(lambda: not backup.exists(), 30, "backup removed")
        res["leftover_hidden_files"] = sorted(p.name for p in APPS.iterdir() if p.name != NAME)
        log = HOME / "Library/Logs/Choir Practice/update.log"
        res["update_log"] = log.read_text().strip().splitlines() if log.exists() else None
    else:
        ok = wait(lambda: (engine_state(APPS) or {}).get("job", {}).get("state") == "error", 90, "refusal")
        st = engine_state(APPS)
        res["job"] = st and {k: st["job"][k] for k in ("state", "error")}
        res["still_version"] = version_of(installed)
        res["app_still_running"] = app.poll() is None
        res["leftover_files"] = sorted(p.name for p in APPS.iterdir() if p.name != NAME)
    print(f"[{name}]", json.dumps(res, indent=1))
    # stop only what this run started: everything whose command line is inside the temp folder, then the server
    for pid in pids_under(TMP) + [app.pid]:
        if pid != srvp.pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    time.sleep(3)
    for pid in pids_under(APPS):
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    srvp.terminate()
    return res


try:
    out = {"badsum": run_scenario("badsum", False), "good": run_scenario("good", True),
           "badstart": run_scenario("badstart", True, broken_new=True)}
    (TMP.parent / "choir_e2e_result.json").write_text(json.dumps(out, indent=1))
    print("result saved to", TMP.parent / "choir_e2e_result.json")
finally:
    subprocess.run(["/usr/bin/hdiutil", "info"], capture_output=True)   # (a leftover mount, if any, is listed by the caller)
    shutil.rmtree(TMP, ignore_errors=True)
