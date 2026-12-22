"""Safety rules for online separation, and the one entry point the app uses to split a song.

Rules (all tested with fake providers, no network):
  1. Online mode is OFF unless settings say cloud.enabled = true.
  2. The teacher must accept a plain-words warning for each song (consent=True).
  3. The key comes only from an environment variable.
  4. The estimated cost must be known and at most the per-song cap, or nothing is sent.
  5. Only the one song file is sent (the adapter enforces the generic upload name).
  6. If the online call fails for any reason, the local splitter runs instead.
  7. Every online attempt is written to an audit log (no audio, no file names).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

from .audio import SR, ChoirError, WavReader
from .cloud import CLOUD_CLASSES, CloudSeparator
from .config import Settings
from .separators import make_local

CLOUD_WARNING = (
    "This will send your song to a company's computers on the internet so they can split it. "
    "Only this one song file is sent. They may keep a copy for a short time. "
    "It may cost a small amount of money, and you will see the most it can cost before it starts. "
    "If you do not want this, choose 'On this Mac' instead."
)


@dataclass
class SeparationResult:
    stems: Dict[str, Path]
    provider_used: str
    fell_back: bool = False
    notice: str = ""
    estimated_usd: Optional[float] = None
    seconds: float = 0.0


def _audit(settings: Settings, entry: dict) -> None:
    try:
        p = settings.home / "cloud_audit.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def separate_song(song: Path, out_dir: Path, provider: str, settings: Settings,
                  consent: bool = False, progress=None, local_fallback: str = "htdemucs",
                  cloud_factory=None) -> SeparationResult:
    t0 = time.time()
    if provider not in CLOUD_CLASSES:
        stems = make_local(provider, settings.allow_model_download).separate(song, out_dir, progress)
        return SeparationResult(stems, provider, seconds=time.time() - t0)

    if not settings.cloud_enabled:
        raise ChoirError("Online splitting is switched off. Choose 'On this Mac', "
                         "or ask the owner to switch online splitting on.")
    if not consent:
        raise ChoirError("Please read the warning and tick the box before using online splitting.\n"
                         + CLOUD_WARNING)
    cloud: CloudSeparator = (cloud_factory or (lambda p: CLOUD_CLASSES[p]()))(provider)
    with WavReader(song) as r:
        seconds = r.seconds
    est = cloud.estimate_usd(seconds)
    entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "provider": provider,
             "song_seconds": round(seconds, 1), "estimated_usd": est,
             "cap_usd": settings.max_usd_per_song}

    def fall_back(why: str, sent: bool) -> SeparationResult:
        _audit(settings, {**entry, "sent": sent, "outcome": "fallback", "why": why})
        stems = make_local(local_fallback, settings.allow_model_download).separate(song, out_dir, progress)
        return SeparationResult(stems, local_fallback, True,
                                f"Online splitting did not work ({why}). I used this Mac instead.",
                                est, time.time() - t0)

    if est is None:
        return fall_back("the price is unknown, so nothing was sent", False)
    if est > settings.max_usd_per_song:
        return fall_back(f"it could cost about ${est:.2f}, more than your limit of "
                         f"${settings.max_usd_per_song:.2f}; nothing was sent", False)
    try:
        cloud.key()
    except ChoirError as e:
        return fall_back(str(e), False)
    try:
        stems = cloud.separate(song, out_dir, progress)
    except (ChoirError, OSError, TimeoutError, ValueError) as e:
        return fall_back(str(e) or type(e).__name__, True)
    _audit(settings, {**entry, "sent": True, "outcome": "ok"})
    return SeparationResult(stems, provider, False, "", est, time.time() - t0)
