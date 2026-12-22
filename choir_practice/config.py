"""Settings file. Online mode is off by default and can only be turned on here, by the owner."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


def default_home() -> Path:
    return Path(os.environ.get("CHOIR_HOME", Path.home() / ".choir-practice"))


@dataclass
class Settings:
    home: Path = field(default_factory=default_home)
    cloud_enabled: bool = False
    max_usd_per_song: float = 0.25
    allow_model_download: bool = True   # the one-time model download (see model_download.py)
    # Memory plan for an 8 GB Mac (see docs/memory_and_disk.md)
    segment_seconds: float = 60.0

    @classmethod
    def load(cls, home: Path | None = None) -> "Settings":
        s = cls(home=home or default_home())
        f = s.home / "settings.json"
        if f.is_file():
            try:
                d = json.loads(f.read_text())
            except ValueError:
                return s
            cloud = d.get("cloud", {})
            s.cloud_enabled = bool(cloud.get("enabled", False))
            s.max_usd_per_song = float(cloud.get("max_usd_per_song", s.max_usd_per_song))
            s.allow_model_download = bool(d.get("allow_model_download", True))
            s.segment_seconds = float(d.get("segment_seconds", s.segment_seconds))
        return s
