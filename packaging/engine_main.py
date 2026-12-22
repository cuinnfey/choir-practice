"""Entry point of the packaged engine (PyInstaller). The window app starts this and reads PORT=n.

Inside the app: Contents/Resources/engine/choir-engine (this) and Contents/Resources/models/ (the
HTDemucs weights, in HuggingFace cache layout). Nothing is downloaded: the network is never needed.
"""
import argparse
import os
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=0)
ap.add_argument("--watch-parent", action="store_true")
a = ap.parse_args()

here = Path(sys.executable).resolve().parent            # .../Resources/engine
models = here.parent / "models"
if models.is_dir():
    os.environ["HF_HUB_CACHE"] = str(models)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("CHOIR_HOME", str(Path.home() / "Library" / "Application Support" / "Choir Practice"))

from choir_practice.server import serve  # noqa: E402

serve(a.port, watch_parent=a.watch_parent)
