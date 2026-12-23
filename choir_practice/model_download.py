"""First-run download of the HTDemucs weights. This is the ONLY place the app uses the network
for the local splitter, and it runs only when the weights are not in the app's own cache.

Source: the public Hugging Face repo adefossez/HTDemucs, pinned to one revision. Each file is checked
against a SHA-256 recorded below. A bad or cancelled download is deleted. Files are stored in the
Hugging Face cache layout (models--adefossez--HTDemucs/snapshots/<revision>/...), so
`get_model("hf://htdemucs")` finds them offline afterwards.

How the hashes were computed: `shasum -a 256` on the two files in the build machine's cache
(~/.cache/huggingface/hub/models--adefossez--HTDemucs/snapshots/cbc8a9b1.../), the same files the
v0.1.0 build bundled. The revision is the content of refs/main in that cache.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import urllib.error
import urllib.request
from pathlib import Path

from .audio import ChoirError

REPO = "adefossez/HTDemucs"
REVISION = "cbc8a9b1a87023b7fd74e7b3412e6321c0eab003"
# (file name, size in bytes, sha256)
FILES = (
    ("htdemucs.yaml", 21, "239c445d0b14454d541ad8bd9bb271c9e536d267e8a4625208744cbb2e7bb66c"),
    ("955717e8.safetensors", 84025440, "d9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd"),
)
URL = "https://huggingface.co/" + REPO + "/resolve/" + REVISION + "/{name}"

FIRST_RUN_MESSAGE = ("First time only: getting the song-splitting model. About 80 MB. "
                     "This takes a minute or two and needs the internet.")
OFFLINE_MESSAGE = "I could not get the model. Please connect to the internet and try again."
BAD_FILE_MESSAGE = ("The model file I got was damaged, so I did not keep it. "
                    "Please try again in a moment.")
NETWORK_ERRORS = (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError)
CHUNK = 1 << 20


def snapshot_dir(cache_root: Path) -> Path:
    return Path(cache_root) / "models--adefossez--HTDemucs" / "snapshots" / REVISION


def _fetch(url: str, dest: Path, size: int, sha: str, base: float, span: float, progress, opener,
           message: str = FIRST_RUN_MESSAGE):
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        try:
            with opener(url, timeout=30) as r, open(part, "wb") as f:
                while True:
                    block = r.read(CHUNK)
                    if not block:
                        break
                    f.write(block)
                    h.update(block)
                    got += len(block)
                    if progress:
                        progress(base + span * min(got / size, 1.0), message)
        except NETWORK_ERRORS as e:
            raise ChoirError(OFFLINE_MESSAGE) from e
        if got != size or h.hexdigest() != sha:
            raise ChoirError(BAD_FILE_MESSAGE)
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)   # cancel, offline, bad hash or any error: no partial file stays


def download_htdemucs(cache_root: Path, progress=None, opener=None) -> None:
    """Fetch the weights into cache_root. `progress(fraction, message)` may raise to cancel.
    `opener(url, timeout=...)` is urllib's urlopen unless a test passes a fake."""
    opener = opener or urllib.request.urlopen
    snap = snapshot_dir(cache_root)
    snap.mkdir(parents=True, exist_ok=True)
    total = sum(s for _, s, _ in FILES)
    done = 0
    for name, size, sha in FILES:
        dest = snap / name
        if not dest.is_file() or dest.stat().st_size != size:
            _fetch(URL.format(name=name), dest, size, sha, done / total, size / total, progress, opener)
        done += size
    refs = snap.parent.parent / "refs"
    refs.mkdir(parents=True, exist_ok=True)
    (refs / "main").write_text(REVISION)
    if progress:
        progress(1.0, FIRST_RUN_MESSAGE)
