import unittest
from decimal import Decimal
from unittest.mock import patch
from mind_trader.app.backtest.financial_scenario import margin_scenario, rollover_scenario
from mind_trader.app.backtest.market_core import backtest_sma_cross

class MarginRolloverTests(unittest.TestCase):
    def test_forex_margin(self):
        self.assertEqual(margin_scenario(mode=0,lots=1,contract_size=100000,price=1.1,leverage=100,margin_rate=1),1000)

    def test_cfd_margin(self):
        self.assertEqual(margin_scenario(mode=4,lots=1,contract_size=1,price=5000,leverage=1,margin_rate="0.05",tick_price=1,tick_size=1),250)

    def test_triple_points(self):
        self.assertEqual(rollover_scenario(mode=1,lots=1,contract_size=100000,point="0.00001",price=1.1,swap_rate=-8,weekday=3,triple_weekday=3),-24)

    def test_interest(self):
        self.assertEqual(rollover_scenario(mode=5,lots=1,contract_size=100,point=".01",price=36,swap_rate=-10,weekday=1,triple_weekday=5,annual_days=360),-1)

    def run_market(self, margin, prices):
        bars=[dict(ts=str(i),open=p,close=p) for i,p in enumerate(prices)]
        with patch("mind_trader.app.backtest.market_core.load_ohlcv",return_value=bars):
            return backtest_sma_cross("EURUSD","M15",fast=2,slow=3,initial_capital=1000,
                contract_multiplier=100, cost_per_trade=1,
                margin_provider=lambda price,ts:margin,
                rollover_provider=lambda start,end,price:-2.0)

    def test_block(self):
        r=self.run_market(1000,[1.1]*12+[1.2]*5+[1.0]*5)
        f=r["financial_reconciliation"]
        self.assertEqual(f["final_cash"],1000)
        self.assertEqual(f["margin_events"][0]["status"],"BLOCKED")
        self.assertEqual(r["trades"],[])

    def test_closed_swap(self):
        r=self.run_market(100,[1.1]*12+[1.2]*5+[1.0]*5)
        t=r["trades"][0]
        f=r["financial_reconciliation"]
        self.assertLess(t["swap"],0)
        self.assertAlmostEqual(t["pnl"],t["gross_pnl"]-t["commission"]+t["swap"])
        self.assertAlmostEqual(f["final_cash"],1000+t["pnl"])
        self.assertEqual(f["used_margin"],0)

    def test_open_swap(self):
        r=self.run_market(100,[1.1]*12+[1.2]*5)
        f=r["financial_reconciliation"]
        self.assertTrue(f["open_position"])
        self.assertLess(f["open_swap"],0)
        self.assertEqual(f["used_margin"],100)
        self.assertAlmostEqual(f["final_cash"],999+f["open_swap"])
        self.assertAlmostEqual(f["free_margin"],f["final_equity"]-100)
        self.assertFalse(r["promotion_allowed"])
