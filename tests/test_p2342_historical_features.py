import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from app.runtime.p2342_historical_features import verified_features

class HistoricalFeaturesTests(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.rows = []
        for i in range(300):
            t = start + timedelta(minutes=i)
            price = 100 + i * .01
            self.rows.append(dict(open_time=t.isoformat(), close_time=(t+timedelta(minutes=1)).isoformat(), open=price, high=price+.2, low=price-.2, close=price+.01))

    def run_features(self, rows, digest=None, cutoff=None):
        payload = dict(symbol="DE40", timeframe="M1", candles=rows)
        sha = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        return verified_features(payload, digest or sha, "DE40", "M1", cutoff or rows[-1]["close_time"])

    def test_features(self):
        result = self.run_features(self.rows)
        self.assertAlmostEqual(result["p2286b"]["sma_9"], sum(x["close"] for x in self.rows[-9:])/9)
        self.assertNotIn("return_next", result["dna"])
        self.assertEqual(result["dna"]["donchian_high_20"], max(x["high"] for x in self.rows[-21:-1]))

    def test_digest(self):
        with self.assertRaisesRegex(ValueError, "DIGEST_MISMATCH"):
            self.run_features(self.rows, "0"*64)

    def test_future_candle(self):
        with self.assertRaisesRegex(ValueError, "UNCLOSED_OR_INVALID_CANDLE"):
            self.run_features(self.rows, cutoff=self.rows[-2]["close_time"])

    def test_warmup(self):
        with self.assertRaisesRegex(ValueError, "INSUFFICIENT_WARMUP"):
            self.run_features(self.rows[:200])

    def test_prefix_invariance(self):
        import pandas as pd
        from app.runtime.p2342_historical_features import add_features
        frame = pd.DataFrame([dict(x, time=x["open_time"]) for x in self.rows])
        a = add_features(frame.iloc[:280])
        b = add_features(frame)
        pd.testing.assert_series_equal(a["market_physics_energy"], b["market_physics_energy"].iloc[:280])
