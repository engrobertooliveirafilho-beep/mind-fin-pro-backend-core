import unittest
from pathlib import Path
from decimal import Decimal
from mind_trader.app.backtest.financial_scenario import trade_scenario

SOURCE = Path(__file__).resolve().parents[2] / "reports/evidence/FTMO_MONETARY_20261130/FTMO_CONTRACT_METADATA.json"

class FinancialScenarioTests(unittest.TestCase):
    def run_trade(self, **changes):
        args = dict(symbol="EURUSD", side="BUY", lots="0.1", entry="1.1",
                    exit="1.11", commission_per_lot_side_usd="3",
                    margin_required_usd="100", swap_cash_usd="-2", epoch=1000)
        args.update(changes)
        return trade_scenario(SOURCE, **args)

    def test_forex_net(self):
        r = self.run_trade()
        self.assertEqual(Decimal(r["net_usd"]), Decimal("97.4"))
        self.assertFalse(r["monetary_authority_verified"])

    def test_short(self):
        self.assertEqual(Decimal(self.run_trade(side="SELL")["gross_usd"]), Decimal("-100"))

    def test_cfd(self):
        r = self.run_trade(symbol="US500.cash", lots="1", entry="5000", exit="5010")
        self.assertEqual(Decimal(r["gross_usd"]), Decimal("10"))

    def test_inverse_fx(self):
        r = self.run_trade(symbol="USDJPY", entry="150", exit="151",
                           fx_quote=dict(pair="USDJPY", bid="149", ask="150", epoch=999))
        self.assertEqual(Decimal(r["gross_usd"]), Decimal("10000")/Decimal("150"))

    def test_future_fx(self):
        with self.assertRaises(ValueError):
            self.run_trade(symbol="USDJPY", fx_quote=dict(pair="USDJPY",bid=149,ask=150,epoch=1001))

    def test_missing_fx(self):
        with self.assertRaises(ValueError):
            self.run_trade(symbol="USDJPY")

    def test_zero_margin(self):
        with self.assertRaises(ValueError):
            self.run_trade(margin_required_usd=0)

    def test_invalid_volume(self):
        with self.assertRaises(ValueError):
            self.run_trade(lots="0.015")

    def test_negative_commission(self):
        with self.assertRaises(ValueError):
            self.run_trade(commission_per_lot_side_usd=-1)
