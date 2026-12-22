import argparse
import webbrowser

from .server import PORT, serve

ap = argparse.ArgumentParser(prog="choir_practice")
ap.add_argument("--port", type=int, default=PORT, help="0 = pick a free port")
ap.add_argument("--no-browser", action="store_true")
ap.add_argument("--watch-parent", action="store_true", help="exit when the parent process ends")
a = ap.parse_args()
if not a.no_browser:
    import threading
    threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{a.port}")).start()
serve(a.port, watch_parent=a.watch_parent)
