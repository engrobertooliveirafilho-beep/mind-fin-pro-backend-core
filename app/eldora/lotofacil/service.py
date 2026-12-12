"""Domain service for the Eldora lottery research foundation."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Callable

from app.eldora.lotofacil.scientific_core import (
    benjamini_hochberg,
    dataset_sha256,
    frequency_report,
    pair_cooccurrence_report,
    validate_draws,
    uniform_frequency_null_test,
    walk_forward,
)


class EldoralotofacilService:
    feature_flag = "ELDORA_CANONICAL_LOTOFACIL"

    def health(self):
        return {
            "family": "lottery_science",
            "status": "experimental_foundation_unvalidated",
            "feature_flag": self.feature_flag,
            "supported_games": ["LOTOFACIL", "MEGA_SENA"],
            "scientific_edge_proven": False,
            "production_prediction_enabled": False,
            "capabilities": [
                "draw_validation",
                "dataset_sha256",
                "frequency_description",
                "pair_cooccurrence_description",
                "uniform_frequency_null_test",
                "walk_forward_scoring",
                "multiple_test_adjustment",
            ],
        }

    def validate(self, game: str, draws: Iterable[Iterable[object]], contest_ids: Sequence[object] | None = None):
        return validate_draws(game, draws, contest_ids=contest_ids)

    def fingerprint(self, path: str | Path):
        return dataset_sha256(path)

    def describe(self, game: str, draws: Iterable[Iterable[object]]):
        materialized = tuple(tuple(draw) for draw in draws)
        return {
            "frequency": frequency_report(game, materialized),
            "pair_cooccurrence": pair_cooccurrence_report(game, materialized),
        }

    def test_uniform_frequency(self, game: str, draws: Iterable[Iterable[object]], simulations: int = 1000, seed: int = 20261212):
        return uniform_frequency_null_test(game, draws, simulations=simulations, seed=seed)

    def score_walk_forward(self, game: str, draws: Iterable[Iterable[object]], predictor: Callable, initial_train_size: int):
        return walk_forward(game, draws, predictor=predictor, initial_train_size=initial_train_size)

    def adjust_multiple_tests(self, p_values: Sequence[float]):
        return benjamini_hochberg(p_values)
