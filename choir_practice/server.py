"""The local web app. Listens on this Mac only (127.0.0.1). No accounts, nothing leaves the Mac
unless online splitting has been switched on in the settings file and accepted for that song."""
from __future__ import annotations

import errno
import gc
import json
import platform
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .audio import SR, ChoirError, WavReader, import_audio
from .config import Settings
from .export import describe, export_all, export_mix, fit_name, preset, unique_path, _safe
from .guard import CLOUD_WARNING, separate_song
from .mixer import settings_from_dict
from . import harmony, updater
from . import harmony_download, model_download
from .harmony_download import DOWNLOAD_MB, is_downloaded
from .model_download import download_htdemucs
from .separators import DISK_GATE_GB, HtdemucsSeparator, check_disk_gate
from .synth import TRUTH_SUFFIX, make_demo_song

STEP1 = "Step 1 of 2: splitting the band from the singers"
STEP1_SHARE = 0.35      # step 1 is about a third of the work on the Apple GPU (measured, see docs/results/v013_report.md)
ETA_GPU, ETA_CPU = 1.3, 1.3    # seconds of work per second of song, for the page's first guess. Measured in the built app on a 16 GB Mac, step 2 on the CPU (the default): 1.28 and 1.20
STATIC = Path(__file__).parent / "static"
PORT = 8765
MAX_UPLOAD = 1_000_000_000
MIN_FREE_BYTES = 1_500_000_000
PROVIDERS = [
    {"id": "mock", "label": "Demo only (practice song)", "online": False},
    {"id": "htdemucs", "label": "On this Mac: HTDemucs", "online": False},
    {"id": "replicate", "label": "Online: Replicate (off unless switched on)", "online": True},
    {"id": "lalal", "label": "Online: LALAL.AI (off unless switched on)", "online": True},
]
DISK_FULL = "Your Mac ran out of space. Please delete some files and try again. Your open song was not changed."
MIN_UPLOAD = 1000   # bytes; anything smaller cannot be a song
HOSTS = {"127.0.0.1", "localhost"}


class Cancelled(ChoirError):
    """Raised inside a job when the teacher pressed Cancel."""


class Job:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancel_flag = threading.Event()
        self.d = {"state": "idle", "kind": "", "progress": 0.0, "message": "", "result": None, "error": ""}

    def start(self, kind, fn):
        with self.lock:
            if self.d["state"] == "running":
                raise ChoirError("I am still busy with the last thing. Please wait a moment.")
            self.cancel_flag.clear()
            self.d = {"state": "running", "kind": kind, "progress": 0.0, "message": "Starting", "result": None, "error": ""}

        def run():
            def prog(f, msg=""):
                if self.cancel_flag.is_set():
                    raise Cancelled("Stopped. Nothing was saved.")
                with self.lock:
                    self.d["progress"] = round(float(f), 3)
                    if msg:
                        self.d["message"] = msg
            try:
                res = fn(prog)
                with self.lock:
                    self.d.update(state="done", progress=1.0, message="Done", result=res)
            except Cancelled as e:
                with self.lock:
                    self.d.update(state="cancelled", error=str(e), message="Stopped")
            except ChoirError as e:
                with self.lock:
                    self.d.update(state="error", error=str(e))
            except OSError as e:
                traceback.print_exc(file=sys.stderr)
                msg = (DISK_FULL if e.errno == errno.ENOSPC else
                       "Something went wrong. Nothing was changed. Please try again, or tell the person who set this up.")
                with self.lock:
                    self.d.update(state="error", error=msg)
            except Exception:
                traceback.print_exc(file=sys.stderr)
                with self.lock:
                    self.d.update(state="error", error="Something went wrong. Nothing was changed. "
                                  "Please try again, or tell the person who set this up.")
        threading.Thread(target=run, daemon=True).start()

    def cancel(self):
        self.cancel_flag.set()

    def snapshot(self):
        with self.lock:
            return dict(self.d)

    def running(self):
        return self.snapshot()["state"] == "running"


