import json
from pathlib import Path

import pytest

from app.p11_data_coverage_engine.engine import (
    build_coverage_matrix,
    coverage_summary,
)


def test_p13_10_data_reaches_p11_without_false_certification():
    matrix = build_coverage_matrix()
    summary = coverage_summary(matrix)

    assert summary["total_slots"] == 208
    assert summary["dataset_present"] == 42
    assert summary["missing"] == 166
    assert summary["certified"] == 0
    assert all(slot["live"] == "FORBIDDEN" for slot in matrix)
    assert all(slot["real_broker"] == "DISABLED" for slot in matrix)


def test_missing_catalog_fails_closed(monkeypatch):
    monkeypatch.delenv("P11_DATASET_CATALOG", raising=False)
    summary = coverage_summary(build_coverage_matrix())

    assert summary["total_slots"] == 208
    assert summary["dataset_present"] == 0
    assert summary["certified"] == 0


def test_tampered_catalog_is_rejected(tmp_path, monkeypatch):
    source = Path(__import__("os").environ["P11_DATASET_CATALOG"])
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["datasets"][0]["sha256"] = "0" * 64
    tampered = tmp_path / "tampered_catalog.json"
    tampered.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("P11_DATASET_CATALOG", str(tampered))

    with pytest.raises(ValueError, match="DATASET_HASH_MISMATCH"):
        build_coverage_matrix()
