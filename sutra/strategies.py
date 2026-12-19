"""Intraday strategies from the Playbook, as code that can be backtested on 5-minute candles.

Each strategy is `fn(day) -> signal or None`, where `day` is a Day object (one stock, one session) and a
signal is a dict: {"i": bar index whose CLOSE is the entry, "side", "entry", "stop", "target", "exit_rule"}.
At most one signal per strategy per stock per day (the first one).

News-driven Playbook strategies (News Catalyst Momentum, Sector Sympathy, ADR read-through, Global Cue
Sector Rotation, Post-Earnings Drift) need a dated news history to backtest, which no free source provides;
they are listed in NOT_BACKTESTABLE and run live only, through the news judge.
"""
import datetime

from . import indicators as ind

T = datetime.time
BUF = 0.0005          # 0.05% clear-break buffer
LAST_ENTRY = T(14, 40)  # bar start time; its close (14:45) is the last entry


class Day:
    """One stock's session plus the context strategies need."""

    def __init__(self, bars, prev_bars=None, prev_days=None, nifty=None, nifty_prev_close=None):
        self.bars = bars                         # today's 5-min bars
        self.prev_bars = prev_bars or []         # yesterday's 5-min bars (indicator warm-up)
        self.prev_days = prev_days or []         # earlier sessions' bars, newest last (for volume averages)
        self.nifty = nifty or []                 # Nifty 5-min bars for the same session
        self.nifty_prev_close = nifty_prev_close
        if self.prev_bars:
            self.pH = max(b[2] for b in self.prev_bars)
            self.pL = min(b[3] for b in self.prev_bars)
            self.pC = self.prev_bars[-1][4]
        else:
            self.pH = self.pL = self.pC = None
        self.vwap = ind.vwap(bars)
        closes = [b[4] for b in self.prev_bars + bars]
        k = len(self.prev_bars)
        self.ema9 = ind.ema(closes, 9)[k:]
        self.ema20 = ind.ema(closes, 20)[k:]
        self.ema21 = ind.ema(closes, 21)[k:]
        st_line, st_dir = ind.supertrend(self.prev_bars + bars)
        self.st_line, self.st_dir = st_line[k:], st_dir[k:]
        self._nifty_at = {b[0]: b for b in self.nifty}

    # ---- helpers -------------------------------------------------------------------------------
    def t(self, i):
        return self.bars[i][0].time()

    def chg(self, i):
        return (self.bars[i][4] / self.pC - 1) * 100 if self.pC else 0.0

    def nifty_chg(self, i):
        b = self._nifty_at.get(self.bars[i][0])
        if not b or not self.nifty_prev_close:
            return None
        return (b[4] / self.nifty_prev_close - 1) * 100

    def nifty_dir(self, i):
        """+1 if Nifty is above its open and its last 5-min bar closed up, -1 for the mirror, else 0."""
        b = self._nifty_at.get(self.bars[i][0])
        if not b or not self.nifty:
            return 0
        open_ = self.nifty[0][1]
        prev = [x for x in self.nifty if x[0] < b[0]]
        last_up = not prev or b[4] >= prev[-1][4]
        last_dn = not prev or b[4] <= prev[-1][4]
        if b[4] > open_ and last_up:
            return 1
        if b[4] < open_ and last_dn:
            return -1
        return 0

    def avg_vol_before(self, i):
        earlier = self.bars[max(0, i - 20):i]
        return sum(b[5] for b in earlier) / len(earlier) if earlier else 0

    def entry_ok(self, i):
        return T(9, 30) <= self.t(i) <= LAST_ENTRY and i < len(self.bars) - 1


def _signal(i, side, entry, stop, target=None, rr=2.0, exit_rule=None):
    risk = entry - stop if side == "LONG" else stop - entry
    if risk <= 0 or entry <= 0:
        return None
    if target is None:
        target = entry + rr * risk if side == "LONG" else entry - rr * risk
    if (side == "LONG" and target <= entry) or (side == "SHORT" and target >= entry):
        return None
    return {"i": i, "side": side, "entry": round(entry, 2), "stop": round(stop, 2),
            "target": round(target, 2), "exit_rule": exit_rule}


