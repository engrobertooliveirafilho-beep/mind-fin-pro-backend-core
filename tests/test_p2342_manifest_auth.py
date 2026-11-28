import hashlib
import hmac
import json
import unittest
from app.runtime.p2342_manifest_auth import authenticate_candles

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

class ManifestAuthTests(unittest.TestCase):
    def setUp(self):
        self.key = b"test-only-key-not-for-production!" * 2
        self.keys = {"fixture": self.key}
        self.cutoff = "2026-01-01T00:01:00+00:00"
        self.payload = {"symbol":"DE40","timeframe":"M1","candles":[{"open_time":"2026-01-01T00:00:00+00:00","close_time":self.cutoff,"open":100,"high":102,"low":99,"close":101}]}
        self.manifest = {"key_id":"fixture","symbol":"DE40","timeframe":"M1","as_of":self.cutoff,"sha256":hashlib.sha256(canonical(self.payload)).hexdigest()}
        self.signature = self.sign()

    def sign(self):
        return hmac.new(self.key, canonical(self.manifest), hashlib.sha256).hexdigest()

    def verify(self):
        return authenticate_candles(self.payload,self.manifest,self.signature,self.keys,"DE40","M1",self.cutoff)

    def test_valid(self):
        self.assertEqual(self.verify()["sha256"],self.manifest["sha256"])

    def test_bad_signature(self):
        self.signature = "0"*64
        with self.assertRaisesRegex(ValueError,"MANIFEST_AUTH_FAILED"):
            self.verify()

    def test_unknown_key(self):
        self.keys = {}
        with self.assertRaisesRegex(ValueError,"UNTRUSTED_KEY"):
            self.verify()

    def test_short_key(self):
        self.keys = {"fixture":b"short"}
        with self.assertRaisesRegex(ValueError,"UNTRUSTED_KEY"):
            self.verify()

    def test_tampered_payload(self):
        self.payload["candles"][0]["close"] = 100
        with self.assertRaisesRegex(ValueError,"DIGEST_MISMATCH"):
            self.verify()

    def test_signed_wrong_identity(self):
        self.manifest["symbol"] = "EURUSD"
        self.signature = self.sign()
        with self.assertRaisesRegex(ValueError,"MANIFEST_IDENTITY_MISMATCH"):
            self.verify()

    def test_malformed_key_id(self):
        self.manifest["key_id"] = []
        with self.assertRaisesRegex(ValueError,"MANIFEST_FIELD_TYPE"):
            self.verify()

    def test_extra_field(self):
        self.manifest["extra"] = True
        with self.assertRaisesRegex(ValueError,"MANIFEST_SCHEMA"):
            self.verify()
