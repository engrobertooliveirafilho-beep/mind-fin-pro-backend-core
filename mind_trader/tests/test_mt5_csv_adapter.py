import csv
import hashlib
import sqlite3

import pytest

from mind_trader.app.backtest.mt5_csv_adapter import (
    normalize_mt5_csv,
    ingest_mt5_csv,
)


def write_source(path, rows, header=None):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header or [
            "time", "open", "high", "low", "close",
            "tick_volume", "spread", "real_volume",
        ])
        writer.writerows(rows)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample_rows():
    return [
        ["2026-01-05 10:00:00", 100, 102, 99, 101, 12, 3, 0],
        ["2026-01-05 10:15:00", 101, 103, 100, 102, 15, 3, 0],
    ]


def test_native_mt5_schema_normalizes_to_market_core(tmp_path):
    source, output = tmp_path / "mt5.csv", tmp_path / "canonical.csv"
    write_source(source, sample_rows())
    result = normalize_mt5_csv(
        source, output, expected_source_sha256=digest(source)
    )
    with output.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    assert reader.fieldnames == ["ts", "open", "high", "low", "close", "volume"]
    assert len(rows) == 2
    assert rows[0]["ts"] == "2026-01-05 10:00:00"
    assert rows[0]["volume"] == "12"
    assert result["synthetic_bars_added"] == 0
    assert result["irregular_interval_count"] == 0


def test_irregular_gaps_are_reported_not_filled(tmp_path):
    source, output = tmp_path / "mt5.csv", tmp_path / "canonical.csv"
    rows = sample_rows()
    rows[1][0] = "2026-01-05 10:45:00"
    write_source(source, rows)
    result = normalize_mt5_csv(
        source, output, expected_source_sha256=digest(source)
    )
    assert result["irregular_interval_count"] == 1
    assert result["irregular_interval_seconds"] == [2700]
    assert result["rows"] == 2
    assert result["synthetic_bars_added"] == 0


def test_source_hash_mismatch_fails_closed(tmp_path):
    source, output = tmp_path / "mt5.csv", tmp_path / "canonical.csv"
    write_source(source, sample_rows())
    with pytest.raises(ValueError, match="SOURCE_SHA256_MISMATCH"):
        normalize_mt5_csv(source, output, expected_source_sha256="0" * 64)


@pytest.mark.parametrize("rows,error", [
    ([["2026-01-05 10:00:00", 100, 99, 98, 101, 12, 3, 0]],
     "INVALID_OHLC_RELATION"),
    ([["2026-01-05 10:00:00", 100, 102, 99, 101, -1, 3, 0]],
     "NEGATIVE_TICK_VOLUME"),
    ([
        ["2026-01-05 10:15:00", 100, 102, 99, 101, 12, 3, 0],
        ["2026-01-05 10:00:00", 101, 103, 100, 102, 15, 3, 0],
    ], "NON_MONOTONIC_TIMESTAMP"),
])
def test_invalid_market_data_rejected(tmp_path, rows, error):
    source, output = tmp_path / "mt5.csv", tmp_path / "canonical.csv"
    write_source(source, rows)
    with pytest.raises(ValueError, match=error):
        normalize_mt5_csv(
            source, output, expected_source_sha256=digest(source)
        )


def test_adapter_ingests_using_existing_market_core(tmp_path):
    source = tmp_path / "mt5.csv"
    normalized = tmp_path / "normalized.csv"
    database = tmp_path / "market.sqlite"
    write_source(source, sample_rows())
    result = ingest_mt5_csv(
        source,
        normalized,
        expected_source_sha256=digest(source),
        db_path=database,
    )
    assert result["market_core_ingestion"]["ingested_rows_seen"] == 2
    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT ts, volume FROM ohlcv WHERE symbol='GER40' AND timeframe='M15' ORDER BY ts"
        ).fetchall()
    assert rows == [
        ("2026-01-05 10:00:00", 12.0),
        ("2026-01-05 10:15:00", 15.0),
    ]


def test_all_97_raw_mt5_files_normalize_without_synthetic_bars(tmp_path):
    from pathlib import Path
    from mind_trader.app.backtest.mt5_csv_adapter import TIMEFRAME_SECONDS
    raw_dir=Path(__file__).resolve().parents[1]/"data"/"raw"/"mt5"
    files=sorted(raw_dir.glob("MT5_*_raw.csv"))
    assert len(files)==97
    seen=set()
    for source in files:
        _,symbol,timeframe,_=source.stem.split("_")
        assert (symbol,timeframe) not in seen
        seen.add((symbol,timeframe))
        output=tmp_path/f"{symbol}_{timeframe}.csv"
        source_hash=digest(source)
        result=normalize_mt5_csv(source,output,expected_source_sha256=source_hash,
            symbol=symbol,timeframe=timeframe,expected_interval_seconds=TIMEFRAME_SECONDS[timeframe])
        assert result["rows"]>=500
        assert result["source_sha256"]==source_hash
        assert result["synthetic_bars_added"]==0 and result["source_mutated"] is False
        with output.open(newline="",encoding="utf-8") as handle:
            reader=csv.DictReader(handle)
            assert reader.fieldnames==["ts","open","high","low","close","volume"]
            assert sum(1 for _ in reader)==result["rows"]


def test_actual_ger40_m15_hash_market_core_ingestion_and_gap_gate(tmp_path):
    from pathlib import Path
    import sqlite3
    from mind_trader.app.backtest.mt5_gap_audit import audit_m15_gaps
    root=Path(__file__).resolve().parents[1]
    source=root/"data"/"raw"/"mt5"/"MT5_GER40_M15_raw.csv"
    normalized=tmp_path/"GER40_M15_normalized.csv"
    database=tmp_path/"market.sqlite"
    expected="ea117d0e564c806c3bbbcb1519d899a63644a113bd840c29ffbc4c241075188c"
    result=ingest_mt5_csv(source,normalized,expected_source_sha256=expected,
        db_path=database,symbol="GER40",timeframe="M15")
    manifest=result["manifest"]
    assert manifest["rows"]==5000
    assert manifest["normalized_sha256"]=="27cb7a5a0ee1afb372bc9546f213cce55f3902895976c00bd9f6366b330b34b5"
    assert manifest["synthetic_bars_added"]==0 and manifest["source_mutated"] is False
    assert result["market_core_ingestion"]["semantic_integrity_verified"] is True
    with sqlite3.connect(database) as con:
        assert con.execute("SELECT COUNT(*) FROM ohlcv WHERE symbol='GER40' AND timeframe='M15'").fetchone()[0]==5000
        assert con.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    replay=ingest_mt5_csv(source,normalized,expected_source_sha256=expected,
        db_path=database,symbol="GER40",timeframe="M15")
    assert replay["market_core_ingestion"]["ingested_rows_seen"]==5000
    with sqlite3.connect(database) as con:
        assert con.execute("SELECT COUNT(*) FROM ohlcv WHERE symbol='GER40' AND timeframe='M15'").fetchone()[0]==5000
    gaps=audit_m15_gaps(normalized)
    assert gaps["gaps_total"]==58
    assert gaps["gap_categories"]["UNRESOLVED_INTRADAY_MISSING_BAR"]==1
    assert gaps["gap_categories"]["UNRESOLVED_EXTENDED_OR_SESSION_GAP"]==1
    assert gaps["backtest_eligible"] is False
