"""Compatibility facade and experimental service API for Eldora Loteria."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Callable

from .analytics import analyze_dataset
from .capabilities import capability_statuses
from .datasets import load_dataset
from .domain import DrawRecord, resolve_game
from .evaluation import benjamini_hochberg, evaluate_walk_forward
from .models import model_registry
from .portfolio import greedy_diverse_portfolio
from .quantum import quantum_status
from .research_engine import EldoraResearchEngine
from .scientific_core import (
    dataset_sha256,
    frequency_report,
    pair_cooccurrence_report,
    validate_draws,
    uniform_frequency_null_test,
    walk_forward,
)


class EldoralotofacilService:
    feature_flag = "ELDORA_CANONICAL_LOTOFACIL"

    def __init__(self) -> None:
        self._engine = EldoraResearchEngine()

    def health(self) -> dict[str, object]:
        return {
            **self._engine.health(),
            "feature_flag": self.feature_flag,
            "capabilities": [
                "local_json_csv_ingestion_and_hash",
                "historical_dataset_validation",
                "descriptive_analytics",
                "uniform_ticket_baseline",
                "temporal_walk_forward",
                "matched_hit_distribution",
                "bh_multiplicity_adjustment_within_run",
                "append_only_hash_chained_local_ledger",
                "candidate_portfolio_diversification",
                "474_requirement_traceability",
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

    def describe_local_dataset(self, path: str | Path, game: str, source_url: str | None = None):
        return self._engine.describe_dataset(path, game, source_url=source_url)

    def test_uniform_frequency(self, game: str, draws: Iterable[Iterable[object]], simulations: int = 1000, seed: int = 20261212):
        return uniform_frequency_null_test(game, draws, simulations=simulations, seed=seed)

    def score_walk_forward(self, game: str, draws: Iterable[Iterable[object]], predictor: Callable, initial_train_size: int):
        return walk_forward(game, draws, predictor=predictor, initial_train_size=initial_train_size)

    def adjust_multiple_tests(self, p_values: Sequence[float]):
        return benjamini_hochberg(p_values)

    def compare_models(self, path: str | Path, game: str, initial_train_size: int, baseline_replicates: int = 1000, seed: int = 20261212, ledger_path: str | Path | None = None):
        return self._engine.compare_baselines(path, game, initial_train_size=initial_train_size, baseline_replicates=baseline_replicates, seed=seed, ledger_path=ledger_path)

    def optimize_portfolio(self, game: str, candidates: Sequence[Sequence[object]], ticket_count: int, objective: str = "pair_coverage"):
        return greedy_diverse_portfolio(resolve_game(game), candidates, ticket_count, objective)

    def capabilities(self):
        return capability_statuses()

    def quantum(self):
        return quantum_status()
