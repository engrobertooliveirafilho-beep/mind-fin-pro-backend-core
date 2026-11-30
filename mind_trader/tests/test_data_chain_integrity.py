import csv
from datetime import datetime,timedelta
from contextlib import closing
import unittest
import tempfile
import pathlib
import hashlib
import sqlite3
import json

from mind_trader.app.data.data_catalog import register_dataset
from mind_trader.app.data.dataset_lineage import (
    create_dataset_lineage,
    lineage_hash
)
from mind_trader.app.data.dataset_lineage_gate import (
    require_dataset_with_lineage
)
from mind_trader.app.backtest.massive_cluster import (
    run_genome_backtest
)


class ChainTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.csv = self.root / "fixture.csv"
        self.db = self.root / "market.sqlite"
        self.catalog = self.root / "catalog.json"
        self.lineage = self.root / "lineage.json"

        from mind_trader.app.backtest.market_core import ingest_ohlcv_csv

        with self.csv.open("w",encoding="utf-8",newline="") as f:
            writer=csv.writer(f)
            writer.writerow(["ts","open","high","low","close","volume"])

            for i in range(220):
                ts=(datetime(2026,1,1)+timedelta(minutes=i)).isoformat()
                p=100+i%20
                writer.writerow([ts,p,p+2,p-2,p+1,1000])

        ingest_ohlcv_csv(self.csv,"TEST","M1",str(self.db))

        digest = hashlib.sha256(
            self.csv.read_bytes()
        ).hexdigest()

        self.ds = register_dataset(
            "TEST", "M1", digest, 220, True,
            str(self.catalog)
        )

        create_dataset_lineage(
            self.ds,
            {
                "file_path": str(self.csv),
                "file_checksum": digest,
                "db_path": str(self.db)
            },
            str(self.lineage)
        )

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self, **kwargs):
        return require_dataset_with_lineage(
            self.ds["dataset_id"],
            str(self.catalog),
            str(self.lineage),
            **kwargs
        )

    def modify_lineage(self, field, value):
        data = json.loads(self.lineage.read_text())
        data[field] = value
        data.pop("lineage_hash", None)
        data["lineage_hash"] = lineage_hash(data)
        self.lineage.write_text(json.dumps(data))

    def test_valid_chain(self):
        r = self.gate(
            expected_symbol="TEST",
            expected_timeframe="M1",
            expected_db_path=str(self.db)
        )
        self.assertTrue(r["allowed"])
        self.assertTrue(r["database_integrity_verified"])
        self.assertFalse(r["provenance_certified"])

    def test_source_tampered(self):
        self.csv.write_bytes(b"changed")
        self.assertFalse(self.gate()["allowed"])

    def test_database_tampered(self):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE ohlcv SET close=close+0.1")
        self.assertEqual(
            self.gate()["decision"],
            "BLOCK_DATABASE_TAMPERED"
        )

    def test_database_substitution(self):
        other = self.root / "other.sqlite"
        other.write_bytes(self.db.read_bytes())
        self.assertEqual(
            self.gate(expected_db_path=str(other))["decision"],
            "BLOCK_DATABASE_SUBSTITUTION"
        )

    def test_symbol_substitution(self):
        self.assertEqual(
            self.gate(expected_symbol="OTHER")["decision"],
            "BLOCK_SYMBOL_MISMATCH"
        )

    def test_timeframe_substitution(self):
        self.assertEqual(
            self.gate(expected_timeframe="H1")["decision"],
            "BLOCK_TIMEFRAME_MISMATCH"
        )

    def test_rehashed_lineage_identity(self):
        self.modify_lineage("symbol", "OTHER")
        self.assertFalse(self.gate()["allowed"])

    def test_catalog_hash_substitution(self):
        data = json.loads(self.catalog.read_text())
        data[0]["source_hash"] = "0" * 64
        self.catalog.write_text(json.dumps(data))
        self.assertFalse(self.gate()["allowed"])

    def test_missing_database_hash(self):
        self.modify_lineage("database_sha256", None)
        self.assertFalse(self.gate()["allowed"])

    def test_missing_database(self):
        self.db.unlink()
        self.assertFalse(self.gate()["allowed"])

    def test_malformed_lineage(self):
        self.lineage.write_text("{invalid")
        self.assertFalse(self.gate()["allowed"])

    def test_malformed_catalog(self):
        self.catalog.write_text("{invalid")
        self.assertFalse(self.gate()["allowed"])

    def test_cluster_wrong_symbol(self):
        r = run_genome_backtest(
            {"genome_id":"fixture", "symbol":"OTHER", "timeframe":"M1"},
            str(self.db),
            self.ds["dataset_id"],
            str(self.catalog),
            str(self.lineage)
        )
        self.assertEqual(r["status"], "BLOCKED_DATASET_LINEAGE")

    def test_cluster_wrong_database(self):
        r = run_genome_backtest(
            {"genome_id":"fixture", "symbol":"TEST", "timeframe":"M1"},
            str(self.root / "other.sqlite"),
            self.ds["dataset_id"],
            str(self.catalog),
            str(self.lineage)
        )
        self.assertEqual(r["status"], "BLOCKED_DATASET_LINEAGE")

    def test_database_handle_released(self):
        from mind_trader.app.data.dataset_lineage import database_identity

        database_identity(self.db)
        self.db.unlink()
        self.assertFalse(self.db.exists())

    def test_no_live_authority(self):
        r = self.gate()
        self.assertEqual(r["production"], "BLOCKED")
        self.assertEqual(r["edge_claim"], "NONE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