class App:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.job = Job()
        self.proj = settings.home / "project"
        self.preview_n = 0
        self.app_version = os.environ.get("CHOIR_APP_VERSION", "")      # set by the window program
        self.app_path = Path(os.environ["CHOIR_APP_PATH"]) if os.environ.get("CHOIR_APP_PATH") else None
        self._update_info = None
        if self.app_path:
            updater.cleanup_backup(self.app_path)       # an old backup that nothing removed (the swap script died)

    # ---- project state
    def meta(self):
        f = self.proj / "meta.json"
        if f.is_file():
            try:
                return json.loads(f.read_text())
            except ValueError:
                return None
        return None

    def stem_paths(self):
        m = self.meta()
        if not m:
            raise ChoirError("Please open a song first.")
        return {k: str(self.proj / "stems" / f"{k}.wav") for k in m["stems"]}

    def state(self):
        m = self.meta()
        shown = m
        if m and m.get("voice_note"):          # the step-2 note lives apart so a later success can drop it
            shown = dict(m, notice=(m.get("notice", "") + " " + m["voice_note"]).strip())
        return {
            "song": shown, "job": self.job.snapshot(), "providers": PROVIDERS,
            "cloud": {"enabled": self.settings.cloud_enabled, "cap": self.settings.max_usd_per_song,
                      "warning": CLOUD_WARNING},
            "default_folder": str(Path.home() / "Music" / "Choir Practice"),
            "first_run": not (self.settings.home / "welcomed").exists(),
            "update": {"enabled": bool(self.app_version and self.app_path), "version": self.app_version,
                       "folder": str(self.app_path.parent) if self.app_path else ""},
            "voices": self.voices_state(m),
            "notice": updater.read_notice(),      # set by update_swap.sh after it put the old version back
        }

    # ---- optional second step: main voice vs backing voices
    def voices_state(self, m):
        """`available`: this song can still get the step (it has a vocals stem and is not the demo).
        `ask`: show the one-time question (a song made by an older version, or one where the step was
        never tried). It is asked once per song: `voice_asked` is saved in meta.json."""
        ok = bool(m) and "vocals" in m["stems"] and not m.get("voice_split") and m.get("provider") != "mock"
        return {"available": ok, "ask": ok and not m.get("voice_asked"),
                "done": bool(m and m.get("voice_split")), "downloaded": is_downloaded(self.settings.home),
                "mb": DOWNLOAD_MB, "gpu": sys.platform == "darwin" and platform.machine() == "arm64",
                "eta_gpu": ETA_GPU, "eta_cpu": ETA_CPU}

    def _save_meta(self, m):
        tmp = self.proj / "meta.json.tmp"
        tmp.write_text(json.dumps(m))
        os.replace(tmp, self.proj / "meta.json")

    def _split_voices_now(self, prog, lo=0.0):
        """Run the step on the open song's vocals stem, then swap the new stem list into meta.json.
        HTDemucs is not run again. Cancel or any error leaves the song exactly as it was."""
        m = self.meta()
        if not m or not self.voices_state(m)["available"]:
            raise ChoirError("This song cannot be split into main and backing voices right now.")
        stems = self.proj / "stems"
        res = harmony.split_voices(stems / "vocals.wav", stems, self.settings.home,
                             lambda f, msg="": prog(lo + (1 - lo) * f, msg),
                             allow_download=self.settings.allow_model_download,
                             opener=getattr(self, "opener", None))
        names = []
        for n in m["stems"]:
            names += [harmony.MAIN, harmony.BACKING] if n == "vocals" else [n]
        m.update(stems=names, voice_split=True, voice_asked=True, voice_device=res["device"],
                 voice_seconds=round(res["seconds"], 1))     # for the person who measures or helps
        m.pop("voice_note", None)
        if res.get("main_quiet"):         # keep the files, say so, and hide the three main-voice presets
            m["voice_main_quiet"] = True
            m["voice_note"] = harmony.NO_MAIN_NOTE
        self._save_meta(m)

    def split_voices(self):
        """Only for a song that has the vocals stem but no split yet (made by an older version)."""
        if not self.meta():
            raise ChoirError("Please open a song first.")
        self._check_space()
        self.job.start("voices", lambda prog: self._split_voices_now(prog))

    def voices_declined(self):
        """The teacher said no to the one-time question: do not ask again for this song."""
        m = self.meta()
        if m:
            m["voice_asked"] = True
            self._save_meta(m)

    # ---- updates (the window program does the swap; see updater.py)
    def update_check(self, auto=False):
        if not (self.app_version and self.app_path):
            raise ChoirError("Updates only work in the installed app.")
        out = updater.check(self.app_version, state_file=self.settings.home / "update_check.json", auto=auto)
        self._update_info = out if out.get("available") else None
        out = {k: v for k, v in out.items() if not k.endswith("_url")}
        out["elsewhere"] = out.get("available", False) and str(self.app_path.parent) != "/Applications"
        out["folder"] = str(self.app_path.parent)
        return out

    def update_download(self):
        info = getattr(self, "_update_info", None)
        if not info:
            raise ChoirError("Please check for updates first.")
        updater.check_can_install(self.app_path)
        self.job.start("update", lambda prog: updater.stage(
            info, self.app_path, self.settings.home / "update", prog))

    def started(self):
        """The page loaded and read /api/state: tell update_swap.sh the new app works, then drop the old backup."""
        if self.app_version and self.app_path:
            updater.mark_started(self.app_version)
            updater.cleanup_backup(self.app_path)

    def welcomed(self):
        (self.settings.home / "welcomed").write_text("1")

    def open_folder(self, path=None):
        """Show a folder (or a saved file) in Finder. Only inside the home folder."""
        target = Path(path).expanduser() if path else Path.home() / "Music" / "Choir Practice"
        try:
            target = target.resolve()
            target.relative_to(Path.home().resolve())
        except (ValueError, OSError):
            raise ChoirError("I can only open folders inside your own home folder.")
        if target.is_file():
            cmd = ["/usr/bin/open", "-R", str(target)]
        else:
            target.mkdir(parents=True, exist_ok=True)
            cmd = ["/usr/bin/open", str(target)]
        try:
            subprocess.run(cmd, timeout=15, check=True)
        except (OSError, subprocess.SubprocessError):
            raise ChoirError("I could not open Finder. Your files are in: " + str(target))

    def _check_space(self):
        free = shutil.disk_usage(str(self.settings.home if self.settings.home.exists() else Path.home())).free
        if free < MIN_FREE_BYTES:
            raise ChoirError("There is very little free space on this Mac. Please free some space first "
                             "(a song needs about 1 GB while it is being split).")

    def _finish_project(self, new, name, song, stems, sections, notice="", provider=""):
        """Write meta.json into the new folder, then swap it in for the open song."""
        with WavReader(song) as r:
            secs = r.seconds
        meta = {"name": name, "seconds": secs, "stems": list(stems), "sections": sections, "notice": notice,
                "provider": provider}
        (new / "meta.json").write_text(json.dumps(meta))
        old = self.proj.with_name(self.proj.name + ".old")
        shutil.rmtree(old, ignore_errors=True)
        if self.proj.exists():
            self.proj.rename(old)
        new.rename(self.proj)
        shutil.rmtree(old, ignore_errors=True)

    def _staging(self):
        """A fresh folder for the song being opened. The open song stays untouched until it is ready."""
        new = self.proj.with_name(self.proj.name + ".new")
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(parents=True)
        return new

    # ---- actions
    def open_demo(self):
        self._check_space()

        def work(prog):
            new = self._staging()
            try:
                prog(0.05, "Making the demo song")
                song = make_demo_song(new / "src", seconds=64.0, name="demo_song")
                res = separate_song(song, new / "stems", "mock", self.settings,
                                    progress=lambda f, m="": prog(0.1 + 0.9 * f, m))
                secs = json.loads((new / "src" / ("demo_song" + TRUTH_SUFFIX) / "sections.json").read_text())
                self._finish_project(new, "Demo song", song, res.stems, secs, provider="mock")
            finally:
                shutil.rmtree(new, ignore_errors=True)   # nothing left behind after a swap, a cancel or an error
        self.job.start("open", work)

    def _voices_after(self, prog, lo):
        """Step 2 of a new song, run on the song that is already open. The song is usable without it, so
        Cancel, no internet, no disk space, too little memory or any other failure only adds a plain note.
        `voice_asked` stays unset, so the one-time question offers 'Yes, split them' again for this song."""
        gc.collect()      # hand step 1's memory back before the second model loads
        tail = " Your song is ready the usual way. You can press 'Yes, split them' to try again."
        try:
            self._split_voices_now(prog, lo)
            return
        except Cancelled:
            note = "You stopped step 2, so the main voice was not split from the backing voices." + tail
        except ChoirError as e:
            note = f"The main voice was not split from the backing voices: {e}" + tail
        except OSError as e:
            traceback.print_exc(file=sys.stderr)
            note = ("The main voice was not split from the backing voices: "
                    + (DISK_FULL if e.errno == errno.ENOSPC else "something went wrong.") + tail)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            note = "The main voice was not split from the backing voices: something went wrong." + tail
        self._note_voices(note)

    def _note_voices(self, note):
        m = self.meta()
        if not m:             # meta.json unreadable: nothing to add the note to, and the song is not lost
            return
        m["voice_note"] = note
        self._save_meta(m)

    def _models_needed(self, provider):
        """(htdemucs missing, karaoke missing) for a real song when downloads are allowed."""
        if provider == "mock" or not self.settings.allow_model_download:
            return False, False
        htd = provider == "htdemucs" and not HtdemucsSeparator().weights_cached()
        return htd, not is_downloaded(self.settings.home)

    def _prefetch(self, prog, htd, kar, lo, hi):
        """Before step 1: check the free space for BOTH models, then download them with one bar.
        The song splitter failing blocks the song. The main-voice model failing only skips step 2:
        returns the note, else ''."""
        wh = sum(x[1] for x in model_download.FILES) if htd else 0
        wk = sum(x[1] for x in harmony_download.FILES) if kar else 0
        mb = (80 if htd else 0) + (DOWNLOAD_MB if kar else 0)      # 80 + 204 = 284, the sizes the guide names
        what = "models" if htd and kar else "model"
        msg = f"First time only: getting the song-splitting {what} (about {mb} MB)..."
        tail = " Your song will be split the usual way. You can press 'Yes, split them' to try again."
        opener = getattr(self, "opener", None)
        try:
            check_disk_gate(DISK_GATE_GB)
        except ChoirError as e:
            if htd:
                raise
            return f"The main voice was not split from the backing voices: {e}" + tail
        tot = wh + wk

        def bar(f0, f1):
            return lambda f, m="": prog(lo + (hi - lo) * (f0 + (f1 - f0) * f), msg)
        prog(lo, msg)
        if htd:
            download_htdemucs(HtdemucsSeparator().cache_root(), bar(0, wh / tot), opener)   # a failure blocks the song
        if kar:
            try:
                harmony_download.download_karaoke(self.settings.home, bar(wh / tot, 1.0), opener)
            except Cancelled:
                raise
            except ChoirError as e:
                return f"The main voice was not split from the backing voices: {e}" + tail
        return ""

    def open_upload(self, tmp_file: Path, name: str, provider: str, consent: bool):
        self._check_space()

        def stop():
            if self.job.cancel_flag.is_set():
                raise Cancelled("Stopped. Nothing was saved.")
            return False

        def work(prog):
            new = self._staging()
            try:
                two = provider != "mock"          # every real song gets both steps; the demo has one
                htd, kar = self._models_needed(provider)
                base, skip = 0.05, ""
                if htd or kar:                    # the one-time downloads come first, with their own part of the bar
                    base = 0.3
                    skip = self._prefetch(prog, htd, kar, 0.0, base)
                prog(base if base > 0.05 else 0.02, "Reading the song")
                song = import_audio(tmp_file, new / "src", should_stop=stop)
                share = STEP1_SHARE if two else 1.0

                def step1(f, m=""):
                    if two and m.startswith("Splitting"):
                        m = STEP1
                    prog(base + (1 - base) * share * f, m)
                res = separate_song(song, new / "stems", provider, self.settings, consent=consent,
                                    progress=step1)
                tmp_file.unlink(missing_ok=True)  # the converted copy is in the project; free the space
                self._finish_project(new, Path(name).stem, song, res.stems, [], res.notice, res.provider_used)
            finally:
                shutil.rmtree(new, ignore_errors=True)
                tmp_file.unlink(missing_ok=True)
            if two and "vocals" in res.stems:
                if skip:
                    self._note_voices(skip)
                else:
                    self._voices_after(prog, base + (1 - base) * share)
        self.job.start("open", work)

    def _render(self, body, out_path, prog, fmt):
        paths = self.stem_paths()
        names = list(paths)
        st = settings_from_dict(names, body.get("stems"))
        return export_mix(paths, st, out_path, float(body.get("start", 0) or 0),
                          None if body.get("end") in (None, "", 0) else float(body["end"]),
                          float(body.get("semitones", 0) or 0), float(body.get("tempo", 1) or 1),
                          fmt, scratch=self.settings.home, progress=prog)

    def preview(self, body):
        self.stem_paths()  # plain error right away when no song is open
        d = self.settings.home / "preview"
        self.preview_n += 1

        def work(prog):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
            p = self._render(body, d / f"listen-{self.preview_n}.wav", prog, "wav")
            return {"url": f"/preview/{p.name}"}
        self.job.start("preview", work)

    def export(self, body):
        folder = Path(str(body.get("folder", "")).strip() or (Path.home() / "Music" / "Choir Practice")).expanduser()
        try:
            folder = folder.resolve()
            folder.relative_to(Path.home().resolve())
        except (ValueError, OSError):
            raise ChoirError("Please pick a folder inside your own home folder (for example Music).")
        fmt = body.get("format", "wav")
        m = self.meta()
        if not m:
            raise ChoirError("Please open a song first.")
        label = _safe(str(body.get("label") or "practice"))[:40]
        sec = _safe(str(body["section_name"]))[:30] if body.get("section_name") else None   # _safe("") would give "song"
        semis, tempo = float(body.get("semitones", 0) or 0), float(body.get("tempo", 1) or 1)
        name = fit_name(m["name"], describe(label, semis, tempo, sec))

        def work(prog):
            out = unique_path(folder, name, "." + fmt)
            self._render(body, out, prog, fmt)
            return {"path": str(out), "folder": str(folder)}
        self.job.start("export", work)

    def export_everything(self, body):
        folder = Path(str(body.get("folder", "")).strip() or (Path.home() / "Music" / "Choir Practice")).expanduser()
        try:
            folder = folder.resolve()
            folder.relative_to(Path.home().resolve())
        except (ValueError, OSError):
            raise ChoirError("Please pick a folder inside your own home folder (for example Music).")
        m = self.meta()
        if not m:
            raise ChoirError("Please open a song first.")
        paths = self.stem_paths()
        fmt = body.get("format", "wav")
        end = None if body.get("end") in (None, "", 0) else float(body["end"])
        start, semis, tempo = float(body.get("start", 0) or 0), float(body.get("semitones", 0) or 0), float(body.get("tempo", 1) or 1)
        sec = _safe(str(body["section_name"]))[:30] if body.get("section_name") else None   # _safe("") would give "song"

        def work(prog):
            try:
                return export_all(paths, m["name"], folder, start, end, semis, tempo, fmt, sec,
                                  scratch=self.settings.home, progress=prog)
            except Cancelled as e:
                n = len(getattr(e, "saved", []))
                raise Cancelled("Stopped. The file being made was deleted." +
                                (f" {n} finished file{'s were' if n != 1 else ' was'} kept." if n else " Nothing was saved."))
        self.job.start("export_all", work)

    def preview_file(self, name):
        if not re.fullmatch(r"listen-\d+\.wav", name):
            return None
        p = self.settings.home / "preview" / name
        return p if p.is_file() else None


