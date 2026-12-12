"""Explicitly disabled quantum optimization extension point.

No simulator or QPU is wired into this foundation. Quantum execution is not a
lottery prediction method; future adapters may only optimize a declared ticket
coverage/diversity objective and must be benchmarked against classical code.
"""
from __future__ import annotations

from typing import Protocol, Sequence


class QuantumBackend(Protocol):
    def optimize(self, objective: Sequence[Sequence[float]], *, seed: int) -> Sequence[int]: ...


def quantum_status() -> dict[str, object]:
    return {
        "available": False,
        "backend": None,
        "qpu_execution_proven": False,
        "state": "DISABLED_NO_CONFIGURED_BACKEND",
        "allowed_research_use": "portfolio_coverage_or_diversity_optimization_only",
        "lottery_prediction_claim": False,
    }


def optimize_with_quantum(
    objective: Sequence[Sequence[float]],
    backend: QuantumBackend | None = None,
    *,
    seed: int = 20261212,
    enabled: bool = False,
) -> dict[str, object]:
    if not enabled:
        return {**quantum_status(), "result": None}
    if backend is None:
        raise RuntimeError("quantum_feature_enabled_without_backend")
    answer = backend.optimize(objective, seed=seed)
    return {
        "available": True,
        "backend": type(backend).__name__,
        "qpu_execution_proven": False,
        "state": "EXPERIMENTAL_OPTIMIZATION_ONLY",
        "objective_solution": list(answer),
        "seed": seed,
        "lottery_prediction_claim": False,
        "note": "Backend identity and external execution evidence must be recorded separately.",
    }
