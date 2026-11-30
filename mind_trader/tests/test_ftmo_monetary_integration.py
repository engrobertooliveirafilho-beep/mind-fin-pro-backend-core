import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.runtime.et621_original_ledger_verification import convert_ftmo_points_scenario
from mind_trader.app.backtest.causal_financial_authority import load_ftmo_contract_metadata
from mind_trader.app.backtest.market_core import backtest_sma_cross

SOURCE = Path(__file__).resolve().parents[2] / "reports/evidence/FTMO_MONETARY_20261130/FTMO_CONTRACT_METADATA.json"

class TestFTMOIntegration(unittest.TestCase):
    def test_original(self):
        spec = load_ftmo_contract_metadata(SOURCE, symbol="EURUSD")
        self.assertEqual(spec["trade_contract_size"], 100000)
        self.assertFalse(spec["monetary_authority_verified"])

    def test_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.json"
            p.write_bytes(SOURCE.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "AUTHORITY_HASH_MISMATCH"):
                load_ftmo_contract_metadata(p, symbol="EURUSD")

    def test_unknown_symbol(self):
        with self.assertRaisesRegex(ValueError, "FTMO_SYMBOL_NOT_FOUND"):
            load_ftmo_contract_metadata(SOURCE, symbol="INVALID_SYMBOL")

    def test_et621(self):
        raw = b"trade_id,edge_id,pnl,symbol,pnl_unit\n1,e,100,EURUSD,points\n"
        report = convert_ftmo_points_scenario(raw, hashlib.sha256(raw).hexdigest(),
            edge_id="e", symbol="EURUSD", volume_lots="0.10", metadata_path=SOURCE)
        self.assertEqual(float(report["rows"][0]["pnl"]), 10)
        self.assertFalse(report["promotion_allowed"])

    def test_market_core(self):
        prices = [1.1]*12 + [1.2]*5 + [1.0]*5
        bars = [dict(ts=str(i), open=p, close=p) for i,p in enumerate(prices)]
        with patch("mind_trader.app.backtest.market_core.load_ohlcv", return_value=bars):
            report = backtest_sma_cross("EURUSD", "M15", fast=2, slow=3,
                ftmo_metadata_path=SOURCE, ftmo_volume_lots=0.1, ftmo_commission_per_side=2)
        self.assertEqual(report["params"]["contract_multiplier"], 10000)
        self.assertEqual(report["params"]["cost_per_trade"], 2)
        self.assertFalse(report["promotion_allowed"])
        self.assertTrue(report["financial_reconciliation"]["cash_reconciled"])

if __name__ == "__main__":
    unittest.main()
