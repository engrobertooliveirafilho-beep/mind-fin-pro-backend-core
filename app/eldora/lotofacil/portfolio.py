"""Diversify a supplied ticket portfolio without claiming a win advantage."""
from __future__ import annotations

from itertools import combinations
from typing import Sequence

from .domain import GameSpec, normalize_numbers


def greedy_diverse_portfolio(
    spec: GameSpec,
    candidates: Sequence[Sequence[object]],
    ticket_count: int,
    objective: str = "pair_coverage",
) -> dict[str, object]:
    """Greedily select candidate tickets for number/pair coverage and low overlap.

    This optimizer only diversifies a user-supplied candidate set. It does not
    estimate draw probabilities or assert that any portfolio is more likely
    to win than another portfolio of the same size.
    """
    if objective not in {"number_coverage", "pair_coverage"}:
        raise ValueError("objective_must_be_number_coverage_or_pair_coverage")
    if isinstance(ticket_count, bool) or not isinstance(ticket_count, int) or ticket_count < 1:
        raise ValueError("ticket_count_must_be_positive_integer")
    normalized = [normalize_numbers(spec, ticket) for ticket in candidates]
    unique: list[tuple[int, ...]] = []
    seen: set[tuple[int, ...]] = set()
    for ticket in normalized:
        if ticket not in seen:
            unique.append(ticket)
            seen.add(ticket)
    if ticket_count > len(unique):
        raise ValueError("ticket_count_exceeds_unique_candidate_count")

    universe = (
        set(range(1, spec.pool_size + 1))
        if objective == "number_coverage"
        else set(combinations(range(1, spec.pool_size + 1), 2))
    )

    def features(ticket: tuple[int, ...]) -> set[object]:
        return set(ticket) if objective == "number_coverage" else set(combinations(ticket, 2))

    candidate_features = [features(ticket) for ticket in unique]
    selected_indices: list[int] = []
    covered: set[object] = set()
    remaining = set(range(len(unique)))
    while len(selected_indices) < ticket_count:
        def rank(index: int) -> tuple[int, int, int]:
            incremental = len(candidate_features[index] - covered)
            overlap = sum(len(set(unique[index]) & set(unique[j])) for j in selected_indices)
            # Deterministic tie-break by lexicographically smaller ticket.
            return incremental, -overlap, -index
        chosen = max(remaining, key=rank)
        selected_indices.append(chosen)
        covered.update(candidate_features[chosen])
        remaining.remove(chosen)

    tickets = [unique[i] for i in selected_indices]
    pairwise_overlaps = [
        len(set(left) & set(right))
        for left, right in combinations(tickets, 2)
    ]
    return {
        "state": "DESCRIPTIVE_PORTFOLIO_OPTIMIZATION_ONLY",
        "objective": objective,
        "candidate_count": len(unique),
        "selected_count": len(tickets),
        "tickets": [list(ticket) for ticket in tickets],
        "coverage": {
            "features_covered": len(covered),
            "features_available": len(universe),
            "fraction": len(covered) / len(universe),
        },
        "mean_pairwise_ticket_overlap": (
            sum(pairwise_overlaps) / len(pairwise_overlaps) if pairwise_overlaps else 0.0
        ),
        "predictive_edge_claim": False,
        "interpretation": "Diversifies a supplied set; does not increase the probability of a random draw.",
    }
