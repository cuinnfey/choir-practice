"""Count peaks in 16-bit WAV files: peak value, samples at full scale (>= 0.999), samples above 0.97.

    .venv/bin/python scripts/peak_count.py FILE.wav [FILE.wav ...]
"""
import sys
import wave

import numpy as np

for p in sys.argv[1:]:
    with wave.open(p) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768
    a = np.abs(x)
    print(f"{p.split('/')[-3]}/{p.split('/')[-1]}: peak {a.max():.4f}  full-scale {int((a >= 0.999).sum())}  over 0.97 {int((a > 0.9705).sum())}")
