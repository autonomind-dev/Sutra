"""Price data: Upstox public candles (no login), Yahoo Finance as backup.

Candles are tuples (datetime_IST, open, high, low, close, volume), oldest first.
"""
import datetime
import gzip
import json
import os
import time
import urllib.parse
import urllib.request

from . import config

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}  # default Python UA gets 403
INDEX_KEYS = {"NIFTY": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank", "VIX": "NSE_INDEX|India VIX"}
YAHOO_INDEX = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "VIX": "^INDIAVIX"}
_keys = None
_daily_cache = {}


def _instruments():
    global _keys
    if _keys is None:
        path = os.path.join(config.DATA_DIR, "NSE.json.gz")
        if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 3 * 86400:
            os.makedirs(config.DATA_DIR, exist_ok=True)
            urllib.request.urlretrieve(
                "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz", path)
        rows = json.load(gzip.open(path))
        _keys = {r["trading_symbol"]: r for r in rows
                 if r.get("segment") == "NSE_EQ" and r.get("instrument_type") == "EQ"}
    return _keys


def upstox_key(sym):
    s = sym.upper()
    return INDEX_KEYS.get(s) or _instruments()[s]["instrument_key"]


def dhan_security_id(sym):
    """Upstox's exchange_token equals Dhan's securityId."""
    return str(_instruments()[sym.upper()]["exchange_token"])


def _upstox(path):
    url = "https://api.upstox.com/v3/historical-candle/" + path
    d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15))
    if d.get("status") != "success":
        raise RuntimeError(d)
    return [(datetime.datetime.fromisoformat(r[0]), r[1], r[2], r[3], r[4], r[5])
            for r in reversed(d["data"]["candles"])]


def _yahoo(sym):
    ys = YAHOO_INDEX.get(sym.upper(), sym.upper() + ".NS")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ys)}?interval=1m&range=1d"
    d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15))
    r = d["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return [(datetime.datetime.fromtimestamp(t, IST), o, h, l, c, v or 0)
            for t, o, h, l, c, v in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"])
            if c is not None]


def intraday(sym):
    """Today's 1-minute candles. Upstox first (0.4 s pause to avoid rate limits), Yahoo if it fails."""
    time.sleep(0.4)
    try:
        return _upstox(f"intraday/{urllib.parse.quote(upstox_key(sym))}/minutes/1")
    except Exception:
        return _yahoo(sym)


def daily(sym, days=10):
    """Recent daily candles (cached once per day)."""
    today = datetime.datetime.now(IST).date()
    key = (sym.upper(), today)
    if key not in _daily_cache:
        _daily_cache[key] = _upstox(
            f"{urllib.parse.quote(upstox_key(sym))}/days/1/{today}/{today - datetime.timedelta(days=days)}")
    return _daily_cache[key]


def prev_close(sym, before_date):
    return [r for r in daily(sym) if r[0].date() < before_date][-1][4]


def data_lag_seconds(rows):
    """Seconds between now and the newest candle's end."""
    if not rows:
        return float("inf")
    end = rows[-1][0] + datetime.timedelta(minutes=1)
    return (datetime.datetime.now(IST) - end).total_seconds()
