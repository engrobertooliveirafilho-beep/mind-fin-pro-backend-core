"""Exact combinatorial reference probabilities under uniform lottery draws."""
from __future__ import annotations

from fractions import Fraction
from math import comb

from .domain import GameSpec


def exact_hit_distribution(spec: GameSpec) -> dict[str, object]:
    """Return exact hypergeometric hit probabilities for one fixed full-size ticket.

    The ticket and winning draw each contain ``draw_size`` distinct numbers
    sampled from the same ``pool_size``. Values are reference odds only; they
    do not depend on historical frequencies or recommend a ticket.
    """
    if spec.pool_size < 1 or spec.draw_size < 1 or spec.draw_size > spec.pool_size:
        raise ValueError("invalid_game_spec")
    denominator = comb(spec.pool_size, spec.draw_size)
    rows = []
    for hits in range(spec.draw_size + 1):
        missed_from_ticket = spec.draw_size - hits
        if hits > spec.draw_size or missed_from_ticket > spec.pool_size - spec.draw_size:
            numerator = 0
        else:
            numerator = comb(spec.draw_size, hits) * comb(
                spec.pool_size - spec.draw_size, missed_from_ticket
            )
        probability = Fraction(numerator, denominator)
        rows.append({
            "hits": hits,
            "numerator": probability.numerator,
            "denominator": probability.denominator,
            "probability": float(probability),
        })
    expected_hits = Fraction(spec.draw_size * spec.draw_size, spec.pool_size)
    return {
        "game": spec.key,
        "model": "hypergeometric_uniform_draw_without_replacement",
        "ticket_size": spec.draw_size,
        "pool_size": spec.pool_size,
        "distribution": rows,
        "probability_of_full_match": 1 / denominator,
        "full_match_denominator": denominator,
        "expected_hits_exact": {
            "numerator": expected_hits.numerator,
            "denominator": expected_hits.denominator,
            "value": float(expected_hits),
        },
        "interpretation": "theoretical_reference_only_no_predictive_edge",
    }


def probability_at_least(spec: GameSpec, minimum_hits: int) -> float:
    """Return exact-reference tail probability as a float for a valid hit count."""
    if isinstance(minimum_hits, bool) or not isinstance(minimum_hits, int):
        raise ValueError("minimum_hits_must_be_integer")
    if minimum_hits < 0 or minimum_hits > spec.draw_size:
        raise ValueError("minimum_hits_out_of_range")
    report = exact_hit_distribution(spec)
    return sum(
        float(row["probability"])
        for row in report["distribution"]
        if int(row["hits"]) >= minimum_hits
    )
