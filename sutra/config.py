"""Sutra settings. Change values here (or with environment variables of the same name)."""
import os


def _f(name, default):
    return float(os.environ.get(name, default))


# Money limits (paper mode by default — Sutra never sends real orders in week 1)
MAX_VALUE = _f("MAX_VALUE", 4750)        # largest position value in ₹ (margin ≈ value / 5)
MAX_LOSS = _f("MAX_LOSS", 10)            # ₹ lost if the stop is hit, per trade
RR = _f("RR", 1.0)                       # target = RR × risk (backtest favoured 1× for buys)
LONG_ONLY = os.environ.get("LONG_ONLY", "1") == "1"   # shorts lost money in the backtest
MAX_TRADES_PER_DAY = int(_f("MAX_TRADES_PER_DAY", 1))
DAILY_LOSS_STOP = _f("DAILY_LOSS_STOP", 30)           # stop for the day after this ₹ loss

# Market filters
VIX_MAX = _f("VIX_MAX", 18)
MAX_RANGE_PCT = _f("MAX_RANGE_PCT", 1.5)              # opening range must be ≤ this % of price
BREAK_BUFFER_PCT = _f("BREAK_BUFFER_PCT", 0.05)       # 5-min close must clear the range by this %
MAX_DATA_LAG_S = _f("MAX_DATA_LAG_S", 90)

# Times (IST, "HH:MM")
SCAN_START = os.environ.get("SCAN_START", "09:30")
LAST_ENTRY = os.environ.get("LAST_ENTRY", "14:45")
SQUARE_OFF = os.environ.get("SQUARE_OFF", "15:08")
POLL_SECONDS = int(_f("POLL", 60))

# Event days with no trading (YYYY-MM-DD). Add RBI policy, Budget, Fed days, etc.
EVENT_DAYS = set(filter(None, os.environ.get("EVENT_DAYS", "").split(",")))

# Charges model (Dhan-like intraday)
BROKERAGE_PCT, BROKERAGE_CAP = 0.0003, 20.0
STT_SELL_PCT, EXCH_PCT, SEBI_PCT, GST_PCT, STAMP_BUY_PCT = 0.00025, 0.0000297, 0.000001, 0.18, 0.00003

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(HERE, "data")
JOURNAL_DIR = os.path.join(HERE, "journal")