# ---- strategies ------------------------------------------------------------------------------
def orb(d, rr=2.0):
    """Opening Range Breakout with every live filter (volume, clear break, VWAP, range, relative strength, Nifty)."""
    if len(d.bars) < 4:
        return None
    orh = max(b[2] for b in d.bars[:3])
    orl = min(b[3] for b in d.bars[:3])
    for i in range(3, len(d.bars)):
        if not d.entry_ok(i):
            continue
        b, c = d.bars[i], d.bars[i][4]
        rng = (orh - orl) / c * 100
        if rng > 1.5 or b[5] <= d.avg_vol_before(i):
            continue
        nc = d.nifty_chg(i)
        if nc is None:
            continue
        mid = (orh + orl) / 2
        if c >= orh * (1 + BUF) and c > d.vwap[i] and d.nifty_dir(i) == 1 and d.chg(i) > nc:
            return _signal(i, "LONG", c, (orl if rng <= 0.8 else mid) - 0.05, rr=rr)
        if c <= orl * (1 - BUF) and c < d.vwap[i] and d.nifty_dir(i) == -1 and d.chg(i) < nc:
            return _signal(i, "SHORT", c, (orh if rng <= 0.8 else mid) + 0.05, rr=rr)
    return None


def vwap_pullback(d):
    for i in range(7, len(d.bars)):
        if not d.entry_ok(i) or d.t(i) < T(10, 0):
            continue
        b, v = d.bars[i], d.vwap[i]
        last6 = range(i - 6, i)
        above = sum(1 for k in last6 if d.bars[k][4] > d.vwap[k])
        nc = d.nifty_chg(i)
        if nc is None:
            continue
        if above >= 4 and d.chg(i) > nc and b[3] <= v * 1.0015 and b[4] > v and b[4] > b[1]:
            return _signal(i, "LONG", b[4], min(b[3], v) * (1 - BUF))
        if above <= 2 and d.chg(i) < nc and b[2] >= v * 0.9985 and b[4] < v and b[4] < b[1]:
            return _signal(i, "SHORT", b[4], max(b[2], v) * (1 + BUF))
    return None


def vwap_mean_reversion(d):
    lo = hi = None
    for i in range(1, len(d.bars)):
        lo = d.bars[i][3] if lo is None else min(lo, d.bars[i][3])
        hi = d.bars[i][2] if hi is None else max(hi, d.bars[i][2])
        if not d.entry_ok(i) or d.t(i) < T(10, 0) or d.t(i) > T(14, 0):
            continue
        b, p, v = d.bars[i], d.bars[i - 1], d.vwap[i]
        slowing = (b[2] - b[3]) < (p[2] - p[3])
        if b[4] <= v * 0.985 and slowing and b[4] > b[1]:
            return _signal(i, "LONG", b[4], min(lo, b[3]) * (1 - BUF), target=v)
        if b[4] >= v * 1.015 and slowing and b[4] < b[1]:
            return _signal(i, "SHORT", b[4], max(hi, b[2]) * (1 + BUF), target=v)
    return None


def prev_day_breakout(d):
    if d.pH is None:
        return None
    for i in range(1, len(d.bars)):
        if not d.entry_ok(i) or d.t(i) < T(10, 0):
            continue
        b, p = d.bars[i], d.bars[i - 1]
        if b[5] <= d.avg_vol_before(i):
            continue
        if b[4] > d.pH * (1 + BUF) and p[4] <= d.pH:
            return _signal(i, "LONG", b[4], min(b[3], d.pH * 0.997))
        if b[4] < d.pL * (1 - BUF) and p[4] >= d.pL:
            return _signal(i, "SHORT", b[4], max(b[2], d.pL * 1.003))
    return None


