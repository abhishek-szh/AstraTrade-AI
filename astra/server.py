import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


def serve(engine, port):
    root = Path(__file__).resolve().parents[1] / "dashboard" / "dist"
    if not (root / "index.html").is_file():
        raise SystemExit("Build the dashboard first with npm ci and npm run build")

    class Handler(BaseHTTPRequestHandler):
        def respond(self, content, kind):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{port}"

        def do_GET(self):
            if not self.valid_host():
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path == "/api/state":
                self.respond(json.dumps(engine.snapshot(300)).encode(), "application/json")
                return
            asset = (root / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if not asset.is_relative_to(root) or not asset.is_file():
                self.send_error(404)
                return
            self.respond(asset.read_bytes(), mimetypes.guess_type(asset)[0] or "application/octet-stream")

        def do_POST(self):
            origin = f"http://127.0.0.1:{port}"
            if (not self.valid_host() or self.headers.get("Origin") != origin
                    or self.headers.get("X-Astra-Control") != "1"):
                self.send_error(403)
                return
            if self.path == "/api/halt":
                engine.halt()
                result = {"halted": True}
            elif self.path == "/api/reconcile":
                result = {"matches": engine.reconcile()}
            else:
                self.send_error(404)
                return
            self.respond(json.dumps(result).encode(), "application/json")

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"AstraTrade dashboard at http://127.0.0.1:{port}", flush=True)
        server.serve_forever()

