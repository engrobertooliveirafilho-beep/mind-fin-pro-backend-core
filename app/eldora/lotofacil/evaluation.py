"""Leakage-resistant experimental evaluation for Eldora Loteria.

This module scores sequential one-step-ahead predictions against a uniform
random-ticket baseline on the same contests. It does not select a confirmatory
holdout, promote models, or certify a predictive edge.
"""
from __future__ import annotations

from collections import Counter
from math import isfinite, sqrt
from random import Random
from statistics import mean, median
from typing import Callable, Sequence

from .domain import DrawRecord, GameSpec, normalize_numbers, validate_records
from .probability import exact_hit_distribution


Predictor = Callable[[tuple[DrawRecord, ...]], Sequence[object]]


def _hit_distribution(hits: Sequence[int], draw_size: int) -> dict[str, object]:
    """Return a complete 0..draw_size histogram, including zero-count bins."""
    counts = Counter(hits)
    total = len(hits)
    return {
        "counts": {str(k): counts.get(k, 0) for k in range(draw_size + 1)},
        "proportions": {
            str(k): (counts.get(k, 0) / total if total else 0.0)
            for k in range(draw_size + 1)
        },
        "observations": total,
    }


def _mean(values: Sequence[float]) -> float:
    return mean(values) if values else 0.0


