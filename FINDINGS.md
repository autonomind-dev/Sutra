# Sutra research findings (19 Dec 2026)

Full tables: `reports/index.html`. Reproduce: `sutra longterm`, `sutra backtest`, `sutra report`.

## 1. Intraday strategies: 24 months, 20 large NSE stocks, 5-minute candles

About 40,000 simulated trades (Dec 2024 – Dec 2026), positions up to ₹10,000, ₹100 risk per trade,
Dhan-like charges, stop before target inside a bar, gap-through-stop fills at the open, breakeven at +1R,
square-off at 15:05. R = profit as a multiple of the risk taken.

| Strategy | Trades | Avg R before charges | Avg R after charges | Verdict |
| --- | --- | --- | --- | --- |
| Gap and Go | 91 | +0.16 | **+0.10** | Only strategy positive after charges, both years; small sample |
| Gap Fill Fade | 389 | +0.03 | −0.05 | Break-even before costs |
| Open = High / Open = Low | 1,094 | +0.03 | −0.05 | Break-even before costs |
| Opening Range Breakout | 4,810 | +0.03 | −0.09 | Break-even before costs |
| Volume Shocker | 161 | +0.03 | −0.19 | Small sample |
| EMA 9/21 + Supertrend | 6,787 | +0.02 | −0.20 | Too many trades |
| Inside Bar Breakout | 4,502 | +0.01 | −0.22 | No edge |
| Previous Day High/Low Breakout | 2,519 | 0.00 | −0.24 | No edge |
| CPR / Pivot Bounce | 5,509 | −0.02 | −0.26 | No edge |
| VWAP Mean Reversion | 278 | −0.04 | −0.45 | Losing |
| VWAP Pullback | 8,287 | −0.01 | −0.47 | Losing; tight stops make charges huge |
| Relative Strength vs Nifty | 5,522 | 0.00 | −0.52 | Losing; tight stops make charges huge |

**What this means**

- Before charges, chart patterns alone are close to a coin flip. Charges (brokerage, STT, GST, stamp) turn
  them negative, and hurt most where stops are tight, because tight stops mean many shares per rupee of risk.
- Only **Gap and Go** (a ≥2% gap that holds its first 15 minutes) kept an edge after costs. It is the
  chart side of *News Catalyst Momentum*: big gaps usually have news behind them.
- The **news filter cannot be backtested** with free data. Live, Sutra trades only when headlines agree,
  which removes most of these trades; whether that adds an edge must be measured in paper trading.
- Short-sells were no better than buys here; the earlier 1-month test that favoured buys was too short.

Strategies needing dated news history (not backtestable for free): News Catalyst Momentum, Sector
Sympathy, ADR read-through, Global Cue Sector Rotation, Post-Earnings Drift.

## 2. Ten years of daily charts: 30 large stocks + Nifty (Dec 2016 – Dec 2026)

Split/bonus adjusted; **not dividend adjusted** (adds ~1–1.5% a year for most; 3–6% for ITC, Coal India,
ONGC, IOC, BPCL, VEDL, so their real returns are much higher than shown). Vedanta's April 2026 demerger is
corrected; four large one-day moves (SBI 2017, BPCL 2018, Vedanta 2019 and 2020) are real news and kept.

- **Nifty 50:** 12.3% a year (3.2× in 10 years), worst fall −38%, every full year positive.
- **Best:** Titan 30.9%, Bajaj Finance 29.4%, BEL 25.4%, JSW Steel 23.6%, ICICI Bank 21.5%, Airtel 20.9%.
- **Weakest (price only):** ONGC 1.0%, VEDL 1.2% (11.6% after the demerger fix), ITC 3.0%, Coal India 3.6%,
  BPCL 4.4%, IOC 4.5% — mostly high-dividend companies.
- Even the best stocks fell **40–70%** at some point in the decade.

Long-term strategies (median across the 31 symbols):

| Strategy | Median yearly return | Median worst fall |
| --- | --- | --- |
| Buy and hold | 11.6% | −55.6% |
| Monthly SIP | 11.7% (XIRR) | — |
| 200-day-average trend filter | 7.0% | −37.1% |
| 52-week-high momentum | 4.9% | −34.1% |

Trend filters cut the worst falls by about a third but gave up 5–7% a year (cash earns nothing in this test;
a liquid fund at ~6.5% while out of the market would narrow the gap).

## 3. Conclusions for Sutra

1. Default to **long-term SIP/ETF investing** for small amounts; intraday is not a reliable earner.
2. Keep intraday **paper-only**, limited to **Gap and Go + confirmed news**, and measure for 4–8 weeks.
3. Prefer **wider stops and fewer trades**: charges are the main enemy of intraday rules.
4. Nothing here guarantees future results.
