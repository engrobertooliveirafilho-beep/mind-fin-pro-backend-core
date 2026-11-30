import unittest
from decimal import Decimal
from mind_trader.app.backtest.financial_scenario import ftmo_margin_native, ftmo_margin_usd

class FTMOMargin(unittest.TestCase):
    def test_crypto(self):
        self.assertEqual(ftmo_margin_native(mode=4,lots=".01",contract_size=100000,price=".148",leverage=100,initial_rate=30),Decimal("44.4"))
    def test_metal(self):
        self.assertEqual(ftmo_margin_native(mode=4,lots=".01",contract_size=100,price=3600,leverage=100,initial_rate=2),Decimal("72"))
    def test_forex(self):
        self.assertEqual(ftmo_margin_native(mode=0,lots=".01",contract_size=100000,price=1,leverage=100,initial_rate=1),Decimal("10"))
    def test_invalid_rate(self):
        with self.assertRaises(ValueError):
            ftmo_margin_native(mode=4,lots=1,contract_size=1,price=1,leverage=100,initial_rate=0)
    def test_usd(self):
        self.assertEqual(ftmo_margin_usd(currency="USD",quote=None,epoch=100,mode=4,lots=1,contract_size=1,price=100,leverage=100,initial_rate=2),Decimal("2"))
