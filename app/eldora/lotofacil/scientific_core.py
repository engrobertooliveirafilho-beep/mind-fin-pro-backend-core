"""Deterministic, auditable primitives for lottery research.

This module measures historical structure and compares predeclared statistics
with a uniform-draw null model. It does not predict winning numbers.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from math import isfinite, sqrt
from pathlib import Path
from random import Random
from typing import Callable, Iterable, Sequence
import hashlib
import unicodedata


Draw = tuple[int, ...]


@dataclass(frozen=True)
class GameSpec:
    key: str
    pool_size: int
    draw_size: int


_GAME_SPECS = {
    "lotofacil": GameSpec("LOTOFACIL", pool_size=25, draw_size=15),
    "megasena": GameSpec("MEGA_SENA", pool_size=60, draw_size=6),
}


def resolve_game(game: str) -> GameSpec:
    """Resolve supported game aliases without accepting an unknown ruleset."""
    normalized = unicodedata.normalize("NFKD", str(game)).encode("ascii", "ignore").decode()
    key = "".join(ch for ch in normalized.lower() if ch.isalnum())
    if key in {"lotofacil", "lf"}:
        return _GAME_SPECS["lotofacil"]
    if key in {"megasena", "mega"}:
        return _GAME_SPECS["megasena"]
    raise ValueError("unsupported_game")


def _as_integer(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError("boolean_is_not_a_number")
    number = int(value)
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("fractional_number")
    return number


def _normalize_draws(game: str, draws: Iterable[Iterable[object]]) -> tuple[GameSpec, list[Draw]]:
    spec = resolve_game(game)
    normalized: list[Draw] = []
    for index, raw_draw in enumerate(draws):
        if isinstance(raw_draw, (str, bytes)):
            raise ValueError(f"draw_{index}_must_be_an_iterable_of_numbers")
        try:
            values = tuple(_as_integer(value) for value in raw_draw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid_number_in_draw_{index}:{exc}") from exc
        if len(values) != spec.draw_size:
            raise ValueError(f"draw_{index}_must_contain_{spec.draw_size}_numbers")
        if len(set(values)) != spec.draw_size:
            raise ValueError(f"duplicate_number_in_draw_{index}")
        if any(value < 1 or value > spec.pool_size for value in values):
            raise ValueError(f"number_out_of_range_in_draw_{index}")
        normalized.append(tuple(sorted(values)))
    if not normalized:
        raise ValueError("dataset_has_no_draws")
    return spec, normalized


def validate_draws(
    game: str,
    draws: Iterable[Iterable[object]],
    contest_ids: Sequence[object] | None = None,
) -> dict[str, object]:
    """Validate game rules and, when supplied, uniqueness of contest IDs.

    Without contest_ids this only validates draw shape/range/within-draw
    uniqueness; callers must not treat it as a duplicate-contest audit.
    """
    spec, normalized = _normalize_draws(game, draws)
    contest_check = "NOT_PROVIDED"
    if contest_ids is not None:
        if len(contest_ids) != len(normalized):
            raise ValueError("contest_id_count_does_not_match_draw_count")
        keys = [str(value).strip() for value in contest_ids]
        if any(not value for value in keys):
            raise ValueError("empty_contest_id")
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate_contest_id")
        contest_check = "UNIQUE"
    return {
        "valid": True,
        "game": spec.key,
        "draw_count": len(normalized),
        "numbers_per_draw": spec.draw_size,
        "number_range": [1, spec.pool_size],
        "contest_id_check": contest_check,
    }


def dataset_sha256(path: str | Path) -> dict[str, object]:
    """Return an exact byte-level fingerprint; this does not version or store data."""
    file_path = Path(path)
    digest = hashlib.sha256()
    byte_count = 0
    with file_path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            byte_count += len(block)
            digest.update(block)
    return {"path": str(file_path), "bytes": byte_count, "sha256": digest.hexdigest()}


def frequency_report(game: str, draws: Iterable[Iterable[object]]) -> dict[str, object]:
    """Describe marginal frequencies against the uniform-game expectation."""
    spec, normalized = _normalize_draws(game, draws)
    counts = Counter(number for draw in normalized for number in draw)
    n_draws = len(normalized)
    probability = spec.draw_size / spec.pool_size
    expected = n_draws * probability
    standard_deviation = sqrt(n_draws * probability * (1.0 - probability))
    rows = []
    for number in range(1, spec.pool_size + 1):
        observed = counts[number]
        z_score = (observed - expected) / standard_deviation if standard_deviation else 0.0
        rows.append({
            "number": number,
            "observed": observed,
            "relative_frequency": observed / (n_draws * spec.draw_size),
            "expected_relative_frequency": 1.0 / spec.pool_size,
            "expected_under_uniform": expected,
            "z_score_unadjusted": z_score,
        })
    return {
        "game": spec.key,
        "draw_count": n_draws,
        "interpretation": "descriptive_only; no predictive claim",
        "frequencies": rows,
    }


def pair_cooccurrence_report(game: str, draws: Iterable[Iterable[object]]) -> dict[str, object]:
    """Report pair counts and their combinatorial expectation under uniform draws."""
    spec, normalized = _normalize_draws(game, draws)
    counts: Counter[tuple[int, int]] = Counter()
    for draw in normalized:
        counts.update(combinations(draw, 2))
    n_draws = len(normalized)
    pair_probability = (spec.draw_size * (spec.draw_size - 1)) / (
        spec.pool_size * (spec.pool_size - 1)
    )
    expected = n_draws * pair_probability
    pairs = []
    for first, second in combinations(range(1, spec.pool_size + 1), 2):
        pairs.append({
            "pair": [first, second],
            "observed": counts[(first, second)],
            "expected_under_uniform": expected,
        })
    return {
        "game": spec.key,
        "draw_count": n_draws,
        "interpretation": "descriptive_only; pair counts require multiplicity correction before claims",
        "pairs": pairs,
    }


def _max_frequency_z(spec: GameSpec, counts: Sequence[int], n_draws: int) -> float:
    probability = spec.draw_size / spec.pool_size
    expected = n_draws * probability
    standard_deviation = sqrt(n_draws * probability * (1.0 - probability))
    if not standard_deviation:
        return 0.0
    return max(
        abs((counts[number] - expected) / standard_deviation)
        for number in range(1, spec.pool_size + 1)
    )


def uniform_frequency_null_test(
    game: str,
    draws: Iterable[Iterable[object]],
    simulations: int = 1000,
    seed: int = 20261212,
) -> dict[str, object]:
    """Test the predeclared max marginal-frequency deviation against uniform draws.

    Each simulated contest samples without replacement within a draw.
    The maximum across numbers is the single test statistic, so the test
    accounts for scanning all numbers for the most extreme frequency.
    """
    spec, normalized = _normalize_draws(game, draws)
    if simulations < 100:
        raise ValueError("simulations_must_be_at_least_100")
    if simulations > 100000:
        raise ValueError("simulations_exceed_safety_limit")
    n_draws = len(normalized)
    observed_counts = Counter(number for draw in normalized for number in draw)
    observed_statistic = _max_frequency_z(
        spec, [observed_counts[number] for number in range(spec.pool_size + 1)], n_draws
    )
    rng = Random(seed)
    population = range(1, spec.pool_size + 1)
    exceedances = 0
    for _ in range(simulations):
        simulated_counts = [0] * (spec.pool_size + 1)
        for _ in range(n_draws):
            for number in rng.sample(population, spec.draw_size):
                simulated_counts[number] += 1
        if _max_frequency_z(spec, simulated_counts, n_draws) >= observed_statistic:
            exceedances += 1
    p_value = (exceedances + 1) / (simulations + 1)
    return {
        "game": spec.key,
        "draw_count": n_draws,
        "test": "maximum_absolute_marginal_frequency_z",
        "null_model": "independent_uniform_draws_without_replacement_within_contest",
        "observed_statistic": observed_statistic,
        "simulations": simulations,
        "seed": seed,
        "p_value_monte_carlo": p_value,
        "interpretation": "failure_to_detect_is_not_proof_of_absence",
        "holdout_used": False,
        "result_state": "EXPLORATORY_ONLY",
    }


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """Return BH-adjusted q-values in the original order."""
    values = [float(value) for value in p_values]
    if any(not isfinite(value) or value < 0.0 or value > 1.0 for value in values):
        raise ValueError("p_values_must_be_finite_and_between_zero_and_one")
    count = len(values)
    if not count:
        return []
    ordered = sorted(enumerate(values), key=lambda pair: pair[1])
    adjusted = [1.0] * count
    running = 1.0
    for rank_index in range(count - 1, -1, -1):
        original_index, p_value = ordered[rank_index]
        rank = rank_index + 1
        running = min(running, p_value * count / rank)
        adjusted[original_index] = min(1.0, running)
    return adjusted


def walk_forward(
    game: str,
    draws: Iterable[Iterable[object]],
    predictor: Callable[[Sequence[Draw]], Iterable[object]],
    initial_train_size: int,
) -> dict[str, object]:
    """Score one-step-ahead predictions using history only up to each target.

    The draws must already be ordered chronologically. This function never
    sorts or exposes the target draw to predictor().
    """
    spec, normalized = _normalize_draws(game, draws)
    if initial_train_size < 1 or initial_train_size >= len(normalized):
        raise ValueError("initial_train_size_must_leave_at_least_one_test_draw")
    results = []
    for target_index in range(initial_train_size, len(normalized)):
        history = tuple(normalized[:target_index])
        prediction = tuple(sorted(set(_as_integer(x) for x in predictor(history))))
        if len(prediction) != spec.draw_size:
            raise ValueError("predictor_must_return_exactly_the_game_draw_size")
        if any(number < 1 or number > spec.pool_size for number in prediction):
            raise ValueError("predictor_returned_number_out_of_range")
        actual = normalized[target_index]
        results.append({
            "target_index": target_index,
            "training_draws": target_index,
            "prediction": list(prediction),
            "hits": len(set(prediction).intersection(actual)),
        })
    hits = [int(row["hits"]) for row in results]
    return {
        "game": spec.key,
        "initial_train_size": initial_train_size,
        "test_draws": len(results),
        "mean_hits": sum(hits) / len(hits),
        "hit_counts": hits,
        "interpretation": "walk_forward_score_only; compare with matched uniform baseline",
        "result_state": "EXPLORATORY_ONLY",
    }
