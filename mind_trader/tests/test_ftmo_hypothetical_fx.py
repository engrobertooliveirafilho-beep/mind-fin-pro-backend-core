import csv
import unittest
from decimal import Decimal
from pathlib import Path
from mind_trader.app.backtest.financial_scenario import ftmo_hypothetical_profit_usd
from mind_trader.app.backtest.causal_financial_authority import sealed_bytes
import io

class HypotheticalFX(unittest.TestCase):
    def test_native_reference(self):
        root=Path(__file__).resolve().parents[2]/"reports/evidence/FTMO_MONETARY_20261130"
        raw=sealed_bytes(root/"FTMO_MQL5_RATES.csv","424ea1dbe70f1fc74e386d707581d8db865fb9b7161c30f1529c722461421071")
        rows=[r for r in csv.DictReader(io.StringIO(raw.decode("ascii"))) if r["symbol"] in ("USDCAD","USDCHF","USDJPY")]
        self.assertEqual(len(rows),54)
        for r in rows:
            with self.subTest(symbol=r["symbol"],side=r["side"],volume=r["volume"],exit=r["exit"]):
                actual=ftmo_hypothetical_profit_usd(symbol=r["symbol"],side=r["side"].removeprefix("ORDER_TYPE_"),lots=r["volume"],contract_size=100000,entry=r["entry"],exit=r["exit"])
                self.assertLessEqual(abs(actual-Decimal(r["profit"])),Decimal("0.005001"))
    def test_unsupported(self):
        with self.assertRaises(ValueError):
            ftmo_hypothetical_profit_usd(symbol="EURJPY",side="BUY",lots=1,contract_size=100000,entry=1,exit=2)
