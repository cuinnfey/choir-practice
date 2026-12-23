"""Run the built engine like a user's Mac would, with a bare environment and no network, on a short clip.

  python3 scripts/smoke_app.py "/path/to/Choir Practice.app" [seconds] [--online] [--home DIR]

  --online   first-run rehearsal: no network sandbox, so the app can download the model once from
             Hugging Face. Checks the "First time only" message was shown and the weights landed in
             the app's own data folder. Needs --home so the second run can reuse the cache.
  (default)  network blocked (sandbox): must work from the cache in --home, or fails with the
             friendly "could not get the model" error if the cache is empty.
  --home DIR use this folder as HOME and keep it (the model cache lives inside it).

What it does: copies the app to a fresh folder, starts Contents/Resources/engine/choir-engine with
`env -i` (only HOME and a minimal PATH), inside macOS `sandbox-exec` that denies all network except
this Mac's own loopback. Uploads a generated clip (not the demo mode), waits for the split, saves a
mix, then stops the engine and checks that nothing is left running. Prints peak memory (sum of the
engine's resident memory, sampled every 0.5 s) and timings. Only its own process ids are touched.
"""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from choir_practice.synth import make_demo_song  # noqa: E402

SANDBOX = '(version 1)(allow default)(deny network*)(allow network* (local ip "localhost:*"))(allow network* (remote ip "localhost:*"))'


def rss_mb(pid):
    """Resident memory of one process in MB, from libproc (PROC_PIDTASKINFO); 0 if it is gone."""
    import ctypes
    buf = (ctypes.c_uint64 * 12)()
    n = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidinfo(int(pid), 4, 0, buf, ctypes.sizeof(buf))
    return buf[1] / 1048576 if n > 0 else 0.0


def footprint_mb(pid):
    """(current, lifetime peak) 'memory footprint' in MB: what Activity Monitor calls Memory. It includes
    GPU memory, which the resident size does not. (0, 0) if the process is gone."""
    import ctypes
    buf = (ctypes.c_uint64 * 40)()
    if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(int(pid), 4, buf) != 0:
        return 0.0, 0.0
    return buf[9] / 1048576, buf[30] / 1048576      # ri_phys_footprint, ri_lifetime_max_phys_footprint


