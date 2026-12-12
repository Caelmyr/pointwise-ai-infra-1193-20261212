"""JSON operations for the editor release desk."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
from urllib.parse import urlsplit

from .application import ReleaseDesk
from .run_ledger import Ledger, LedgerError


GET = {
    "/v1/readout": "readout",
    "/v1/calibration": "calibration",
    "/v1/reviewer-feed": "reviewer_feed",
    "/v1/active-card": "active_card",
    "/v1/cards": "cards",
    "/v1/history": "history",
}
POST = {
    "/v1/frames": "load_frame",
    "/v1/draws": "load_draws",
    "/v1/ballots": "load_ballots",
    "/v1/cards": "publish",
    "/v1/route": "route",
    "/v1/route-preview": "route_preview",
}
MAX_DOCUMENT = 4 * 1024 * 1024


def dispatch(database, method, path, document=None):
    path = urlsplit(path).path
    if method == "GET" and path == "/healthz":
        return 200, {"status": "ok"}
    if method == "GET" and path == "/routes":
        return 200, {"GET": ["/healthz", "/routes", *GET], "POST": list(POST)}
    routes = GET if method == "GET" else POST
    operation = routes.get(path)
    if operation is None:
        return 404, {"error": "unknown route"}
    try:
        with Ledger(database) as ledger:
            invoke = getattr(ReleaseDesk(ledger), operation)
            result = invoke() if method == "GET" else invoke(document)
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except (LedgerError, sqlite3.Error):
        return 503, {"error": "run archive is unavailable"}
    return 200, result


def handler_for(database):
    class ReleaseHandler(BaseHTTPRequestHandler):
        def reply(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(*dispatch(database, "GET", self.path))

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "-1"))
                if length > MAX_DOCUMENT:
                    self.reply(413, {"error": "document exceeds body limit"})
                    return
                if length <= 0:
                    raise ValueError("request body is required")
                document = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeError) as exc:
                self.reply(400, {"error": str(exc)})
                return
            self.reply(*dispatch(database, "POST", self.path, document))

    return ReleaseHandler


def serve(database, host, port):
    with ThreadingHTTPServer((host, port), handler_for(database)) as server:
        server.serve_forever()