def gap_and_go(d, min_gap=2.0):
    if d.pC is None or len(d.bars) < 4:
        return None
    gap = (d.bars[0][1] / d.pC - 1) * 100
    orh = max(b[2] for b in d.bars[:3])
    orl = min(b[3] for b in d.bars[:3])
    for i in range(3, len(d.bars)):
        if not d.entry_ok(i):
            continue
        c = d.bars[i][4]
        if gap >= min_gap and orl > d.pC and c > orh * (1 + BUF):
            return _signal(i, "LONG", c, orl)
        if gap <= -min_gap and orh < d.pC and c < orl * (1 - BUF):
            return _signal(i, "SHORT", c, orh)
        if d.t(i) > T(11, 0):
            break
    return None


def gap_fill_fade(d):
    if d.pC is None or len(d.bars) < 4:
        return None
    gap = (d.bars[0][1] / d.pC - 1) * 100
    if not 1.0 <= abs(gap) < 3.0:
        return None
    first = d.bars[0]
    morning_hi = max(b[2] for b in d.bars[:3])
    morning_lo = min(b[3] for b in d.bars[:3])
    if gap > 0 and morning_hi > first[2]:     # made a new high: gap is holding, no fade
        return None
    if gap < 0 and morning_lo < first[3]:
        return None
    for i in range(3, len(d.bars)):
        if not d.entry_ok(i) or d.t(i) > T(11, 30):
            break
        c = d.bars[i][4]
        if gap > 0 and c < first[3]:
            return _signal(i, "SHORT", c, morning_hi * (1 + BUF), target=d.pC)
        if gap < 0 and c > first[2]:
            return _signal(i, "LONG", c, morning_lo * (1 - BUF), target=d.pC)
    return None


def open_high_low(d):
    if len(d.bars) < 7:
        return None
    o = d.bars[0][1]
    first6 = d.bars[:6]
    hi, lo = max(b[2] for b in first6), min(b[3] for b in first6)
    is_open_low = abs(lo - o) <= o * BUF
    is_open_high = abs(hi - o) <= o * BUF
    for i in range(6, len(d.bars)):
        if not d.entry_ok(i):
            continue
        c = d.bars[i][4]
        if is_open_low and c > hi * (1 + BUF) and d.nifty_dir(i) == 1:
            return _signal(i, "LONG", c, lo * (1 - BUF))
        if is_open_high and c < lo * (1 - BUF) and d.nifty_dir(i) == -1:
            return _signal(i, "SHORT", c, hi * (1 + BUF))
    return None


def cpr_bounce(d):
    if d.pH is None:
        return None
    lv = ind.cpr(d.pH, d.pL, d.pC)
    for i in range(6, len(d.bars)):
        if not d.entry_ok(i):
            continue
        b, p = d.bars[i], d.bars[i - 1]
        if p[4] > lv["tc"] and b[3] <= lv["tc"] * 1.001 and b[4] > lv["tc"] and b[4] > b[1]:
            tgt = lv["r1"] if lv["r1"] > b[4] else None
            return _signal(i, "LONG", b[4], min(b[3], lv["bc"]) * (1 - BUF), target=tgt)
        if p[4] < lv["bc"] and b[2] >= lv["bc"] * 0.999 and b[4] < lv["bc"] and b[4] < b[1]:
            tgt = lv["s1"] if lv["s1"] < b[4] else None
            return _signal(i, "SHORT", b[4], max(b[2], lv["tc"]) * (1 + BUF), target=tgt)
    return None


def ema_supertrend(d):
    for i in range(1, len(d.bars)):
        if not d.entry_ok(i) or d.t(i) < T(9, 45):
            continue
        c = d.bars[i][4]
        up_cross = d.ema9[i - 1] <= d.ema21[i - 1] and d.ema9[i] > d.ema21[i]
        dn_cross = d.ema9[i - 1] >= d.ema21[i - 1] and d.ema9[i] < d.ema21[i]
        if up_cross and d.st_dir[i] == 1 and d.st_line[i] < c:
            return _signal(i, "LONG", c, d.st_line[i], rr=4.0, exit_rule="ema_cross")
        if dn_cross and d.st_dir[i] == -1 and d.st_line[i] > c:
            return _signal(i, "SHORT", c, d.st_line[i], rr=4.0, exit_rule="ema_cross")
    return None