def main():
    argv = sys.argv[1:]
    online = "--online" in argv
    keep_home = None
    if "--home" in argv:
        keep_home = Path(argv[argv.index("--home") + 1]).resolve()
        argv = [a for i, a in enumerate(argv) if a != "--home" and (i == 0 or argv[i - 1] != "--home")]
    argv = [a for a in argv if a != "--online"]
    app_src = Path(argv[0]).resolve()
    secs = float(argv[1]) if len(argv) > 1 else 30.0
    work = Path(tempfile.mkdtemp(prefix="choir_smoke_", dir=Path.home()))
    try:
        t = time.time()
        shutil.copytree(app_src, work / "app.app", symlinks=True)
        print(f"copied app in {time.time() - t:.1f}s")
        home = keep_home or work / "home"
        home.mkdir(parents=True, exist_ok=True)
        clip = make_demo_song(work / "clip", seconds=secs, name="practice_clip")
        engine = work / "app.app/Contents/Resources/engine/choir-engine"
        base = ["/usr/bin/env", "-i", f"HOME={home}", "PATH=/usr/bin:/bin", str(engine), "--port", "0", "--watch-parent"]
        if os.environ.get("CHOIR_VOICE_DEVICE"):      # measuring: force step 2 onto "cpu" or "mps"
            base.insert(4, "CHOIR_VOICE_DEVICE=" + os.environ["CHOIR_VOICE_DEVICE"])
        probe = subprocess.run(["/usr/bin/sandbox-exec", "-p", SANDBOX, "/usr/bin/true"], capture_output=True)
        sandboxed = probe.returncode == 0 and not online
        if online:
            print("network sandbox: OFF on purpose (first-run download rehearsal)")
        if not online:
          print("network sandbox:", "ON (all but loopback denied)" if sandboxed else
              "NOT AVAILABLE here (nested sandbox); watching sockets with lsof instead")
        cmd = (["/usr/bin/sandbox-exec", "-p", SANDBOX] if sandboxed else []) + base
        remote = set()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        port = None
        errlines = []
        threading.Thread(target=lambda: errlines.extend(p.stderr), daemon=True).start()
        for line in p.stdout:
            if line.startswith("PORT="):
                port = int(line.strip()[5:])
                break
        assert port, "engine did not report a port: " + "".join(errlines)[:500]
        pids = {p.pid}
        peak = [0.0]
        fpeak = [0.0]
        cur_msg = [""]
        by_step = {}      # step message -> highest memory footprint seen while it was shown
        stop = threading.Event()

        def sample():
            while not stop.is_set():
                kids = subprocess.run(["/usr/bin/pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
                grand = []
                for k in kids:
                    pids.add(int(k))
                    grand += subprocess.run(["/usr/bin/pgrep", "-P", k], capture_output=True, text=True).stdout.split()
                for g in grand:
                    pids.add(int(g))
                for x in list(pids):
                    o = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-i", "-p", str(x)], capture_output=True, text=True).stdout
                    for ln in o.splitlines()[1:]:
                        if "127.0.0.1" not in ln and "localhost" not in ln and "[::1]" not in ln:
                            remote.add(ln.strip())
                cur = sum(rss_mb(x) for x in pids)
                peak[0] = max(peak[0], cur)
                fp = sum(footprint_mb(x)[0] for x in pids)
                fpeak[0] = max(fpeak[0], fp)
                k = cur_msg[0][:40]
                by_step[k] = max(by_step.get(k, 0.0), fp)
                time.sleep(0.5)
        threading.Thread(target=sample, daemon=True).start()

        def call(method, path, body=None, raw=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
            h = {"X-Choir": "1"}
            data = raw
            if body is not None:
                data = json.dumps(body).encode()
                h["Content-Type"] = "application/json"
            c.request(method, path, data, h)
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"{}")

        print("state:", call("GET", "/api/state")[1]["first_run"], "(first run)")
        t0 = time.time()
        st, j = call("POST", "/api/upload?name=practice_clip.wav&provider=htdemucs&consent=0", raw=Path(clip).read_bytes())
        assert st == 200, j
        messages = set()
        while True:
            s = call("GET", "/api/state")[1]["job"]
            if s["message"] not in messages:
                print(f"  {time.time() - t0:6.1f}s  {s['message'][:90]}", flush=True)   # when each step began
            messages.add(s["message"])
            cur_msg[0] = s["message"]
            if s["state"] != "running":
                break
            time.sleep(0.5)
        saw_first = any(m.startswith("First time only") for m in messages)
        saw_steps = any(m.startswith("Step 1 of 2") for m in messages) and any(m.startswith("Step 2 of 2") for m in messages)
        print("first-run message shown:", saw_first, "| Step 1 of 2 and Step 2 of 2 shown:", saw_steps)
        print("messages:", sorted(messages))
        split_s = time.time() - t0
        print(f"split: state={s['state']} error={s['error']!r} in {split_s:.1f}s for a {secs:.0f}s clip")
        if s["state"] != "done":
            time.sleep(0.5)
            print("ENGINE STDERR:", "".join(errlines)[-1500:])
        assert s["state"] == "done", s
        meta = call("GET", "/api/state")[1]["song"]
        print("step 2 ran on:", meta.get("voice_device"), "in", meta.get("voice_seconds"), "s")
        folder = home / "Music" / "Choir Practice"
        st, j = call("POST", "/api/export", {"stems": {"main_voice": {"mute": True, "solo": False, "volume": 1}, "backing_voices": {"mute": True, "solo": False, "volume": 1}},
                                              "format": "wav", "folder": str(folder), "label": "Without the singers"})
        assert st == 200, j
        while True:
            s = call("GET", "/api/state")[1]["job"]
            if s["state"] != "running":
                break
            time.sleep(0.3)
        print("export:", s["state"], s["error"], s["result"])
        files = sorted(x.name for x in folder.glob("*"))
        print("saved files:", files, "stems:", meta["stems"])
        # "Make all practice tracks" through the real engine: 12 files (both steps ran), one folder named after the song
        st, j = call("POST", "/api/export_all", {"format": "wav", "folder": str(folder)})
        assert st == 200, j
        while True:
            s = call("GET", "/api/state")[1]["job"]
            if s["state"] != "running":
                break
            time.sleep(0.3)
        all_files = sorted(Path(x).name for x in (s["result"] or {}).get("files", []))
        print("make all:", s["state"], s["error"], len(all_files), "files:", all_files)
        assert all(Path(x).is_file() for x in s["result"]["files"])
        assert s["state"] == "done" and len(all_files) == 12 and "main_voice" in meta["stems"], s
        # MP3 and M4A import: short synthetic clips (never a real song). afconvert cannot write MP3, so the
        # dev venv's lameenc makes it; lameenc is not in the app.
        extra_ok = True
        short = make_demo_song(work / "short", seconds=min(secs, 12.0), name="short")
        m4a = work / "short.m4a"
        subprocess.run(["/usr/bin/afconvert", "-f", "m4af", "-d", "aac", str(short), str(m4a)], check=True)
        import lameenc, wave
        with wave.open(str(short)) as w:
            pcm, nch = w.readframes(w.getnframes()), w.getnchannels()
        enc = lameenc.Encoder()
        enc.set_bit_rate(128); enc.set_in_sample_rate(44100); enc.set_channels(nch); enc.set_quality(2)
        mp3 = work / "short.mp3"
        mp3.write_bytes(bytes(enc.encode(pcm)) + bytes(enc.flush()))
        for f in (m4a, mp3):
            st, j = call("POST", f"/api/upload?name={f.name}&provider=htdemucs&consent=0", raw=f.read_bytes())
            assert st == 200, j
            while True:
                s2 = call("GET", "/api/state")[1]
                if s2["job"]["state"] != "running":
                    break
                time.sleep(0.5)
            good = s2["job"]["state"] == "done" and abs(s2["song"]["seconds"] - min(secs, 12.0)) < 1.0
            print(f"import {f.suffix}: state={s2['job']['state']} error={s2['job']['error']!r} seconds={(s2['song'] or {}).get('seconds')} ->", "ok" if good else "FAIL")
            extra_ok = extra_ok and good
        stop.set()
        engine_pid = p.pid
        life = max(footprint_mb(x)[1] for x in pids)     # the engine's own lifetime peak, not sampled
        # stop like the window app does (SIGTERM) and check nothing remains
        p.terminate()
        p.wait(timeout=15)
        time.sleep(1.0)
        left = [x for x in pids if subprocess.run(["/bin/kill", "-0", str(x)], capture_output=True).returncode == 0]
        print(f"engine pid {engine_pid} exit code {p.returncode}; own processes left running: {left}")
        print("non-loopback sockets seen:", sorted(remote) or "none")
        print(f"PEAK memory (sum of resident memory of the engine and its children): {peak[0]:.0f} MB")
        print(f"PEAK memory footprint (sampled every 0.5 s, includes GPU memory): {fpeak[0]:.0f} MB")
        print("footprint peak per step (MB):", {k: round(v) for k, v in by_step.items()})
        print(f"engine lifetime peak footprint (MB, from macOS, not sampled): {life:.0f}")
        mroot = home / "Library/Application Support/Choir Practice/models"
        model = list(mroot.rglob("*.safetensors")) + list(mroot.rglob("*.ckpt"))
        print("model in the app's data folder:", [str(m.relative_to(home)) for m in model])
        if online:   # first run: must have downloaded, and said so; sockets to Hugging Face are expected
            ok = s["state"] == "done" and bool(files) and not left and extra_ok and saw_first and saw_steps and len(model) == 2
        else:        # later runs: from the cache, no message, no outside socket
            ok = s["state"] == "done" and bool(files) and not left and not remote and extra_ok and not saw_first and saw_steps and len(model) == 2
        print("SMOKE", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)   # --home DIR is outside work and is kept


sys.exit(main())
