import hashlib
import hmac
import json
import unittest
from datetime import datetime, timedelta, timezone
from app.runtime.p2342_historical_features import authenticated_features

def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

class AuthenticatedFeaturesTests(unittest.TestCase):
    def setUp(self):
        start = datetime(2026,1,1,tzinfo=timezone.utc)
        rows = []
        for i in range(300):
            t = start + timedelta(minutes=i)
            price = 100+i*.01
            rows.append(dict(open_time=t.isoformat(),close_time=(t+timedelta(minutes=1)).isoformat(),open=price,high=price+.2,low=price-.2,close=price+.01,return_next=999,trend_filter=True))
        self.payload = dict(symbol="DE40",timeframe="M1",candles=rows)
        self.cutoff = rows[-1]["close_time"]
        self.key = b"fixture-only"*4
        self.manifest = dict(key_id="fixture",symbol="DE40",timeframe="M1",as_of=self.cutoff,sha256=hashlib.sha256(canonical(self.payload)).hexdigest())
        self.signature = hmac.new(self.key,canonical(self.manifest),hashlib.sha256).hexdigest()

    def run_auth(self):
        return authenticated_features(self.payload,self.manifest,self.signature,{"fixture":self.key},"DE40","M1",self.cutoff)

    def test_authenticated_causal_features(self):
        result = self.run_auth()
        self.assertEqual(result["sha256"],self.manifest["sha256"])
        self.assertNotIn("return_next",result["dna"])
        self.assertNotIn("trend_filter",result["dna"])
        self.assertAlmostEqual(result["p2286b"]["sma_9"],sum(x["close"] for x in self.payload["candles"][-9:])/9)

    def test_tampered_candle(self):
        self.payload["candles"][-1]["close"] -= .01
        with self.assertRaisesRegex(ValueError,"DIGEST_MISMATCH"):
            self.run_auth()

    def test_invalid_signature(self):
        self.signature = "0"*64
        with self.assertRaisesRegex(ValueError,"MANIFEST_AUTH_FAILED"):
            self.run_auth()
