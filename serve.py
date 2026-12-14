"""Serve the pork demand index page: index.html and data/data.json, nothing else.

A whitelist server rather than a directory listing, so only the two files the page
needs are reachable. data.json is read from disk on every request, so a refresh only
has to replace the file; no restart.

Environment
  PORT        default 8054
  BIND        default 127.0.0.1 (the container sets 0.0.0.0)
  URL_PREFIX  default "/"; "/pork-demand/" behind the shared Tailscale Funnel port,
              which forwards the full path (the Funnel target repeats the mount point)
  DATA_DIR    default ./data next to this file
Usage:  python3 serve.py
"""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8054"))
BIND = os.environ.get("BIND", "127.0.0.1")
PREFIX = "/" + os.environ.get("URL_PREFIX", "/").strip("/") + "/"
PREFIX = "/" if PREFIX == "//" else PREFIX
DATA_DIR = Path(os.environ.get("DATA_DIR", HERE / "data"))

FILES = {
    "": (HERE / "index.html", "text/html; charset=utf-8", "no-cache"),
    "index.html": (HERE / "index.html", "text/html; charset=utf-8", "no-cache"),
    "data.json": (DATA_DIR / "data.json", "application/json", "no-cache"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "pork-demand-viz"
    sys_version = ""

    def _send(self, body_wanted):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path + "/" == PREFIX:
            self.send_response(301)
            self.send_header("Location", PREFIX)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        entry = FILES.get(path[len(PREFIX):]) if path.startswith(PREFIX) else None
        if entry is None or not entry[0].is_file():
            self.send_error(404)
            return
        f, ctype, cache = entry
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        if body_wanted:
            self.wfile.write(body)

    def do_GET(self):
        self._send(True)

    def do_HEAD(self):
        self._send(False)

    def log_message(self, fmt, *args):  # one line per request on stderr (journald)
        print(f"{self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    print(f"Serving http://{BIND}:{PORT}{PREFIX} (data: {DATA_DIR})", flush=True)
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()