def _sample_sd(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    center = mean(values)
    return sqrt(sum((value - center) ** 2 for value in values) / (len(values) - 1))


def _temporal_stability_summary(
    model_hits: Sequence[int],
    baseline_means: Sequence[float],
    test_records: Sequence[DrawRecord],
    *,
    target_window_draws: int = 5,
) -> dict[str, object]:
    if not model_hits or len(model_hits) != len(baseline_means) or len(model_hits) != len(test_records):
        raise ValueError("aligned_nonempty_temporal_series_required")
    if isinstance(target_window_draws, bool) or not isinstance(target_window_draws, int) or target_window_draws < 1:
        raise ValueError("target_window_draws_must_be_positive_integer")
    n = len(model_hits)
    window_count = max(1, min(4, n // target_window_draws))
    windows = []
    deltas = []
    for index in range(window_count):
        start = index * n // window_count
        end = (index + 1) * n // window_count
        model_mean = _mean(model_hits[start:end])
        baseline_mean = _mean(baseline_means[start:end])
        delta = model_mean - baseline_mean
        deltas.append(delta)
        windows.append({
            "window_index": index + 1,
            "test_positions_zero_based": [start, end],
            "first_contest_id": test_records[start].contest_id,
            "last_contest_id": test_records[end - 1].contest_id,
            "draw_count": end - start,
            "model_mean_hits": model_mean,
            "matched_uniform_baseline_mean_hits": baseline_mean,
            "mean_difference_model_minus_baseline": delta,
        })
    return {
        "available": window_count >= 2,
        "window_count": window_count,
        "minimum_target_draws_per_window": target_window_draws,
        "windows": windows,
        "mean_window_difference": _mean(deltas),
        "sample_sd_of_window_differences": _sample_sd(deltas),
        "positive_window_fraction": sum(delta > 0 for delta in deltas) / len(deltas),
        "last_minus_first_window_difference_change": deltas[-1] - deltas[0] if len(deltas) >= 2 else None,
        "interpretation": "descriptive_stability_and_degradation_only_not_a_promotion_gate",
    }


def _paired_sign_flip_test(
    paired_differences: Sequence[float], *, seed: int, replicates: int
) -> dict[str, object]:
    """Monte Carlo paired sign-flip test under a symmetric zero-effect null."""
    observed = _mean(paired_differences)
    rng = Random(seed)
    greater_equal = 0
    two_sided = 0
    for _ in range(replicates):
        randomized = sum(
            value if rng.getrandbits(1) else -value
            for value in paired_differences
        ) / len(paired_differences)
        if randomized >= observed:
            greater_equal += 1
        if abs(randomized) >= abs(observed):
            two_sided += 1
    return {
        "method": "paired_sign_flip_monte_carlo",
        "null_assumption": "paired_differences_are_exchangeable_and_symmetric_under_zero_effect",
        "alternative_one_sided": "model_mean_hits_greater_than_uniform_baseline",
        "observed_paired_mean_difference": observed,
        "replicates": replicates,
        "seed": seed,
        "p_value_one_sided": (greater_equal + 1) / (replicates + 1),
        "p_value_two_sided": (two_sided + 1) / (replicates + 1),
    }


def evaluate_walk_forward(
    spec: GameSpec,
    records: Sequence[DrawRecord],
    predictor: Predictor,
    initial_train_size: int,
    baseline_replicates: int = 1000,
    seed: int = 20261212,
) -> dict[str, object]:
    """Evaluate a predictor in chronological one-step-ahead walk-forward.

    At target index ``i``, the predictor receives only ``records[:i]`` as an
    immutable tuple. The target draw and all later records are never passed to
    it. A uniform-ticket baseline is simulated on exactly the same target
    contests and compared both by Monte Carlo and a paired sign-flip test.

    The resulting p-values are exploratory. This function deliberately does
    not designate or select a confirmatory holdout and never promotes a model.
    """
    if not isinstance(spec, GameSpec):
        raise TypeError("spec_must_be_GameSpec")
    if not callable(predictor):
        raise TypeError("predictor_must_be_callable")
    if isinstance(initial_train_size, bool) or not isinstance(initial_train_size, int):
        raise ValueError("initial_train_size_must_be_an_integer")
    if initial_train_size < 1:
        raise ValueError("initial_train_size_must_be_at_least_one")
    if isinstance(baseline_replicates, bool) or not isinstance(baseline_replicates, int):
        raise ValueError("baseline_replicates_must_be_an_integer")
    if baseline_replicates < 100:
        raise ValueError("baseline_replicates_must_be_at_least_100")
    if baseline_replicates > 100_000:
        raise ValueError("baseline_replicates_exceed_safety_limit")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed_must_be_an_integer")

    ordered_records = tuple(records)
    validate_records(spec, ordered_records)
    if initial_train_size >= len(ordered_records):
        raise ValueError("initial_train_size_must_leave_at_least_one_test_draw")

    test_records = ordered_records[initial_train_size:]
    model_hits: list[int] = []
    model_rows: list[dict[str, object]] = []

    for target_index in range(initial_train_size, len(ordered_records)):
        history = ordered_records[:target_index]
        target = ordered_records[target_index]

        # The predictor sees only the immutable history prefix: no target or
        # future record is passed into its call.
        prediction = normalize_numbers(spec, predictor(history))
        actual = normalize_numbers(spec, target.numbers)
        hit_count = len(set(prediction).intersection(actual))
        model_hits.append(hit_count)
        model_rows.append(
            {
                "contest_id": target.contest_id,
                "draw_date": target.draw_date,
                "hit_count": hit_count,
            }
        )

    # Generate independent uniform tickets against the exact same test
    # contests. Keep per-contest sums (rather than a full replicate matrix) so
    # memory use is O(number_of_test_draws).
    baseline_rng = Random(seed)
    population = range(1, spec.pool_size + 1)
    baseline_per_contest_sums = [0] * len(test_records)
    baseline_all_hits: list[int] = []
    baseline_replicate_means: list[float] = []

    for _ in range(baseline_replicates):
        replicate_hits: list[int] = []
        for index, target in enumerate(test_records):
            ticket = baseline_rng.sample(population, spec.draw_size)
            actual = normalize_numbers(spec, target.numbers)
            hit_count = len(set(ticket).intersection(actual))
            replicate_hits.append(hit_count)
            baseline_per_contest_sums[index] += hit_count
            baseline_all_hits.append(hit_count)
        baseline_replicate_means.append(_mean(replicate_hits))

    baseline_per_contest_means = [
        value / baseline_replicates for value in baseline_per_contest_sums
    ]
    paired_differences = [
        model_hit - baseline_mean
        for model_hit, baseline_mean in zip(model_hits, baseline_per_contest_means)
    ]
    model_mean = _mean(model_hits)
    baseline_mean = _mean(baseline_all_hits)
    paired_mean_difference = _mean(paired_differences)
    monte_carlo_exceedances = sum(
        replicate_mean >= model_mean for replicate_mean in baseline_replicate_means
    )

    permutation_seed = seed ^ 0x9E3779B9
    permutation = _paired_sign_flip_test(
        paired_differences, seed=permutation_seed, replicates=baseline_replicates
    )

    return {
        "game": spec.key,
        "result_state": "EXPERIMENTAL_ONLY",
        "edge_proven": False,
        "confirmatory_holdout_selected": False,
        "promotion_performed": False,
        "evaluation_method": "strict_temporal_one_step_ahead_walk_forward",
        "history_policy": "predictor_receives_only_records_before_target_index",
        "shuffle_used": False,
        "initial_train_size": initial_train_size,
        "test_draws": len(test_records),
        "test_window": {
            "first_contest_id": test_records[0].contest_id,
            "first_draw_date": test_records[0].draw_date,
            "last_contest_id": test_records[-1].contest_id,
            "last_draw_date": test_records[-1].draw_date,
        },
        "model": {
            "mean_hits": model_mean,
            "median_hits": median(model_hits),
            "hit_distribution": _hit_distribution(model_hits, spec.draw_size),
            "per_contest": model_rows,
        },
        "uniform_ticket_baseline": {
            "window_matches_model": True,
            "seed": seed,
            "replicates": baseline_replicates,
            "rng": "random.Random.sample_without_replacement",
            "mean_hits": baseline_mean,
            "median_hits": median(baseline_all_hits),
            "replicate_mean_sd": _sample_sd(baseline_replicate_means),
            "hit_distribution": _hit_distribution(baseline_all_hits, spec.draw_size),
            "mean_hits_by_contest": [
                {
                    "contest_id": target.contest_id,
                    "draw_date": target.draw_date,
                    "mean_hits": per_contest_mean,
                }
                for target, per_contest_mean in zip(test_records, baseline_per_contest_means)
            ],
            "replicate_mean_hits": baseline_replicate_means,
        },
        "theoretical_uniform_reference": exact_hit_distribution(spec),
        "paired_comparison": {
            "mean_difference_hits_model_minus_baseline": paired_mean_difference,
            "paired_difference_by_contest": paired_differences,
            "monte_carlo_p_value_one_sided": (
                monte_carlo_exceedances + 1
            ) / (baseline_replicates + 1),
            "monte_carlo_exceedances": monte_carlo_exceedances,
            "monte_carlo_seed": seed,
            "monte_carlo_replicates": baseline_replicates,
            "permutation_test": permutation,
        },
        "temporal_stability": _temporal_stability_summary(
            model_hits, baseline_per_contest_means, test_records,
        ),
        "interpretation": (
            "Exploratory walk-forward comparison only. These results do not prove an edge; "
            "independent confirmation requires a separately frozen protocol and untouched data."
        ),
    }


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """Return Benjamini-Hochberg adjusted q-values in the input order."""
    values = list(p_values)
    if not values:
        return []

    normalized: list[float] = []
    for value in values:
        if isinstance(value, bool):
            raise ValueError("p_values_must_be_finite_numbers_between_zero_and_one")
        try:
            p_value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("p_values_must_be_finite_numbers_between_zero_and_one") from exc
        if not isfinite(p_value) or not 0.0 <= p_value <= 1.0:
            raise ValueError("p_values_must_be_finite_numbers_between_zero_and_one")
        normalized.append(p_value)

    n = len(normalized)
    order = sorted(range(n), key=normalized.__getitem__)
    adjusted = [1.0] * n
    running_min = 1.0
    for reverse_rank in range(n - 1, -1, -1):
        original_index = order[reverse_rank]
        rank = reverse_rank + 1
        candidate = normalized[original_index] * n / rank
        running_min = min(running_min, candidate, 1.0)
        adjusted[original_index] = running_min
    return adjusted

