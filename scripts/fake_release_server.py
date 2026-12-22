"""A fake GitHub release server for the updater test. 127.0.0.1 only. Prints its port, then serves a folder.
  GET /releases/latest  -> JSON like GitHub's, pointing at the .dmg and SHA256SUMS.txt in the folder
  GET /<file>           -> that file
The version it announces is read from the dmg name: ChoirPractice-<version>-arm64.dmg."""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(sys.argv[1])


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/releases/latest":
            dmg = next(ROOT.glob("ChoirPractice-*-arm64.dmg"))
            ver = re.match(r"ChoirPractice-(.+)-arm64\.dmg", dmg.name).group(1)
            base = f"http://127.0.0.1:{self.server.server_port}/"
            body = json.dumps({"tag_name": "v" + ver, "draft": False, "prerelease": False, "assets": [
                {"name": dmg.name, "browser_download_url": base + dmg.name},
                {"name": "SHA256SUMS.txt", "browser_download_url": base + "SHA256SUMS.txt"}]}).encode()
            ctype = "application/json"
        else:
            f = ROOT / Path(self.path).name
            if not f.is_file():
                self.send_error(404)
                return
            body, ctype = f.read_bytes(), "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


srv = HTTPServer(("127.0.0.1", 0), H)
print(srv.server_port, flush=True)
srv.serve_forever()
