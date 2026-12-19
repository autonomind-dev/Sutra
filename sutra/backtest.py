"""Backtest the intraday strategies on cached 5-minute candles.

  python3 -m sutra.backtest                 # all strategies, default stock list, 24 months
  python3 -m sutra.backtest --months 12 --stocks SBIN ITC

Results are in R (multiples of the risk taken), so strategies with different stop sizes compare fairly,
plus rupees for the configured position size. Charges are included. Rules of the simulation:
- entry at the close of the signal bar; exits checked from the next bar
- if a bar opens beyond the stop, the exit is at that open (gap slippage), else at the stop
- stop is checked before target inside a bar (conservative)
- at +1R the stop moves to entry (breakeven), as the live rules do
- strategy exit rules (e.g. opposite EMA cross) are checked at each bar close
- everything still open is closed at the open of the 15:05 bar (square-off)
"""
import argparse
import collections
import datetime
import json
import os

from . import config, history, paper, strategies, universe

SQUARE_OFF = datetime.time(15, 5)


def simulate(bars, sig, day=None, breakeven=True):
    side, entry, stop, target = sig["side"], sig["entry"], sig["stop"], sig["target"]
    long_ = side == "LONG"
    risk = abs(entry - stop)
    moved = False
    for j in range(sig["i"] + 1, len(bars)):
        b = bars[j]
        o, h, l, c = b[1], b[2], b[3], b[4]
        if b[0].time() >= SQUARE_OFF:
            return o, "SQUARE_OFF", j
        if long_ and o <= stop:
            return o, "GAP_STOP", j
        if not long_ and o >= stop:
            return o, "GAP_STOP", j
        if (long_ and l <= stop) or (not long_ and h >= stop):
            return stop, "BREAKEVEN" if moved else "STOP", j
        if (long_ and h >= target) or (not long_ and l <= target):
            return target, "TARGET", j
        if breakeven and not moved and ((long_ and h >= entry + risk) or (not long_ and l <= entry - risk)):
            stop, moved = entry, True
        if sig.get("exit_rule") == "ema_cross" and day is not None:
            if (long_ and day.ema9[j] < day.ema21[j]) or (not long_ and day.ema9[j] > day.ema21[j]):
                return c, "EXIT_RULE", j
    last = bars[-1]
    return last[4], "SQUARE_OFF", len(bars) - 1


