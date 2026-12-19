"""Long-term (daily, up to 10 years) analysis of each stock and of simple delivery strategies.

  python3 -m sutra.longterm                    # default list, 10 years
  python3 -m sutra.longterm --stocks ITC SBIN --years 7

Prices are split/bonus adjusted but NOT dividend adjusted, so returns understate the total return
by roughly the dividend yield (about 1–1.5% a year for most large caps).
Strategies compared (all long-only, delivery, no leverage):
- Buy and hold
- Monthly SIP: equal amount on the first trading day of each month
- 200-day trend: hold only while the close is above the 200-day average
- 52-week-high momentum: buy within 5% of the 52-week high and above the 200-day average; exit below it
"""
import argparse
import datetime
import json
import math
import os

from . import config, history, indicators as ind, universe

RISK_FREE = 0.065   # Indian 10-year government bond, approximate


def _years(rows):
    return (rows[-1][0] - rows[0][0]).days / 365.25


def cagr(start, end, years):
    return (end / start) ** (1 / years) - 1 if years > 0 and start > 0 else None


def max_drawdown(closes, dates):
    peak, peak_i, dd, a, b = closes[0], 0, 0.0, 0, 0
    for i, c in enumerate(closes):
        if c > peak:
            peak, peak_i = c, i
        x = c / peak - 1
        if x < dd:
            dd, a, b = x, peak_i, i
    recovered = next((dates[k] for k in range(b, len(closes)) if closes[k] >= closes[a]), None)
    return dd, dates[a], dates[b], recovered


def yearly_returns(rows):
    out, by_year = {}, {}
    for r in rows:
        by_year.setdefault(r[0].year, []).append(r[4])
    years = sorted(by_year)
    for k, y in enumerate(years):
        start = by_year[years[k - 1]][-1] if k else by_year[y][0]
        out[y] = by_year[y][-1] / start - 1
    return out


def stock_stats(rows):
    closes = [r[4] for r in rows]
    dates = [r[0].date() for r in rows]
    yrs = _years(rows)
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    mean = sum(rets) / len(rets)
    vol = math.sqrt(sum((x - mean) ** 2 for x in rets) / (len(rets) - 1)) * math.sqrt(250)
    g = cagr(closes[0], closes[-1], yrs)
    dd, dd_from, dd_to, rec = max_drawdown(closes, dates)
    yr = yearly_returns(rows)
    full_years = {y: v for y, v in yr.items() if y not in (dates[0].year, dates[-1].year)}
    sma200 = ind.sma(closes, 200)[-1]
    hi52 = max(closes[-250:])
    return {
        "from": dates[0].isoformat(), "to": dates[-1].isoformat(), "years": round(yrs, 1),
        "start_price": round(closes[0], 2), "last_price": round(closes[-1], 2),
        "cagr_pct": round(100 * g, 1) if g is not None else None,
        "volatility_pct": round(100 * vol, 1),
        "sharpe": round((g - RISK_FREE) / vol, 2) if g is not None and vol else None,
        "max_drawdown_pct": round(100 * dd, 1), "drawdown_from": dd_from.isoformat(),
        "drawdown_bottom": dd_to.isoformat(), "recovered_on": rec.isoformat() if rec else "not yet",
        "best_year": max(full_years.items(), key=lambda kv: kv[1], default=(None, 0))[0],
        "best_year_pct": round(100 * max(full_years.values()), 1) if full_years else None,
        "worst_year": min(full_years.items(), key=lambda kv: kv[1], default=(None, 0))[0],
        "worst_year_pct": round(100 * min(full_years.values()), 1) if full_years else None,
        "positive_years_pct": round(100 * sum(v > 0 for v in full_years.values()) / len(full_years))
        if full_years else None,
        "above_200dma": closes[-1] > sma200 if sma200 else None,
        "pct_below_52w_high": round(100 * (closes[-1] / hi52 - 1), 1),
        "yearly_pct": {str(y): round(100 * v, 1) for y, v in yr.items()},
    }


def _equity_stats(equity, dates, yrs, invested=None, trades=None, exposure=None):
    g = cagr(equity[0] if invested is None else invested, equity[-1], yrs) if invested is None else None
    dd = max_drawdown(equity, dates)[0]
    out = {"final_multiple": round(equity[-1] / (invested or equity[0]), 2),
           "max_drawdown_pct": round(100 * dd, 1)}
    if g is not None:
        out["cagr_pct"] = round(100 * g, 1)
    if trades is not None:
        out["trades"] = trades
    if exposure is not None:
        out["time_in_market_pct"] = round(100 * exposure, 1)
    return out


