"""Historical candles with a local cache (data/cache/), from Upstox's free public API.

- daily(sym, years=10): split- and bonus-adjusted daily candles (not dividend-adjusted).
- intraday(sym, months=24, minutes=5): 5-minute candles; Upstox serves 1 month per request, back to 2022.
Candles are tuples (datetime_IST, open, high, low, close, volume), oldest first, de-duplicated.
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.parse

from . import config, data

CACHE = os.path.join(config.DATA_DIR, "cache")
PAUSE = 0.35


def _fetch(path, tries=4):
    for i in range(tries):
        try:
            time.sleep(PAUSE)
            return data._upstox(path)
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < tries - 1:
                time.sleep(2 ** (i + 1))
                continue
            if e.code == 400:      # range not available (e.g. before listing)
                return []
            raise
        except urllib.error.URLError:
            if i < tries - 1:
                time.sleep(2 ** (i + 1))
                continue
            raise
    return []


def _clean(rows):
    """Sort, drop duplicates and rows with missing or non-positive prices."""
    seen = {}
    for r in rows:
        if r and all(v is not None for v in r[1:5]) and min(r[1:5]) > 0 and r[2] >= r[3]:
            seen[r[0]] = r
    return [seen[k] for k in sorted(seen)]


def _save(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump([[r[0].isoformat(), *r[1:6]] for r in rows], f)


def _load(path):
    with open(path) as f:
        return [(datetime.datetime.fromisoformat(r[0]), *r[1:6]) for r in json.load(f)]


def _fresh(path, max_age_h=12):
    return os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_h * 3600


def daily(sym, years=10, refresh=False):
    path = os.path.join(CACHE, "day", f"{sym.upper()}.json")
    if not refresh and _fresh(path):
        return _load(path)
    today = datetime.date.today()
    start = today.replace(year=today.year - years)
    rows = _fetch(f"{urllib.parse.quote(data.upstox_key(sym))}/days/1/{today}/{start}")
    rows = _clean(rows)
    _save(path, rows)
    return rows


def intraday(sym, months=24, minutes=5, refresh=False):
    """Fetch month by month; finished months are cached forever, the current month for 12 h."""
    sym = sym.upper()
    key = urllib.parse.quote(data.upstox_key(sym))
    today = datetime.date.today()
    out = []
    y, m = today.year, today.month
    for _ in range(months):
        first = datetime.date(y, m, 1)
        nxt = datetime.date(y + (m == 12), m % 12 + 1, 1)
        last = min(nxt - datetime.timedelta(days=1), today)
        path = os.path.join(CACHE, f"{minutes}m", sym, f"{first:%Y-%m}.json")
        current = first.year == today.year and first.month == today.month
        if os.path.exists(path) and not refresh and (not current or _fresh(path)):
            rows = _load(path)
        else:
            rows = _clean(_fetch(f"{key}/minutes/{minutes}/{last}/{first}"))
            _save(path, rows)
        out = rows + out
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return _clean(out)


def by_day(rows):
    """Group candles into {date: [candles]} keeping only regular session 09:15–15:30."""
    days = {}
    for r in rows:
        t = r[0].time()
        if datetime.time(9, 15) <= t < datetime.time(15, 30):
            days.setdefault(r[0].date(), []).append(r)
    return days
