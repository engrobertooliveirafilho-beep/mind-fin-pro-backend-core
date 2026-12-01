"""Auditable adapter for native MetaTrader 5 OHLCV CSV exports.

The source file is never modified. Normalization is explicit and records both
source and normalized SHA-256 identities. Irregular intervals are reported,
not silently filled or discarded.
"""
from __future__ import annotations

import csv
import hashlib
import math
import os
import tempfile
from datetime import datetime
from pathlib import Path

SOURCE_FIELDS = ("time", "open", "high", "low", "close", "tick_volume")
CANONICAL_FIELDS = ("ts", "open", "high", "low", "close", "volume")
EXPECTED_INTERVAL_SECONDS = 900
TIMEFRAME_SECONDS = {
    "M1": 60, "M2": 120, "M5": 300, "M15": 900,
    "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400,
}


def _finite_number(value: str, field: str, line: int) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"INVALID_{field.upper()}_AT_LINE_{line}") from exc
    if not math.isfinite(number):
        raise ValueError(f"NONFINITE_{field.upper()}_AT_LINE_{line}")
    return number


def normalize_mt5_csv(
    source_path: str | Path,
    output_path: str | Path,
    *,
    expected_source_sha256: str,
    expected_interval_seconds: int | None = None,
    symbol: str = "GER40",
    timeframe: str = "M15",
) -> dict:
    """Normalize native MT5 time/tick_volume to Market Core ts/volume.

    expected_source_sha256 is mandatory. Timestamps must be strictly
    increasing; gaps are preserved and reported. No synthetic bars are added.
    """
    source = Path(source_path).resolve(strict=True)
    output = Path(output_path).resolve()
    if source == output:
        raise ValueError("SOURCE_AND_OUTPUT_MUST_DIFFER")
    if not isinstance(expected_source_sha256, str) or len(expected_source_sha256) != 64:
        raise ValueError("INVALID_EXPECTED_SOURCE_SHA256")
    actual_source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    if actual_source_sha256 != expected_source_sha256.lower():
        raise ValueError("SOURCE_SHA256_MISMATCH")
    timeframe = timeframe.upper()
    if expected_interval_seconds is None:
        expected_interval_seconds = TIMEFRAME_SECONDS.get(timeframe)
    if type(expected_interval_seconds) is not int or expected_interval_seconds <= 0:
        raise ValueError("INVALID_EXPECTED_INTERVAL")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("INVALID_SYMBOL")

    rows, timestamps, irregular_intervals = [], [], []
    previous_dt, seen = None, set()

    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(SOURCE_FIELDS).issubset(reader.fieldnames or []):
            raise ValueError("INVALID_MT5_CSV_SCHEMA")

        for line, item in enumerate(reader, start=2):
            stamp = (item.get("time") or "").strip()
            try:
                current_dt = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S")
            except ValueError as exc:
                raise ValueError(f"INVALID_TIMESTAMP_AT_LINE_{line}") from exc
            if stamp in seen:
                raise ValueError(f"DUPLICATE_TIMESTAMP_AT_LINE_{line}")
            if previous_dt is not None and current_dt <= previous_dt:
                raise ValueError(f"NON_MONOTONIC_TIMESTAMP_AT_LINE_{line}")

            values = {
                key: _finite_number(item.get(key, ""), key, line)
                for key in ("open", "high", "low", "close", "tick_volume")
            }
            o, h, low, close, volume = (
                values["open"], values["high"], values["low"],
                values["close"], values["tick_volume"]
            )
            if h < max(o, close) or low > min(o, close) or h < low:
                raise ValueError(f"INVALID_OHLC_RELATION_AT_LINE_{line}")
            if volume < 0:
                raise ValueError(f"NEGATIVE_TICK_VOLUME_AT_LINE_{line}")
            if not volume.is_integer():
                raise ValueError(f"NONINTEGER_TICK_VOLUME_AT_LINE_{line}")

            if previous_dt is not None:
                delta = int((current_dt - previous_dt).total_seconds())
                if delta != expected_interval_seconds:
                    irregular_intervals.append({
                        "previous_ts": timestamps[-1],
                        "current_ts": stamp,
                        "delta_seconds": delta,
                    })

            rows.append((stamp, o, h, low, close, int(volume)))
            timestamps.append(stamp)
            seen.add(stamp)
            previous_dt = current_dt

    if not rows:
        raise ValueError("EMPTY_MT5_DATASET")

    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=output.name + ".", suffix=".tmp", dir=output.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(CANONICAL_FIELDS)
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, output)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise

    normalized_sha256 = hashlib.sha256(output.read_bytes()).hexdigest()
    deltas = [x["delta_seconds"] for x in irregular_intervals]
    return {
        "schema": "ELDORA_MT5_CANONICAL_ADAPTER_V1",
        "source_path": str(source),
        "source_sha256": actual_source_sha256,
        "normalized_path": str(output),
        "normalized_sha256": normalized_sha256,
        "symbol": symbol.upper(),
        "timeframe": timeframe,
        "rows": len(rows),
        "first_ts": timestamps[0],
        "last_ts": timestamps[-1],
        "expected_interval_seconds": expected_interval_seconds,
        "irregular_interval_count": len(irregular_intervals),
        "irregular_interval_seconds": sorted(set(deltas)),
        "irregular_intervals": irregular_intervals,
        "synthetic_bars_added": 0,
        "source_mutated": False,
        "market_core_schema_compatible": True,
    }


def ingest_mt5_csv(
    source_path: str | Path,
    normalized_path: str | Path,
    *,
    expected_source_sha256: str,
    db_path: str | Path,
    symbol: str = "GER40",
    timeframe: str = "M15",
    expected_interval_seconds: int | None = None,
) -> dict:
    """Normalize then ingest through the existing Market Core API."""
    manifest = normalize_mt5_csv(
        source_path,
        normalized_path,
        expected_source_sha256=expected_source_sha256,
        expected_interval_seconds=expected_interval_seconds,
        symbol=symbol,
        timeframe=timeframe,
    )
    from .market_core import ingest_ohlcv_csv

    result = ingest_ohlcv_csv(
        normalized_path, symbol.upper(), timeframe.upper(), str(db_path)
    )
    if result.get("ingested_rows_seen") != manifest["rows"]:
        raise RuntimeError("MARKET_CORE_ROW_COUNT_MISMATCH")
    return {"manifest": manifest, "market_core_ingestion": result}
