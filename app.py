"""Serve a small read-only dashboard and independently refresh each data source."""
import json
import logging
import os
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from feeds import FEEDS

STATIC = Path(__file__).resolve().parent / "static"
STATE = Path(os.getenv("MARKET_STATE", Path.home() / ".local/state/market-pulse"))
ROUTES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
snapshot = {}
lock = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def refresh(key, source, interval):
    cache = STATE / (key + ".json")
    if cache.exists():
        try:
            saved = json.loads(cache.read_text(encoding="utf-8"))
            with lock:
                snapshot[key] = {**saved, "status": "cached"}
        except (OSError, ValueError, TypeError):
            logging.warning("Ignoring unreadable cache for %s", key)
    failures = 0
    while True:
        try:
            item = {"data": source(), "fetched": now(), "status": "ok"}
            temporary = cache.with_suffix(".tmp")
            temporary.write_text(json.dumps(item, allow_nan=False), encoding="utf-8")
            temporary.replace(cache)
            with lock:
                snapshot[key] = item
            failures = 0
            delay = interval.total_seconds()
        except Exception as error:
            logging.warning("Refresh failed for %s (%s)", key, type(error).__name__)
            with lock:
                item = snapshot.get(key, {})
                snapshot[key] = {**item, "status": "cached" if "data" in item else "unavailable",
                                 "failedAt": now()}
            failures += 1
            delay = min(interval.total_seconds(), 60 * 2 ** min(failures - 1, 5))
        threading.Event().wait(delay)


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/market":
            with lock:
                body = json.dumps(snapshot, ensure_ascii=False).encode()
            mime = "application/json"
        elif path in ROUTES:
            filename, mime = ROUTES[path]
            body = (STATIC / filename).read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer((os.getenv("MARKET_HOST", "127.0.0.1"),
                                  int(os.getenv("MARKET_PORT", "8176"))), Dashboard)
    STATE.mkdir(parents=True, exist_ok=True)
    for name, (loader, period) in FEEDS.items():
        threading.Thread(target=refresh, args=(name, loader, period), daemon=True).start()
    server.serve_forever()
