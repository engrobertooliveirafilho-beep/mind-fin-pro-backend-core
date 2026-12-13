"""Transparent baseline models. These generate research candidates, not advice."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from math import isfinite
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


def beta_binomial_inclusion_posterior(
    spec: GameSpec,
    history: Sequence[DrawRecord],
    prior_strength: float = 20.0,
) -> list[dict[str, float | int]]:
    """Estimate each number's marginal inclusion probability with a Beta prior.

    The prior mean is the game's uniform inclusion rate. This is a marginal
    approximation: per-number posteriors are dependent because each draw has
    a fixed number of selections. It is therefore a ranking baseline, not a
    joint probability distribution over tickets.
    """
    if isinstance(prior_strength, bool) or not isinstance(prior_strength, (int, float)) or not isfinite(prior_strength) or prior_strength <= 0:
        raise ValueError("prior_strength_must_be_a_positive_finite_number")
    if not history:
        raise ValueError("history_required")
    accumulator = BetaBinomialInclusionAccumulator(spec, prior_strength)
    for draw in history:
        accumulator.observe_draw(draw.numbers)
    return accumulator.posterior()


@dataclass
class BetaBinomialInclusionAccumulator:
    """Incremental marginal Beta-Binomial state for fixed-size draw inclusion.

    The model approximates each number's inclusion as a Bernoulli process.
    Its marginals are dependent because each lottery draw has fixed size; this
    accumulator is a ranking baseline, not a joint ticket distribution.
    """
    spec: GameSpec
    prior_strength: float = 20.0
    draws_observed: int = 0
    successes: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        _validate_prior_strength(self.prior_strength)
        if isinstance(self.draws_observed, bool) or not isinstance(self.draws_observed, int) or self.draws_observed < 0:
            raise ValueError("draws_observed_must_be_nonnegative_integer")
        if not self.successes:
            self.successes = [0] * (self.spec.pool_size + 1)
        if len(self.successes) != self.spec.pool_size + 1 or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > self.draws_observed
            for value in self.successes
        ):
            raise ValueError("success_counts_incompatible_with_game_or_draw_count")

    def observe_draw(self, numbers: Sequence[object]) -> None:
        normalized = normalize_numbers(self.spec, numbers)
        for number in normalized:
            self.successes[number] += 1
        self.draws_observed += 1

    def posterior(self) -> list[dict[str, float | int]]:
        prior_mean = self.spec.draw_size / self.spec.pool_size
        alpha_prior = prior_mean * float(self.prior_strength)
        beta_prior = (1.0 - prior_mean) * float(self.prior_strength)
        result = []
        for number in range(1, self.spec.pool_size + 1):
            alpha = alpha_prior + self.successes[number]
            beta = beta_prior + self.draws_observed - self.successes[number]
            total = alpha + beta
            result.append({
                "number": number,
                "observed_inclusions": self.successes[number],
                "draws_observed": self.draws_observed,
                "posterior_alpha": alpha,
                "posterior_beta": beta,
                "posterior_mean_inclusion_probability": alpha / total,
                "posterior_variance": alpha * beta / (total * total * (total + 1.0)),
                "prior_mean_inclusion_probability": prior_mean,
            })
        return result


def _validate_prior_strength(prior_strength: float) -> None:
    if isinstance(prior_strength, bool) or not isinstance(prior_strength, (int, float)) or not isfinite(prior_strength) or prior_strength <= 0:
        raise ValueError("prior_strength_must_be_a_positive_finite_number")


def bayesian_smoothed_frequency(spec: GameSpec, prior_strength: float = 20.0) -> Predictor:
    """Rank numbers by Beta-Binomial posterior mean under a uniform prior."""
    _validate_prior_strength(prior_strength)
    def predict(history: Sequence[DrawRecord]) -> tuple[int, ...]:
        rows = beta_binomial_inclusion_posterior(spec, history, prior_strength)
        ranked = sorted(rows, key=lambda row: (-float(row["posterior_mean_inclusion_probability"]), int(row["number"])))
        return tuple(sorted(int(row["number"]) for row in ranked[:spec.draw_size]))
    return predict


def markov_presence_probabilities(
    spec: GameSpec,
    history: Sequence[DrawRecord],
    prior_strength: float = 20.0,
) -> list[dict[str, float | int | bool]]:
    """Estimate next-draw inclusion conditional on each number's last state.

    This is a first-order binary-presence Markov baseline with Beta smoothing.
    It uses only adjacent transitions inside the supplied history; it is not a
    hidden-state or regime model.
    """
    _validate_prior_strength(prior_strength)
    if not history:
        raise ValueError("history_required")
    prior_mean = spec.draw_size / spec.pool_size
    alpha_prior = prior_mean * float(prior_strength)
    beta_prior = (1.0 - prior_mean) * float(prior_strength)
    present_successes = [0] * (spec.pool_size + 1)
    present_trials = [0] * (spec.pool_size + 1)
    absent_successes = [0] * (spec.pool_size + 1)
    absent_trials = [0] * (spec.pool_size + 1)
    for previous, current in zip(history, history[1:]):
        previous_set = set(previous.numbers)
        current_set = set(current.numbers)
        for number in range(1, spec.pool_size + 1):
            if number in previous_set:
                present_trials[number] += 1
                present_successes[number] += number in current_set
            else:
                absent_trials[number] += 1
                absent_successes[number] += number in current_set
    last_set = set(history[-1].numbers)
    result = []
    for number in range(1, spec.pool_size + 1):
        was_present = number in last_set
        trials = present_trials[number] if was_present else absent_trials[number]
        successes = present_successes[number] if was_present else absent_successes[number]
        alpha = alpha_prior + successes
        beta = beta_prior + trials - successes
        result.append({
            "number": number,
            "last_state_present": was_present,
            "transition_trials_for_last_state": trials,
            "transition_successes": successes,
            "posterior_next_inclusion_probability": alpha / (alpha + beta),
            "prior_mean_inclusion_probability": prior_mean,
        })
    return result


def markov_presence_one_step(spec: GameSpec, prior_strength: float = 20.0) -> Predictor:
    """Rank numbers by smoothed P(present next | present/absent now)."""
    _validate_prior_strength(prior_strength)
    def predict(history: Sequence[DrawRecord]) -> tuple[int, ...]:
        rows = markov_presence_probabilities(spec, history, prior_strength)
        ranked = sorted(rows, key=lambda row: (-float(row["posterior_next_inclusion_probability"]), int(row["number"])))
        return tuple(sorted(int(row["number"]) for row in ranked[:spec.draw_size]))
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
        "bayesian_smoothed_frequency_beta20": bayesian_smoothed_frequency(spec, prior_strength=20.0),
        "markov_presence_beta20": markov_presence_one_step(spec, prior_strength=20.0),
    }


def validate_prediction(spec: GameSpec, values: Sequence[object]) -> tuple[int, ...]:
    return normalize_numbers(spec, values)


def unavailable_historical_method(name: str) -> None:
    """Fail closed when a dossier names a method without a complete formula/contract."""
    raise NotImplementedError(f"method_definition_not_certified:{name}")

