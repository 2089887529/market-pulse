"""Serve a small read-only dashboard and independently refresh each data source."""
import json
import logging
import os
import threading
from datetime import datetime, timezone, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from feeds import FEEDS, XUEQIU_API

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


def xueqiu_page(item):
    def local_time(value):
        return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")

    if item.get("failedAt"):
        status = "最近采集失败：" + local_time(item["failedAt"]) + "，等待自动重试。"
    else:
        status = "采集成功" if item.get("status") == "ok" else "等待本轮采集"
    fetched = local_time(item["fetched"]) if item.get("fetched") else "暂无记录"
    rows = []
    for row in item.get("data", {}).get("rows", []):
        cells = [row["name"], row["date"], f'{row["pe"]:.2f}', f'{row["peRank"]:.2f}%', f'{row["pbRank"]:.2f}%']
        rows.append('<tr id="' + escape(row["code"]) + '">' +
                    "".join("<td>" + escape(value) + "</td>" for value in cells) + "</tr>")
    table_rows = "".join(rows) or '<tr><td colspan="5">暂无成功采集的数据</td></tr>'
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>雪球基金采集记录 · 市场温度台</title>
<link rel="stylesheet" href="/style.css"><main class="wrap"><div class="heading"><h1>雪球基金采集记录</h1>
<a href="/">返回看板</a></div><p>{status} · 最近成功时间（北京时间） {fetched}</p>
<p>服务器每 6 小时检查一次美股估值。表内显示最近一次成功读取的数值和雪球标注的数据日。</p>
<section class="board scroll"><table><thead><tr><th>指数</th><th>上游数据日</th><th>PE</th><th>PE 分位</th><th>PB 分位</th></tr></thead>
<tbody>{table_rows}</tbody></table></section><p>采集接口：<a href="{XUEQIU_API}">{XUEQIU_API}</a></p>
</main></html>""".encode()


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/market":
            with lock:
                body = json.dumps(snapshot, ensure_ascii=False).encode()
            mime = "application/json"
        elif path == "/sources/xueqiu":
            with lock:
                item = snapshot.get("usValuations", {})
            body = xueqiu_page(item)
            mime = "text/html"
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
