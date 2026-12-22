import argparse
import webbrowser

from .server import PORT, serve

ap = argparse.ArgumentParser(prog="choir_practice")
ap.add_argument("--port", type=int, default=PORT)
ap.add_argument("--no-browser", action="store_true")
a = ap.parse_args()
if not a.no_browser:
    import threading
    threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{a.port}")).start()
serve(a.port)