def size(entry, risk, max_value, max_loss):
    if risk <= 0 or entry <= 0:
        return 0
    return int(min(max_value // entry, max_loss // risk))


def trade_result(sig, exit_price, reason, qty):
    long_ = sig["side"] == "LONG"
    risk = abs(sig["entry"] - sig["stop"])
    move = (exit_price - sig["entry"]) * (1 if long_ else -1)
    gross = move * qty
    ch = paper.charges(sig["entry"], exit_price, qty, sig["side"]) if qty else 0.0
    net = gross - ch
    return {"r_gross": move / risk, "r_net": (net / (qty * risk)) if qty else move / risk,
            "gross": round(gross, 2), "charges": ch, "net": round(net, 2), "reason": reason}


def build_days(sym, months, nifty_days):
    days = history.by_day(history.intraday(sym, months))
    dates = sorted(days)
    out = []
    for k, dt in enumerate(dates):
        if k == 0:
            continue
        prev = days[dates[k - 1]]
        n_dates = sorted(d for d in nifty_days if d < dt)
        n_prev_close = nifty_days[n_dates[-1]][-1][4] if n_dates else None
        out.append((dt, strategies.Day(days[dt], prev_bars=prev,
                                       prev_days=[days[x] for x in dates[max(0, k - 10):k]],
                                       nifty=nifty_days.get(dt), nifty_prev_close=n_prev_close)))
    return out


def run(stocks, months, max_value, max_loss, only=None, log=print):
    nifty_days = history.by_day(history.intraday("NIFTY", months))
    trades = []
    for sym in stocks:
        try:
            days = build_days(sym, months, nifty_days)
        except Exception as e:
            log(f"{sym}: skipped ({e})")
            continue
        for dt, day in days:
            for name, fn in strategies.STRATEGIES.items():
                if only and name not in only:
                    continue
                sig = fn(day)
                if not sig:
                    continue
                qty = size(sig["entry"], abs(sig["entry"] - sig["stop"]), max_value, max_loss)
                if qty < 1:
                    continue
                px, why, _ = simulate(day.bars, sig, day)
                res = trade_result(sig, px, why, qty)
                trades.append(dict(res, strategy=name, symbol=sym, date=dt.isoformat(), side=sig["side"],
                                   entry=sig["entry"], stop=sig["stop"], target=sig["target"], exit=px,
                                   qty=qty, time=day.bars[sig["i"]][0].strftime("%H:%M")))
        log(f"{sym}: {len(days)} days")
    return trades


def stats(ts):
    if not ts:
        return {"trades": 0}
    r = [t["r_net"] for t in ts]
    net = [t["net"] for t in ts]
    wins = [x for x in r if x > 0]
    losses = [x for x in r if x <= 0]
    eq, peak, dd, streak, worst_streak = 0.0, 0.0, 0.0, 0, 0
    for t in sorted(ts, key=lambda t: (t["date"], t["time"])):
        eq += t["net"]
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
        streak = streak + 1 if t["r_net"] <= 0 else 0
        worst_streak = max(worst_streak, streak)
    gp, gl = sum(x for x in net if x > 0), -sum(x for x in net if x <= 0)
    return {"trades": len(ts), "win_pct": round(100 * len(wins) / len(ts), 1),
            "avg_R": round(sum(r) / len(r), 3), "avg_win_R": round(sum(wins) / len(wins), 2) if wins else 0,
            "avg_loss_R": round(sum(losses) / len(losses), 2) if losses else 0,
            "net_rs": round(sum(net), 2), "profit_factor": round(gp / gl, 2) if gl else None,
            "max_drawdown_rs": round(dd, 2), "worst_losing_streak": worst_streak}


def report(trades):
    out = {"by_strategy": {}, "by_strategy_side": {}, "by_strategy_year": {}, "by_stock": {}}
    groups = collections.defaultdict(list)
    for t in trades:
        groups[("s", t["strategy"])].append(t)
        groups[("ss", t["strategy"], t["side"])].append(t)
        groups[("sy", t["strategy"], t["date"][:4])].append(t)
        groups[("k", t["symbol"])].append(t)
    for k, ts in groups.items():
        s = stats(ts)
        if k[0] == "s":
            out["by_strategy"][k[1]] = s
        elif k[0] == "ss":
            out["by_strategy_side"][f"{k[1]} | {k[2]}"] = s
        elif k[0] == "sy":
            out["by_strategy_year"][f"{k[1]} | {k[2]}"] = s
        else:
            out["by_stock"][k[1]] = s
    out["not_backtestable"] = strategies.NOT_BACKTESTABLE
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Backtest Sutra's intraday strategies")
    ap.add_argument("--stocks", nargs="*", default=universe.INTRADAY)
    ap.add_argument("--months", type=int, default=24)
    ap.add_argument("--max-value", type=float, default=10000)
    ap.add_argument("--max-loss", type=float, default=100)
    ap.add_argument("--out", default=os.path.join(config.HERE, "reports", "intraday_backtest.json"))
    a = ap.parse_args(argv)
    trades = run([s.upper() for s in a.stocks], a.months, a.max_value, a.max_loss)
    rep = report(trades)
    rep["settings"] = {"stocks": a.stocks, "months": a.months, "max_value": a.max_value, "max_loss": a.max_loss,
                       "generated": datetime.datetime.now().isoformat(timespec="minutes")}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(rep, f, indent=1)
    with open(a.out.replace(".json", "_trades.json"), "w") as f:
        json.dump(trades, f)
    for name, s in sorted(rep["by_strategy"].items(), key=lambda kv: -kv[1].get("avg_R", -9)):
        print(f"{name:32s} {json.dumps(s)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
