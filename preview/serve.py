"""Serve a preview of the synthetic desktop demo on the local machine only."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from sentinelcode.gui.demo import populate

ROOT = Path(__file__).resolve().parent


def sample():
    with TemporaryDirectory() as temp:
        store = populate(Path(temp))
        current = store.start()
        snapshots = []
        for snapshot in current.snapshots:
            view = store.load(current.name, snapshot["id"])
            files, more = store.files(view, "Current files", limit=500)
            removed, more_removed = store.files(view, "Deleted", limit=500)
            if more or more_removed:
                raise ValueError("Sample is too large for the preview")
            snapshots.append(dict(**snapshot, requirements=view.requirements, history=view.history,
                                  files=sorted(files + removed, key=lambda f: f["path"])))
        return json.dumps(dict(name=current.name, snapshots=snapshots)).replace("<", r"\u003c")


class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/" and (ROOT / "index.html").is_file():
            page = (ROOT / "index.html").read_text(encoding="utf-8")
            body = page.replace("/*SAMPLE*/", self.server.sample).encode()
            kind = "text/html; charset=utf-8"
        elif path in ("/", "/desktop", "/review"):
            file = "desktop-review.png" if path == "/review" else "desktop-overview.png"
            body = (ROOT.parent / "docs" / file).read_bytes()
            kind = "image/png"
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=4173)
    with ThreadingHTTPServer(("127.0.0.1", args.parse_args().port), Preview) as server:
        server.sample = sample()
        print(f"SentinelCode demo at http://localhost:{server.server_port}/", flush=True)
        server.serve_forever()
