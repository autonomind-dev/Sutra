"""Chart rules (code, no AI): Opening Range Breakout with volume, VWAP, relative-strength and Nifty filters.

Checklist items handled here: volume above average, 0.05% clear break, relative strength vs Nifty,
opening range ≤ 1.5%, price beyond VWAP, Nifty moving the same way, position size from ₹ risk.
"""
import datetime

from . import config, data

T = datetime.time


def five_min(rows):
    out = {}
    for r in rows:
        k = r[0].replace(minute=r[0].minute - r[0].minute % 5, second=0)
        o = out.get(k)
        out[k] = [k, r[1], r[2], r[3], r[4], r[5]] if o is None else \
            [k, o[1], max(o[2], r[2]), min(o[3], r[3]), r[4], o[5] + r[5]]
    return [tuple(v) for v in sorted(out.values())]


def vwap(rows):
    v = sum(r[5] for r in rows)
    return sum((r[2] + r[3] + r[4]) / 3 * r[5] for r in rows) / v if v else None


def closed_before(rows, now_t):
    return [r for r in rows if (r[0] + datetime.timedelta(minutes=1)).time() <= now_t]


def nifty_state(now_t, fetch=data.intraday):
    n = closed_before(fetch("NIFTY"), now_t)
    pc = data.prev_close("NIFTY", n[0][0].date())
    last = n[-1][4]
    n5 = five_min(n)
    up = last > n[0][1] and (len(n5) < 2 or n5[-1][4] >= n5[-2][4])
    down = last < n[0][1] and (len(n5) < 2 or n5[-1][4] <= n5[-2][4])
    return {"last": last, "chg_pct": (last / pc - 1) * 100, "up": up, "down": down}


def scan_symbol(sym, now_t, nifty, fetch=data.intraday):
    """Return (setup dict or None, status line)."""
    rows = closed_before(fetch(sym), now_t)
    opening = [r for r in rows if r[0].time() < T(9, 30)]
    if len(opening) < 10 or len(rows) <= len(opening):
        return None, f"{sym}: waiting for data"
    orh, orl = max(r[2] for r in opening), min(r[3] for r in opening)
    last, vw = rows[-1][4], vwap(rows)
    bars = [b for b in five_min(rows) if (b[0] + datetime.timedelta(minutes=5)).time() <= now_t]
    if len(bars) < 4:
        return None, f"{sym}: not enough 5-min bars"
    bar = bars[-1]
    earlier = bars[-21:-1]
    vol_ok = bar[5] > sum(b[5] for b in earlier) / max(1, len(earlier))
    range_pct = (orh - orl) / last * 100
    chg = (last / data.prev_close(sym, rows[0][0].date()) - 1) * 100
    buf = last * config.BREAK_BUFFER_PCT / 100

    side = None
    if bar[4] >= orh + buf and last > orh and last > vw and nifty["up"] and chg > nifty["chg_pct"]:
        side = "LONG"
    if (not config.LONG_ONLY and bar[4] <= orl - buf and last < orl and last < vw
            and nifty["down"] and chg < nifty["chg_pct"]):
        side = "SHORT"
    status = (f"{sym}: {chg:+.2f}% last {last:.2f} OR {orl:.2f}-{orh:.2f} VWAP {vw:.2f} "
              f"vol {'ok' if vol_ok else 'low'} range {range_pct:.2f}%" + (f" -> {side}" if side else ""))
    if not side or not vol_ok or range_pct > config.MAX_RANGE_PCT or last > config.MAX_VALUE:
        return None, status

    mid = (orh + orl) / 2
    if side == "LONG":
        stop = round((orl if range_pct <= 0.8 else mid) - 0.05, 2)
    else:
        stop = round((orh if range_pct <= 0.8 else mid) + 0.05, 2)
    entry = round(last, 2)
    risk = abs(entry - stop)
    if risk <= 0:
        return None, status
    qty = int(min(config.MAX_VALUE // entry, config.MAX_LOSS // risk))
    if qty < 1:
        return None, status + " (risk too large for 1 share)"
    target = round(entry + config.RR * risk if side == "LONG" else entry - config.RR * risk, 2)
    return {
        "symbol": sym, "side": side, "strategy": "Opening Range Breakout",
        "entry": entry, "stop": stop, "target": target, "qty": qty,
        "value": round(qty * entry, 2), "risk_rs": round(qty * risk, 2),
        "orh": orh, "orl": orl, "vwap": round(vw, 2), "chg_pct": round(chg, 2),
        "nifty_chg_pct": round(nifty["chg_pct"], 2), "candle": bar[0].strftime("%H:%M"),
        "data_lag_s": round(data.data_lag_seconds(rows)),
    }, status
