"""Predeclared uniform-null diagnostics for marginals, pairs, and serial overlap."""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from math import comb, sqrt
from random import Random
from typing import Sequence

from .domain import DrawRecord, GameSpec, normalize_numbers, validate_records
from .evaluation import benjamini_hochberg


MAX_NULL_OPERATIONS = 80_000_000


def _max_standardized_deviation(
    counts: Sequence[int], population_size: int, per_draw_subset_size: int, draw_count: int
) -> float:
    probability = per_draw_subset_size / population_size
    variance = draw_count * probability * (1.0 - probability)
    if variance <= 0:
        return 0.0
    expected = draw_count * probability
    return max(abs(value - expected) / sqrt(variance) for value in counts)


def run_uniform_null_battery(
    spec: GameSpec,
    records: Sequence[DrawRecord],
    *,
    simulations: int = 100,
    seed: int = 20261213,
) -> dict[str, object]:
    """Joint Monte Carlo tests under independent, uniform, without-replacement draws.

    The predeclared family contains maximum marginal-frequency deviation,
    maximum pair co-occurrence deviation, and mean adjacent-draw overlap.
    Monte Carlo p-values are adjusted together with Benjamini-Hochberg. This is
    an exploratory diagnostic; rejection identifies a deviation from this H0,
    not a predictive model or causal mechanism.
    """
    if isinstance(simulations, bool) or not isinstance(simulations, int) or not 100 <= simulations <= 100_000:
        raise ValueError("simulations_must_be_an_integer_between_100_and_100000")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed_must_be_an_integer")
    ordered = tuple(records)
    validate_records(spec, ordered)
    draw_count = len(ordered)
    if draw_count < 2:
        raise ValueError("at_least_two_draws_required_for_serial_overlap_test")

    pair_order = comb(spec.draw_size, 2)
    possible_pairs = comb(spec.pool_size, 2)
    operation_estimate = simulations * (
        draw_count * (spec.draw_size + pair_order) + possible_pairs
    )
    if operation_estimate > MAX_NULL_OPERATIONS:
        raise ValueError("null_simulation_operation_budget_exceeded")

    observed_marginal = [0] * (spec.pool_size + 1)
    observed_pairs: Counter[tuple[int, int]] = Counter()
    observed_overlaps: list[int] = []
    previous: set[int] | None = None
    for record in ordered:
        draw = normalize_numbers(spec, record.numbers)
        for number in draw:
            observed_marginal[number] += 1
        observed_pairs.update(combinations(draw, 2))
        current = set(draw)
        if previous is not None:
            observed_overlaps.append(len(previous & current))
        previous = current

    marginal_probability = spec.draw_size / spec.pool_size
    expected_marginal = draw_count * marginal_probability
    marginal_variance = draw_count * marginal_probability * (1.0 - marginal_probability)
    observed_marginal_statistic = _max_standardized_deviation(
        observed_marginal[1:], spec.pool_size, spec.draw_size, draw_count
    )

    pair_probability = pair_order / comb(spec.pool_size, 2)
    expected_pair = draw_count * pair_probability
    pair_variance = draw_count * pair_probability * (1.0 - pair_probability)
    observed_pair_statistic = max(
        abs(observed_pairs[(left, right)] - expected_pair) / sqrt(pair_variance)
        for left, right in combinations(range(1, spec.pool_size + 1), 2)
    )

    overlap_mean = sum(observed_overlaps) / len(observed_overlaps)
    overlap_expected = spec.draw_size * spec.draw_size / spec.pool_size
    overlap_variance_one = (
        spec.draw_size
        * (spec.draw_size / spec.pool_size)
        * (1.0 - spec.draw_size / spec.pool_size)
        * ((spec.pool_size - spec.draw_size) / (spec.pool_size - 1))
    )
    overlap_standard_error = sqrt(overlap_variance_one / len(observed_overlaps))
    observed_overlap_statistic = abs(overlap_mean - overlap_expected) / overlap_standard_error

    rng = Random(seed)
    exceedances = {"marginal": 0, "pairs": 0, "serial_overlap": 0}
    population = range(1, spec.pool_size + 1)
    for _ in range(simulations):
        marginal = [0] * (spec.pool_size + 1)
        pair_counts: Counter[tuple[int, int]] = Counter()
        overlap_total = 0
        prior: set[int] | None = None
        for _ in range(draw_count):
            draw = tuple(sorted(rng.sample(population, spec.draw_size)))
            for number in draw:
                marginal[number] += 1
            pair_counts.update(combinations(draw, 2))
            current = set(draw)
            if prior is not None:
                overlap_total += len(prior & current)
            prior = current
        marginal_statistic = _max_standardized_deviation(
            marginal[1:], spec.pool_size, spec.draw_size, draw_count
        )
        pair_statistic = max(
            abs(pair_counts[(left, right)] - expected_pair) / sqrt(pair_variance)
            for left, right in combinations(range(1, spec.pool_size + 1), 2)
        )
        simulated_overlap_mean = overlap_total / len(observed_overlaps)
        overlap_statistic = abs(simulated_overlap_mean - overlap_expected) / overlap_standard_error
        exceedances["marginal"] += marginal_statistic >= observed_marginal_statistic
        exceedances["pairs"] += pair_statistic >= observed_pair_statistic
        exceedances["serial_overlap"] += overlap_statistic >= observed_overlap_statistic

    p_values = {
        key: (value + 1) / (simulations + 1)
        for key, value in exceedances.items()
    }
    q_values = benjamini_hochberg([p_values[key] for key in ("marginal", "pairs", "serial_overlap")])
    tests = []
    for (name, statistic), q_value in zip(
        (
            ("marginal", observed_marginal_statistic),
            ("pairs", observed_pair_statistic),
            ("serial_overlap", observed_overlap_statistic),
        ),
        q_values,
    ):
        p_value = p_values[name]
        tests.append({
            "hypothesis_family_member": name,
            "observed_statistic": statistic,
            "p_value_monte_carlo": p_value,
            "monte_carlo_standard_error": sqrt(p_value * (1.0 - p_value) / (simulations + 1)),
            "bh_q_value": q_value,
            "exceedances": exceedances[name],
            "simulations": simulations,
            "seed": seed,
            "result_state": "EXPLORATORY_ONLY",
        })
    return {
        "game": spec.key,
        "dataset_draw_count": draw_count,
        "null_model": "independent_uniform_draws_without_replacement_within_each_contest",
        "family": ["marginal", "pairs", "serial_overlap"],
        "family_size": len(tests),
        "multiple_testing_adjustment": "Benjamini-Hochberg",
        "tests": tests,
        "descriptive_effects": {
            "expected_marginal_frequency_per_number": expected_marginal,
            "expected_pair_count_per_specific_pair": expected_pair,
            "observed_mean_adjacent_overlap": overlap_mean,
            "expected_mean_adjacent_overlap": overlap_expected,
        },
        "operation_estimate": operation_estimate,
        "result_state": "EXPLORATORY_ONLY",
        "scientific_edge_proven": False,
        "interpretation": "Failure to detect a deviation is not proof of absence; a detected deviation is not proof of predictive value.",
    }
