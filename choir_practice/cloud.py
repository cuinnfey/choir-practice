"""Online separation providers. WRITTEN FROM THE PROVIDERS' PUBLIC DOCS, NEVER CALLED in milestone 1.

Nothing here runs unless the owner turns online mode on, the teacher accepts the warning for that
song, a key is in an environment variable, and the estimated cost is under the cap (see guard.py).
Each adapter sends exactly one thing: the one song file, under the generic name 'audio.wav'.

Sources (read 2026-12-22, see docs/providers.md for the full list and what was NOT verified):
  Replicate  https://replicate.com/docs/reference/http
  LALAL.AI   https://www.lalal.ai/api/v1/openapi.json
Not coded, only documented: fal.ai (Demucs), Music.AI / Moises. OpenRouter is not a separator.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Dict, Optional, Tuple

from .audio import ChoirError
from .separators import Separator

UPLOAD_NAME = "audio.wav"          # never the real file name: titles can identify people
POLL_SECONDS = 3.0
MAX_WAIT_SECONDS = 20 * 60


class Transport:
    """The only code that touches the network. Tests replace it with a fake."""

    def request(self, method: str, url: str, headers: Optional[dict] = None,
                data: Optional[bytes] = None, timeout: float = 120.0) -> Tuple[int, bytes]:
        req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()


def _json(status: int, body: bytes, what: str) -> dict:
    if status >= 400:
        raise ChoirError(f"The online service refused the request ({what}, code {status}).")
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError as e:
        raise ChoirError(f"The online service sent an answer I could not read ({what}).") from e


class CloudSeparator(Separator):
    online = True
    key_env = ""
    stems: tuple = ()

    def __init__(self, env=None, transport: Transport | None = None, sleep=time.sleep):
        self.env = os.environ if env is None else env
        self.http = transport or Transport()
        self.sleep = sleep

    def key(self) -> str:
        k = self.env.get(self.key_env, "")
        if not k:
            raise ChoirError(f"No online key found (environment variable {self.key_env} is empty).")
        return k

    def estimate_usd(self, seconds: float) -> Optional[float]:
        """Best-effort price for one song, or None when unknown (then the guard refuses)."""
        raise NotImplementedError

    def _download(self, url: str, dst: Path, headers=None) -> Path:
        status, body = self.http.request("GET", url, headers=headers)
        if status >= 400 or not body:
            raise ChoirError("Downloading a result from the online service failed.")
        dst.write_bytes(body)
        return dst

    def _wait(self, poll):
        waited = 0.0
        while waited <= MAX_WAIT_SECONDS:
            done = poll()
            if done is not None:
                return done
            self.sleep(POLL_SECONDS)
            waited += POLL_SECONDS
        raise ChoirError("The online service took too long.")


class ReplicateSeparator(CloudSeparator):
    """Hosted GPU: a Demucs model on Replicate.

    Price: the model page says about $0.010 per run on an Nvidia T4 (varies with input).
    Retention: Replicate removes API inputs and outputs after an hour by default.
    UNVERIFIED (read from the web page, never executed): the model's input field names, the
    version hash (you must set REPLICATE_DEMUCS_VERSION, it is not guessed here), the shape of
    its output, and the /v1/files upload route.
    """
    id = "replicate"
    label = "Online: Replicate (Demucs on a hosted GPU)"
    key_env = "REPLICATE_API_TOKEN"
    base = "https://api.replicate.com/v1"
    price_per_run_usd = 0.010
    input_names = {"audio": "audio", "model": "model", "format": "output_format"}  # unverified

    def estimate_usd(self, seconds):
        return self.price_per_run_usd

    def separate(self, song, out_dir, progress=None):
        key = self.key()
        version = self.env.get("REPLICATE_DEMUCS_VERSION", "")
        if not version:
            raise ChoirError("Set REPLICATE_DEMUCS_VERSION to the model version to run.")
        auth = {"Authorization": f"Bearer {key}"}
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        data = Path(song).read_bytes()
        boundary = uuid.uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"content\"; "
                f"filename=\"{UPLOAD_NAME}\"\r\nContent-Type: audio/wav\r\n\r\n").encode() \
            + data + f"\r\n--{boundary}--\r\n".encode()
        if progress:
            progress(0.05, "Sending the song to the online service")
        f = _json(*self.http.request("POST", f"{self.base}/files", {
            **auth, "Content-Type": f"multipart/form-data; boundary={boundary}"}, body), "upload")
        file_url = (f.get("urls") or {}).get("get")
        if not file_url:
            raise ChoirError("The online service did not accept the upload.")
        n = self.input_names
        payload = json.dumps({"version": version, "input": {
            n["audio"]: file_url, n["model"]: "htdemucs", n["format"]: "wav"}}).encode()
        p = _json(*self.http.request("POST", f"{self.base}/predictions",
                                     {**auth, "Content-Type": "application/json"}, payload), "start")
        get_url = (p.get("urls") or {}).get("get")
        if not get_url:
            raise ChoirError("The online service did not start the job.")

        def poll():
            q = _json(*self.http.request("GET", get_url, auth), "status")
            st = q.get("status")
            if progress:
                progress(0.5, "The online service is splitting the song")
            if st == "succeeded":
                return q
            if st in ("failed", "canceled"):
                raise ChoirError("The online service could not split this song.")
            return None

        out = self._wait(poll).get("output")
        if not isinstance(out, dict) or not out:
            raise ChoirError("The online service returned results in a shape I do not know.")
        stems = {}
        for i, (name, url) in enumerate(sorted(out.items())):
            if isinstance(url, str) and url.startswith("http"):
                stems[name] = self._download(url, out_dir / f"{name}.wav")  # no key sent to the file host
                if progress:
                    progress(0.6 + 0.4 * (i + 1) / len(out), f"Getting {name}")
        if not stems:
            raise ChoirError("The online service returned no audio.")
        return stems


class LalalSeparator(CloudSeparator):
    """Commercial API: LALAL.AI v1. One call gives two files: vocals and 'everything else'.

    That two-part split is exactly what a choir teacher needs (singers / backing).
    Cost: LALAL.AI bills in processing minutes on a plan; the per-minute price is not on a page
    I could read, so set LALAL_PRICE_PER_MIN_USD yourself. With it unset the cost is 'unknown'
    and the guard refuses to upload.
    Key goes in the X-License-Key header, from LALAL_LICENSE_KEY, never in a URL.
    After the download the source file and results are deleted from their server (/delete/).
    """
    id = "lalal"
    label = "Online: LALAL.AI (vocals and backing)"
    key_env = "LALAL_LICENSE_KEY"
    base = "https://www.lalal.ai/api/v1"

    def estimate_usd(self, seconds):
        p = self.env.get("LALAL_PRICE_PER_MIN_USD")
        try:
            return float(p) * seconds / 60.0 if p else None
        except ValueError:
            return None

    def separate(self, song, out_dir, progress=None):
        h = {"X-License-Key": self.key()}
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        if progress:
            progress(0.05, "Sending the song to the online service")
        up = _json(*self.http.request("POST", f"{self.base}/upload/", {
            **h, "Content-Type": "application/octet-stream",
            "Content-Disposition": f"attachment; filename={UPLOAD_NAME}"},
            Path(song).read_bytes()), "upload")
        source_id = up.get("id")
        if not source_id:
            raise ChoirError("The online service did not accept the upload.")
        try:
            body = json.dumps({"source_id": source_id, "presets": {
                "stem": "vocals", "encoder_format": "wav"}}).encode()
            t = _json(*self.http.request("POST", f"{self.base}/split/stem_separator/",
                                         {**h, "Content-Type": "application/json"}, body), "start")
            task = t.get("task_id")
            if not task:
                raise ChoirError("The online service did not start the job.")

            def poll():
                c = _json(*self.http.request("POST", f"{self.base}/check/", {
                    **h, "Content-Type": "application/json"},
                    json.dumps({"task_ids": [task]}).encode()), "status")
                r = (c.get("result") or {}).get(task) or {}
                st = r.get("status")
                if progress:
                    progress(0.1 + 0.5 * (r.get("progress", 0) or 0) / 100, "The online service is splitting")
                if st == "success":
                    return r
                if st in ("error", "server_error", "cancelled"):
                    raise ChoirError("The online service could not split this song.")
                return None

            tracks = (self._wait(poll).get("result") or {}).get("tracks") or []
            names = {"stem": "vocals", "back": "accompaniment"}
            stems = {}
            for tr in tracks:
                name = names.get(tr.get("type"))
                if name and tr.get("url"):
                    stems[name] = self._download(tr["url"], out_dir / f"{name}.wav", h)
            if len(stems) != 2:
                raise ChoirError("The online service returned results in a shape I do not know.")
            return stems
        finally:
            try:  # best effort: remove the song and results from their server
                self.http.request("POST", f"{self.base}/delete/", {**h, "Content-Type": "application/json"},
                                  json.dumps({"source_id": source_id}).encode())
            except Exception:
                pass


CLOUD_CLASSES = {"replicate": ReplicateSeparator, "lalal": LalalSeparator}
