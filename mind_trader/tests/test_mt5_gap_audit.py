import csv

import pytest

from mind_trader.app.backtest.mt5_gap_audit import audit_m15_gaps


def make_csv(path, stamps):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ts", "open", "high", "low", "close", "volume"])
        for i, stamp in enumerate(stamps):
            writer.writerow([stamp, 100+i, 101+i, 99+i, 100.5+i, 10])


def test_recurring_daily_break_and_weekend_are_classified_without_filling(tmp_path):
    p = tmp_path / "bars.csv"
    make_csv(p, [
        "2026-03-30 22:45:00",
        "2026-03-31 01:00:00",
        "2026-03-31 01:15:00",
        "2026-04-03 21:45:00",
        "2026-04-06 01:00:00",
    ])
    result = audit_m15_gaps(p)
    assert result["gap_categories"]["RECURRING_DAILY_SESSION_BREAK_PATTERN"] == 1
    assert result["gap_categories"]["WEEKEND_CLOSURE_PATTERN"] == 1
    assert result["bars_synthesized"] == 0
    assert result["bars_dropped"] == 0


def test_intraday_gap_remains_unresolved_and_blocks_backtest(tmp_path):
    p = tmp_path / "bars.csv"
    make_csv(p, ["2026-06-15 12:00:00", "2026-06-15 12:30:00"])
    result = audit_m15_gaps(p)
    assert result["gap_categories"]["UNRESOLVED_INTRADAY_MISSING_BAR"] == 1
    assert result["backtest_eligible"] is False


def test_non_monotonic_timestamps_fail_closed(tmp_path):
    p = tmp_path / "bars.csv"
    make_csv(p, ["2026-06-15 12:30:00", "2026-06-15 12:00:00"])
    with pytest.raises(ValueError, match="NON_MONOTONIC_TIMESTAMPS"):
        audit_m15_gaps(p)


def test_easter_holiday_window_matches_official_ftmo_event(tmp_path):
    p = tmp_path / "bars.csv"
    make_csv(p, ["2026-04-02 22:45:00", "2026-04-07 03:15:00"])
    result = audit_m15_gaps(p)
    assert result["gap_categories"]["EASTER_HOLIDAY_WINDOW_FTMO_NOTICE_MATCH"] == 1
    assert result["backtest_eligible"] is True

def test_may_day_closure_and_late_open_match_ftmo_notice(tmp_path):
    p = tmp_path / "bars.csv"
    make_csv(p, ["2026-04-30 22:45:00", "2026-05-04 03:15:00"])
    result = audit_m15_gaps(p)
    assert result["gap_categories"]["MAY_DAY_AND_LATE_OPEN_FTMO_NOTICE_MATCH"] == 1
    assert result["backtest_eligible"] is True


def test_unexplained_three_hour_gap_remains_blocked(tmp_path):
    p = tmp_path / "bars.csv"
    make_csv(p, ["2026-03-31 22:45:00", "2026-04-01 01:45:00"])
    result = audit_m15_gaps(p)
    assert result["gap_categories"]["UNRESOLVED_EXTENDED_OR_SESSION_GAP"] == 1
    assert result["backtest_eligible"] is False
