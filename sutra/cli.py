"""`sutra` command line.

  sutra run BEL NYKAA            paper-trade today (09:30–15:08)
  sutra run BEL --replay 10:15   one check on today's data up to 10:15
  sutra backtest                 backtest every intraday strategy (5-min data, 24 months)
  sutra longterm                 10-year analysis of each stock and long-term strategies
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
    if cmd == "journal":
        import json
        from . import journal
        print(json.dumps(journal.summary(), indent=2))
        return 0
    print(f"unknown command: {cmd}\n{USAGE}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
