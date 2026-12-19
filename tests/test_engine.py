"""Corner-case tests for indicators, strategies, the backtest simulator, history cleaning and long-term stats.
Offline: synthetic candles only.  Run: python3 -m unittest discover -s tests
"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sutra import backtest, history, indicators as ind, longterm, paper, strategies as st  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
D = datetime.date(2026, 12, 21)


def bar(hh, mm, o, h, l, c, v=1000, day=D):
    return (datetime.datetime.combine(day, datetime.time(hh, mm), IST), o, h, l, c, v)


def session(prices, vol=1000, day=D, start=(9, 15)):
    """Bars every 5 min from 09:15; each price p gives a bar o=h=l=c=p unless a tuple (o,h,l,c[,v])."""
    out = []
    t = datetime.datetime.combine(day, datetime.time(*start), IST)
    for p in prices:
        if isinstance(p, tuple):
            o, h, l, c = p[:4]
            v = p[4] if len(p) > 4 else vol
        else:
            o = h = l = c = p
            v = vol
        out.append((t, o, h, l, c, v))
        t += datetime.timedelta(minutes=5)
    return out


def flat_prev(price=100.0, day=D - datetime.timedelta(days=1)):
    return session([price] * 75, day=day)


class IndicatorTests(unittest.TestCase):
    def test_ema_constant(self):
        self.assertTrue(all(abs(x - 5) < 1e-9 for x in ind.ema([5] * 10, 3)))

    def test_sma_warmup_none(self):
        s = ind.sma([1, 2, 3, 4], 3)
        self.assertEqual(s[:2], [None, None])
        self.assertAlmostEqual(s[2], 2)

    def test_vwap_zero_volume(self):
        v = ind.vwap(session([(10, 11, 9, 10, 0), (10, 12, 10, 11, 0)]))
        self.assertAlmostEqual(v[0], 10)          # falls back to the typical price, no division by zero

    def test_cpr_ordering(self):
        c = ind.cpr(110, 90, 95)
        self.assertLessEqual(c["bc"], c["tc"])
        self.assertGreater(c["r1"], c["pivot"])
        self.assertLess(c["s1"], c["pivot"])

    def test_resample_15(self):
        b15 = ind.resample(session([(1, 2, 0.5, 1.5, 10), (1.5, 3, 1, 2, 10), (2, 2.5, 1.8, 2.2, 10)]), 15)
        self.assertEqual(len(b15), 1)
        self.assertEqual(b15[0][2], 3)
        self.assertEqual(b15[0][3], 0.5)
        self.assertEqual(b15[0][5], 30)

    def test_supertrend_flips(self):
        rising = session([100 + i for i in range(30)])
        falling = session([130 - 2 * i for i in range(30)], start=(11, 45))
        _, d = ind.supertrend(rising + falling)
        self.assertEqual(d[25], 1)
        self.assertEqual(d[-1], -1)


class StrategyCornerCases(unittest.TestCase):
    def day(self, bars, prev=None, nifty=None, **kw):
        prev = prev if prev is not None else flat_prev()
        n = nifty if nifty is not None else session([20000 + i for i in range(len(bars))])
        return st.Day(bars, prev_bars=prev, prev_days=[prev] * 10, nifty=n, nifty_prev_close=20000, **kw)

    def test_all_strategies_survive_empty_and_tiny_days(self):
        for bars in ([], session([100]), session([100, 101, 102])):
            d = self.day(bars, nifty=session([20000] * max(1, len(bars))))
            for name, fn in st.STRATEGIES.items():
                with self.subTest(name=name, n=len(bars)):
                    self.assertIsNone(fn(d))

    def test_all_strategies_survive_no_previous_day(self):
        d = st.Day(session([100] * 40), prev_bars=[], prev_days=[], nifty=[], nifty_prev_close=None)
        for name, fn in st.STRATEGIES.items():
            with self.subTest(name=name):
                fn(d)   # must not raise

    def test_orb_long_signal(self):
        bars = session([(100, 100.4, 99.8, 100.2, 1000)] * 3 + [(100.2, 101, 100.2, 100.9, 5000)] + [100.9] * 10)
        sig = st.orb(self.day(bars))
        self.assertIsNotNone(sig)
        self.assertEqual(sig["side"], "LONG")
        self.assertLess(sig["stop"], sig["entry"])
        self.assertGreater(sig["target"], sig["entry"])

    def test_orb_needs_clear_break(self):
        # closes exactly at the range high: not a clear 0.05% break
        bars = session([(100, 100.4, 99.8, 100.2)] * 3 + [(100.2, 100.42, 100.2, 100.4, 5000)] + [100.4] * 10)
        self.assertIsNone(st.orb(self.day(bars)))

    def test_orb_no_signal_against_nifty(self):
        bars = session([(100, 100.4, 99.8, 100.2)] * 3 + [(100.2, 101, 100.2, 100.9, 5000)] + [100.9] * 10)
        falling_nifty = session([20000 - 5 * i for i in range(len(bars))])
        self.assertIsNone(st.orb(self.day(bars, nifty=falling_nifty)))

    def test_orb_wide_range_skipped(self):
        bars = session([(100, 103, 99, 101)] * 3 + [(101, 104, 101, 103.5, 5000)] + [103.5] * 10)
        self.assertIsNone(st.orb(self.day(bars)))

    def test_no_entry_after_1445(self):
        bars = session([100] * 66 + [(100, 105, 100, 105, 99999)] + [105] * 8)
        sig = st.orb(self.day(bars))
        if sig:
            self.assertLessEqual(bars[sig["i"]][0].time(), datetime.time(14, 40))

    def test_gap_and_go_requires_gap(self):
        bars = session([(101, 101.5, 100.8, 101.2)] * 3 + [(101.2, 103, 101.2, 102.9)] + [102.9] * 10)
        self.assertIsNone(st.gap_and_go(self.day(bars)))   # 1% gap < 2% minimum

    def test_gap_fill_fade_targets_previous_close(self):
        prev = flat_prev(100)
        bars = session([(102, 102.2, 101.8, 102), (102, 102.1, 101.7, 101.8), (101.8, 102.0, 101.6, 101.7),
                        (101.7, 101.7, 101.0, 101.2)] + [101.2] * 10)
        sig = st.gap_fill_fade(self.day(bars, prev=prev))
        self.assertIsNotNone(sig)
        self.assertEqual(sig["side"], "SHORT")
        self.assertAlmostEqual(sig["target"], 100)

    def test_signal_rejects_zero_risk(self):
        self.assertIsNone(st._signal(5, "LONG", 100, 100))
        self.assertIsNone(st._signal(5, "SHORT", 100, 99))
        self.assertIsNone(st._signal(5, "LONG", 100, 99, target=99.5))   # target on the wrong side


class SimulatorCornerCases(unittest.TestCase):
    def sig(self, i=0, side="LONG", entry=100, stop=99, target=102, rule=None):
        return {"i": i, "side": side, "entry": entry, "stop": stop, "target": target, "exit_rule": rule}

    def test_stop_and_target_in_same_bar_counts_as_stop(self):
        bars = session([100, (100, 103, 98, 101)])
        px, why, _ = backtest.simulate(bars, self.sig())
        self.assertEqual((px, why), (99, "STOP"))

    def test_gap_through_stop_fills_at_open(self):
        bars = session([100, (97, 98, 96, 97)])
        px, why, _ = backtest.simulate(bars, self.sig())
        self.assertEqual((px, why), (97, "GAP_STOP"))

    def test_breakeven_after_one_r(self):
        bars = session([100, (100, 101.2, 100, 101), (101, 101, 99.5, 99.8)])
        px, why, _ = backtest.simulate(bars, self.sig())
        self.assertEqual((px, why), (100, "BREAKEVEN"))

    def test_square_off_at_1505(self):
        bars = session([100] * 72)       # last bars start at 15:05+
        px, why, j = backtest.simulate(bars, self.sig())
        self.assertEqual(why, "SQUARE_OFF")
        self.assertEqual(bars[j][0].time(), datetime.time(15, 5))

    def test_short_target(self):
        bars = session([100, (100, 100.2, 97.5, 98)])
        px, why, _ = backtest.simulate(bars, self.sig(side="SHORT", stop=101, target=98))
        self.assertEqual((px, why), (98, "TARGET"))

    def test_signal_on_last_bar_squares_off_at_its_close(self):
        bars = session([100, 100.5])
        px, why, _ = backtest.simulate(bars, self.sig(i=1))
        self.assertEqual((px, why), (100.5, "SQUARE_OFF"))

    def test_size_limits(self):
        self.assertEqual(backtest.size(100, 1, 10000, 100), 100)
        self.assertEqual(backtest.size(100, 5, 10000, 100), 20)     # ₹ risk limit binds
        self.assertEqual(backtest.size(20000, 50, 10000, 100), 0)   # one share costs more than the limit
        self.assertEqual(backtest.size(100, 0, 10000, 100), 0)      # zero risk never trades

    def test_trade_result_includes_charges(self):
        r = backtest.trade_result(self.sig(), 102, "TARGET", 10)
        self.assertAlmostEqual(r["gross"], 20)
        self.assertLess(r["net"], r["gross"])
        self.assertAlmostEqual(r["r_gross"], 2)

    def test_brokerage_cap(self):
        # ₹1,000 buy / ₹1,010 sell: brokerage 0.03% each side, STT on the sell, GST, stamp duty ≈ ₹1.07
        self.assertAlmostEqual(paper.charges(100, 101, 10, "LONG"), 1.07, places=2)
        # ₹10 lakh per side: brokerage capped at ₹20 an order (₹40, not ₹603); total ≈ ₹402.5
        self.assertAlmostEqual(paper.charges(1000, 1010, 1000, "LONG"), 402.5, delta=1)


class HistoryCleaning(unittest.TestCase):
    def test_clean_sorts_dedupes_and_drops_bad_rows(self):
        a, b = bar(9, 20, 10, 11, 9, 10), bar(9, 15, 10, 11, 9, 10)
        bad = [bar(9, 25, None, 11, 9, 10), bar(9, 30, 10, 9, 11, 10), bar(9, 35, 0, 1, 0, 1)]
        out = history._clean([a, b, a] + bad)
        self.assertEqual([r[0].time() for r in out], [datetime.time(9, 15), datetime.time(9, 20)])

    def test_by_day_drops_pre_and_post_market(self):
        rows = [bar(9, 0, 1, 1, 1, 1), bar(9, 15, 1, 1, 1, 1), bar(15, 25, 1, 1, 1, 1), bar(15, 30, 1, 1, 1, 1)]
        self.assertEqual(len(history.by_day(rows)[D]), 2)


class LongTermTests(unittest.TestCase):
    def daily(self, closes, start=datetime.date(2016, 1, 1)):
        return [(datetime.datetime.combine(start + datetime.timedelta(days=i), datetime.time(), IST),
                 c, c, c, c, 1) for i, c in enumerate(closes)]

    def test_cagr(self):
        self.assertAlmostEqual(longterm.cagr(100, 200, 1), 1.0)
        self.assertIsNone(longterm.cagr(100, 200, 0))

    def test_max_drawdown_and_recovery(self):
        closes = [100, 120, 60, 90, 130]
        dates = [D + datetime.timedelta(days=i) for i in range(5)]
        dd, a, b, rec = longterm.max_drawdown(closes, dates)
        self.assertAlmostEqual(dd, -0.5)
        self.assertEqual((a, b, rec), (dates[1], dates[2], dates[4]))

    def test_verified_corporate_action_is_adjusted(self):
        rows = self.daily([100.0] * 5 + [40.0] * 5, start=datetime.date(2026, 4, 25))
        rows[5] = (rows[5][0], 40.0, 40.0, 40.0, 40.0, 1)
        idx = self.daily([20000.0] * 10, start=datetime.date(2026, 4, 25))
        fixed, notes = longterm.fix_corporate_actions("VEDL", rows, idx)
        self.assertAlmostEqual(fixed[0][4], 40.0)
        self.assertTrue(any("verified" in n for n in notes))

    def test_unknown_big_move_is_flagged_not_adjusted(self):
        rows = self.daily([100.0] * 5 + [130.0] * 5)
        idx = self.daily([20000.0] * 10)
        fixed, notes = longterm.fix_corporate_actions("SBIN", rows, idx)
        self.assertEqual(fixed[0][4], 100.0)
        self.assertTrue(any("CHECK" in n for n in notes))

    def test_strategies_on_steady_uptrend(self):
        rows = self.daily([100 * (1.0004 ** i) for i in range(800)])
        s = longterm.strategies(rows)
        self.assertGreater(s["Buy and hold"]["final_multiple"], 1.3)
        self.assertGreater(s["Monthly SIP"]["xirr_pct"], 0)
        self.assertEqual(s["Buy and hold"]["max_drawdown_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
