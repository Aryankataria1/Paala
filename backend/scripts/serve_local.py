"""Local dev server: dashboard at http://localhost:8787, API under /api/*.

    python backend/scripts/serve_local.py

Uses the same routes as the Lambda API, with farmers from data/seed_farmers.json.
"""

import json
import pathlib
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
FRONTEND = ROOT.parent / "frontend"
sys.path.insert(0, str(ROOT / "src"))

from paala.api import route  # noqa: E402

SEED = ROOT / "data" / "seed_farmers.json"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8787


LOCAL = ROOT / "data" / "local_fields.json"  # fields registered while running locally (gitignored)


def load_fields():
    extra = json.loads(LOCAL.read_text(encoding="utf-8")) if LOCAL.exists() else []
    overridden = {f["farmer_id"] for f in extra}
    seed = [f for f in json.loads(SEED.read_text(encoding="utf-8")) if f["farmer_id"] not in overridden]
    return seed + [f for f in extra if not f.get("deleted")]


def save_field(field):
    """Insert or replace (seed farmers edited locally are stored as overrides)."""
    extra = json.loads(LOCAL.read_text(encoding="utf-8")) if LOCAL.exists() else []
    extra = [f for f in extra if f["farmer_id"] != field["farmer_id"]] + [field]
    LOCAL.write_text(json.dumps(extra, ensure_ascii=False, indent=1), encoding="utf-8")


def delete_field(farmer_id):
    """Locally a deleted field is kept as a marker, so a seed farmer stays deleted too."""
    save_field({"farmer_id": farmer_id, "deleted": True})


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(FRONTEND), **kw)

    def do_GET(self):
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            return super().do_GET()
        if url.path == "/api/alerts":  # alert history lives in DynamoDB when deployed
            return self._json(200, [])
        self._json(*route(url.path[4:], dict(parse_qsl(url.query)), load_fields,
                          site_url=f"http://localhost:{PORT}"))

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == "/api/transcribe":  # Amazon Transcribe runs only when deployed
            return self._json(501, {"error": "transcribe needs AWS; use browser speech locally"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "invalid JSON"})
        self._json(*route(url.path[4:], {}, load_fields, body, save_field=save_field,
                          delete_field=delete_field))

    def _json(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print(f"Paala dashboard: http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
