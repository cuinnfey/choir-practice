"""Entry point of the packaged engine (PyInstaller). The window app starts this and reads PORT=n.

The model weights live in the app's own data folder (Application Support/Choir Practice/models). They are
downloaded once, on first use, by choir_practice/model_download.py. The network is used for nothing else.
"""
import argparse
import os
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=0)
ap.add_argument("--watch-parent", action="store_true")
a = ap.parse_args()

os.environ.setdefault("CHOIR_HOME", str(Path.home() / "Library" / "Application Support" / "Choir Practice"))
os.environ["HF_HUB_CACHE"] = str(Path(os.environ["CHOIR_HOME"]) / "models")
os.environ["HF_HUB_OFFLINE"] = "1"   # the Hugging Face library never goes online; only model_download.py does

from choir_practice.server import serve  # noqa: E402

serve(a.port, watch_parent=a.watch_parent)