def make_handler(app: App):
    class H(BaseHTTPRequestHandler):
        server_version = "ChoirPractice/1"

        def log_message(self, fmt, *a):
            pass

        def _host_ok(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return host in HOSTS

        def _send(self, code, body: bytes, ctype="application/json", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode())

        def _err(self, msg, code=400):
            self._json({"error": msg}, code)

        def _file(self, p: Path, ctype):
            size = p.stat().st_size
            rng = self.headers.get("Range")
            start, end, code = 0, size - 1, 200
            if rng:
                m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
                if m and (m.group(1) or m.group(2)):
                    if m.group(1):
                        start = int(m.group(1))
                        end = int(m.group(2)) if m.group(2) else size - 1
                    else:
                        start = max(0, size - int(m.group(2)))
                    end = min(end, size - 1)
                    code = 206
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with open(p, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

        def do_GET(self):
            if not self._host_ok():
                return self._err("Not allowed.", 403)
            path = urlparse(self.path).path
            if path == "/":
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/api/ping":
                return self._json({"app": "choir-practice"})
            if path == "/api/state":
                return self._json(app.state())
            if path.startswith("/preview/"):
                p = app.preview_file(path[len("/preview/"):])
                return self._file(p, "audio/wav") if p else self._err("Not found.", 404)
            self._err("Not found.", 404)

        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-Choir") != "1":
                return self._err("Not allowed.", 403)
            u = urlparse(self.path)
            try:
                if u.path == "/api/upload":
                    return self._upload(parse_qs(u.query))
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(min(n, 1_000_000)) or b"{}")
                if not isinstance(body, dict):
                    return self._err("I did not understand that request.")
                if u.path == "/api/demo":
                    app.open_demo()
                elif u.path == "/api/update/check":
                    return self._json(app.update_check(bool(body.get("auto"))))
                elif u.path == "/api/update/download":
                    app.update_download()
                elif u.path == "/api/cancel":
                    app.job.cancel()
                elif u.path == "/api/started":
                    app.started()
                elif u.path == "/api/notice_seen":
                    updater.clear_notice()
                elif u.path == "/api/welcomed":
                    app.welcomed()
                elif u.path == "/api/open_folder":
                    app.open_folder(body.get("path"))
                elif u.path == "/api/voices":
                    app.split_voices()
                elif u.path == "/api/voices_declined":
                    app.voices_declined()
                elif u.path == "/api/preview":
                    app.preview(body)
                elif u.path == "/api/export_all":
                    app.export_everything(body)
                elif u.path == "/api/export":
                    app.export(body)
                elif u.path == "/api/preset":
                    names = (app.meta() or {}).get("stems", [])
                    s = preset(body.get("name", ""), names)
                    return self._json({k: {"mute": v.mute, "solo": v.solo, "volume": v.volume} for k, v in s.items()})
                else:
                    return self._err("Not found.", 404)
                self._json({"ok": True})
            except ChoirError as e:
                self._err(str(e))
            except OSError as e:
                if e.errno != errno.ENOSPC:
                    raise
                self._err(DISK_FULL)
            except (ValueError, KeyError):
                self._err("I did not understand that request.")

        def _upload(self, q):
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_UPLOAD:
                return self._err("That file is empty or too big (limit 1 GB).")
            name = Path((q.get("name") or ["song"])[0]).name or "song"
            provider = (q.get("provider") or ["mock"])[0]
            consent = (q.get("consent") or ["0"])[0] == "1"
            if provider not in {p["id"] for p in PROVIDERS}:
                return self._err("I do not know that splitter.")
            if app.job.running():   # check before touching the uploads folder: it may hold the running job's song
                self.close_connection = True
                return self._err("I am still busy with the last thing. Please wait a moment.")
            app._check_space()
            up = app.settings.home / "uploads"
            shutil.rmtree(up, ignore_errors=True)
            up.mkdir(parents=True)
            tmp = up / (_safe(Path(name).stem) + re.sub(r"[^\w.]", "_", Path(name).suffix))   # keeps ".mp3" even for a song called ".."
            left = n
            with open(tmp, "wb") as f:
                while left > 0:
                    c = self.rfile.read(min(1 << 20, left))
                    if not c:
                        break
                    f.write(c)
                    left -= len(c)
            if left > 0:
                tmp.unlink(missing_ok=True)
                self.close_connection = True
                try:
                    return self._err("The song did not arrive completely. Please try again.")
                except OSError:   # the page already gave up (Cancel): nobody is listening
                    return None
            if n < MIN_UPLOAD:
                tmp.unlink(missing_ok=True)
                return self._err("That file is too small to be a song.")
            app.open_upload(tmp, name, provider, consent)
            self._json({"ok": True})

    return H


def _watch_parent(srv, ppid):
    """Exit when the window app that started us is gone, so no engine is ever left running."""
    import time
    while True:
        time.sleep(1.0)
        if os.getppid() != ppid:
            srv.shutdown()
            return


def serve(port: int = PORT, settings: Settings | None = None, watch_parent: bool = False) -> None:
    settings = settings or Settings.load()
    settings.home.mkdir(parents=True, exist_ok=True)
    app = App(settings)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    port = srv.server_address[1]
    print(f"Choir Practice is running: http://localhost:{port}   (press Control-C to stop)", flush=True)
    print(f"PORT={port}", flush=True)
    if watch_parent:
        threading.Thread(target=_watch_parent, args=(srv, os.getppid()), daemon=True).start()
    # SIGTERM (what the window app and `kill` send) stops the server the same way as Control-C.
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        srv.server_close()
        shutil.rmtree(settings.home / "uploads", ignore_errors=True)
        shutil.rmtree(settings.home / "preview", ignore_errors=True)