def inside_bar(d):
    b15 = ind.resample(d.bars, 15)
    for k in range(5, len(b15)):          # mother candle from 10:15 onwards
        mother, inner = b15[k - 1], b15[k]
        if not (inner[2] <= mother[2] and inner[3] >= mother[3]):
            continue
        end = inner[0] + datetime.timedelta(minutes=15)
        for i, b in enumerate(d.bars):
            if b[0] < end or not d.entry_ok(i):
                continue
            if b[0] >= end + datetime.timedelta(minutes=30):
                break
            if b[4] > mother[2] * (1 + BUF):
                return _signal(i, "LONG", b[4], mother[3])
            if b[4] < mother[3] * (1 - BUF):
                return _signal(i, "SHORT", b[4], mother[2])
        break                                 # only the first inside bar of the day
    return None


def relative_strength(d):
    for i in range(1, len(d.bars)):
        if not d.entry_ok(i) or d.t(i) < T(10, 0):
            continue
        nc = d.nifty_chg(i)
        if nc is None:
            continue
        b, sc = d.bars[i], d.chg(i)
        support = max(d.vwap[i], d.ema20[i])
        resist = min(d.vwap[i], d.ema20[i])
        if sc > 0 > nc and b[3] <= support * 1.002 and b[4] > support and b[4] > b[1]:
            return _signal(i, "LONG", b[4], b[3] * (1 - BUF))
        if sc < 0 < nc and b[2] >= resist * 0.998 and b[4] < resist and b[4] < b[1]:
            return _signal(i, "SHORT", b[4], b[2] * (1 + BUF))
    return None


def volume_shocker(d, mult=3.0):
    if len(d.prev_days) < 5 or len(d.bars) < 13:
        return None
    first_hour = sum(b[5] for b in d.bars[:12])
    usual = [sum(b[5] for b in day[:12]) for day in d.prev_days[-10:] if len(day) >= 12]
    if not usual or first_hour < mult * (sum(usual) / len(usual)):
        return None
    move = (d.bars[11][4] / d.bars[0][1] - 1) * 100
    for i in range(12, len(d.bars)):
        if not d.entry_ok(i):
            continue
        b, v = d.bars[i], d.vwap[i]
        if move >= 1 and b[3] <= v * 1.002 and b[4] > v:
            return _signal(i, "LONG", b[4], v * 0.997)
        if move <= -1 and b[2] >= v * 0.998 and b[4] < v:
            return _signal(i, "SHORT", b[4], v * 1.003)
    return None


STRATEGIES = {
    "Opening Range Breakout": orb,
    "VWAP Pullback": vwap_pullback,
    "VWAP Mean Reversion": vwap_mean_reversion,
    "Previous Day High/Low Breakout": prev_day_breakout,
    "Gap and Go": gap_and_go,
    "Gap Fill Fade": gap_fill_fade,
    "Open = High / Open = Low": open_high_low,
    "CPR / Pivot Bounce": cpr_bounce,
    "EMA 9/21 + Supertrend": ema_supertrend,
    "Inside Bar Breakout": inside_bar,
    "Relative Strength vs Nifty": relative_strength,
    "Volume Shocker": volume_shocker,
}

NOT_BACKTESTABLE = {
    "News Catalyst Momentum": "needs dated company news history",
    "Sector Sympathy Play": "needs dated sector news history",
    "ADR / US Overnight Read-through": "needs US ADR prices and news history",
    "Global Cue Sector Rotation": "needs overnight global news history",
    "Post-Earnings Drift": "needs results dates and surprise data",
}
