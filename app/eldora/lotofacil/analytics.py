"""Deterministic, descriptive analytics for historical lottery draws.

This module reports properties of the supplied dataset only. It does not
forecast draws, recommend tickets, or establish that any observed structure
will persist.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from math import comb, factorial, isfinite, log2
from random import Random
from statistics import fmean, median, pstdev
from typing import Any, Iterable, Sequence

from .domain import DrawRecord, GameSpec, normalize_numbers, validate_records
from .combinatorics import cooccurrence_by_order


DEFAULT_WINDOWS: tuple[int, ...] = (50, 100, 250)


def _validate_spec(spec: GameSpec) -> None:
    if spec.pool_size < 1:
        raise ValueError("game_pool_size_must_be_positive")
    if spec.draw_size < 1 or spec.draw_size > spec.pool_size:
        raise ValueError("game_draw_size_must_be_between_one_and_pool_size")


def _binary_entropy(probability: float) -> float:
    if probability <= 0.0 or probability >= 1.0:
        return 0.0
    return -probability * log2(probability) - (1.0 - probability) * log2(1.0 - probability)


def _distribution(values: Iterable[int]) -> list[dict[str, int | float]]:
    counts = Counter(values)
    total = sum(counts.values())
    return [
        {"value": value, "count": count, "fraction": count / total}
        for value, count in sorted(counts.items())
    ]


def _consecutive_runs(numbers: Sequence[int]) -> list[int]:
    """Return lengths of maximal runs containing at least two consecutive numbers."""
    if not numbers:
        return []

    runs: list[int] = []
    run_length = 1
    previous = numbers[0]
    for number in numbers[1:]:
        if number == previous + 1:
            run_length += 1
        else:
            if run_length > 1:
                runs.append(run_length)
            run_length = 1
        previous = number
    if run_length > 1:
        runs.append(run_length)
    return runs


def _composition_rollup(
    records: Sequence[DrawRecord], normalized_draws: Sequence[tuple[int, ...]]
) -> dict[str, Any]:
    draw_count = len(records)
    sums = [sum(draw) for draw in normalized_draws]
    odd_counts = [sum(number % 2 for number in draw) for draw in normalized_draws]
    even_counts = [len(draw) - odd for draw, odd in zip(normalized_draws, odd_counts)]
    adjacent_pair_counts = [
        sum(right == left + 1 for left, right in zip(draw, draw[1:]))
        for draw in normalized_draws
    ]
    run_lengths = [_consecutive_runs(draw) for draw in normalized_draws]

    parity_rows = [
        {
            "contest_id": str(record.contest_id),
            "odd_count": odd,
            "even_count": even,
        }
        for record, odd, even in zip(records, odd_counts, even_counts)
    ]
    sum_rows = [
        {"contest_id": str(record.contest_id), "sum": value}
        for record, value in zip(records, sums)
    ]
    consecutive_rows = [
        {
            "contest_id": str(record.contest_id),
            "adjacent_pair_count": adjacent,
            "run_lengths": runs,
            "longest_run": max(runs, default=1),
        }
        for record, adjacent, runs in zip(records, adjacent_pair_counts, run_lengths)
    ]

    return {
        "parity_per_draw": parity_rows,
        "parity_distribution": [
            {
                "odd_count": row["odd_count"],
                "even_count": row["even_count"],
                "draw_count": sum(
                    other["odd_count"] == row["odd_count"]
                    and other["even_count"] == row["even_count"]
                    for other in parity_rows
                ),
            }
            for row in sorted(
                { (x["odd_count"], x["even_count"]): x for x in parity_rows }.values(),
                key=lambda x: (x["odd_count"], x["even_count"]),
            )
        ],
        "sum_per_draw": sum_rows,
        "sum_distribution": _distribution(sums),
        "sum_summary": {
            "minimum": min(sums),
            "maximum": max(sums),
            "mean": fmean(sums),
            "median": median(sums),
            "population_standard_deviation": pstdev(sums),
        },
        "consecutive_numbers_per_draw": consecutive_rows,
        "consecutive_adjacent_pair_distribution": _distribution(adjacent_pair_counts),
        "consecutive_run_length_distribution": _distribution(
            length for runs in run_lengths for length in runs
        ),
        "draw_count": draw_count,
    }


def _window_summary(
    spec: GameSpec,
    records: Sequence[DrawRecord],
    normalized_draws: Sequence[tuple[int, ...]],
) -> dict[str, Any]:
    draw_count = len(records)
    number_counts = [0] * (spec.pool_size + 1)
    for draw in normalized_draws:
        for number in draw:
            number_counts[number] += 1

    sums = [sum(draw) for draw in normalized_draws]
    odd_counts = [sum(number % 2 for number in draw) for draw in normalized_draws]
    adjacent_counts = [
        sum(right == left + 1 for left, right in zip(draw, draw[1:]))
        for draw in normalized_draws
    ]
    total_picks = draw_count * spec.draw_size
    return {
        "draw_count": draw_count,
        "first_contest_id": str(records[0].contest_id),
        "last_contest_id": str(records[-1].contest_id),
        "first_draw_date": str(records[0].draw_date),
        "last_draw_date": str(records[-1].draw_date),
        "number_frequency": [
            {
                "number": number,
                "absolute": number_counts[number],
                "relative_per_draw": number_counts[number] / draw_count,
            }
            for number in range(1, spec.pool_size + 1)
        ],
        "sum_summary": {
            "minimum": min(sums),
            "maximum": max(sums),
            "mean": fmean(sums),
            "median": median(sums),
        },
        "mean_odd_count": fmean(odd_counts),
        "mean_even_count": spec.draw_size - fmean(odd_counts),
        "consecutive_adjacent_pair_distribution": _distribution(adjacent_counts),
        "empirical_marginal_entropy_bits": sum(
            _binary_entropy(number_counts[number] / draw_count)
            for number in range(1, spec.pool_size + 1)
        )
        / spec.pool_size,
        "frequency_distribution_entropy_bits": -sum(
            (number_counts[number] / total_picks)
            * log2(number_counts[number] / total_picks)
            for number in range(1, spec.pool_size + 1)
            if number_counts[number] > 0
        ),
    }


def analyze_dataset(
    spec: GameSpec,
    records: Iterable[DrawRecord],
    windows: Sequence[int] = DEFAULT_WINDOWS,
) -> dict[str, Any]:
    """Return reproducible descriptive statistics for a validated draw history.

    ``windows`` lists trailing contest counts to summarize. A requested window
    is marked unavailable when the dataset contains fewer contests. A full
    history summary is always returned. Output is descriptive and non-predictive.
    """
    _validate_spec(spec)
    record_list = list(records)
    validation = validate_records(spec, record_list)

    requested_windows = list(windows)
    if any(isinstance(width, bool) or not isinstance(width, int) or width < 1 for width in requested_windows):
        raise ValueError("window_sizes_must_be_positive_integers")
    if len(requested_windows) != len(set(requested_windows)):
        raise ValueError("window_sizes_must_be_unique")

    normalized_draws = [normalize_numbers(spec, record.numbers) for record in record_list]
    draw_count = len(record_list)
    total_picks = draw_count * spec.draw_size
    number_counts = [0] * (spec.pool_size + 1)
    last_seen: list[int | None] = [None] * (spec.pool_size + 1)
    pair_counts: Counter[tuple[int, int]] = Counter()
    for draw_index, draw in enumerate(normalized_draws):
        for number in draw:
            number_counts[number] += 1
            last_seen[number] = draw_index
        pair_counts.update(combinations(draw, 2))

    frequency = [
        {
            "number": number,
            "absolute": number_counts[number],
            "relative_per_draw": number_counts[number] / draw_count,
        }
        for number in range(1, spec.pool_size + 1)
    ]
    delays = [
        {
            "number": number,
            "draws_since_last_seen": (
                None if last_seen[number] is None else draw_count - 1 - last_seen[number]
            ),
            "seen_in_history": last_seen[number] is not None,
        }
        for number in range(1, spec.pool_size + 1)
    ]

    total_pairs = comb(spec.pool_size, 2) if spec.pool_size >= 2 else 0
    expected_pair_probability = (
        comb(spec.draw_size, 2) / total_pairs if total_pairs else 0.0
    )
    expected_pair_count = draw_count * expected_pair_probability
    pair_rows = [
        {
            "numbers": [left, right],
            "observed_count": pair_counts[(left, right)],
            "expected_count_under_uniform_draws": expected_pair_count,
            "observed_minus_expected": pair_counts[(left, right)] - expected_pair_count,
        }
        for left, right in combinations(range(1, spec.pool_size + 1), 2)
    ]

    ranked_frequencies = sorted(
        frequency,
        key=lambda row: (-int(row["absolute"]), int(row["number"])),
    )
    counts_only = [number_counts[number] for number in range(1, spec.pool_size + 1)]
    count_mean = fmean(counts_only)
    count_range_width = max(counts_only) - min(counts_only)
    hhi = sum((count / total_picks) ** 2 for count in counts_only)
    gini_numerator = sum(
        abs(left - right)
        for left in counts_only
        for right in counts_only
    )
    gini = gini_numerator / (2 * spec.pool_size * sum(counts_only)) if sum(counts_only) else 0.0

    number_ranges = []
    for start in range(1, spec.pool_size + 1, 10):
        end = min(start + 9, spec.pool_size)
        observed = sum(number_counts[start : end + 1])
        number_ranges.append({
            "range": [start, end],
            "number_count": end - start + 1,
            "observed_picks": observed,
            "expected_picks_if_uniform": total_picks * (end - start + 1) / spec.pool_size,
            "mean_picks_per_number": observed / (end - start + 1),
        })

    entropy_by_number = [
        {
            "number": number,
            "hit_probability_in_observed_history": number_counts[number] / draw_count,
            "binary_entropy_bits": _binary_entropy(number_counts[number] / draw_count),
        }
        for number in range(1, spec.pool_size + 1)
    ]
    frequency_entropy = -sum(
        (number_counts[number] / total_picks) * log2(number_counts[number] / total_picks)
        for number in range(1, spec.pool_size + 1)
        if number_counts[number] > 0
    )

    overlap_rows: list[dict[str, Any]] = []
    state_counts = {
        "present_to_present": 0,
        "present_to_absent": 0,
        "absent_to_present": 0,
        "absent_to_absent": 0,
    }
    per_number_transitions = {
        number: {
            "present_to_present": 0,
            "present_to_absent": 0,
            "absent_to_present": 0,
            "absent_to_absent": 0,
        }
        for number in range(1, spec.pool_size + 1)
    }
    for index in range(1, draw_count):
        previous = set(normalized_draws[index - 1])
        current = set(normalized_draws[index])
        shared = len(previous & current)
        overlap_rows.append(
            {
                "from_contest_id": str(record_list[index - 1].contest_id),
                "to_contest_id": str(record_list[index].contest_id),
                "shared_number_count": shared,
                "new_number_count": len(current - previous),
                "removed_number_count": len(previous - current),
            }
        )
        for number in range(1, spec.pool_size + 1):
            was_present = number in previous
            is_present = number in current
            if was_present and is_present:
                state_counts["present_to_present"] += 1
                per_number_transitions[number]["present_to_present"] += 1
            elif was_present:
                state_counts["present_to_absent"] += 1
                per_number_transitions[number]["present_to_absent"] += 1
            elif is_present:
                state_counts["absent_to_present"] += 1
                per_number_transitions[number]["absent_to_present"] += 1
            else:
                state_counts["absent_to_absent"] += 1
                per_number_transitions[number]["absent_to_absent"] += 1

    transition_matrix = []
    for number, counts in per_number_transitions.items():
        row: dict[str, Any] = {"number": number, "counts": counts, "probabilities": {}}
        for source, _ in (
            ("present", "present_to_present"),
            ("absent", "absent_to_present"),
        ):
            destination_keys = (
                ("present_to_present", "present_to_absent")
                if source == "present"
                else ("absent_to_present", "absent_to_absent")
            )
            denominator = sum(counts[key] for key in destination_keys)
            row["probabilities"][source] = (
                {
                    "present": counts[destination_keys[0]] / denominator,
                    "absent": counts[destination_keys[1]] / denominator,
                }
                if denominator
                else None
            )
        transition_matrix.append(row)

    windows_result: dict[str, Any] = {}
    window_comparisons: dict[str, Any] = {}
    for width in requested_windows:
        key = f"last_{width}"
        if draw_count < width:
            windows_result[key] = {
                "available": False,
                "requested_draw_count": width,
                "available_draw_count": draw_count,
                "reason": "not_enough_contests",
            }
            continue
        windows_result[key] = {
            "available": True,
            **_window_summary(
                spec,
                record_list[-width:],
                normalized_draws[-width:],
            ),
        }
        compare_key = f"adjacent_{width}_draw_windows"
        if draw_count < 2 * width:
            window_comparisons[compare_key] = {
                "available": False,
                "required_draw_count": 2 * width,
                "available_draw_count": draw_count,
            }
        else:
            prior_draws = normalized_draws[-2 * width : -width]
            recent_draws = normalized_draws[-width:]
            prior_counts = [0] * (spec.pool_size + 1)
            recent_counts = [0] * (spec.pool_size + 1)
            for draw in prior_draws:
                for number in draw:
                    prior_counts[number] += 1
            for draw in recent_draws:
                for number in draw:
                    recent_counts[number] += 1
            prior_rates = [prior_counts[number] / width for number in range(1, spec.pool_size + 1)]
            recent_rates = [recent_counts[number] / width for number in range(1, spec.pool_size + 1)]
            window_comparisons[compare_key] = {
                "available": True,
                "prior_contest_range": [str(record_list[-2 * width].contest_id), str(record_list[-width - 1].contest_id)],
                "recent_contest_range": [str(record_list[-width].contest_id), str(record_list[-1].contest_id)],
                "total_variation_distance_of_marginal_inclusion_rates": (
                    0.5 * sum(abs(a - b) for a, b in zip(prior_rates, recent_rates))
                ),
                "mean_absolute_inclusion_rate_change": (
                    sum(abs(a - b) for a, b in zip(prior_rates, recent_rates)) / spec.pool_size
                ),
                "interpretation": "exploratory_window_comparison_not_a_confirmed_regime_change",
            }

    higher_order_cooccurrence = {
        str(order): cooccurrence_by_order(spec, record_list, order, top_k=25)
        for order in range(2, min(3, spec.draw_size) + 1)
    }
    weighted_pair_degree = [
        {
            "number": number,
            "weighted_degree": sum(
                pair_counts[tuple(sorted((number, other)))]
                for other in range(1, spec.pool_size + 1)
                if other != number
            ),
        }
        for number in range(1, spec.pool_size + 1)
    ]

    return {
        "status": "DESCRIPTIVE_ONLY_NON_PREDICTIVE",
        "predictive_claim": False,
        "game": spec.key,
        "dataset": {
            "draw_count": draw_count,
            "numbers_per_draw": spec.draw_size,
            "number_range": [1, spec.pool_size],
            "first_contest_id": str(record_list[0].contest_id),
            "last_contest_id": str(record_list[-1].contest_id),
            "first_draw_date": str(record_list[0].draw_date),
            "last_draw_date": str(record_list[-1].draw_date),
            "validation": validation,
        },
        "frequency": {
            "by_number": frequency,
            "distribution_of_absolute_counts": _distribution(
                number_counts[1:]
            ),
            "hot_numbers_descriptive_top_10": ranked_frequencies[:10],
            "cold_numbers_descriptive_bottom_10": sorted(
                frequency, key=lambda row: (int(row["absolute"]), int(row["number"]))
            )[:10],
            "concentration_and_dispersion": {
                "count_mean": count_mean,
                "count_standard_deviation_population": pstdev(counts_only),
                "count_range_width": count_range_width,
                "hhi_of_pick_shares": hhi,
                "gini_of_frequency_counts": gini,
                "interpretation": "descriptive_only_not_future_probability",
            },
            "by_numeric_range_width_10": number_ranges,
            "network_weighted_pair_degree": weighted_pair_degree,
        },
        "current_delays": delays,
        "composition": _composition_rollup(record_list, normalized_draws),
        "cooccurrence_pairs": {
            "pair_count": total_pairs,
            "observed_and_expected": pair_rows,
            "expected_inclusion_probability_per_pair_under_uniform_sampling": expected_pair_probability,
            "expected_count_per_pair_under_uniform_sampling": expected_pair_count,
            "observed_pair_count_distribution": _distribution(
                pair_counts[(left, right)]
                for left, right in combinations(range(1, spec.pool_size + 1), 2)
            ),
        },
        "cooccurrence_by_order": higher_order_cooccurrence,
        "marginal_entropy": {
            "per_number_binary_entropy_bits": entropy_by_number,
            "mean_binary_entropy_bits": fmean(
                item["binary_entropy_bits"] for item in entropy_by_number
            ),
            "frequency_distribution_entropy_bits": frequency_entropy,
            "maximum_frequency_distribution_entropy_bits": log2(spec.pool_size),
        },
        "transitions": {
            "transition_count": len(overlap_rows),
            "overlap_per_transition": overlap_rows,
            "overlap_distribution": _distribution(
                row["shared_number_count"] for row in overlap_rows
            ),
            "mean_shared_numbers": (
                fmean(row["shared_number_count"] for row in overlap_rows)
                if overlap_rows
                else None
            ),
            "expected_shared_numbers_under_independent_uniform_draws": (
                spec.draw_size * spec.draw_size / spec.pool_size
            ),
            "presence_state_transition_counts": state_counts,
            "per_number_presence_transition_matrix": transition_matrix,
            "transition_scope": "descriptive_first_order_presence_counts_not_a_validated_predictor",
        },
        "windows": {
            "full_history": {
                "available": True,
                **_window_summary(spec, record_list, normalized_draws),
            },
            **windows_result,
        },
        "adjacent_window_comparisons": window_comparisons,
    }


def temporal_complexity_summary(
    values: Sequence[float],
    *,
    embedding_dimension: int = 3,
    delay: int = 1,
    tolerance_fraction: float = 0.2,
) -> dict[str, Any]:
    """Compute descriptive ordinal, approximate, and sample entropy.

    The input is a univariate time series (for lottery data, draw sums are a
    common choice). Ties in ordinal patterns are broken by earlier position.
    Approximate and sample entropy use the Chebyshev distance and a tolerance
    equal to ``tolerance_fraction * population_std``. Estimates are descriptive
    and are not randomness tests or evidence of predictive structure.
    """
    if isinstance(embedding_dimension, bool) or not isinstance(embedding_dimension, int) or embedding_dimension < 2:
        raise ValueError("embedding_dimension_must_be_integer_at_least_two")
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 1:
        raise ValueError("delay_must_be_positive_integer")
    if isinstance(tolerance_fraction, bool) or not isinstance(tolerance_fraction, (int, float)) or not isfinite(tolerance_fraction) or tolerance_fraction <= 0:
        raise ValueError("tolerance_fraction_must_be_positive_finite")
    series = [float(value) for value in values]
    if any(not isfinite(value) for value in series):
        raise ValueError("series_values_must_be_finite")
    if not series:
        raise ValueError("series_required")

    dimension = embedding_dimension
    ordinal_count = len(series) - (dimension - 1) * delay
    permutation_entropy, tie_window_count, _ = _normalized_permutation_entropy(series, dimension, delay)

    standard_deviation = pstdev(series) if len(series) > 1 else 0.0
    tolerance = float(tolerance_fraction) * standard_deviation

    def matching_pairs(order: int) -> tuple[int, int]:
        # Use identical start positions for m and m+1 templates: every m
        # template in the denominator must have an observed next value.
        count = len(series) - dimension
        if count < 1:
            return 0, 0
        templates = [series[index:index + order] for index in range(count)]
        matches = 0
        comparisons = 0
        for left in range(count):
            for right in range(left + 1, count):
                comparisons += 1
                if max(abs(a - b) for a, b in zip(templates[left], templates[right])) <= tolerance:
                    matches += 1
        return matches, comparisons

    approximate_entropy = None
    if len(series) >= dimension + 1:
        def phi(order: int) -> float:
            count = len(series) - order + 1
            templates = [series[index:index + order] for index in range(count)]
            logs = []
            for template in templates:
                matches = sum(
                    max(abs(a - b) for a, b in zip(template, other)) <= tolerance
                    for other in templates
                )
                logs.append(log2(matches / count))
            return fmean(logs)
        approximate_entropy = phi(dimension) - phi(dimension + 1)

    sample_entropy = None
    matches_m, comparisons_m = matching_pairs(dimension)
    matches_next, comparisons_next = matching_pairs(dimension + 1)
    if matches_m > 0 and matches_next > 0:
        sample_entropy = -log2(matches_next / matches_m)

    return {
        "status": "DESCRIPTIVE_ONLY_NON_PREDICTIVE",
        "series_length": len(series),
        "method": {
            "embedding_dimension": dimension,
            "delay": delay,
            "tie_rule": "stable_earlier_position_first",
            "distance": "chebyshev",
            "tolerance_fraction_of_population_standard_deviation": float(tolerance_fraction),
            "tolerance": tolerance,
            "sample_entropy_excludes_self_matches": True,
        },
        "permutation_entropy": {
            "available": permutation_entropy is not None,
            "normalized_0_to_1": permutation_entropy,
            "ordinal_windows": max(ordinal_count, 0),
            "windows_with_ties": tie_window_count,
        },
        "approximate_entropy": {
            "available": approximate_entropy is not None,
            "bits": approximate_entropy,
            "undefined_reason": None if approximate_entropy is not None else "series_too_short",
        },
        "sample_entropy": {
            "available": sample_entropy is not None,
            "bits": sample_entropy,
            "matching_template_pairs_m": matches_m,
            "template_pairs_m": comparisons_m,
            "matching_template_pairs_m_plus_1": matches_next,
            "template_pairs_m_plus_1": comparisons_next,
            "undefined_reason": None if sample_entropy is not None else "no_matching_template_pairs",
        },
        "interpretation": "descriptive_series_complexity_not_a_randomness_test_or_predictive_edge",
    }


def _categorical_entropy_bits(values: Sequence[Any]) -> float:
    if not values:
        raise ValueError("categorical_series_required")
    counts = Counter(values)
    size = len(values)
    return -sum((count / size) * log2(count / size) for count in counts.values())


def _normalized_permutation_entropy(
    series: Sequence[float], dimension: int, delay: int
) -> tuple[float | None, int, int]:
    ordinal_count = len(series) - (dimension - 1) * delay
    if ordinal_count <= 0:
        return None, 0, max(ordinal_count, 0)
    patterns: Counter[tuple[int, ...]] = Counter()
    tie_window_count = 0
    for start in range(ordinal_count):
        indices = tuple(start + offset * delay for offset in range(dimension))
        values = [series[index] for index in indices]
        if len(set(values)) < dimension:
            tie_window_count += 1
        pattern = tuple(sorted(range(dimension), key=lambda i: (values[i], i)))
        patterns[pattern] += 1
    total = sum(patterns.values())
    entropy = -sum((count / total) * log2(count / total) for count in patterns.values())
    return entropy / log2(factorial(dimension)), tie_window_count, ordinal_count


def permutation_entropy_uniform_null_test(
    spec: GameSpec,
    records: Sequence[DrawRecord],
    *,
    simulations: int = 100,
    seed: int = 20261213,
    embedding_dimension: int = 3,
    delay: int = 1,
    max_operations: int = 50_000_000,
) -> dict[str, Any]:
    """Compare draw-sum permutation entropy with simulated legal lottery histories.

    Each null history has the same number of contests and uses the supplied
    game's without-replacement draw size. This tests temporal order in the
    draw-sum series; it does not test every possible pattern or establish edge.
    """
    ordered = tuple(records)
    validation = validate_records(spec, ordered)
    if not validation.get("valid"):
        raise ValueError("records_must_be_valid")
    if isinstance(simulations, bool) or not isinstance(simulations, int) or simulations < 100:
        raise ValueError("simulations_must_be_integer_at_least_100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed_must_be_integer")
    if isinstance(embedding_dimension, bool) or not isinstance(embedding_dimension, int) or embedding_dimension < 2:
        raise ValueError("embedding_dimension_must_be_integer_at_least_two")
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 1:
        raise ValueError("delay_must_be_positive_integer")
    if len(ordered) - (embedding_dimension - 1) * delay <= 0:
        raise ValueError("series_too_short_for_permutation_entropy")
    operation_estimate = simulations * len(ordered) * spec.draw_size
    if operation_estimate > max_operations:
        raise ValueError("entropy_simulation_operation_budget_exceeded")

    observed_sums = [sum(normalize_numbers(spec, row.numbers)) for row in ordered]
    observed_entropy, tie_windows, ordinal_windows = _normalized_permutation_entropy(
        observed_sums, embedding_dimension, delay
    )
    if observed_entropy is None:
        raise ValueError("observed_permutation_entropy_unavailable")
    rng = Random(seed)
    population = range(1, spec.pool_size + 1)
    simulated_entropies = []
    for _ in range(simulations):
        simulated_sums = [sum(rng.sample(population, spec.draw_size)) for _ in ordered]
        entropy, _, _ = _normalized_permutation_entropy(simulated_sums, embedding_dimension, delay)
        if entropy is None:
            raise RuntimeError("simulated_permutation_entropy_unavailable")
        simulated_entropies.append(entropy)
    lower_exceedances = sum(value <= observed_entropy for value in simulated_entropies)
    upper_exceedances = sum(value >= observed_entropy for value in simulated_entropies)
    lower_p = (lower_exceedances + 1) / (simulations + 1)
    upper_p = (upper_exceedances + 1) / (simulations + 1)
    two_sided_p = min(1.0, 2.0 * min(lower_p, upper_p))
    return {
        "game": spec.key,
        "series": "sum_of_drawn_numbers",
        "draw_count": len(ordered),
        "observed_normalized_permutation_entropy": observed_entropy,
        "tie_windows": tie_windows,
        "ordinal_windows": ordinal_windows,
        "null_model": "independent_uniform_legal_draws_without_replacement_within_contest",
        "null_entropy_mean": fmean(simulated_entropies),
        "null_entropy_population_sd": pstdev(simulated_entropies),
        "null_entropy_min": min(simulated_entropies),
        "null_entropy_max": max(simulated_entropies),
        "lower_tail_p_value": lower_p,
        "upper_tail_p_value": upper_p,
        "two_sided_monte_carlo_p_value": two_sided_p,
        "monte_carlo_standard_error": (two_sided_p * (1.0 - two_sided_p) / (simulations + 1)) ** 0.5,
        "simulations": simulations,
        "seed": seed,
        "embedding_dimension": embedding_dimension,
        "delay": delay,
        "operation_estimate": operation_estimate,
        "result_state": "EXPLORATORY_ONLY",
        "scientific_edge_proven": False,
        "interpretation": "compares_one_predeclared_temporal_statistic_with_simulated_null; no prediction claim",
    }


def mutual_information_bits(left: Sequence[Any], right: Sequence[Any]) -> float:
    """Plug-in mutual information I(left; right), in bits, without correction."""
    if not left or not right or len(left) != len(right):
        raise ValueError("aligned_nonempty_series_required")
    h_left = _categorical_entropy_bits(left)
    h_right = _categorical_entropy_bits(right)
    joint = list(zip(left, right))
    return max(0.0, h_left + h_right - _categorical_entropy_bits(joint))


def conditional_mutual_information_bits(
    left: Sequence[Any], right: Sequence[Any], condition: Sequence[Any]
) -> float:
    """Plug-in conditional mutual information I(left; right | condition), bits."""
    if not left or len(left) != len(right) or len(left) != len(condition):
        raise ValueError("aligned_nonempty_series_required")
    groups: dict[Any, list[int]] = {}
    for index, category in enumerate(condition):
        groups.setdefault(category, []).append(index)
    size = len(left)
    result = 0.0
    for indices in groups.values():
        weight = len(indices) / size
        l_values = [left[index] for index in indices]
        r_values = [right[index] for index in indices]
        lr_values = list(zip(l_values, r_values))
        result += weight * (
            _categorical_entropy_bits(l_values)
            + _categorical_entropy_bits(r_values)
            - _categorical_entropy_bits(lr_values)
        )
    return max(0.0, result)


def information_theory_summary(
    source: Sequence[Any], target: Sequence[Any], *, lag: int = 1
) -> dict[str, Any]:
    """Report joint information, lagged MI, and transfer entropy in bits.

    Transfer entropy is the plug-in estimate ``I(source_t; target_(t+lag) |
    target_t)`` for one-step conditioning. No finite-sample bias correction,
    null simulation, or inferential claim is made.
    """
    if not source or not target or len(source) != len(target):
        raise ValueError("aligned_nonempty_series_required")
    if isinstance(lag, bool) or not isinstance(lag, int) or lag < 1:
        raise ValueError("lag_must_be_a_positive_integer")
    if len(source) <= lag:
        raise ValueError("series_must_exceed_lag")
    source_past = source[:-lag]
    target_future = target[lag:]
    target_past = target[:-lag]
    mi = mutual_information_bits(source_past, target_future)
    joint_entropy = _categorical_entropy_bits(list(zip(source_past, target_future)))
    return {
        "sample_count": len(source_past),
        "lag": lag,
        "joint_entropy_bits": joint_entropy,
        "mutual_information_bits": mi,
        "transfer_entropy_bits": conditional_mutual_information_bits(
            source_past, target_future, target_past
        ),
        "estimator": "empirical_plugin_no_bias_correction",
        "status": "DESCRIPTIVE_EXPLORATORY_ONLY",
        "interpretation": "not_a_significance_test_or_predictive_edge",
    }


def permutation_mean_change_point(
    values: Sequence[float],
    *,
    simulations: int = 1000,
    seed: int = 20261213,
    min_segment: int = 5,
    max_operations: int = 50_000_000,
) -> dict[str, Any]:
    """Test for one unknown mean shift using a max-statistic permutation test.

    The statistic is the largest absolute difference between adjacent segment
    means over all admissible split points. Permuting the full series and
    recalculating that maximum accounts for the scan over split locations.
    Validity assumes exchangeable observations under the null; serially
    dependent series need a different null generator. Results are exploratory.
    """
    if not values:
        raise ValueError("series_required")
    series = [float(value) for value in values]
    if any(not isfinite(value) for value in series):
        raise ValueError("series_values_must_be_finite")
    if isinstance(simulations, bool) or not isinstance(simulations, int) or simulations < 100:
        raise ValueError("simulations_must_be_integer_at_least_100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed_must_be_integer")
    if isinstance(min_segment, bool) or not isinstance(min_segment, int) or min_segment < 2:
        raise ValueError("min_segment_must_be_integer_at_least_two")
    if isinstance(max_operations, bool) or not isinstance(max_operations, int) or max_operations < 1:
        raise ValueError("max_operations_must_be_positive_integer")
    n = len(series)
    if n < 2 * min_segment:
        raise ValueError("series_too_short_for_two_minimum_segments")
    operation_estimate = n * simulations
    if operation_estimate > max_operations:
        raise ValueError("change_point_operation_budget_exceeded")

    def scan(sequence: Sequence[float]) -> tuple[int, float, float, float]:
        prefix = [0.0]
        for value in sequence:
            prefix.append(prefix[-1] + value)
        best_split = min_segment
        best_delta = -1.0
        best_left = best_right = 0.0
        for split in range(min_segment, n - min_segment + 1):
            left_mean = prefix[split] / split
            right_mean = (prefix[n] - prefix[split]) / (n - split)
            delta = abs(left_mean - right_mean)
            if delta > best_delta:
                best_split, best_delta = split, delta
                best_left, best_right = left_mean, right_mean
        return best_split, best_delta, best_left, best_right

    observed_split, observed_statistic, left_mean, right_mean = scan(series)
    rng = Random(seed)
    exceedances = 0
    for _ in range(simulations):
        shuffled = list(series)
        rng.shuffle(shuffled)
        _, simulated_statistic, _, _ = scan(shuffled)
        exceedances += simulated_statistic >= observed_statistic
    p_value = (exceedances + 1) / (simulations + 1)
    return {
        "series_length": n,
        "minimum_segment_length": min_segment,
        "change_point_index_zero_based": observed_split,
        "mean_before": left_mean,
        "mean_after": right_mean,
        "absolute_mean_difference": observed_statistic,
        "test_statistic": "maximum_absolute_adjacent_segment_mean_difference",
        "null_model": "exchangeable_observations_under_no_mean_change",
        "split_scan_multiplicity": "controlled_by_permuting_the_max_statistic",
        "permutation_p_value": p_value,
        "monte_carlo_standard_error": (p_value * (1.0 - p_value) / (simulations + 1)) ** 0.5,
        "simulations": simulations,
        "seed": seed,
        "operation_estimate": operation_estimate,
        "result_state": "EXPLORATORY_ONLY",
        "scientific_edge_proven": False,
        "limitations": [
            "assumes_exchangeable_observations_under_the_null",
            "one_mean_shift_statistic_only",
            "multiple_series_and_metrics_require_external_family_correction",
            "does_not_establish_predictability_or_causality",
        ],
    }

