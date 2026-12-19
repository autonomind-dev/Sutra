"""`sutra` command line.

  sutra run BEL NYKAA            paper-trade today (09:30–15:08)
  sutra run BEL --replay 10:15   one check on today's data up to 10:15
  sutra backtest                 backtest every intraday strategy (5-min data, 24 months)
  sutra longterm                 10-year analysis of each stock and long-term strategies
  sutra stock TITAN [YEARS]      quick long-term view of one stock
  sutra report                   build the HTML report from the latest results
  sutra journal                  paper-trading results so far
"""
import sys

USAGE = __doc__


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "run":
        from . import run
        return run.main(rest)
    if cmd == "backtest":
        from . import backtest
        return backtest.main(rest)
    if cmd == "longterm":
        from . import longterm
        return longterm.main(rest)
    if cmd == "report":
        from . import report
        return report.main(rest)
    if cmd == "stock":
        if not rest:
            print("usage: sutra stock SYMBOL [YEARS]")
            return 2
        from . import longterm
        sym, years = rest[0].upper(), int(rest[1]) if len(rest) > 1 else 10
        r = longterm.analyse([sym], years)[sym]
        if "error" in r:
            print(f"{sym}: {r['error']}")
            return 1
        s = r["stats"]
        print(f"{sym}  {s['from']} → {s['to']}  ({s['years']} years)   ₹{s['start_price']} → ₹{s['last_price']}")
        print(f"  Yearly return {s['cagr_pct']}%   worst fall {s['max_drawdown_pct']}% "
              f"({s['drawdown_from']} → {s['drawdown_bottom']}, recovered {s['recovered_on']})")
        print(f"  Volatility {s['volatility_pct']}%   positive years {s['positive_years_pct']}%   "
              f"best {s['best_year']} {s['best_year_pct']}%   worst {s['worst_year']} {s['worst_year_pct']}%")
        print(f"  Now {s['pct_below_52w_high']}% from its 52-week high, "
              f"{'above' if s['above_200dma'] else 'below'} its 200-day average")
        print("  By year: " + "  ".join(f"{y} {v:+.0f}%" for y, v in s["yearly_pct"].items()))
        for name, st in r["strategies"].items():
            ret = st.get("cagr_pct", st.get("xirr_pct"))
            dd = st.get("max_drawdown_pct")
            print(f"  {name:24s} {ret:+6.1f}% a year" + (f"   worst fall {dd}%" if dd is not None else ""))
        for n in r.get("data_notes", []):
            print("  note: " + n)
        return 0
    if cmd == "journal":
        import json
        from . import journal
        print(json.dumps(journal.summary(), indent=2))
        return 0
    print(f"unknown command: {cmd}\n{USAGE}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
