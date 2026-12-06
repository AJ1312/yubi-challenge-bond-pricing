"""Local review desk. Calculations are stateless. Only known assets are served."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .engine import canonical, receipt, verify
from .schema import decode

WEB = Path(__file__).parent / "web"
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "application/javascript"),
}


class Desk(BaseHTTPRequestHandler):
    def reply(self, status, body, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ASSETS:
            file, mime = ASSETS[path]
            self.reply(200, (WEB / file).read_bytes(), mime)
        elif path == "/api/examples":
            rows = [
                decode(file.read_text())
                for file in sorted(EXAMPLES.glob("case-*.json"))
            ]
            self.reply(200, canonical(rows).encode())
        else:
            self.reply(404, b'{"error":"Unknown route"}')

    def do_POST(self):
        if self.path not in ("/api/price", "/api/verify"):
            return self.reply(404, b'{"error":"Unknown route"}')
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 2_000_000:
                return self.reply(413, b'{"error":"Expected a body up to 2 MB"}')
            data = decode(self.rfile.read(size))
            result = (
                receipt(data)
                if self.path == "/api/price"
                else {"verified": verify(data)}
            )
            self.reply(200, canonical(result).encode())
        except (ValueError, ArithmeticError, RecursionError) as exc:
            self.reply(422, canonical({"error": str(exc)}).encode())


def serve(host, port):
    with ThreadingHTTPServer((host, port), Desk) as server:
        print(f"Ledgerline listening on {host}:{port}", flush=True)
        server.serve_forever()
