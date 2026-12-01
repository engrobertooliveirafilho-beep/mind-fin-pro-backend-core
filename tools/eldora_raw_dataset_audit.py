from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

SUPPORTED_P2377 = {"M1", "M5", "M15", "M30", "H1", "H4", "D1"}
NAME_RE = re.compile(r"^MT5_(?P<symbol>[A-Za-z0-9_.#+-]+)_(?P<timeframe>M\\d+|H\\d+|D1)_raw\\.csv$", re.I)
REQUIRED = {"time", "open", "high", "low", "close"}


def _delimiter(path: Path) -> str:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(4096)
    return ";" if sample.splitlines() and sample.splitlines()[0].count(";") > sample.splitlines()[0].count(",") else ","


def audit_dataset(path: Path) -> dict:
    match = NAME_RE.match(path.name)
    if not match:
        raise ValueError(f"Unexpected MT5 dataset filename: {path.name}")
    symbol = match.group("symbol").upper()
    timeframe = match.group("timeframe").upper()
    digest = hashlib.sha256()
    with path.open("rb") as raw:
        for chunk in iter(lambda: raw.read(1024 * 1024), b""):
            digest.update(chunk)

    errors = []
    rows = 0
    duplicates = 0
    non_monotonic = 0
    previous_time = None
    delimiter = _delimiter(path)
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=delimiter)
        columns = {str(c or "").strip().lower() for c in (reader.fieldnames or [])}
        missing = sorted(REQUIRED - columns)
        if missing:
            errors.append("MISSING_COLUMNS:" + ",".join(missing))
        seen_times = set()
        for row in reader:
            rows += 1
            stamp = str(row.get("time", "")).strip()
            if not stamp:
                errors.append("EMPTY_TIMESTAMP")
            else:
                if stamp in seen_times:
                    duplicates += 1
                seen_times.add(stamp)
                if previous_time is not None and stamp < previous_time:
                    non_monotonic += 1
                previous_time = stamp
            values = {}
            for field in ("open", "high", "low", "close"):
                try:
                    value = float(str(row.get(field, "")).replace(",", ".").strip())
                    if not math.isfinite(value):
                        raise ValueError
                    values[field] = value
                except (TypeError, ValueError):
                    errors.append("INVALID_OHLC:" + field)
                    values = {}
                    break
            if values:
                if values["high"] < max(values["open"], values["close"], values["low"]):
                    errors.append("INVALID_HIGH_LOW_RELATION")
                if values["low"] > min(values["open"], values["close"], values["high"]):
                    errors.append("INVALID_HIGH_LOW_RELATION")

    if rows == 0:
        errors.append("EMPTY_DATASET")
    if duplicates:
        errors.append(f"DUPLICATE_TIMESTAMPS:{duplicates}")
    if non_monotonic:
        errors.append(f"NON_MONOTONIC_TIMESTAMPS:{non_monotonic}")
    return {
        "file": path.name,
        "symbol": symbol,
        "timeframe": timeframe,
        "rows": rows,
        "bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
        "p2377_timeframe_supported": timeframe in SUPPORTED_P2377,
        "schema_and_ohlc_valid": not errors,
        "errors": sorted(set(errors)),
    }


def build_report(data_dir: Path) -> dict:
    files = sorted(data_dir.glob("MT5_*_raw.csv"))
    results = [audit_dataset(path) for path in files]
    by_symbol = Counter(x["symbol"] for x in results)
    by_timeframe = Counter(x["timeframe"] for x in results)
    return {
        "mission": "ELDORA_RAW_MT5_DATASET_AUDIT",
        "mode": "PAPER_ONLY",
        "real_orders": "FORBIDDEN",
        "dataset_root": str(data_dir),
        "files_total": len(results),
        "files_valid": sum(x["schema_and_ohlc_valid"] for x in results),
        "files_rejected": sum(not x["schema_and_ohlc_valid"] for x in results),
        "symbols_total": len(by_symbol),
        "symbols": dict(sorted(by_symbol.items())),
        "timeframes": dict(sorted(by_timeframe.items())),
        "p2377_compatible_files": sum(x["p2377_timeframe_supported"] for x in results),
        "p2377_incompatible_files": sum(not x["p2377_timeframe_supported"] for x in results),
        "total_rows": sum(x["rows"] for x in results),
        "total_bytes": sum(x["bytes"] for x in results),
        "results": results,
        "certification": "DATA_INTEGRITY_AUDIT_ONLY_NOT_STRATEGY_OR_EDGE_CERTIFICATION",
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    data_dir = root / "mind_trader" / "data" / "raw" / "mt5"
    out_dir = root / "artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = build_report(data_dir)
    target = out_dir / "eldora_raw_mt5_dataset_audit.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2, ensure_ascii=False))
    print(f"REPORT={target}")
    return 0 if report["files_total"] > 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
