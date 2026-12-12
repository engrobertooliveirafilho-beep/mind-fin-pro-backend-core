"""Transparent baseline models. These generate research candidates, not advice."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from random import Random
from typing import Callable

from .domain import DrawRecord, GameSpec, normalize_numbers


Predictor = Callable[[Sequence[DrawRecord]], tuple[int, ...]]


def random_uniform(spec: GameSpec, seed: int = 20261212) -> Predictor:
    """Uniform ticket generator used only as a matched research baseline."""
    rng = Random(seed)

    def predict(history: Sequence[DrawRecord]) -> tuple[int, ...]:
        return tuple(sorted(rng.sample(range(1, spec.pool_size + 1), spec.draw_size)))

    return predict


def historical_frequency(spec: GameSpec) -> Predictor:
    """Select the most frequent past numbers; ties break by number, never by target."""
    def predict(history: Sequence[DrawRecord]) -> tuple[int, ...]:
        if not history:
            raise ValueError("history_required")
        counts = Counter(number for row in history for number in row.numbers)
        ranked = sorted(range(1, spec.pool_size + 1), key=lambda n: (-counts[n], n))
        return tuple(sorted(ranked[:spec.draw_size]))
    return predict


def recency_weighted(spec: GameSpec, half_life_draws: float = 100.0) -> Predictor:
    """Exponentially down-weight old observations; parameter must be frozen in protocol."""
    if half_life_draws <= 0:
        raise ValueError("half_life_draws_must_be_positive")
    decay = 0.5 ** (1.0 / half_life_draws)

    def predict(history: Sequence[DrawRecord]) -> tuple[int, ...]:
        if not history:
            raise ValueError("history_required")
        scores = [0.0] * (spec.pool_size + 1)
        for age, row in enumerate(reversed(history)):
            weight = decay ** age
            for number in row.numbers:
                scores[number] += weight
        ranked = sorted(range(1, spec.pool_size + 1), key=lambda n: (-scores[n], n))
        return tuple(sorted(ranked[:spec.draw_size]))
    return predict


def cooccurrence_greedy(spec: GameSpec, pair_weight: float = 0.25) -> Predictor:
    """Greedy marginal-plus-pair score baseline; descriptive structure is not edge."""
    if pair_weight < 0:
        raise ValueError("pair_weight_must_be_nonnegative")

    def predict(history: Sequence[DrawRecord]) -> tuple[int, ...]:
        if not history:
            raise ValueError("history_required")
        n = len(history)
        marginal = Counter(x for row in history for x in row.numbers)
        pair_counts: Counter[tuple[int, int]] = Counter()
        for row in history:
            values = tuple(sorted(row.numbers))
            for i, left in enumerate(values):
                for right in values[i + 1:]:
                    pair_counts[(left, right)] += 1
        selected: list[int] = []
        remaining = set(range(1, spec.pool_size + 1))
        while len(selected) < spec.draw_size:
            def score(candidate: int) -> tuple[float, int]:
                interaction = sum(pair_counts[tuple(sorted((candidate, chosen)))] for chosen in selected)
                return (marginal[candidate] + pair_weight * interaction / max(1, n), -candidate)
            choice = max(remaining, key=score)
            selected.append(choice)
            remaining.remove(choice)
        return tuple(sorted(selected))
    return predict


def model_registry(spec: GameSpec, *, random_seed: int = 20261212) -> dict[str, Predictor]:
    """Return explicit implemented baselines; unspecified historical methods are omitted."""
    return {
        # Keep the model's random stream distinct from the evaluator's matched
        # uniform baseline stream (which uses the protocol seed directly).
        "uniform_random": random_uniform(spec, seed=random_seed ^ 0xA5A5A5A5),
        "historical_frequency": historical_frequency(spec),
        "recency_weighted_100": recency_weighted(spec, half_life_draws=100),
        "cooccurrence_greedy_025": cooccurrence_greedy(spec, pair_weight=0.25),
    }


def validate_prediction(spec: GameSpec, values: Sequence[object]) -> tuple[int, ...]:
    return normalize_numbers(spec, values)


def unavailable_historical_method(name: str) -> None:
    """Fail closed when a dossier names a method without a complete formula/contract."""
    raise NotImplementedError(f"method_definition_not_certified:{name}")
