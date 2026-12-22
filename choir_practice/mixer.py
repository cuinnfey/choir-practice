"""Stem mixer: mute, solo and volume per stem, rendered a block at a time."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterator

import numpy as np

from .audio import ChoirError, WavReader, to_stereo

MAX_VOLUME = 2.0


@dataclass
class StemSetting:
    mute: bool = False
    solo: bool = False
    volume: float = 1.0


def settings_from_dict(names, raw: dict | None) -> Dict[str, StemSetting]:
    raw = raw or {}
    out = {}
    for n in names:
        r = raw.get(n, {})
        v = float(r.get("volume", 1.0))
        if not 0.0 <= v <= MAX_VOLUME:
            raise ChoirError(f"The volume for '{n}' must be between 0% and {int(MAX_VOLUME * 100)}%.")
        out[n] = StemSetting(bool(r.get("mute", False)), bool(r.get("solo", False)), v)
    return out


def effective_gains(settings: Dict[str, StemSetting]) -> Dict[str, float]:
    """Solo wins over mute-state of others: if any stem is soloed, only soloed stems play.
    A stem that is both soloed and muted stays silent."""
    any_solo = any(s.solo for s in settings.values())
    gains = {}
    for name, s in settings.items():
        audible = (s.solo if any_solo else True) and not s.mute
        gains[name] = s.volume if audible else 0.0
    return gains


def mix_blocks(stem_paths: Dict[str, str], gains: Dict[str, float], start: int, end: int,
               block: int = 44100 * 10, scale: float = 1.0) -> Iterator[np.ndarray]:
    """Yield the mix of all audible stems between frames start..end, `block` frames at a time."""
    active = [n for n, g in gains.items() if g > 0 and n in stem_paths]
    readers = {n: WavReader(stem_paths[n]) for n in active}
    try:
        pos = start
        while pos < end:
            n = min(block, end - pos)
            acc = np.zeros((n, 2), np.float32)
            for name in active:
                x = to_stereo(readers[name].read(pos, n))
                acc[: len(x)] += x * (gains[name] * scale)
            yield acc
            pos += n
    finally:
        for r in readers.values():
            r.close()


def peak_of_mix(stem_paths, gains, start: int, end: int) -> float:
    peak = 0.0
    for b in mix_blocks(stem_paths, gains, start, end):
        if len(b):
            peak = max(peak, float(np.abs(b).max()))
    return peak
