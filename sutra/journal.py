"""Journal: one CSV row per signal (taken or skipped, with every check's result) and per closed trade."""
import csv
import json
import os

from . import config

SIGNAL_FIELDS = ["time", "symbol", "side", "entry", "stop", "target", "qty", "risk_rs", "chg_pct",
                 "nifty_chg_pct", "news_direction", "news_material", "same_company", "pending_risk",
                 "news_reasons", "decision", "fail_reasons"]
TRADE_FIELDS = ["date", "symbol", "strategy", "side", "entry", "stop", "target", "qty", "opened", "closed",
                "exit", "exit_reason", "gross", "charges", "net"]


def _append(name, fields, row):
    os.makedirs(config.JOURNAL_DIR, exist_ok=True)
    path = os.path.join(config.JOURNAL_DIR, name)
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
    return path


def log_signal(now, setup, verdict, ok, fails):
    row = dict(setup, time=now.strftime("%Y-%m-%d %H:%M"),
               news_direction=verdict.get("direction"), news_material=verdict.get("material"),
               same_company=verdict.get("same_company"), pending_risk=verdict.get("pending_risk"),
               news_reasons="; ".join(verdict.get("reasons", [])),
               decision="PAPER TRADE" if ok else "SKIP", fail_reasons="; ".join(fails))
    return _append("signals.csv", SIGNAL_FIELDS, row)


def log_trade(date, trade):
    return _append("trades.csv", TRADE_FIELDS, dict(trade, date=date))


def summary():
    path = os.path.join(config.JOURNAL_DIR, "trades.csv")
    if not os.path.exists(path):
        return {"trades": 0}
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    nets = [float(r["net"]) for r in rows]
    wins = [n for n in nets if n > 0]
    return {"trades": len(nets), "wins": len(wins),
            "win_rate_pct": round(100 * len(wins) / len(nets), 1) if nets else 0,
            "net_total": round(sum(nets), 2),
            "avg_per_trade": round(sum(nets) / len(nets), 2) if nets else 0}


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2))
