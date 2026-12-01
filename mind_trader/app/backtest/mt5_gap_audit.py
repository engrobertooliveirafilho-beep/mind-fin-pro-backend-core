"""Conservative M15 gap classification; never fills or drops market bars."""
from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path


def audit_m15_gaps(csv_path: str | Path) -> dict:
    rows = list(csv.DictReader(Path(csv_path).open(
        "r", encoding="utf-8-sig", newline=""
    )))
    if not rows:
        raise ValueError("EMPTY_DATASET")
    stamps = []
    for i, row in enumerate(rows, start=2):
        try:
            stamps.append(datetime.strptime(row["ts"], "%Y-%m-%d %H:%M:%S"))
        except (KeyError, ValueError) as exc:
            raise ValueError(f"INVALID_TIMESTAMP_AT_ROW_{i}") from exc
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("NON_MONOTONIC_TIMESTAMPS")

    gaps = []
    for before, after in zip(stamps, stamps[1:]):
        minutes = int((after - before).total_seconds() // 60)
        if minutes == 15:
            continue
        if minutes == 135 and before.hour == 22 and before.minute == 45 and after.hour == 1 and after.minute == 0:
            category = "RECURRING_DAILY_SESSION_BREAK_PATTERN"
            confidence = "OBSERVED_PATTERN_NOT_BROKER_CALENDAR_CERTIFIED"
        elif minutes == 3075 and before.weekday() == 4 and after.weekday() == 0:
            category = "WEEKEND_CLOSURE_PATTERN"
            confidence = "OBSERVED_PATTERN_NOT_BROKER_CALENDAR_CERTIFIED"
        elif minutes == 6030 and before.strftime("%Y-%m-%d") == "2026-04-02" and after.strftime("%Y-%m-%d") == "2026-04-07":
            category = "EASTER_HOLIDAY_WINDOW_FTMO_NOTICE_MATCH"
            confidence = "CORROBORATED_BY_FTMO_PUBLIC_TRADING_NOTICE"
        elif minutes == 4590 and before.strftime("%Y-%m-%d") == "2026-04-30" and after.strftime("%Y-%m-%d") == "2026-05-04":
            category = "MAY_DAY_AND_LATE_OPEN_FTMO_NOTICE_MATCH"
            confidence = "CORROBORATED_BY_FTMO_PUBLIC_TRADING_NOTICE"
        elif minutes == 30 and before.date() == after.date():
            category = "UNRESOLVED_INTRADAY_MISSING_BAR"
            confidence = "UNRESOLVED"
        else:
            category = "UNRESOLVED_EXTENDED_OR_SESSION_GAP"
            confidence = "UNRESOLVED"
        gaps.append({
            "previous_ts": before.strftime("%Y-%m-%d %H:%M:%S"),
            "next_ts": after.strftime("%Y-%m-%d %H:%M:%S"),
            "gap_minutes": minutes,
            "category": category,
            "confidence": confidence,
        })

    counts = Counter(g["category"] for g in gaps)
    return {
        "schema": "ELDORA_M15_GAP_AUDIT_V1",
        "rows": len(stamps),
        "first_ts": stamps[0].strftime("%Y-%m-%d %H:%M:%S"),
        "last_ts": stamps[-1].strftime("%Y-%m-%d %H:%M:%S"),
        "gaps_total": len(gaps),
        "gap_categories": dict(sorted(counts.items())),
        "gaps": gaps,
        "bars_synthesized": 0,
        "bars_dropped": 0,
        "backtest_eligible": not any(
            g["category"].startswith("UNRESOLVED") for g in gaps
        ),
    }
