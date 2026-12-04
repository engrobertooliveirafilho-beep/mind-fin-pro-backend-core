from pathlib import Path
from app.p11_global_research_certification.engine import certify


def test_p117_certification_fails_closed_without_trusted_provenance():
    snapshot = certify()["P11_STATE_SNAPSHOT"]
    assert snapshot["STATUS"] == "P11_CERTIFICATION_BLOCKED"
    assert snapshot["CERTIFIED_DATA_SLOTS"] == 0
    assert snapshot["MODULES_CERTIFIED"] == []
    assert "TRUSTED_PROVENANCE_NOT_INTEGRATED" in snapshot["BLOCKERS"]
    assert snapshot["LIVE"] == "FORBIDDEN"
    assert snapshot["REAL_BROKER"] == "DISABLED"
    assert snapshot["EDGE"] == "NOT_PROVEN"
    assert snapshot["EXPORT_READY"] is True


def test_p117_reports_written():
    certify()
    assert Path("reports/P11.7_GLOBAL_RESEARCH_CERTIFICATION/P11_STATE_SNAPSHOT.json").exists()
    assert Path("reports/P11.7_GLOBAL_RESEARCH_CERTIFICATION/P11.7_manifest.json").exists()


def test_p117_next_phase():
    snapshot = certify()["P11_STATE_SNAPSHOT"]
    assert snapshot["NEXT_PHASE"] == "P11_TRUSTED_PROVENANCE_INTEGRATION"
