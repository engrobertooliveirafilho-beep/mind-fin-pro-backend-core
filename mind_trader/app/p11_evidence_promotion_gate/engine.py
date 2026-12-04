import json
from pathlib import Path
from datetime import datetime, UTC
from app.p11_edge_evidence_engine.engine import evaluate_edge_evidence
from app.p11_causality_evidence_firewall.engine import evaluate_causality_claim, REQUIRED_CAUSALITY_TESTS


def _blocked_edge(candidate_id, reason):
    return {
        "candidate_id": candidate_id,
        "checks": {},
        "evidence_score": 0.0,
        "paper_edge_evidence": False,
        "causality_proven": False,
        "live_allowed": False,
        "real_broker_allowed": False,
        "promotion_allowed": False,
        "status": "INSUFFICIENT_EVIDENCE",
        "reason": str(reason),
    }


def _blocked_causality(claim_id, reason):
    return {
        "claim_id": claim_id,
        "checks": {},
        "causality_score": 0.0,
        "causality_proven": False,
        "live_allowed": False,
        "real_broker_allowed": False,
        "promotion_allowed": False,
        "status": "CAUSALITY_NOT_PROVEN",
        "reason": str(reason),
    }


def evaluate_paper_promotion(candidate):
    if not isinstance(candidate, dict):
        candidate = {}

    candidate_id = candidate.get("candidate_id", "unknown")
    edge_candidate = candidate.get("edge_candidate", {})
    causality_claim = candidate.get("causality_claim", {})

    try:
        edge = evaluate_edge_evidence(edge_candidate)
    except (ValueError, TypeError, KeyError, AttributeError, ZeroDivisionError) as exc:
        edge_id = (
            edge_candidate.get("candidate_id", candidate_id)
            if isinstance(edge_candidate, dict) else candidate_id
        )
        edge = _blocked_edge(edge_id, exc)

    try:
        causality = evaluate_causality_claim(causality_claim)
    except (ValueError, TypeError, KeyError, AttributeError, ZeroDivisionError) as exc:
        claim_id = (
            causality_claim.get("claim_id", candidate_id)
            if isinstance(causality_claim, dict) else candidate_id
        )
        causality = _blocked_causality(claim_id, exc)

    # Complete diagnostic checks are not an independent promotion authority.
    diagnostic_checks_complete = (
        edge.get("paper_edge_evidence") is True
        and causality.get("causality_proven") is True
    )

    return {
        "candidate_id": candidate_id,
        "edge": edge,
        "causality": causality,
        "diagnostic_checks_complete": diagnostic_checks_complete,
        "paper_promotion_allowed": False,
        "live_promotion_allowed": False,
        "real_broker_allowed": False,
        "ftmo_real_allowed": False,
        "status": (
            "DIAGNOSTIC_ONLY_INDEPENDENT_CERTIFICATION_REQUIRED"
            if diagnostic_checks_complete
            else "PROMOTION_BLOCKED_INSUFFICIENT_EVIDENCE"
        ),
        "evaluated_at": datetime.now(UTC).isoformat(),
    }


def run():
    out = Path("reports/P11.2_EVIDENCE_PROMOTION_GATE")
    out.mkdir(parents=True, exist_ok=True)
    candidate = {
        "candidate_id": "sample",
        "edge_candidate": {
            "candidate_id": "edge_sample",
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
            "claim_id": "causal_sample",
            "tests": {test: True for test in REQUIRED_CAUSALITY_TESTS},
        },
    }
    evaluation = evaluate_paper_promotion(candidate)
    manifest = {
        "STATUS": "P11.2_EVIDENCE_PROMOTION_GATE_IMPLEMENTED",
        "SAMPLE_STATUS": evaluation["status"],
        "DIAGNOSTIC_CHECKS_COMPLETE": evaluation["diagnostic_checks_complete"],
        "PAPER_PROMOTION_ALLOWED": False,
        "LIVE_PROMOTION_ALLOWED": False,
        "REAL_BROKER_ALLOWED": False,
        "FTMO_REAL_ALLOWED": False,
        "EXPORT_READY": True,
    }
    (out / "P11.2_sample_promotion_gate.json").write_text(
        json.dumps(evaluation, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out / "P11.2_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, ensure_ascii=False))
