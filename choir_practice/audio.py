"""Audio file helpers: WAV reading and writing in small pieces, plus import of other formats.

Everything is 44.1 kHz, 2 channels (stereo) inside the app. Files are always read and
written in blocks so a whole song is never held in memory more than once.
"""
from __future__ import annotations

import shutil
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

SR = 44100
CHANNELS = 2


class ChoirError(Exception):
    """An error whose message is safe to show to a non-technical person."""


class WavWriter:
    """Writes 16-bit stereo WAV a block at a time. Values outside -1..1 are clipped."""

    def __init__(self, path, sr: int = SR, channels: int = CHANNELS):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._w = wave.open(str(self.path), "wb")
        self._w.setnchannels(channels)
        self._w.setsampwidth(2)
        self._w.setframerate(sr)
        self.channels = channels
        self.frames = 0

    def write(self, block: np.ndarray) -> None:
        if block.ndim == 1:
            block = block[:, None]
        pcm = np.clip(block, -1.0, 1.0)
        pcm = np.round(pcm * 32767.0).astype("<i2")
        self._w.writeframes(pcm.tobytes())
        self.frames += len(pcm)

    def close(self) -> None:
        self._w.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class WavReader:
    """Reads 16-bit PCM WAV as float32 arrays of shape (frames, channels)."""

    def __init__(self, path):
        self.path = Path(path)
        try:
            self._w = wave.open(str(self.path), "rb")
        except (wave.Error, EOFError) as e:
            raise ChoirError(f"I could not read '{self.path.name}' as a WAV file.") from e
        if self._w.getsampwidth() != 2:
            self._w.close()
            raise ChoirError(f"'{self.path.name}' is not a standard 16-bit WAV file.")
        self.channels = self._w.getnchannels()
        self.sr = self._w.getframerate()
        self.frames = self._w.getnframes()

    @property
    def seconds(self) -> float:
        return self.frames / self.sr

    def read(self, start: int, count: int) -> np.ndarray:
        start = max(0, min(start, self.frames))
        count = max(0, min(count, self.frames - start))
        self._w.setpos(start)
        raw = self._w.readframes(count)
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        return x.reshape(-1, self.channels)

    def blocks(self, size: int, start: int = 0, end: int | None = None):
        end = self.frames if end is None else min(end, self.frames)
        pos = start
        while pos < end:
            yield self.read(pos, min(size, end - pos))
            pos += size

    def close(self) -> None:
        self._w.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def to_stereo(x: np.ndarray) -> np.ndarray:
    if x.shape[1] == 1:
        return np.repeat(x, 2, axis=1)
    return x[:, :2]


def import_audio(src, dst_dir, should_stop=None, timeout: float = 600.0) -> Path:
    """Return a 44.1 kHz 16-bit WAV copy of `src` inside `dst_dir`.

    WAV files already in that format are copied. Anything else (MP3, M4A, ...) is converted
    with `afconvert`, which ships with macOS, so nothing extra has to be installed.
    """
    src = Path(src)
    dst_dir = Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    if not src.is_file():
        raise ChoirError("I could not find that song file.")
    dst = dst_dir / (src.stem + ".wav")
    ok = False
    if src.suffix.lower() == ".wav":
        try:
            with WavReader(src) as r:
                ok = r.sr == SR and r.channels in (1, 2)
        except ChoirError:
            ok = False
    if ok and src.resolve() != dst.resolve():
        shutil.copyfile(src, dst)
        return dst
    if ok:
        return dst
    if shutil.which("afconvert") is None:
        raise ChoirError(
            "This song is not a standard WAV file, and the converter is missing. "
            "Please save it as a WAV file first.")
    cmd = ["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "2", str(src), str(dst)]
    code = run_converter(cmd, should_stop, timeout)
    if code != 0 or not dst.exists():
        dst.unlink(missing_ok=True)
        raise ChoirError(f"I could not open '{src.name}'. Is it a song file (WAV, MP3 or M4A)?")
    return dst


def run_converter(cmd, should_stop=None, timeout: float = 600.0) -> int:
    """Run a converter program. Stops it when `should_stop()` turns true (the teacher pressed
    Cancel) or after `timeout` seconds. Returns its exit code; raises ChoirError on a timeout.
    The caller decides what a stop means: when `should_stop` is true the code is -1."""
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    try:
        while True:
            try:
                return p.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                pass
            if should_stop and should_stop():
                return -1
            if time.time() - t0 > timeout:
                raise ChoirError("Reading this song is taking far too long, so I stopped. "
                                 "Please try a different file.")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()


class OverlapAdd:
    """Streams pieces that overlap slightly into one continuous WAV, with cross-fades.

    Pieces are added in order with their start position in the output. Anything before the
    next piece's start is final and is written out at once, so memory stays at one piece.
    """

    def __init__(self, writer: WavWriter):
        self.writer = writer
        self.buf = np.zeros((0, writer.channels), np.float32)
        self.base = 0

    def add(self, y: np.ndarray, offset: int, fade_in: int = 0, fade_out: int = 0) -> None:
        y = y.copy()
        if fade_in:
            n = min(fade_in, len(y))
            y[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
        if fade_out:
            n = min(fade_out, len(y))
            y[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)[:, None]
        rel = offset - self.base
        if rel < 0:  # starts a little before what is already written: drop the early part
            y = y[-rel:]
            rel = 0
        end = rel + len(y)
        if end > len(self.buf):
            pad = np.zeros((end - len(self.buf), y.shape[1]), np.float32)
            self.buf = np.concatenate([self.buf, pad])
        self.buf[rel:end] += y

    def flush_to(self, pos: int) -> None:
        n = max(0, min(pos - self.base, len(self.buf)))
        if n:
            self.writer.write(self.buf[:n])
            self.buf = self.buf[n:]
            self.base += n

    def finish(self, total: int | None = None) -> None:
        if total is not None:
            have = self.base + len(self.buf)
            if have > total:
                self.buf = self.buf[: len(self.buf) - (have - total)]
            elif have < total:
                pad = np.zeros((total - have, self.writer.channels), np.float32)
                self.buf = np.concatenate([self.buf, pad])
        self.flush_to(self.base + len(self.buf))
