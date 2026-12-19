"""Indicators on candle tuples (dt, o, h, l, c, v). All functions return lists aligned with the input."""


def ema(values, n):
    out, k, e = [], 2 / (n + 1), None
    for v in values:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def sma(values, n):
    out, s = [], 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def vwap(bars):
    """Running VWAP from the first bar given (pass one session's bars)."""
    out, pv, vol = [], 0.0, 0.0
    for b in bars:
        typical = (b[2] + b[3] + b[4]) / 3
        pv += typical * b[5]
        vol += b[5]
        out.append(pv / vol if vol else typical)
    return out


def atr(bars, n=10):
    trs, prev = [], None
    for b in bars:
        tr = b[2] - b[3] if prev is None else max(b[2] - b[3], abs(b[2] - prev), abs(b[3] - prev))
        trs.append(tr)
        prev = b[4]
    return ema(trs, n)


def supertrend(bars, n=10, mult=3.0):
    """Returns (line, direction) lists; direction +1 = up (green), -1 = down (red)."""
    a = atr(bars, n)
    line, direction = [], []
    up_band = dn_band = None
    d = 1
    for i, b in enumerate(bars):
        mid = (b[2] + b[3]) / 2
        ub, lb = mid + mult * a[i], mid - mult * a[i]
        if i == 0:
            up_band, dn_band = ub, lb
        else:
            prev_close = bars[i - 1][4]
            up_band = ub if (ub < up_band or prev_close > up_band) else up_band
            dn_band = lb if (lb > dn_band or prev_close < dn_band) else dn_band
            if d == 1 and b[4] < dn_band:
                d = -1
            elif d == -1 and b[4] > up_band:
                d = 1
        line.append(dn_band if d == 1 else up_band)
        direction.append(d)
    return line, direction


def cpr(prev_high, prev_low, prev_close):
    """Central Pivot Range and first support/resistance from yesterday's high/low/close."""
    pivot = (prev_high + prev_low + prev_close) / 3
    bc = (prev_high + prev_low) / 2
    tc = 2 * pivot - bc
    return {"pivot": pivot, "bc": min(bc, tc), "tc": max(bc, tc),
            "r1": 2 * pivot - prev_low, "s1": 2 * pivot - prev_high}


def resample(bars, minutes):
    """Combine intraday bars into larger ones (e.g. 5-min -> 15-min), aligned to 09:15."""
    out = {}
    for b in bars:
        mins = (b[0].hour * 60 + b[0].minute) - (9 * 60 + 15)
        k = b[0].replace(hour=9, minute=15, second=0) + __import__("datetime").timedelta(
            minutes=mins - mins % minutes)
        o = out.get(k)
        out[k] = [k, b[1], b[2], b[3], b[4], b[5]] if o is None else \
            [k, o[1], max(o[2], b[2]), min(o[3], b[3]), b[4], o[5] + b[5]]
    return [tuple(v) for v in sorted(out.values())]
