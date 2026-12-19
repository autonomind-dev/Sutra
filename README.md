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

## Run

```bash
python3 -m unittest discover -s tests          # offline tests
python3 -m sutra.run BEL NYKAA --replay 10:15  # one check on today's data up to 10:15
python3 -m sutra.run BEL NYKAA GRASIM          # paper-trade today, 09:30–15:08
python3 -m sutra.journal                       # results so far
```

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
