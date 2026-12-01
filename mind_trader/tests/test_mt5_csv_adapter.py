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
