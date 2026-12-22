import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from choir_practice.audio import SR  # noqa: E402


def dominant_hz(x: np.ndarray, start_s=0.5, dur_s=2.0) -> float:
    """Pitch of the loudest frequency, from an FFT with parabolic peak interpolation."""
    m = x.mean(axis=1) if x.ndim == 2 else x
    seg = m[int(start_s * SR): int((start_s + dur_s) * SR)]
    w = np.hanning(len(seg))
    nfft = 1 << 19
    mag = np.abs(np.fft.rfft(seg * w, nfft))
    k = int(np.argmax(mag))
    a, b, c = np.log(mag[k - 1] + 1e-12), np.log(mag[k] + 1e-12), np.log(mag[k + 1] + 1e-12)
    off = 0.5 * (a - c) / (a - 2 * b + c)
    return (k + off) * SR / nfft


def cents(f: float, ref: float) -> float:
    return 1200 * np.log2(f / ref)
