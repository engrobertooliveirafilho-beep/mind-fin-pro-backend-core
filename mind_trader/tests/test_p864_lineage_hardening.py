import unittest
import tempfile
import pathlib
import hashlib

from mind_trader.app.data.dataset_lineage import (
    create_dataset_lineage,
    verify_lineage,
    lineage_hash
)

class LineageTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.source = self.root / "fixture.csv"
        self.source.write_bytes(b"fixture-data")
        self.digest = hashlib.sha256(
            self.source.read_bytes()
        ).hexdigest()

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, digest=None):
        return create_dataset_lineage(
            {
                "dataset_id":"fixture-1",
                "symbol":"TEST",
                "timeframe":"M1"
            },
            {
                "file_path":str(self.source),
                "file_checksum":(
                    self.digest if digest is None else digest
                )
            },
            str(self.root / "lineage.json")
        )

    def test_valid_source(self):
        r = verify_lineage(self.make())
        self.assertTrue(r["valid"])
        self.assertTrue(r["source_integrity_verified"])
        self.assertFalse(r["provenance_certified"])

    def test_modified_source(self):
        m = self.make()
        self.source.write_bytes(b"modified")
        self.assertEqual(
            verify_lineage(m)["decision"],
            "LINEAGE_SOURCE_TAMPERED"
        )

    def test_missing_source(self):
        m = self.make()
        self.source.unlink()
        self.assertFalse(verify_lineage(m)["valid"])

    def test_invalid_checksum(self):
        self.assertFalse(
            verify_lineage(self.make("abc"))["valid"]
        )

    def test_wrong_checksum(self):
        self.assertFalse(
            verify_lineage(self.make("0"*64))["valid"]
        )

    def test_manifest_tampered(self):
        m = self.make()
        m["symbol"] = "OTHER"
        self.assertFalse(verify_lineage(m)["valid"])

    def test_rehashed_false_source(self):
        m = self.make()
        m["source_hash"] = "0"*64
        m.pop("lineage_hash")
        m["lineage_hash"] = lineage_hash(m)
        self.assertFalse(verify_lineage(m)["valid"])

    def test_malformed_manifest(self):
        self.assertFalse(verify_lineage(None)["valid"])

    def test_no_production_authority(self):
        r = verify_lineage(self.make())
        self.assertEqual(r["production"],"BLOCKED")
        self.assertEqual(r["edge_claim"],"NONE")

    def test_missing_identity(self):
        m = self.make()
        m["dataset_id"] = None
        m.pop("lineage_hash")
        m["lineage_hash"] = lineage_hash(m)
        self.assertFalse(verify_lineage(m)["valid"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
