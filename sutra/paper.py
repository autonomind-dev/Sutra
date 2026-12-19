"""Paper broker: pretends to fill orders at the signal price and tracks stop, target, breakeven and square-off.
No real orders. Week 3+ adds a Dhan broker with the same methods."""
from . import config


def charges(entry, exit_price, qty, side):
    buy, sell = (entry, exit_price) if side == "LONG" else (exit_price, entry)
    bv, sv = buy * qty, sell * qty
    brk = min(config.BROKERAGE_CAP, config.BROKERAGE_PCT * bv) + min(config.BROKERAGE_CAP, config.BROKERAGE_PCT * sv)
    exch = config.EXCH_PCT * (bv + sv)
    sebi = config.SEBI_PCT * (bv + sv)
    return round(brk + config.STT_SELL_PCT * sv + exch + sebi + config.GST_PCT * (brk + exch + sebi)
                 + config.STAMP_BUY_PCT * bv, 2)


class PaperBroker:
    def __init__(self):
        self.position = None

    def open(self, setup, now):
        self.position = dict(setup, opened=now.strftime("%H:%M"), breakeven=False)
        return self.position

    def update(self, high, low, last, now, square_off=False):
        """Feed the latest candle. Returns a closed-trade dict when the position exits, else None."""
        p = self.position
        if not p:
            return None
        long_ = p["side"] == "LONG"
        risk = abs(p["entry"] - p["stop"]) if not p["breakeven"] else None
        exit_price, why = None, None
        # Stop is checked before target (conservative)
        if (long_ and low <= p["stop"]) or (not long_ and high >= p["stop"]):
            exit_price, why = p["stop"], "STOP" if not p["breakeven"] else "BREAKEVEN"
        elif (long_ and high >= p["target"]) or (not long_ and low <= p["target"]):
            exit_price, why = p["target"], "TARGET"
        elif square_off:
            exit_price, why = last, "SQUARE_OFF"
        if exit_price is None:
            # At +1R move the stop to entry
            if risk and ((long_ and high >= p["entry"] + risk) or (not long_ and low <= p["entry"] - risk)):
                p["stop"], p["breakeven"] = p["entry"], True
            return None
        gross = round((exit_price - p["entry"]) * p["qty"] * (1 if long_ else -1), 2)
        ch = charges(p["entry"], exit_price, p["qty"], p["side"])
        closed = dict(p, exit=exit_price, exit_reason=why, closed=now.strftime("%H:%M"),
                      gross=gross, charges=ch, net=round(gross - ch, 2))
        self.position = None
        return closed
