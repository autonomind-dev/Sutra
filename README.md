# Sutra

A rule-first intraday trading agent for NSE stocks. **Paper mode only**: it never sends real orders.

Code decides when and how much to trade; the news judge only says whether a stock's own headlines support the trade; a risk gate in code has the final say. Design and lessons: see the *Trading Agent Blueprint* PDF.

## Parts

| File | Job |
| --- | --- |
| `sutra/config.py` | All limits: ₹ risk per trade, position size, buy-only, 1 trade a day, VIX, times |
| `sutra/data.py` | 1-minute candles from Upstox's public API, Yahoo Finance as backup |
| `sutra/signals.py` | Opening Range Breakout + volume, VWAP, relative strength, Nifty direction |
| `sutra/news.py` | News judge. Week 1: free keyword rules. Week 2: Claude Haiku 5.5 |
| `sutra/risk.py` | Hard limits no news verdict can override |
| `sutra/paper.py` | Paper broker: fills, +1R breakeven, stop, target, 15:08 square-off, charges |
| `sutra/journal.py` | `journal/signals.csv` (every signal, taken or skipped, with reasons) and `journal/trades.csv` |
| `sutra/run.py` | The daily loop |
| `sutra/strategies.py` | 12 Playbook intraday strategies as code (5 news-only ones listed as not backtestable) |
| `sutra/backtest.py` | Backtester: R-multiples, charges, gap slippage, breakeven, square-off |
| `sutra/history.py` | Cached downloads: 10+ years daily, 5-minute back to 2022 |
| `sutra/longterm.py` | 10-year stock stats; buy-and-hold, SIP, 200-day trend, 52-week-high momentum |
| `sutra/report.py` | Self-contained HTML report (`reports/index.html`) |
| `sutra/cli.py` | The `sutra` terminal command |

## Install and run (free, Python 3.10+, no other packages)

```bash
pip install -e .                    # gives you the `sutra` command
python3 -m unittest discover -s tests
sutra longterm                      # 10-year analysis of 30 large stocks + Nifty
sutra backtest                      # 12 intraday strategies, 20 stocks, 24 months
sutra report                        # builds reports/index.html
sutra run BEL NYKAA --replay 10:15  # one paper check on today's data up to 10:15
sutra run BEL NYKAA GRASIM          # paper-trade today, 09:30–15:08
sutra journal                       # paper results so far
```

Latest results: see [FINDINGS.md](FINDINGS.md).

## Free report website

`.github/workflows/report-site.yml` rebuilds the report every weekday at 17:15 IST and publishes it with
GitHub Pages: tests, 10-year analysis, intraday backtest, then `sutra report --out site/index.html`.
Market data is cached between runs. To switch it on: repository **Settings → Pages → Source: GitHub
Actions** (GitHub Pages is free on public repositories), then **Actions → Report website → Run workflow**.

Before 09:30, put each watchlist stock's last-24-hour headlines in `data/headlines.json`:

```json
{"BEL": [{"title": "BEL bags ₹500 crore defence order", "source": "https://…", "date": "2026-12-21"}]}
```

A stock with no headlines is never traded.

## Roadmap

1. **Week 1** — keyword news judge, paper trading, journal. *(this version)*
2. **Week 2** — Claude Haiku 5.5 news judge (`NEWS_JUDGE=claude`), compared with keywords on the same headlines.
3. **Weeks 3–8** — paper-trade daily; backtest on 6–12 months of data; review every 20 trades.
4. **Later** — Dhan broker module for real orders, only after good paper results.

Nothing here guarantees profit. Most intraday traders lose money; use paper mode until the journal says otherwise.
