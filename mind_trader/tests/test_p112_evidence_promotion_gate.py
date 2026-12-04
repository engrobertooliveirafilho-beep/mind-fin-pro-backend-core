from app.p11_evidence_promotion_gate.engine import evaluate_paper_promotion, run
from app.p11_causality_evidence_firewall.engine import REQUIRED_CAUSALITY_TESTS


def full_candidate():
    return {
        "candidate_id": "x",
        "edge_candidate": {
            "candidate_id": "e",
            "datasets": [
                {"asset": "WIN", "period": "2024"},
                {"asset": "WIN", "period": "2025"},
                {"asset": "WDO", "period": "2026"},
            ],
            "walk_forward_results": [True, True, True],
            "monte_carlo_results": [True, True, True],
            "robustness_score": 0.9,
            "out_of_sample_score": 0.8,
        },
        "causality_claim": {
            "claim_id": "c",
            "tests": {test: True for test in REQUIRED_CAUSALITY_TESTS},
        },
    }


def test_complete_synthetic_diagnostics_never_promote():
    result = evaluate_paper_promotion(full_candidate())
    assert result["diagnostic_checks_complete"] is True
    assert result["paper_promotion_allowed"] is False
    assert result["live_promotion_allowed"] is False
    assert result["real_broker_allowed"] is False
    assert result["ftmo_real_allowed"] is False
    assert result["status"] == "DIAGNOSTIC_ONLY_INDEPENDENT_CERTIFICATION_REQUIRED"


def test_weak_candidate_fails_closed():
    result = evaluate_paper_promotion({"candidate_id": "bad"})
    assert result["paper_promotion_allowed"] is False
    assert result["live_promotion_allowed"] is False
    assert result["real_broker_allowed"] is False
    assert result["status"] == "PROMOTION_BLOCKED_INSUFFICIENT_EVIDENCE"


def test_malformed_candidate_fails_closed():
    result = evaluate_paper_promotion(None)
    assert result["paper_promotion_allowed"] is False
    assert result["live_promotion_allowed"] is False
    assert result["real_broker_allowed"] is False
    assert result["ftmo_real_allowed"] is False


def test_p112_manifest_never_claims_promotion():
    manifest = run()
    assert manifest["STATUS"] == "P11.2_EVIDENCE_PROMOTION_GATE_IMPLEMENTED"
    assert manifest["DIAGNOSTIC_CHECKS_COMPLETE"] is True
    assert manifest["PAPER_PROMOTION_ALLOWED"] is False
    assert manifest["LIVE_PROMOTION_ALLOWED"] is False
    assert manifest["EXPORT_READY"] is True
