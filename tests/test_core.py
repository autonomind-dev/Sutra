"""Offline tests: no network needed.  Run: python3 -m unittest discover -s tests"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sutra import news, paper, risk  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW = datetime.datetime(2026, 12, 21, 10, 15, tzinfo=IST)
SETUP = {"symbol": "BEL", "side": "LONG", "entry": 416.2, "stop": 411.55, "target": 420.85, "qty": 2,
         "value": 832.4, "risk_rs": 9.3, "data_lag_s": 20}
GOOD = {"direction": "positive", "material": True, "same_company": True, "pending_risk": False, "reasons": []}
STATE = {"trades_today": 0, "realised_pnl": 0.0, "open_position": False}


class NewsTests(unittest.TestCase):
    def setUp(self):
        news._company_names = lambda s: {s.lower()}  # avoid the instrument download

    def test_positive_order_win(self):
        v = news.KeywordJudge().judge("BEL", [{"title": "BEL bags ₹500 crore defence order"}])
        self.assertEqual(v["direction"], "positive")
        self.assertTrue(v["material"] and v["same_company"])

    def test_ofs_is_negative_and_risky(self):
        v = news.KeywordJudge().judge("SAIL", [{"title": "Government launches SAIL OFS at ₹148 floor"}])
        self.assertEqual(v["direction"], "negative")
        self.assertTrue(v["pending_risk"])

    def test_subsidiary_news_does_not_count(self):
        v = news.KeywordJudge().judge("VEDL", [{"title": "Vedanta Aluminium adds capacity expansion"}])
        self.assertFalse(v["same_company"])

    def test_no_headlines(self):
        self.assertEqual(news.KeywordJudge().judge("BEL", [])["direction"], "neutral")


class RiskTests(unittest.TestCase):
    def test_all_pass(self):
        ok, fails = risk.check(SETUP, GOOD, dict(STATE), NOW, vix=14)
        self.assertTrue(ok, fails)

    def test_news_against_trade(self):
        ok, fails = risk.check(SETUP, dict(GOOD, direction="negative"), dict(STATE), NOW, vix=14)
        self.assertFalse(ok)

    def test_one_trade_a_day(self):
        ok, _ = risk.check(SETUP, GOOD, dict(STATE, trades_today=1), NOW, vix=14)
        self.assertFalse(ok)

    def test_high_vix_and_late_entry(self):
        late = NOW.replace(hour=14, minute=50)
        ok, fails = risk.check(SETUP, GOOD, dict(STATE), late, vix=20)
        self.assertFalse(ok)
        self.assertEqual(len(fails), 2)


class PaperTests(unittest.TestCase):
    def test_breakeven_then_stop_at_entry(self):
        b = paper.PaperBroker()
        b.open(dict(SETUP, target=430.0), NOW)
        self.assertIsNone(b.update(421.0, 416.0, 420.5, NOW))   # +1R reached -> stop moves to entry
        self.assertEqual(b.position["stop"], 416.2)
        t = b.update(417.0, 415.0, 415.5, NOW)
        self.assertEqual(t["exit_reason"], "BREAKEVEN")

    def test_target(self):
        b = paper.PaperBroker()
        b.open(SETUP, NOW)
        t = b.update(421.0, 416.0, 420.9, NOW)
        self.assertEqual(t["exit_reason"], "TARGET")
        self.assertAlmostEqual(t["gross"], 9.3, places=2)
        self.assertLess(t["net"], t["gross"])

    def test_square_off(self):
        b = paper.PaperBroker()
        b.open(SETUP, NOW)
        t = b.update(417.0, 415.0, 416.0, NOW, square_off=True)
        self.assertEqual(t["exit_reason"], "SQUARE_OFF")


if __name__ == "__main__":
    unittest.main()
