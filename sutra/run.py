"""Sutra main loop (paper mode).

  python3 -m sutra.run BEL NYKAA GRASIM            # live paper trading from 09:30, checks every POLL seconds
  python3 -m sutra.run BEL --replay 10:15          # one check using today's candles up to 10:15 (testing)

Each check: scan the watchlist (chart rules) -> judge each setup's headlines -> risk gate ->
paper-open at most one trade -> manage it (breakeven at +1R, stop, target, 15:08 square-off) -> journal.
"""
import argparse
import datetime
import json
import sys
import time

from . import config, data, journal, news, paper, risk, signals

T = datetime.time


def _t(hhmm):
    h, m = map(int, hhmm.split(":"))
    return T(h, m)


def vix_now():
    try:
        return data.intraday("VIX")[-1][4]
    except Exception:
        return None


def one_check(symbols, now, state, broker, judge, headlines, log=print):
    """Run one scan + decision. Returns the opened setup or None."""
    nifty = signals.nifty_state(now.time())
    log(f"{now:%H:%M} Nifty {nifty['last']:.2f} ({nifty['chg_pct']:+.2f}%)")
    vix = vix_now()
    for sym in symbols:
        try:
            setup, status = signals.scan_symbol(sym, now.time(), nifty)
        except Exception as e:  # one bad symbol must not stop the loop
            log(f"  {sym}: data error {e}")
            continue
        log("  " + status)
        if not setup:
            continue
        verdict = judge.judge(sym, headlines.get(sym, []))
        ok, fails = risk.check(setup, verdict, state, now, vix)
        journal.log_signal(now, setup, verdict, ok, fails)
        if ok:
            broker.open(setup, now)
            state["open_position"] = True
            log(f"  PAPER {setup['side']} {sym} x{setup['qty']} @ {setup['entry']} "
                f"stop {setup['stop']} target {setup['target']} | news: {', '.join(verdict['reasons'])}")
            return setup
        log(f"  SKIP {sym}: {'; '.join(fails)}")
    return None


def manage(broker, now, state, log=print):
    p = broker.position
    if not p:
        return None
    rows = signals.closed_before(data.intraday(p["symbol"]), now.time())
    last = rows[-1]
    closed = broker.update(last[2], last[3], last[4], now, square_off=now.time() >= _t(config.SQUARE_OFF))
    if closed:
        state.update(open_position=False, trades_today=state["trades_today"] + 1,
                     realised_pnl=state["realised_pnl"] + closed["net"])
        journal.log_trade(now.date().isoformat(), closed)
        log(f"  CLOSED {closed['symbol']} {closed['exit_reason']} @ {closed['exit']} net ₹{closed['net']}")
    return closed


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sutra paper-trading agent")
    ap.add_argument("symbols", nargs="+")
    ap.add_argument("--replay", help="HH:MM: run one check on today's candles up to this time")
    a = ap.parse_args(argv)
    symbols = [s.upper() for s in a.symbols]
    judge, headlines = news.get_judge(), news.load_headlines()
    state = {"trades_today": 0, "realised_pnl": 0.0, "open_position": False}
    broker = paper.PaperBroker()

    if a.replay:
        now = datetime.datetime.combine(datetime.datetime.now(data.IST).date(), _t(a.replay), data.IST)
        one_check(symbols, now, state, broker, judge, headlines)
        return 0

    while True:
        now = datetime.datetime.now(data.IST)
        t = now.time()
        if broker.position:
            manage(broker, now, state)
        elif t >= _t(config.SQUARE_OFF):
            print(json.dumps(journal.summary()))
            return 0
        elif t >= _t(config.SCAN_START) and t < _t(config.LAST_ENTRY):
            try:
                one_check(symbols, now, state, broker, judge, headlines)
            except Exception as e:
                print(f"{t:%H:%M:%S} error {e}", flush=True)
        if t >= _t(config.SQUARE_OFF) and not broker.position:
            print(json.dumps(journal.summary()))
            return 0
        sys.stdout.flush()
        time.sleep(config.POLL_SECONDS if t >= _t(config.SCAN_START) else 30)


if __name__ == "__main__":
    sys.exit(main())
