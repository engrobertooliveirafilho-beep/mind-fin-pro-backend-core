"""Local, reproducible research runner for Eldora Loteria."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .analytics import analyze_dataset
from .agents import HypothesisProposal, validate_proposal
from .capabilities import capability_statuses
from .combinatorics import cooccurrence_by_order
from .datasets import load_dataset
from .evaluation import benjamini_hochberg, evaluate_walk_forward
from .hypotheses import run_uniform_null_battery
from .ledger import append_event
from .models import model_registry
from .portfolio import greedy_diverse_portfolio
from .protocol import ExperimentProtocol
from .quantum import quantum_status
from .storage import EldoraStore


class EldoraResearchEngine:
    """Exploratory engine; it cannot certify an edge or enable production picks."""

    version = "0.1.0-experimental"

    def health(self) -> dict[str, object]:
        return {
            "product": "ELDORA_LOTERIA",
            "state": "EXPERIMENTAL_LOCAL_RESEARCH",
            "engine_version": self.version,
            "supported_games": ["LOTOFACIL", "MEGA_SENA"],
            "powerball_state": "BLOCKED_NO_CERTIFIED_DATASET",
            "scientific_edge_proven": False,
            "production_prediction_enabled": False,
            "quantum_adapter_enabled": False,
            "capability_catalog_count": 474,
        }

    def capabilities(self) -> dict[str, object]:
        return capability_statuses()

    def quantum(self) -> dict[str, object]:
        return quantum_status()

    def review_hypothesis(self, proposal: HypothesisProposal) -> dict[str, object]:
        return validate_proposal(proposal)

    def diversify_portfolio(self, game: str, candidates, ticket_count: int, objective: str = "pair_coverage"):
        from .domain import resolve_game

        spec = resolve_game(game)
        return greedy_diverse_portfolio(spec, candidates, ticket_count, objective=objective)

    def cooccurrence(self, path: str | Path, game: str, order: int, top_k: int = 100) -> dict[str, object]:
        snapshot = load_dataset(path, game=game)
        return cooccurrence_by_order(snapshot.spec, snapshot.records, order, top_k=top_k)

    def persist_dataset(self, path: str | Path, game: str, store_path: str | Path, source_url: str | None = None):
        snapshot = load_dataset(path, game=game, source_url=source_url)
        storage = EldoraStore(store_path).store_dataset(snapshot)
        return {"dataset": snapshot.to_dict(), "storage": storage, "run_state": "DATASET_VERSION_PERSISTED_BY_SHA256"}

    def test_hypotheses(
        self, path: str | Path, game: str, *, simulations: int = 100, seed: int = 20261213,
        ledger_path: str | Path | None = None, storage_path: str | Path | None = None,
    ) -> dict[str, object]:
        snapshot = load_dataset(path, game=game)
        result = run_uniform_null_battery(snapshot.spec, snapshot.records, simulations=simulations, seed=seed)
        result["dataset"] = snapshot.to_dict()
        if ledger_path is not None:
            result["ledger_event"] = append_event(
                ledger_path,
                "exploratory_uniform_null_battery",
                {
                    "game": snapshot.spec.key,
                    "dataset_sha256": snapshot.sha256,
                    "simulations": simulations,
                    "seed": seed,
                    "hypotheses": result["family"],
                    "result_state": result["result_state"],
                },
            )
        if storage_path is not None:
            store = EldoraStore(storage_path)
            store.store_dataset(snapshot)
            result["storage_event"] = store.store_experiment(result, dataset_sha256=snapshot.sha256)
        return result

    def describe_dataset(self, path: str | Path, game: str, source_url: str | None = None, storage_path: str | Path | None = None) -> dict[str, Any]:
        snapshot = load_dataset(path, game=game, source_url=source_url)
        analysis = analyze_dataset(snapshot.spec, snapshot.records)
        result = {
            "run_state": "DESCRIPTIVE_ONLY",
            "dataset": snapshot.to_dict(),
            "analysis": analysis,
            "scientific_edge_proven": False,
            "production_prediction_enabled": False,
        }
        if storage_path is not None:
            store = EldoraStore(storage_path)
            store.store_dataset(snapshot)
            result["storage_event"] = store.store_experiment(result, dataset_sha256=snapshot.sha256)
        return result

    def compare_baselines(
        self,
        path: str | Path,
        game: str,
        *,
        initial_train_size: int,
        baseline_replicates: int = 1000,
        seed: int = 20261212,
        source_url: str | None = None,
        ledger_path: str | Path | None = None,
        storage_path: str | Path | None = None,
    ) -> dict[str, Any]:
        snapshot = load_dataset(path, game=game, source_url=source_url)
        predictors = model_registry(snapshot.spec, random_seed=seed)
        results: list[dict[str, Any]] = []
        p_values: list[float] = []
        protocols: list[dict[str, Any]] = []
        for index, (model_name, predictor) in enumerate(predictors.items()):
            run_seed = seed + index
            protocol = ExperimentProtocol(
                protocol_id=f"ELDORA-EXP-{snapshot.spec.key}-{index + 1:02d}",
                game=snapshot.spec.key,
                dataset_sha256=snapshot.sha256,
                hypothesis=f"{model_name}_beats_matched_uniform_ticket_baseline",
                model_name=model_name,
                initial_train_size=initial_train_size,
                simulations=baseline_replicates,
                seed=run_seed,
                confirmatory_holdout=False,
            )
            outcome = evaluate_walk_forward(
                snapshot.spec,
                snapshot.records,
                predictor,
                initial_train_size=initial_train_size,
                baseline_replicates=baseline_replicates,
                seed=run_seed,
            )
            outcome["model_name"] = model_name
            outcome["protocol_sha256"] = protocol.frozen_sha256()
            outcome["protocol"] = protocol.canonical_dict()
            results.append(outcome)
            protocols.append({"protocol": protocol.canonical_dict(), "sha256": protocol.frozen_sha256()})
            p_values.append(float(outcome["paired_comparison"]["monte_carlo_p_value_one_sided"]))
        q_values = benjamini_hochberg(p_values)
        for result, q in zip(results, q_values):
            result["bh_q_value_within_this_run"] = q
            result["interpretation"] = "EXPLORATORY_ONLY; this family does not include undisclosed prior experiments"
        leaderboard = sorted(
            results,
            key=lambda row: (-float(row["model"]["mean_hits"]), str(row["model_name"])),
        )
        leaderboard_rows = [
            {
                "rank_by_exploratory_mean_hits": rank,
                "model_name": row["model_name"],
                "mean_hits": row["model"]["mean_hits"],
                "median_hits": row["model"]["median_hits"],
                "monte_carlo_p_value_one_sided": row["paired_comparison"]["monte_carlo_p_value_one_sided"],
                "bh_q_value_within_this_run": row["bh_q_value_within_this_run"],
                "result_state": "EXPLORATORY_ONLY_NOT_CHAMPION_PROMOTION",
            }
            for rank, row in enumerate(leaderboard, start=1)
        ]
        result = {
            "schema_version": "eldora-research-run/1",
            "run_state": "EXPLORATORY_ONLY",
            "game": snapshot.spec.key,
            "dataset": snapshot.to_dict(),
            "analysis": analyze_dataset(snapshot.spec, snapshot.records),
            "protocols_frozen_before_scoring": protocols,
            "model_results": results,
            "leaderboard": {
                "ordering_rule": "descending_mean_hits_then_model_name_ascending",
                "status": "EXPLORATORY_ONLY_NO_CHAMPION_SELECTED",
                "promoted_model": None,
                "rows": leaderboard_rows,
            },
            "multiplicity": {
                "method": "Benjamini-Hochberg",
                "family_size": len(results),
                "scope": "models in this invocation only; prior exploratory attempts must be added before confirmatory claims",
            },
            "seed_policy": {
                "protocol_and_uniform_baseline_seed": seed,
                "uniform_model_seed": seed ^ 0xA5A5A5A5,
                "streams_are_independent_by_deterministic_seed_derivation": True,
            },
            "scientific_edge_proven": False,
            "production_prediction_enabled": False,
            "confirmatory_holdout_used": False,
        }
        if ledger_path is not None:
            event = append_event(ledger_path, "exploratory_model_comparison", {
                "game": snapshot.spec.key,
                "dataset_sha256": snapshot.sha256,
                "protocol_hashes": [p["sha256"] for p in protocols],
                "result_state": result["run_state"],
                "model_names": list(predictors),
            })
            result["ledger_event"] = event
        if storage_path is not None:
            store = EldoraStore(storage_path)
            store.store_dataset(snapshot)
            result["storage_event"] = store.store_experiment(result, dataset_sha256=snapshot.sha256)
        return result

