"""Immutable experiment protocol and promotion gates."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from typing import Any


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class ExperimentProtocol:
    protocol_id: str
    game: str
    dataset_sha256: str
    hypothesis: str
    model_name: str
    initial_train_size: int
    evaluation: str = "expanding_window_walk_forward"
    baseline: str = "matched_uniform_ticket"
    simulations: int = 1000
    seed: int = 20261212
    alpha: float = 0.05
    correction_family: str = "benjamini_hochberg"
    confirmatory_holdout: bool = False
    protocol_version: str = "1.0"

    def __post_init__(self) -> None:
        if not self.protocol_id.strip() or not self.hypothesis.strip() or not self.model_name.strip():
            raise ProtocolError("protocol_hypothesis_and_model_are_required")
        if len(self.dataset_sha256) != 64 or any(c not in "0123456789abcdef" for c in self.dataset_sha256.lower()):
            raise ProtocolError("dataset_sha256_must_be_64_hex_chars")
        if self.initial_train_size < 1:
            raise ProtocolError("initial_train_size_must_be_positive")
        if self.simulations < 100:
            raise ProtocolError("at_least_100_baseline_replicates_required")
        if not 0.0 < self.alpha < 1.0:
            raise ProtocolError("alpha_must_be_between_zero_and_one")
        if self.confirmatory_holdout:
            raise ProtocolError("confirmation_requires_separate_pre_registered_release_gate")

    def canonical_dict(self) -> dict[str, Any]:
        return asdict(self)

    def frozen_sha256(self) -> str:
        payload = json.dumps(self.canonical_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def promotion_decision(
    *,
    integrated_runtime: bool,
    oos_complete: bool,
    independent_replication: bool,
    data_provenance_complete: bool,
    multiple_testing_controlled: bool,
) -> dict[str, object]:
    """Fail-closed status; this foundation never certifies prediction edge by itself."""
    gates = {
        "data_provenance": bool(data_provenance_complete),
        "integrated_runtime": bool(integrated_runtime),
        "oos": bool(oos_complete),
        "multiplicity": bool(multiple_testing_controlled),
        "independent_replication": bool(independent_replication),
    }
    passed = all(gates.values())
    return {
        "gates": gates,
        "promotion_state": "REQUIRES_EXTERNAL_REVIEW" if passed else "BLOCKED",
        "scientific_edge_proven": False,
        "production_prediction_enabled": False,
        "note": "A software gate does not establish lottery predictability.",
    }
