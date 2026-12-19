"""Build reports/index.html from reports/longterm.json and reports/intraday_backtest.json.

One self-contained page (no external scripts), suitable for free hosting on GitHub Pages.
"""
import html
import json
import os

from . import config

CSS = """
:root{--bg:#fbfbfa;--fg:#1d1d1b;--muted:#6b6b66;--line:#e4e2dc;--good:#1f7a4d;--bad:#b3261e;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe6;--muted:#a3a29b;--line:#33322f;
--good:#5cc28d;--bad:#f2867e;--card:#1f1f1d}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 8px}p.note{color:var(--muted);margin:4px 0 12px}
.wrap{overflow-x:auto;border:1px solid var(--line);border-radius:8px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{font-weight:600;font-size:13px;color:var(--muted)}
tr:last-child td{border-bottom:0}.g{color:var(--good)}.b{color:var(--bad)}
"""


def _cls(v):
    return "g" if isinstance(v, (int, float)) and v > 0 else "b" if isinstance(v, (int, float)) and v < 0 else ""


SIGNED = ("Avg R", "Net ₹", "Max drawdown ₹", "CAGR %", "Max drawdown %", "Best year %", "Worst year %",
          "From 52-week high %", "Hold CAGR", "Hold DD", "SIP XIRR", "200-day CAGR", "200-day DD",
          "Momentum CAGR", "Momentum DD", "Sharpe")


def _table(headers, rows):
    """Only profit/return columns get green/red; counts and percentages of trades stay neutral."""
    signed = {k for k, x in enumerate(headers) if x in SIGNED}
    h = "".join(f"<th>{html.escape(x)}</th>" for x in headers)
    body = []
    for r in rows:
        cells = []
        for k, v in enumerate(r):
            txt = "–" if v is None else (f"{v:,.2f}" if isinstance(v, float) else str(v))
            cells.append(f"<td class='{_cls(v) if k in signed else ''}'>{html.escape(txt)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"<div class='wrap'><table><thead><tr>{h}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def build(reports_dir=None, out=None):
    reports_dir = reports_dir or os.path.join(config.HERE, "reports")
    parts = ["<h1>Sutra research report</h1>",
             "<p class='note'>Paper research only. Past results do not predict future returns. "
             "Prices are split/bonus adjusted, not dividend adjusted.</p>"]

    bt_path = os.path.join(reports_dir, "intraday_backtest.json")
    if os.path.exists(bt_path):
        bt = json.load(open(bt_path))
        s = bt.get("settings", {})
        parts.append("<h2>Intraday strategies</h2>")
        parts.append(f"<p class='note'>{len(s.get('stocks', []))} stocks, {s.get('months')} months of 5-minute "
                     f"candles; position up to ₹{s.get('max_value', 0):,.0f}, risk ₹{s.get('max_loss', 0):,.0f} "
                     "per trade; charges included. R = profit in multiples of the risk taken.</p>")
        rows = [[k, v["trades"], v.get("win_pct"), v.get("avg_R"), v.get("profit_factor"), v.get("net_rs"),
                 v.get("max_drawdown_rs"), v.get("worst_losing_streak")]
                for k, v in sorted(bt["by_strategy"].items(), key=lambda kv: -(kv[1].get("avg_R") or -9))]
        parts.append(_table(["Strategy", "Trades", "Win %", "Avg R", "Profit factor", "Net ₹",
                             "Max drawdown ₹", "Worst losing streak"], rows))
        rows = [[k, v["trades"], v.get("win_pct"), v.get("avg_R"), v.get("net_rs")]
                for k, v in sorted(bt["by_strategy_side"].items())]
        parts.append("<h2>Buys vs short-sells</h2>")
        parts.append(_table(["Strategy | side", "Trades", "Win %", "Avg R", "Net ₹"], rows))
        rows = [[k, v["trades"], v.get("win_pct"), v.get("avg_R"), v.get("net_rs")]
                for k, v in sorted(bt["by_strategy_year"].items())]
        parts.append("<h2>By year</h2>")
        parts.append(_table(["Strategy | year", "Trades", "Win %", "Avg R", "Net ₹"], rows))
        nb = bt.get("not_backtestable", {})
        if nb:
            parts.append("<h2>Not backtestable with free data</h2>")
            parts.append(_table(["Strategy", "Why"], [[k, v] for k, v in nb.items()]))

    lt_path = os.path.join(reports_dir, "longterm.json")
    if os.path.exists(lt_path):
        lt = json.load(open(lt_path))
        ok = {k: v for k, v in lt.items() if "stats" in v}
        parts.append("<h2>Stocks over 10 years</h2>")
        rows = []
        for k, v in sorted(ok.items(), key=lambda kv: -(kv[1]["stats"]["cagr_pct"] or -99)):
            st = v["stats"]
            rows.append([k, st["cagr_pct"], st["max_drawdown_pct"], st["volatility_pct"], st["sharpe"],
                         st["positive_years_pct"], st["best_year_pct"], st["worst_year_pct"],
                         st["pct_below_52w_high"]])
        parts.append(_table(["Stock", "CAGR %", "Max drawdown %", "Volatility %", "Sharpe", "Positive years %",
                             "Best year %", "Worst year %", "From 52-week high %"], rows))
        parts.append("<h2>Long-term strategies (CAGR %, max drawdown %)</h2>")
        rows = []
        for k, v in sorted(ok.items()):
            s = v["strategies"]
            rows.append([k, s["Buy and hold"].get("cagr_pct"), s["Buy and hold"]["max_drawdown_pct"],
                         s["Monthly SIP"]["xirr_pct"], s["200-day trend"].get("cagr_pct"),
                         s["200-day trend"]["max_drawdown_pct"], s["52-week-high momentum"].get("cagr_pct"),
                         s["52-week-high momentum"]["max_drawdown_pct"]])
        parts.append(_table(["Stock", "Hold CAGR", "Hold DD", "SIP XIRR", "200-day CAGR", "200-day DD",
                             "Momentum CAGR", "Momentum DD"], rows))
        notes = [[k, n] for k, v in sorted(lt.items()) for n in v.get("data_notes", [])]
        if notes:
            parts.append("<h2>Data notes</h2>")
            parts.append(_table(["Stock", "Note"], notes))

    import datetime
    stamp = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    parts.insert(1, f"<p class='note'>Updated {stamp:%d %b %Y, %H:%M} IST · "
                    "<a href='https://github.com/autonomind-dev/Sutra'>source and method</a></p>")
    page = ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'><title>Sutra report</title>"
            "<meta name='description' content='Free research on NSE stocks: 10-year performance and "
            "intraday strategy backtests, with charges.'>"
            f"<style>{CSS}a{{color:inherit}}</style></head><body><main>{''.join(parts)}</main></body></html>")
    out = out or os.path.join(reports_dir, "index.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Build the HTML report")
    ap.add_argument("--out", help="where to write the page (default reports/index.html)")
    a = ap.parse_args(argv)
    print(build(out=a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
