"""Draw the app icon (a blue rounded square with a white music note) as a 1024 px PNG. numpy + zlib only."""
import struct
import sys
import zlib

import numpy as np

N = 1024
y, x = np.mgrid[0:N, 0:N].astype(np.float32)
# rounded square, 10% margin
m, r = 100, 190
cx = np.clip(x, m + r, N - m - r)
cy = np.clip(y, m + r, N - m - r)
sq = ((x - cx) ** 2 + (y - cy) ** 2) <= r * r
img = np.zeros((N, N, 4), np.uint8)
t = (y / N)[..., None]
img[..., :3] = (np.array([0x2a, 0x78, 0xd8]) * (1 - t) + np.array([0x16, 0x45, 0x92]) * t).astype(np.uint8)
img[..., 3] = (sq * 255).astype(np.uint8)
white = np.zeros((N, N), bool)
white |= ((x - 430) ** 2 / 130 ** 2 + (y - 700) ** 2 / 95 ** 2) <= 1          # note head (left)
white |= (x > 530) & (x < 575) & (y > 280) & (y < 700)                         # stem
white |= ((x - 760) ** 2 / 130 ** 2 + (y - 640) ** 2 / 95 ** 2) <= 1          # second head
white |= (x > 860) & (x < 905) & (y > 230) & (y < 640)                         # second stem
white |= (x > 530) & (x < 905) & (y > 230 + (x - 530) * 0 ) & (y < 330)        # beam
img[white & sq] = [255, 255, 255, 255]
raw = b"".join(b"\x00" + img[i].tobytes() for i in range(N))


def chunk(tag, data):
    c = struct.pack(">I", len(data)) + tag + data
    return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 6, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
open(sys.argv[1], "wb").write(png)
