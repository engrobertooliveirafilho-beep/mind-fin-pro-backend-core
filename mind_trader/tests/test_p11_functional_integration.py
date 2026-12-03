import os
import json
import tempfile
import pathlib
import unittest
from unittest.mock import patch

from app.p11_data_coverage_engine.engine import (
    build_coverage_matrix, coverage_summary
)
from app.p11_multi_market_research_grid.engine import (
    build_grid, summarize
)
from app.p11_global_research_certification.engine import certify
from app.p11_evidence_promotion_gate.engine import evaluate_paper_promotion
from app.p11_causality_evidence_firewall.engine import REQUIRED_CAUSALITY_TESTS
from app.backtest import market_core

class FunctionalIntegration(unittest.TestCase):

    @unittest.skipUnless(
        os.environ.get("P11_DATASET_CATALOG"),
        "Requires audited local catalog"
    )
    def test_real_catalog_coverage(self):
        catalog = json.loads(
            pathlib.Path(os.environ["P11_DATASET_CATALOG"]).read_text(
                encoding="utf-8"
            )
        )
        expected_present = len({
            (item["symbol"], item["timeframe"])
            for item in catalog.get("datasets", [])
            if item.get("structural_pass") is True
        })
        s = coverage_summary(build_coverage_matrix())
        self.assertEqual(s["total_slots"],208)
        self.assertEqual(s["dataset_present"],expected_present)
        self.assertEqual(s["certified"],0)

    def test_missing_catalog_fail_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            s = coverage_summary(build_coverage_matrix())
            self.assertEqual(s["dataset_present"],0)
            self.assertEqual(s["certified"],0)

    @unittest.skipUnless(
        os.environ.get("P11_DATASET_CATALOG"),
        "Requires audited local catalog"
    )
    def test_tampered_catalog_rejected(self):
        original = pathlib.Path(os.environ["P11_DATASET_CATALOG"])
        payload = json.loads(original.read_text(encoding="utf-8"))
        payload["datasets"][0]["sha256"] = "0"*64

        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)/"catalog.json"
            p.write_text(json.dumps(payload))
            with patch.dict(os.environ, {"P11_DATASET_CATALOG":str(p)}):
                with self.assertRaises(ValueError):
                    build_coverage_matrix()

    def test_grid_remains_blocked(self):
        s = summarize(build_grid())
        self.assertEqual(s["total_jobs"],624)
        self.assertEqual(s["queued"],0)
        self.assertEqual(s["blocked_missing_certified_data"],624)

    def test_false_certification_blocked(self):
        s = certify()["P11_STATE_SNAPSHOT"]
        self.assertEqual(s["STATUS"],"P11_CERTIFICATION_BLOCKED")
        self.assertEqual(s["MODULES_CERTIFIED"],[])
        self.assertEqual(s["LIVE"],"FORBIDDEN")

    def test_synthetic_promotion_blocked(self):
        c = {
            "edge_candidate":{
                "datasets":[
                    {"asset":"WIN","period":"2024"},
                    {"asset":"WIN","period":"2025"},
                    {"asset":"WDO","period":"2026"}
                ],
                "walk_forward_results":[True]*3,
                "monte_carlo_results":[True]*3,
                "robustness_score":0.9,
                "out_of_sample_score":0.8
            },
            "causality_claim":{
                "tests":{t:True for t in REQUIRED_CAUSALITY_TESTS}
            }
        }
        r = evaluate_paper_promotion(c)
        self.assertFalse(r["paper_promotion_allowed"])
        self.assertFalse(r["live_promotion_allowed"])

    def test_floating_drawdown(self):
        r = market_core.metrics([1000,1100,1000],[])
        self.assertEqual(r["max_drawdown"],100)

    def test_closed_trade_drawdown(self):
        r = market_core.metrics(
            [1000,1100,950],
            [{"pnl":-50}]
        )
        self.assertEqual(r["max_drawdown"],150)

    def test_empty_equity(self):
        self.assertEqual(
            market_core.metrics([],[])["max_drawdown"],0
        )

    def test_walk_forward_isolation(self):
        rows = [
            {
                "ts":f"{i:04d}",
                "open":100,
                "high":101,
                "low":99,
                "close":100,
                "volume":1
            }
            for i in range(120)
        ]

        paths = []

        def fake_backtest(*args, **kwargs):
            p = kwargs["db_path"]
            paths.append(p)
            self.assertTrue(pathlib.Path(p).exists())
            return {"metrics":{"trades":0}}

        with patch.object(market_core,"load_ohlcv",return_value=rows):
            with patch.object(market_core,"backtest_sma_cross",side_effect=fake_backtest):
                market_core.walk_forward("EURUSD","M5")
                market_core.walk_forward("EURUSD","M5")

        self.assertEqual(len(paths),6)
        self.assertEqual(len(set(paths)),6)
        self.assertTrue(all(not pathlib.Path(p).exists() for p in paths))

if __name__ == "__main__":
    unittest.main(verbosity=2)
