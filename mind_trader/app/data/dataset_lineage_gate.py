import json
import sqlite3
from pathlib import Path

from mind_trader.app.data.data_catalog import (
    require_dataset_approved,
    dataset_id
)
from mind_trader.app.data.dataset_lineage import (
    verify_lineage,
    database_identity
)


def verify_semantic_content(lineage, record):
    import tempfile
    from contextlib import closing
    from mind_trader.app.data.ingestion_adapters import normalize_csv
    from mind_trader.app.backtest.market_core import read_canonical_ohlcv
    from mind_trader.app.data.dataset_lineage import file_sha256

    source = Path(lineage["source_file"]).resolve(strict=True)
    source_hash = lineage["source_hash"]

    if file_sha256(source) != source_hash:
        return False

    with tempfile.TemporaryDirectory(prefix="eldora_semantic_") as work:
        normalized = Path(work) / "normalized.csv"
        normalize_csv(source, normalized)
        expected = read_canonical_ohlcv(normalized)

    if file_sha256(source) != source_hash:
        return False

    if len(expected) != record.get("rows"):
        return False

    if len(expected) < 90 or record.get("quality_passed") is not True:
        return False

    database = Path(lineage["db_path"]).resolve(strict=True)

    with closing(sqlite3.connect(
        database.as_uri() + "?mode=ro&immutable=1",
        uri=True
    )) as conn:
        actual = conn.execute(
            """SELECT ts,open,high,low,close,volume
               FROM ohlcv WHERE symbol=? AND timeframe=?
               ORDER BY ts""",
            (record["symbol"],record["timeframe"])
        ).fetchall()

    return expected == actual


def require_dataset_with_lineage(
    dataset_id_value,
    catalog_path="mind_trader/reports/P8.61_data_catalog.json",
    lineage_path="mind_trader/reports/P8.64_dataset_lineage.json",
    *,
    expected_symbol=None,
    expected_timeframe=None,
    expected_db_path=None
):
    def block(reason):
        return {
            "allowed": False,
            "decision": reason,
            "production": "BLOCKED",
            "edge_claim": "NONE",
            "provenance_certified": False
        }

    try:
        ds = require_dataset_approved(dataset_id_value, catalog_path)

        if not ds["allowed"]:
            return block(ds["decision"])

        record = ds["dataset"]

        p = Path(lineage_path)

        if not p.is_file():
            return block("BLOCK_LINEAGE_NOT_FOUND")

        lineage = json.loads(p.read_text(encoding="utf-8"))

        if not isinstance(lineage, dict):
            return block("BLOCK_LINEAGE_INVALID")

        if lineage.get("dataset_id") != dataset_id_value:
            return block("BLOCK_LINEAGE_DATASET_MISMATCH")

        for field in ("symbol", "timeframe", "source_hash"):
            if record.get(field) != lineage.get(field):
                return block("BLOCK_CATALOG_LINEAGE_MISMATCH")

        calculated_id = dataset_id(
            record["symbol"],
            record["timeframe"],
            record["source_hash"]
        )

        if calculated_id != dataset_id_value:
            return block("BLOCK_DATASET_IDENTITY_INVALID")

        if expected_symbol is not None:
            if expected_symbol != record["symbol"]:
                return block("BLOCK_SYMBOL_MISMATCH")

        if expected_timeframe is not None:
            if expected_timeframe != record["timeframe"]:
                return block("BLOCK_TIMEFRAME_MISMATCH")

        verification = verify_lineage(lineage)

        if not verification["valid"]:
            return block("BLOCK_LINEAGE_INVALID")

        if not lineage.get("database_sha256"):
            return block("BLOCK_DATABASE_HASH_MISSING")

        identity = database_identity(lineage["db_path"])

        if identity["sha256"] != lineage["database_sha256"]:
            return block("BLOCK_DATABASE_TAMPERED")

        if expected_db_path is not None:
            if Path(expected_db_path).resolve() != Path(identity["path"]):
                return block("BLOCK_DATABASE_SUBSTITUTION")

        if not verify_semantic_content(lineage, record):
            return block("BLOCK_CSV_SQLITE_CONTENT_MISMATCH")

        if database_identity(lineage["db_path"])["sha256"] != identity["sha256"]:
            return block("BLOCK_DATABASE_CHANGED_DURING_VERIFICATION")

        return {
            "allowed": True,
            "semantic_integrity_verified": True,
            "decision": "DATASET_AND_LINEAGE_OK",
            "dataset_check": ds,
            "lineage_check": verification,
            "database_integrity_verified": True,
            "database_sha256": identity["sha256"],
            "provenance_certified": False,
            "production": "BLOCKED",
            "edge_claim": "NONE"
        }

    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        return block("BLOCK_DATA_CHAIN_VERIFICATION_ERROR")
