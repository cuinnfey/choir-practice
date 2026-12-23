"""Optional one-time download of the 'main voice vs backing voices' model.

Same pattern as model_download.py (HTDemucs): the only network use for this feature, only when
the files are not already in the app's own folder, hash-checked, partial file deleted on any
failure, Cancel works because `progress` may raise.

Source: https://huggingface.co/anvuew/karaoke_bs_roformer, pinned to one revision. The weights card
declares GPL-3.0 and states nothing else. See THIRD_PARTY_NOTICES.md. Not bundled in any dmg.
The files go to <app data folder>/models/karaoke_bs_roformer/.
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

from .audio import ChoirError
from .model_download import BAD_FILE_MESSAGE, OFFLINE_MESSAGE, _fetch

REPO = "anvuew/karaoke_bs_roformer"
REVISION = "0d4423d42e12cf2ba39ae09171028507b8a2a7be"
CKPT = "karaoke_bs_roformer_anvuew.ckpt"
YAML = "karaoke_bs_roformer_anvuew.yaml"
# (file name, size in bytes, sha256). Checked against the model page's own SHA-256 on 2026-12-22.
FILES = (
    (YAML, 1973, "5cb3f127ecbc6a8e37f31ea7e05f60f360a44da43e857bde805b7b68558f6338"),
    (CKPT, 204486925, "206d04757cb5f75ca3b55f8a0a48f5c26aa2351d4ff3c7adbfc9affa30ea3ae4"),
)
URL = "https://huggingface.co/" + REPO + "/resolve/" + REVISION + "/{name}"
DOWNLOAD_MB = 204

FIRST_RUN_MESSAGE = ("First time only: getting the main-voice model. About 204 MB. "
                     "This takes a few minutes and needs the internet.")

__all__ = ["FILES", "CKPT", "YAML", "FIRST_RUN_MESSAGE", "OFFLINE_MESSAGE", "BAD_FILE_MESSAGE",
           "model_dir", "is_downloaded", "download_karaoke", "ChoirError"]


def model_dir(home: Path) -> Path:
    return Path(home) / "models" / "karaoke_bs_roformer"


def is_downloaded(home: Path) -> bool:
    d = model_dir(home)
    return all((d / n).is_file() and (d / n).stat().st_size == s for n, s, _ in FILES)


def download_karaoke(home: Path, progress=None, opener=None) -> Path:
    """Fetch the two files into model_dir(home) and return that folder.
    `progress(fraction, message)` may raise to cancel. `opener(url, timeout=...)` is urlopen
    unless a test passes a fake."""
    opener = opener or urllib.request.urlopen
    d = model_dir(home)
    d.mkdir(parents=True, exist_ok=True)
    total = sum(s for _, s, _ in FILES)
    done = 0
    for name, size, sha in FILES:
        dest = d / name
        if not dest.is_file() or dest.stat().st_size != size:
            _fetch(URL.format(name=name), dest, size, sha, done / total, size / total,
                   progress, opener, FIRST_RUN_MESSAGE)
        done += size
    if progress:
        progress(1.0, FIRST_RUN_MESSAGE)
    return d
