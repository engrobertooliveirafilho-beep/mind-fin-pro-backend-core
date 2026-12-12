"""Safe hypothesis-proposal contract for future scientific agents."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HypothesisProposal:
    proposal_id: str
    statement: str
    game: str
    model_name: str
    outcome_metric: str
    baseline: str
    test_family: str
    seed: int
    train_window: int
    data_sha256: str
    source_agent: str = "human_or_external_agent"


def validate_proposal(proposal: HypothesisProposal) -> dict[str, object]:
    """Require a falsifiable, traceable proposal; this does not run/promote it."""
    missing = [
        name for name in ("proposal_id", "statement", "game", "model_name", "outcome_metric", "baseline", "test_family", "data_sha256")
        if not str(getattr(proposal, name)).strip()
    ]
    if proposal.train_window < 1:
        missing.append("train_window")
    if not (len(proposal.data_sha256) == 64 and all(c in "0123456789abcdef" for c in proposal.data_sha256.lower())):
        missing.append("valid_sha256")
    return {
        "valid_for_protocol_review": not missing,
        "missing_or_invalid_fields": missing,
        "state": "PROPOSAL_ONLY_REQUIRES_FROZEN_PROTOCOL",
        "agent_can_promote_model": False,
        "agent_can_claim_scientific_edge": False,
    }
