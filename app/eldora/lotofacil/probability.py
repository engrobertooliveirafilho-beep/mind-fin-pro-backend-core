"""Exact combinatorial reference probabilities under uniform lottery draws."""
from __future__ import annotations

from fractions import Fraction
from math import comb

from .domain import GameSpec


def exact_hit_distribution(spec: GameSpec, ticket_size: int | None = None) -> dict[str, object]:
    """Return exact hypergeometric hit probabilities for a fixed-size play.

    A play may contain any number of distinct selections from ``draw_size`` to
    ``pool_size``. If it contains extra numbers, it represents every
    draw_size-sized ticket inside the selection. These are reference odds only.
    """
    if spec.pool_size < 1 or spec.draw_size < 1 or spec.draw_size > spec.pool_size:
        raise ValueError("invalid_game_spec")
    if ticket_size is None:
        ticket_size = spec.draw_size
    if isinstance(ticket_size, bool) or not isinstance(ticket_size, int):
        raise ValueError("ticket_size_must_be_an_integer")
    if ticket_size < spec.draw_size or ticket_size > spec.pool_size:
        raise ValueError("ticket_size_must_be_between_draw_size_and_pool_size")
    denominator = comb(spec.pool_size, spec.draw_size)
    rows = []
    minimum_hits = max(0, spec.draw_size - (spec.pool_size - ticket_size))
    for hits in range(spec.draw_size + 1):
        if hits < minimum_hits or hits > min(ticket_size, spec.draw_size):
            numerator = 0
        else:
            numerator = comb(ticket_size, hits) * comb(
                spec.pool_size - ticket_size, spec.draw_size - hits
            )
        probability = Fraction(numerator, denominator)
        rows.append({
            "hits": hits,
            "numerator": probability.numerator,
            "denominator": probability.denominator,
            "probability": float(probability),
        })
    expected_hits = Fraction(spec.draw_size * ticket_size, spec.pool_size)
    jackpot_probability = Fraction(comb(ticket_size, spec.draw_size), denominator)
    return {
        "game": spec.key,
        "model": "hypergeometric_uniform_draw_without_replacement",
        "ticket_size": ticket_size,
        "pool_size": spec.pool_size,
        "distribution": rows,
        "probability_of_full_match": float(jackpot_probability),
        "probability_of_full_match_exact": {
            "numerator": jackpot_probability.numerator,
            "denominator": jackpot_probability.denominator,
        },
        "full_match_denominator": denominator,
        "expected_hits_exact": {
            "numerator": expected_hits.numerator,
            "denominator": expected_hits.denominator,
            "value": float(expected_hits),
        },
        "interpretation": "theoretical_reference_only_no_predictive_edge",
    }


def probability_at_least(spec: GameSpec, minimum_hits: int, ticket_size: int | None = None) -> float:
    """Return exact-reference tail probability as a float for a valid hit count."""
    if isinstance(minimum_hits, bool) or not isinstance(minimum_hits, int):
        raise ValueError("minimum_hits_must_be_integer")
    if minimum_hits < 0 or minimum_hits > spec.draw_size:
        raise ValueError("minimum_hits_out_of_range")
    report = exact_hit_distribution(spec, ticket_size=ticket_size)
    return sum(
        float(row["probability"])
        for row in report["distribution"]
        if int(row["hits"]) >= minimum_hits
    )

