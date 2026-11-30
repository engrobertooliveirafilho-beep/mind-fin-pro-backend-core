import unittest

from mind_trader.app.p10_dataset_certification_runtime.engine import certify_dataset
from mind_trader.app.p10_real_dataset_registry_bridge.engine import bridge_dataset
from mind_trader.app.backtest.massive_cluster import (
    synthetic_trades_from_backtest,
    run_genome_backtest
)

def complete_audit():
    return {
        "schema_ok":True,
        "rows":220,
        "timestamp_order":True,
        "duplicate_ratio":0,
        "missing_ratio":0,
        "ohlcv_consistency":True,
        "unique_closes":60,
        "volume_validity":True
    }

class SecurityTests(unittest.TestCase):

    def test_missing_checks_rejected(self):
        r = certify_dataset({"schema_ok":True,"rows":220})
        self.assertFalse(r["quality_checks_passed"])

    def test_complete_quality_not_provenance(self):
        r = certify_dataset(complete_audit())
        self.assertTrue(r["quality_checks_passed"])
        self.assertFalse(r["certified"])

    def test_every_missing_field(self):
        for key in complete_audit():
            with self.subTest(key=key):
                audit = complete_audit()
                del audit[key]
                self.assertFalse(
                    certify_dataset(audit)["quality_checks_passed"]
                )

    def test_negative_ratio(self):
        a = complete_audit()
        a["duplicate_ratio"] = -1
        self.assertFalse(certify_dataset(a)["quality_checks_passed"])

    def test_nonfinite_ratio(self):
        a = complete_audit()
        a["missing_ratio"] = float("nan")
        self.assertFalse(certify_dataset(a)["quality_checks_passed"])

    def test_invalid_numeric_type(self):
        a = complete_audit()
        a["rows"] = "220"
        self.assertFalse(certify_dataset(a)["quality_checks_passed"])

    def test_malformed_audit(self):
        self.assertFalse(certify_dataset(None)["certified"])

    def test_bridge_blocks_declared_quality(self):
        r = bridge_dataset({
            "dataset_id":"fixture",
            "asset":"WIN",
            "timeframe":"M1",
            "source":"MT5_CSV",
            "audit":complete_audit()
        })
        self.assertFalse(r["backtest_allowed"])

    def test_missing_dataset_blocks_backtest(self):
        r = run_genome_backtest({"genome_id":"fixture"})
        self.assertEqual(r["status"],"BLOCKED_DATASET_LINEAGE")

    def test_synthetic_trade_fallback_removed(self):
        with self.assertRaises(ValueError):
            synthetic_trades_from_backtest({
                "metrics":{"trades":100,"expectancy":5}
            })

    def test_observed_trades_preserved(self):
        trades = [{"pnl":2},{"pnl":-1}]
        self.assertEqual(
            synthetic_trades_from_backtest({"trades":trades}),
            trades
        )

    def test_empty_observed_trades_preserved(self):
        self.assertEqual(
            synthetic_trades_from_backtest({"trades":[]}),
            []
        )

if __name__ == "__main__":
    unittest.main(verbosity=2)
