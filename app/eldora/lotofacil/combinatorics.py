"""Observed k-subset frequencies for pairs, triples, and higher tuples."""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from math import comb
from typing import Iterable

from .domain import DrawRecord, GameSpec, normalize_numbers, validate_records


MAX_SUBSET_OPERATIONS = 50_000_000


def cooccurrence_by_order(
    spec: GameSpec,
    records: Iterable[DrawRecord],
    order: int,
    *,
    top_k: int = 100,
) -> dict[str, object]:
    """Count observed k-subsets and give their uniform combinatorial expectation.

    The report lists only observed subsets, ranked by count. It does not run a
    significance test and must not be read as evidence that a tuple predicts
    future draws. Work is bounded before enumeration.
    """
    if isinstance(order, bool) or not isinstance(order, int) or order < 2 or order > spec.draw_size:
        raise ValueError("order_must_be_between_two_and_draw_size")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        raise ValueError("top_k_must_be_positive_integer")
    materialized = tuple(records)
    validate_records(spec, materialized)
    operations = len(materialized) * comb(spec.draw_size, order)
    if operations > MAX_SUBSET_OPERATIONS:
        raise ValueError("cooccurrence_operation_budget_exceeded")

    counts: Counter[tuple[int, ...]] = Counter()
    for record in materialized:
        draw = normalize_numbers(spec, record.numbers)
        counts.update(combinations(draw, order))
    expected_probability = comb(spec.draw_size, order) / comb(spec.pool_size, order)
    expected_count = len(materialized) * expected_probability
    ranked = sorted(counts.items(), key=lambda row: (-row[1], row[0]))[:top_k]
    return {
        "game": spec.key,
        "order": order,
        "draw_count": len(materialized),
        "possible_subsets": comb(spec.pool_size, order),
        "observed_unique_subsets": len(counts),
        "observed_coverage_fraction": len(counts) / comb(spec.pool_size, order),
        "subset_occurrences_counted": operations,
        "expected_occurrence_count_per_specific_subset_under_uniform": expected_count,
        "expected_inclusion_probability_per_specific_subset_under_uniform": expected_probability,
        "top_observed_subsets": [
            {"numbers": list(subset), "observed_count": count, "expected_count_under_uniform": expected_count}
            for subset, count in ranked
        ],
        "interpretation": "descriptive_cooccurrence_only_no_predictive_claim",
    }