def strategies(rows):
    closes = [r[4] for r in rows]
    dates = [r[0].date() for r in rows]
    yrs = _years(rows)
    sma200 = ind.sma(closes, 200)
    out = {"Buy and hold": _equity_stats(closes, dates, yrs)}

    # Monthly SIP of ₹1 per month: compare value to money put in; money-weighted return by bisection
    units, invested, flows, eq, month = 0.0, 0.0, [], [], None
    for d, c in zip(dates, closes):
        if (d.year, d.month) != month:
            month = (d.year, d.month)
            units += 1 / c
            invested += 1
            flows.append((d, 1.0))
        eq.append(units * c)
    final = eq[-1]

    def npv(rate):
        return sum(f / (1 + rate) ** ((dates[-1] - d).days / 365.25 * -1) for d, f in flows) - final

    lo, hi = -0.99, 2.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if npv(mid) > 0:      # contributions grown at `mid` exceed the final value: rate too high
            hi = mid
        else:
            lo = mid
    out["Monthly SIP"] = {"final_multiple": round(final / invested, 2), "xirr_pct": round(100 * mid, 1),
                          "months": len(flows)}

    def run(rule):
        cash, units, eq, trades, days_in = 1.0, 0.0, [], 0, 0
        for i, c in enumerate(closes):
            want = rule(i)
            if want and units == 0:
                units, cash, trades = cash / c, 0.0, trades + 1
            elif not want and units > 0:
                cash, units = units * c, 0.0
            days_in += units > 0
            eq.append(cash + units * c)
        return _equity_stats(eq, dates, yrs, trades=trades, exposure=days_in / len(closes))

    out["200-day trend"] = run(lambda i: sma200[i] is not None and closes[i] > sma200[i])
    state = {"in": False}

    def momentum(i):
        if sma200[i] is None or i < 250:
            return False
        hi52 = max(closes[i - 249:i + 1])
        if not state["in"] and closes[i] >= 0.95 * hi52 and closes[i] > sma200[i]:
            state["in"] = True
        elif state["in"] and closes[i] < sma200[i]:
            state["in"] = False
        return state["in"]

    out["52-week-high momentum"] = run(momentum)
    return out


ETFS = {"NIFTYBEES", "JUNIORBEES", "BANKBEES", "GOLDBEES", "MID150BEES", "SETFNIF50"}

# Verified corporate actions the free data does NOT adjust for (ex-date). Earlier prices are scaled by
# (ex-date open / previous close), the market's own estimate of the value that left the share.
CORPORATE_ACTIONS = {
    "VEDL": ["2026-04-30"],   # Vedanta demerger into separately listed companies
}


def fix_corporate_actions(sym, rows, index_rows):
    """Adjust for the verified corporate actions in CORPORATE_ACTIONS, and flag (never adjust) any other
    close-to-close move beyond ±20% on a day the index moved less than ±5%, for a person to check.
    Automatic adjustment was tried and rejected: it mistook SBI's real +28% day (25 Oct 2017) for a split.
    """
    idx_move = {index_rows[k][0].date(): index_rows[k][4] / index_rows[k - 1][4] - 1
                for k in range(1, len(index_rows))}
    rows = list(rows)
    notes = []
    known = set(CORPORATE_ACTIONS.get(sym.upper(), []))
    for i in range(1, len(rows)):
        day = rows[i][0].date()
        if day.isoformat() in known:
            ratio = rows[i][1] / rows[i - 1][4]
            for k in range(i):
                d, o, h, l, c, v = rows[k]
                rows[k] = (d, o * ratio, h * ratio, l * ratio, c * ratio, v)
            notes.append(f"{day}: verified corporate action; earlier prices scaled by {ratio:.3f}")
            continue
        move = rows[i][4] / rows[i - 1][4] - 1
        if abs(move) > 0.20 and abs(idx_move.get(day, 0)) < 0.05:
            notes.append(f"{day}: CHECK: close moved {100 * move:+.1f}% while the index was calm "
                         f"(real news, or an unadjusted corporate action?)")
    return rows, notes


def analyse(stocks, years):
    res = {}
    index_rows = history.daily("NIFTY", years)
    for s in stocks:
        rows = history.daily(s, years)
        if len(rows) < 300:
            res[s] = {"error": f"only {len(rows)} days of data"}
            continue
        notes = []
        if s.upper() != "NIFTY":
            rows, notes = fix_corporate_actions(s, rows, index_rows)
        res[s] = {"stats": stock_stats(rows), "strategies": strategies(rows), "data_notes": notes}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Long-term stock and strategy analysis")
    ap.add_argument("--stocks", nargs="*", default=universe.LONG_TERM + ["NIFTY"])
    ap.add_argument("--years", type=int, default=10)
    ap.add_argument("--out", default=os.path.join(config.HERE, "reports", "longterm.json"))
    a = ap.parse_args(argv)
    res = analyse([s.upper() for s in a.stocks], a.years)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)
    for s, r in sorted(res.items(), key=lambda kv: -(kv[1].get("stats", {}).get("cagr_pct") or -99)):
        st = r.get("stats")
        if st:
            print(f"{s:11s} CAGR {st['cagr_pct']:6.1f}%  maxDD {st['max_drawdown_pct']:6.1f}%  "
                  f"vol {st['volatility_pct']:5.1f}%  +yrs {st['positive_years_pct']}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
