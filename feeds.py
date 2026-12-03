"""Public, read-only market feeds."""
import json
import math
import re
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from urllib.parse import quote
from urllib.request import Request, urlopen


def fetch(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (Market Pulse dashboard)"})
    with urlopen(request, timeout=18) as response:
        return response.read(4_000_000).decode("utf-8")


def number(value):
    try:
        parsed = float(value)
    except (ValueError, TypeError):
        return None
    return parsed if math.isfinite(parsed) else None


class ValuationTable(HTMLParser):
    """Read attributes and labels only from the source's valuation table."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.active = False
        self.row = None
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.active = "data-index-category-filter" in attrs
        if not self.active:
            return
        if tag == "tr" and attrs.get("id", "").startswith("idx-"):
            self.row = {"code": attrs["id"][4:], "category": attrs.get("data-category"), "cells": []}
        if self.row is None:
            return
        if tag == "td":
            self.row["cells"].append(attrs.get("data-v"))
        elif tag == "a" and re.fullmatch(r"/index/[\w-]+/", attrs.get("href", "")):
            self.row["url"] = "https://baifenwei.com" + attrs["href"]
        elif tag == "strong":
            self.capture = "name"
        elif tag == "span" and "tag" in attrs.get("class", "").split():
            self.capture = "tone"

    def handle_data(self, data):
        if self.capture and self.row is not None:
            self.row[self.capture] = self.row.get(self.capture, "") + data.strip()

    def handle_endtag(self, tag):
        if tag in ("span", "strong"):
            self.capture = None
        if tag == "tr" and self.row is not None:
            cells = self.row.pop("cells")
            if len(cells) == 9 and self.row.get("name") and self.row.get("url"):
                self.row["date"] = cells[1]
                keys = ["pe", "peRank", "pb", "pbRank", "ps", "psRank"]
                self.row.update(zip(keys, map(number, cells[2:8])))
                self.rows.append(self.row)
            self.row = None
        if tag == "table":
            self.active = False


def valuations():
    table = ValuationTable()
    table.feed(fetch("https://baifenwei.com/indices/"))
    if not table.rows or not any(r["peRank"] is not None for r in table.rows):
        raise ValueError("Valuation table unavailable")
    return {"rows": table.rows}


XUEQIU_API = "https://danjuanfunds.com/djapi/index_eva/dj"


def us_valuations():
    payload = json.loads(fetch(XUEQIU_API))
    if payload.get("result_code") != 0:
        raise ValueError("US index valuations unavailable")
    entries = {row["index_code"]: row for row in payload["data"]["items"]}
    rows = []
    for code, name in [("SP500", "标普 500"), ("NDX", "纳斯达克 100")]:
        entry = entries[code]
        pe = number(entry.get("pe"))
        pe_rank = number(entry.get("pe_percentile"))
        pb_rank = number(entry.get("pb_percentile"))
        if pe is None or pe <= 0 or not all(v is not None and 0 <= v <= 1 for v in (pe_rank, pb_rank)):
            raise ValueError("Incomplete US index valuation")
        # The feed timestamps its observation at midnight in China.
        day = datetime.fromtimestamp(entry["ts"] / 1000, timezone(timedelta(hours=8))).date()
        thresholds = [(0.10, "极冷"), (0.30, "偏冷"), (0.70, "正常"), (0.90, "偏热")]
        tone = next((label for limit, label in thresholds if pe_rank < limit), "极热")
        rows.append({"code": code, "name": name, "category": "us", "date": day.isoformat(),
                     "pe": pe, "peRank": pe_rank * 100, "pbRank": pb_rank * 100,
                     "psRank": None, "tone": tone,
                     "url": "https://danjuanfunds.com/djapi/index_eva/detail/" + code})
    return {"rows": rows}


def price_metrics(points, window):
    points = points[-window:]
    if len(points) < 2:
        raise ValueError("Insufficient price history")
    previous, latest = points[-2][1], points[-1][1]
    history = [value for _, value in points]
    return {"price": latest, "date": points[-1][0], "change": 100 * (latest / previous - 1),
            "rank": 100 * sum(v <= latest for v in history) / len(history),
            "count": len(history), "series": history[-30:]}


def index(symbol):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(symbol, safe="")
    result = json.loads(fetch(url + "?range=2y&interval=1d"))["chart"]["result"][0]
    if result["meta"]["symbol"] != symbol:
        raise ValueError("Unexpected index")
    # US cash-market daily bar timestamps always fall on the same UTC calendar date.
    closes = result["indicators"]["quote"][0]["close"]
    points = {}
    for stamp, close in zip(result["timestamp"], closes):
        if number(close) is not None and close > 0:
            day = datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()
            points[day] = close
    return price_metrics(sorted(points.items()), 252)


def pearl():
    url = "https://api.kraken.com/0/public/OHLC?pair=PEARLUSD&interval=1440"
    bars = json.loads(fetch(url))["result"]["PEARLUSD"]
    points = [(datetime.fromtimestamp(row[0], timezone.utc).date().isoformat(), float(row[4]))
              for row in bars if number(row[4]) is not None and float(row[4]) > 0]
    return price_metrics(points, 90)


FEEDS = {"nasdaq": (lambda: index("^IXIC"), timedelta(minutes=15)),
         "sp500": (lambda: index("^GSPC"), timedelta(minutes=15)),
         "pearl": (pearl, timedelta(minutes=5)),
         "valuations": (valuations, timedelta(hours=3)),
         "usValuations": (us_valuations, timedelta(hours=6))}
