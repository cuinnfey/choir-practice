"""One real song through the built engine with the network blocked (sandbox-exec), then a per-10-second
comparison of the new main voice and backing voices with earlier files.

  .venv/bin/python scripts/real_song_check.py APP.app SONG.mp3 HOME_DIR OUT_DIR [OLD_MAIN OLD_BACKING OLD_VOCALS]

HOME_DIR must already hold the models under "Library/Application Support/Choir Practice/models" (copied by the
caller: this script never downloads). Writes OUT_DIR/new_main_voice.wav, new_backing_voices.wav and, when the old
files are given, OUT_DIR/compare.txt. Only its own engine process is started and stopped.
Method (as in the independent review): for every 10 s window, whole-window correlation of the new and old
samples (both channels flattened), level of each in dBFS rms, and the residual (new - old) in dB relative to old.
"""
import http.client
import json
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

SANDBOX = '(version 1)(allow default)(deny network*)(allow network* (local ip "localhost:*"))(allow network* (remote ip "localhost:*"))'


def footprint(pid):
    import ctypes
    buf = (ctypes.c_uint64 * 40)()
    if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(int(pid), 4, buf) != 0:
        return 0.0, 0.0
    return buf[9] / 1048576, buf[30] / 1048576


def read_wav(p):
    with wave.open(str(p)) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768
    return x.reshape(-1, ch), sr


def db(v):
    return 20 * np.log10(max(v, 1e-9))


def compare(name, new, old, sr, out):
    out.append(f"\n== {name}: frames new {len(new)} old {len(old)} sr {sr}")
    n = min(len(new), len(old))
    new, old = new[:n], old[:n]
    W = 10 * sr
    meds, lv = [], []
    for s in range(0, n, W):
        a, b = new[s:s + W].ravel(), old[s:s + W].ravel()
        if a.std() < 1e-9 or b.std() < 1e-9:
            c = float("nan")
        else:
            c = float(np.corrcoef(a, b)[0, 1])
        ra, rb = float(np.sqrt((a * a).mean())), float(np.sqrt((b * b).mean()))
        rr = float(np.sqrt(((a - b) ** 2).mean()))
        out.append(f"{s // sr:4d}s corr {c:.4f} lvl_diff {db(ra) - db(rb):+.2f} dB (new {db(ra):.1f} old {db(rb):.1f}) "
                   f"resid {db(rr) - db(rb):+.1f} dB rel")
        if ra > 1e-3 and rb > 1e-3:       # windows with real signal (above about -60 dBFS)
            meds.append(c); lv.append(db(ra) - db(rb))
    whole = float(np.corrcoef(new.ravel(), old.ravel())[0, 1])
    out.append(f"SUMMARY {name}: windows with signal {len(meds)}, corr min {np.nanmin(meds):.4f} median "
               f"{np.nanmedian(meds):.4f}; level diff min {min(lv):+.2f} max {max(lv):+.2f} dB; whole-file corr {whole:.4f}")


def main():
    app, song, home, outd = (Path(a).resolve() for a in sys.argv[1:5])
    old = [Path(a) for a in sys.argv[5:8]]
    outd.mkdir(parents=True, exist_ok=True)
    engine = app / "Contents/Resources/engine/choir-engine"
    ok = subprocess.run(["/usr/bin/sandbox-exec", "-p", SANDBOX, "/usr/bin/true"], capture_output=True).returncode == 0
    print("network sandbox:", "ON" if ok else "not available here; watching sockets with lsof instead")
    cmd = (["/usr/bin/sandbox-exec", "-p", SANDBOX] if ok else []) + ["/usr/bin/env", "-i", f"HOME={home}", "PATH=/usr/bin:/bin",
           str(engine), "--port", "0", "--watch-parent"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    errs = []
    threading.Thread(target=lambda: errs.extend(p.stderr), daemon=True).start()
    port = None
    for line in p.stdout:
        if line.startswith("PORT="):
            port = int(line.strip()[5:]); break
    assert port, "".join(errs)[:500]
    pids, peak, stop, remote = {p.pid}, [0.0], threading.Event(), set()

    def sample():
        while not stop.is_set():
            for k in subprocess.run(["/usr/bin/pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split():
                pids.add(int(k))
            for x in list(pids):
                o = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-i", "-p", str(x)], capture_output=True, text=True).stdout
                remote.update(l.strip() for l in o.splitlines()[1:] if "127.0.0.1" not in l and "localhost" not in l and "[::1]" not in l)
            peak[0] = max(peak[0], sum(footprint(x)[0] for x in pids))
            time.sleep(0.5)
    threading.Thread(target=sample, daemon=True).start()

    def call(method, path, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        c.request(method, path, raw, {"X-Choir": "1"})
        r = c.getresponse()
        return r.status, json.loads(r.read() or b"{}")
    try:
        t0 = time.time()
        st, j = call("POST", "/api/upload?name=song_a.mp3&provider=htdemucs&consent=0", song.read_bytes())
        assert st == 200, j
        seen = set()
        while True:
            s = call("GET", "/api/state")[1]
            m = s["job"]["message"]
            if m not in seen:
                print(f"{time.time() - t0:7.1f}s {m[:100]}", flush=True); seen.add(m)
            if s["job"]["state"] != "running":
                break
            time.sleep(1)
        total = time.time() - t0
        meta = s["song"]
        if s["job"]["state"] != "done":
            print("ENGINE STDERR:", "".join(errs)[-1500:])
            raise SystemExit(1)
        print(f"state={s['job']['state']} error={s['job']['error']!r} total {total:.1f}s")
        print("step 2:", meta.get("voice_device"), meta.get("voice_seconds"), "s; notice:", repr(meta.get("notice")),
              "; stems:", meta["stems"])
        print("non-loopback sockets seen:", sorted(remote) or "none")
        life = max(footprint(x)[1] for x in pids)
        print(f"peak footprint sampled {peak[0]:.0f} MB, engine lifetime peak {life:.0f} MB")
        stems = home / "Library/Application Support/Choir Practice/project/stems"
        if not stems.is_dir():
            cand = list(home.rglob("main_voice.wav"))
            stems = cand[0].parent
        shutil.copyfile(stems / "main_voice.wav", outd / "new_main_voice.wav")
        shutil.copyfile(stems / "backing_voices.wav", outd / "new_backing_voices.wav")
    finally:
        stop.set()
        p.terminate()
        p.wait(timeout=20)
    if len(old) == 3:
        out = []
        nm, sr = read_wav(outd / "new_main_voice.wav")
        nb, _ = read_wav(outd / "new_backing_voices.wav")
        for name, new, o in (("main_voice", nm, old[0]), ("backing_voices", nb, old[1]), ("vocals (main + backing)", nm + nb, old[2])):
            ov, osr = read_wav(o)
            compare(name, new, ov, sr, out)
        (outd / "compare.txt").write_text("\n".join(out) + "\n")
        print("\n".join(l for l in out if l.startswith("SUMMARY")))


main()
