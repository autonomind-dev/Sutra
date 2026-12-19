"""Risk gate (code): hard limits that no news verdict or AI output can override."""
import datetime

from . import config


def _t(hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.time(h, m)


def check(setup, verdict, state, now, vix=None):
    """Return (ok, reasons). `state` holds today's trades_today, realised_pnl and open_position."""
    fails = []
    if state.get("open_position"):
        fails.append("a position is already open")
    if state.get("trades_today", 0) >= config.MAX_TRADES_PER_DAY:
        fails.append(f"already {state['trades_today']} trade(s) today")
    if state.get("realised_pnl", 0) <= -config.DAILY_LOSS_STOP:
        fails.append("daily loss stop reached")
    if now.time() >= _t(config.LAST_ENTRY):
        fails.append(f"after last entry time {config.LAST_ENTRY}")
    if now.date().isoformat() in config.EVENT_DAYS:
        fails.append("event day (RBI/Budget/Fed etc.)")
    if vix is not None and vix > config.VIX_MAX:
        fails.append(f"India VIX {vix:.1f} above {config.VIX_MAX}")
    if setup.get("data_lag_s", 0) > config.MAX_DATA_LAG_S:
        fails.append(f"data {setup['data_lag_s']} s old")
    if setup["risk_rs"] > config.MAX_LOSS + 0.01:
        fails.append(f"risk ₹{setup['risk_rs']} above ₹{config.MAX_LOSS}")
    if setup["value"] > config.MAX_VALUE:
        fails.append(f"position ₹{setup['value']} above ₹{config.MAX_VALUE}")
    if setup["side"] == "SHORT" and config.LONG_ONLY:
        fails.append("buy-only mode")
    # News must support the trade
    want = "positive" if setup["side"] == "LONG" else "negative"
    if not verdict.get("same_company"):
        fails.append("no headline about this listed company")
    if verdict.get("direction") != want:
        fails.append(f"news is {verdict.get('direction')}, trade needs {want}")
    if not verdict.get("material"):
        fails.append("news not material")
    if verdict.get("pending_risk"):
        fails.append("risky event pending (results/OFS/block deal/regulator)")
    return (not fails), fails
