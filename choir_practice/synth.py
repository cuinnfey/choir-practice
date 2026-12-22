"""Synthetic test audio: a small four-part 'song' made of sine waves and noise.

Used for the demo, the tests and the mock separator. No real music, no copyright, no downloads.
The parts are written first (the 'truth'), then added together to make the song.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .audio import SR, WavWriter

# C - G - Am - F, one bar = 2 seconds
BARS = [
    dict(root=65.41, chord=(261.63, 329.63, 392.00), tune=(523.25, 392.00, 659.25, 392.00)),
    dict(root=49.00, chord=(196.00, 246.94, 293.66), tune=(493.88, 392.00, 587.33, 392.00)),
    dict(root=55.00, chord=(220.00, 261.63, 329.63), tune=(523.25, 440.00, 659.25, 440.00)),
    dict(root=43.65, chord=(174.61, 220.00, 261.63), tune=(440.00, 349.23, 523.25, 349.23)),
]
STEMS = ("vocals", "drums", "bass", "other")
BAR_S = 2.0
BEAT_S = 0.5
TRUTH_SUFFIX = ".truth"


def _tone(f, t, harmonics=(1.0, 0.3, 0.1)):
    return sum(a * np.sin(2 * np.pi * f * (k + 1) * t) for k, a in enumerate(harmonics))


def _block(t0: float, n: int, block_index: int):
    t = t0 + np.arange(n) / SR
    bar = (t // BAR_S).astype(int) % len(BARS)
    beat = ((t % BAR_S) // BEAT_S).astype(int)
    tb = t % BEAT_S  # time inside the beat
    env = np.minimum(tb / 0.02, 1.0) * np.exp(-2.5 * tb)
    vocal = np.zeros(n)
    bass = np.zeros(n)
    other = np.zeros(n)
    for i, bar_def in enumerate(BARS):
        m = bar == i
        if not m.any():
            continue
        for b in range(4):
            mb = m & (beat == b)
            vocal[mb] = _tone(bar_def["tune"][b], t[mb]) * env[mb]
        bass[m] = np.sin(2 * np.pi * bar_def["root"] * t[m]) * (0.6 + 0.4 * np.exp(-3 * tb[m]))
        other[m] = sum(np.sin(2 * np.pi * f * t[m]) for f in bar_def["chord"]) / 3
    # vibrato-free 'voice' sections: silent on the last bar of each 8 (a rest to loop around)
    rest = ((t // BAR_S).astype(int) % 8) == 7
    vocal[rest] = 0
    rng = np.random.default_rng(1000 + block_index)
    kick = np.sin(2 * np.pi * (50 + 80 * np.exp(-30 * tb)) * tb) * np.exp(-8 * tb) * (beat % 2 == 0)
    hat = rng.standard_normal(n) * np.exp(-60 * (t % (BEAT_S / 2))) * 0.25
    drums = kick + hat
    st = lambda x, g, pan: np.stack([x * g * (1 - pan), x * g * (1 + pan)], axis=1).astype(np.float32)
    return {
        "vocals": st(vocal, 0.22, 0.1),
        "drums": st(drums, 0.30, 0.0),
        "bass": st(bass, 0.30, -0.05),
        "other": st(other, 0.22, -0.15),
    }


def make_demo_song(out_dir, seconds: float = 64.0, name: str = "demo_song") -> Path:
    """Write `<name>.wav` plus the true parts in `<name>.truth/`. Returns the song path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    song = out_dir / f"{name}.wav"
    truth = out_dir / f"{name}{TRUTH_SUFFIX}"
    truth.mkdir(exist_ok=True)
    total = int(seconds * SR)
    block = SR * 8
    ws = {s: WavWriter(truth / f"{s}.wav") for s in STEMS}
    mix = WavWriter(song)
    try:
        for bi, pos in enumerate(range(0, total, block)):
            n = min(block, total - pos)
            parts = _block(pos / SR, n, bi)
            for s in STEMS:
                ws[s].write(parts[s])
            mix.write(sum(parts.values()))
    finally:
        for w in ws.values():
            w.close()
        mix.close()
    sections = [{"name": f"Part {i + 1}", "start": i * 16.0, "end": min((i + 1) * 16.0, seconds)}
                for i in range(int(np.ceil(seconds / 16.0)))]
    (truth / "sections.json").write_text(json.dumps(sections))
    return song


def sine(freq: float, seconds: float, amp: float = 0.5) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    x = (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    return np.stack([x, x], axis=1)
