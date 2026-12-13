"""Technical behavior checks for the Eldora experimental foundation.

Passing these tests certifies only the exercised software contracts on local
fixtures. It does not certify official data, predictive edge, or production.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

try:  # Canonical import path in the application repository.
    from app.eldora.lotofacil import agents, analytics, combinatorics, datasets, domain, evaluation, hypotheses, ledger, models, portfolio, probability, protocol, quantum, scientific_core, storage
    from app.eldora.lotofacil.cli import main
    from app.eldora.lotofacil.capabilities import TECHNICAL_TEST_EVIDENCE, capability_statuses
    from app.eldora.lotofacil.research_engine import EldoraResearchEngine
except ModuleNotFoundError:  # Standalone local package used during this build.
    from eldora_loteria_engine import agents, analytics, combinatorics, datasets, domain, evaluation, hypotheses, ledger, models, portfolio, probability, protocol, quantum, scientific_core, storage
    from eldora_loteria_engine.cli import main
    from eldora_loteria_engine.capabilities import TECHNICAL_TEST_EVIDENCE, capability_statuses
    from eldora_loteria_engine.research_engine import EldoraResearchEngine


def lotofacil_records(count: int = 6) -> tuple[domain.DrawRecord, ...]:
    return tuple(
        domain.DrawRecord(
            contest_id=str(index + 1),
            draw_date=f"2026-01-{index + 1:02d}",
            numbers=tuple(range(index + 1, index + 16)),
        )
        for index in range(count)
    )


class DomainCertification(unittest.TestCase):
    def test_validates_both_supported_game_rules(self) -> None:
        self.assertEqual(domain.resolve_game("Lotof�cil").draw_size, 15)
        self.assertEqual(domain.resolve_game("Mega-Sena").pool_size, 60)

    def test_validates_sequence_range_duplicates_normalization_and_gaps(self) -> None:
        spec = domain.resolve_game("Lotof�cil")
        records = list(lotofacil_records(3))
        records[2] = domain.DrawRecord("4", records[2].draw_date, records[2].numbers)
        result = domain.validate_records(spec, records)
        self.assertTrue(result["valid"])
        self.assertEqual(result["contest_gaps"], 1)
        self.assertEqual(domain.normalize_numbers(spec, reversed(records[0].numbers)), records[0].numbers)
        with self.assertRaises(domain.LotteryDomainError):
            domain.normalize_numbers(spec, [*range(1, 15), 15, 15])
        with self.assertRaises(domain.LotteryDomainError):
            domain.normalize_numbers(spec, [*range(1, 15), 26])
        with self.assertRaises(domain.LotteryDomainError):
            domain.validate_records(spec, list(reversed(records)))

    def test_blocks_powerball_without_certified_rules(self) -> None:
        with self.assertRaises(domain.UnsupportedGameError):
            domain.resolve_game("Powerball")


class DatasetCertification(unittest.TestCase):
    def test_json_ingestion_validation_and_sha256(self) -> None:
        payload = {
            "game": "LOTOFACIL",
            "generated_at": "2026-12-12T12:00:00Z",
            "draws": [
                {"concurso": row.contest_id, "data": row.draw_date, "dezenas": list(row.numbers)}
                for row in lotofacil_records(4)
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "draws.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            snapshot = datasets.load_dataset(path, "lotofacil")
            self.assertEqual(len(snapshot.records), 4)
            self.assertEqual(len(snapshot.sha256), 64)
            self.assertEqual(snapshot.validation["schema_version"], "r4_official_json_v1")
            self.assertEqual(snapshot.to_dict()["draw_count"], 4)
            self.assertEqual(snapshot.sha256, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_sqlite_persists_content_addressed_dataset_and_experiment_history(self) -> None:
        payload = {
            "game": "LOTOFACIL",
            "draws": [
                {"concurso": row.contest_id, "data": row.draw_date, "dezenas": list(row.numbers)}
                for row in lotofacil_records(3)
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dataset_path = root / "draws.json"
            dataset_path.write_text(json.dumps(payload), encoding="utf-8")
            snapshot = datasets.load_dataset(dataset_path, "LOTOFACIL")
            store = storage.EldoraStore(root / "research.sqlite")
            first = store.store_dataset(snapshot)
            second = store.store_dataset(snapshot)
            self.assertEqual(first["dataset_sha256"], second["dataset_sha256"])
            self.assertEqual(store.read_dataset_bytes(snapshot.sha256), dataset_path.read_bytes())
            with self.assertRaises(KeyError):
                store.store_experiment({"game": "LOTOFACIL", "run_state": "EXPLORATORY_ONLY"}, dataset_sha256="0" * 64)
            event = store.store_experiment(
                {"game": "LOTOFACIL", "run_state": "EXPLORATORY_ONLY", "dataset": snapshot.to_dict()},
                dataset_sha256=snapshot.sha256,
            )
            self.assertEqual(event["dataset_sha256"], snapshot.sha256)
            self.assertEqual(len(store.list_experiments()), 1)

    def test_csv_ingestion_and_duplicate_contest_rejection(self) -> None:
        rows = lotofacil_records(2)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "draws.csv"
            lines = ["concurso,data,dezenas"]
            lines.extend(f"{r.contest_id},{r.draw_date},\"{','.join(map(str, r.numbers))}\"" for r in rows)
            path.write_text("\n".join(lines), encoding="utf-8")
            self.assertEqual(len(datasets.load_dataset(path, "lf").records), 2)
            path.write_text("\n".join([lines[0], lines[1], lines[1]]), encoding="utf-8")
            with self.assertRaises(datasets.DatasetLoadError):
                datasets.load_dataset(path, "lf")


class AnalysisAndModelCertification(unittest.TestCase):
    def test_descriptive_statistics_have_expected_shapes(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        result = analytics.analyze_dataset(spec, lotofacil_records(), windows=(3,))
        self.assertEqual(result["dataset"]["draw_count"], 6)
        self.assertEqual(len(result["frequency"]["by_number"]), 25)
        frequencies = {row["number"]: row for row in result["frequency"]["by_number"]}
        self.assertEqual(frequencies[1]["absolute"], 1)
        self.assertEqual(frequencies[6]["absolute"], 6)
        self.assertEqual(frequencies[21]["absolute"], 0)
        self.assertEqual(result["current_delays"][0]["draws_since_last_seen"], 5)
        self.assertFalse(result["current_delays"][-1]["seen_in_history"])
        self.assertEqual(result["cooccurrence_pairs"]["pair_count"], 300)
        pairs = {tuple(row["numbers"]): row["observed_count"] for row in result["cooccurrence_pairs"]["observed_and_expected"]}
        self.assertEqual(pairs[(1, 2)], 1)
        self.assertEqual(pairs[(10, 11)], 6)
        self.assertEqual(result["composition"]["sum_per_draw"][0]["sum"], 120)
        self.assertEqual(result["composition"]["parity_per_draw"][0]["odd_count"], 8)
        self.assertEqual(result["composition"]["parity_per_draw"][0]["even_count"], 7)
        self.assertEqual(result["windows"]["last_3"]["available"], True)
        self.assertEqual(result["windows"]["last_3"]["sum_summary"]["mean"], 180)
        self.assertEqual(len(result["marginal_entropy"]["per_number_binary_entropy_bits"]), 25)
        self.assertLessEqual(result["marginal_entropy"]["frequency_distribution_entropy_bits"], 5.0)
        self.assertEqual(result["frequency"]["hot_numbers_descriptive_top_10"][0]["number"], 6)
        self.assertEqual(result["frequency"]["cold_numbers_descriptive_bottom_10"][0]["number"], 21)
        self.assertEqual(sum(row["number_count"] for row in result["frequency"]["by_numeric_range_width_10"]), 25)
        concentration = result["frequency"]["concentration_and_dispersion"]
        self.assertGreaterEqual(concentration["hhi_of_pick_shares"], 0.0)
        self.assertGreaterEqual(concentration["gini_of_frequency_counts"], 0.0)
        self.assertEqual(concentration["count_range_width"], 6)
        self.assertEqual(sum(row["observed_picks"] for row in result["frequency"]["by_numeric_range_width_10"]), 90)
        self.assertEqual(len(result["frequency"]["network_weighted_pair_degree"]), 25)
        self.assertEqual(sum(row["weighted_degree"] for row in result["frequency"]["network_weighted_pair_degree"]), 1260)
        self.assertTrue(result["adjacent_window_comparisons"]["adjacent_3_draw_windows"]["available"])
        self.assertGreater(result["adjacent_window_comparisons"]["adjacent_3_draw_windows"]["total_variation_distance_of_marginal_inclusion_rates"], 0.0)
        self.assertEqual(len(result["transitions"]["per_number_presence_transition_matrix"]), 25)
        first_number_transition = result["transitions"]["per_number_presence_transition_matrix"][0]
        self.assertEqual(first_number_transition["counts"]["present_to_absent"], 1)
        self.assertEqual(first_number_transition["probabilities"]["present"]["absent"], 1.0)
        self.assertEqual(set(result["cooccurrence_by_order"]), {"2", "3"})
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY_NON_PREDICTIVE")

    def test_all_registered_baselines_return_valid_tickets(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        history = lotofacil_records(4)
        for predictor in models.model_registry(spec).values():
            self.assertEqual(len(domain.normalize_numbers(spec, predictor(history))), 15)
        first = models.random_uniform(spec, seed=87)
        second = models.random_uniform(spec, seed=87)
        self.assertEqual(first(history), second(history))

    def test_bayesian_and_markov_baselines_are_smoothed_and_valid(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        history = lotofacil_records(6)
        posterior = models.beta_binomial_inclusion_posterior(spec, history, prior_strength=20)
        self.assertEqual(len(posterior), 25)
        self.assertLess(posterior[0]["posterior_mean_inclusion_probability"], posterior[5]["posterior_mean_inclusion_probability"])
        self.assertGreater(posterior[0]["posterior_variance"], 0.0)
        transitions = models.markov_presence_probabilities(spec, history, prior_strength=20)
        self.assertEqual(len(transitions), 25)
        self.assertTrue(all(0.0 <= row["posterior_next_inclusion_probability"] <= 1.0 for row in transitions))
        for predictor in (
            models.bayesian_smoothed_frequency(spec, 20),
            models.markov_presence_one_step(spec, 20),
        ):
            self.assertEqual(len(domain.normalize_numbers(spec, predictor(history))), 15)
        with self.assertRaises(ValueError):
            models.bayesian_smoothed_frequency(spec, 0)

    def test_bayesian_posterior_updates_incrementally_and_matches_batch(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        history = lotofacil_records(6)
        accumulator = models.BetaBinomialInclusionAccumulator(spec, prior_strength=20)
        for draw in history:
            accumulator.observe_draw(draw.numbers)
        self.assertEqual(accumulator.draws_observed, len(history))
        self.assertEqual(accumulator.posterior(), models.beta_binomial_inclusion_posterior(spec, history, 20))
        before = accumulator.posterior()
        with self.assertRaises(ValueError):
            accumulator.observe_draw([1, 1] + list(range(2, 15)))
        self.assertEqual(accumulator.posterior(), before)

    def test_temporal_complexity_metrics_are_defined_and_fail_closed(self) -> None:
        series = [7, 11, 9, 14, 8, 12, 10, 15, 6, 13, 9, 16, 8, 12, 7, 14]
        report = analytics.temporal_complexity_summary(series, embedding_dimension=3, delay=1, tolerance_fraction=1.0)
        self.assertTrue(report["permutation_entropy"]["available"])
        self.assertTrue(0.0 <= report["permutation_entropy"]["normalized_0_to_1"] <= 1.0)
        self.assertTrue(report["approximate_entropy"]["available"])
        self.assertTrue(report["sample_entropy"]["available"])
        self.assertEqual(report["status"], "DESCRIPTIVE_ONLY_NON_PREDICTIVE")
        constant = analytics.temporal_complexity_summary([4.0] * 12)
        self.assertEqual(constant["permutation_entropy"]["normalized_0_to_1"], 0.0)
        self.assertTrue(constant["sample_entropy"]["available"])
        self.assertEqual(constant["sample_entropy"]["bits"], 0.0)
        with self.assertRaises(ValueError):
            analytics.temporal_complexity_summary([1.0, float("nan"), 2.0])

    def test_information_theory_estimators_are_aligned_and_exploratory(self) -> None:
        balanced = [0, 0, 1, 1]
        self.assertEqual(analytics.mutual_information_bits(balanced, balanced), 1.0)
        independent = [0, 0, 1, 1]
        independent_y = [0, 1, 0, 1]
        self.assertEqual(analytics.mutual_information_bits(independent, independent_y), 0.0)
        self.assertEqual(
            analytics.conditional_mutual_information_bits(balanced, balanced, balanced),
            0.0,
        )
        report = analytics.information_theory_summary(
            [0, 1, 0, 1, 1, 0], [0, 0, 1, 0, 1, 0], lag=1
        )
        self.assertEqual(report["sample_count"], 5)
        self.assertGreaterEqual(report["joint_entropy_bits"], report["mutual_information_bits"])
        self.assertGreaterEqual(report["transfer_entropy_bits"], 0.0)
        self.assertEqual(report["status"], "DESCRIPTIVE_EXPLORATORY_ONLY")
        with self.assertRaises(ValueError):
            analytics.information_theory_summary([0, 1], [1], lag=1)

    def test_mean_change_point_uses_max_statistic_permutation_and_budget(self) -> None:
        series = [0.0] * 20 + [1.0] * 20
        result = analytics.permutation_mean_change_point(
            series, simulations=500, seed=742, min_segment=5,
        )
        self.assertEqual(result["change_point_index_zero_based"], 20)
        self.assertEqual(result["absolute_mean_difference"], 1.0)
        self.assertEqual(result["split_scan_multiplicity"], "controlled_by_permuting_the_max_statistic")
        self.assertLess(result["permutation_p_value"], 0.05)
        self.assertFalse(result["scientific_edge_proven"])
        with self.assertRaises(ValueError):
            analytics.permutation_mean_change_point(series, simulations=500, seed=742, max_operations=10)

    def test_permutation_entropy_is_compared_with_legal_uniform_histories(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        history = lotofacil_records(6)
        result = analytics.permutation_entropy_uniform_null_test(spec, history, simulations=200, seed=991)
        repeated = analytics.permutation_entropy_uniform_null_test(spec, history, simulations=200, seed=991)
        self.assertEqual(result, repeated)
        self.assertEqual(result["null_model"], "independent_uniform_legal_draws_without_replacement_within_contest")
        self.assertEqual(result["draw_count"], 6)
        self.assertGreaterEqual(result["two_sided_monte_carlo_p_value"], 0.0)
        self.assertLessEqual(result["two_sided_monte_carlo_p_value"], 1.0)
        self.assertEqual(result["result_state"], "EXPLORATORY_ONLY")
        self.assertFalse(result["scientific_edge_proven"])
        with self.assertRaises(ValueError):
            analytics.permutation_entropy_uniform_null_test(spec, history, simulations=200, seed=991, max_operations=10)

    def test_portfolio_optimizer_selects_unique_candidates_and_disclaims_edge(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        candidates = [row.numbers for row in lotofacil_records(4)]
        report = portfolio.greedy_diverse_portfolio(spec, candidates, 3)
        self.assertEqual(report["selected_count"], 3)
        self.assertGreater(report["coverage"]["fraction"], 0.0)
        self.assertGreaterEqual(report["mean_pairwise_ticket_overlap"], 0.0)
        self.assertFalse(report["predictive_edge_claim"])

    def test_general_cooccurrence_counter_supports_pairs_through_senas(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        records = lotofacil_records(3)
        for order in range(2, 7):
            report = combinatorics.cooccurrence_by_order(spec, records, order, top_k=5)
            self.assertEqual(report["order"], order)
            self.assertLessEqual(len(report["top_observed_subsets"]), 5)
            self.assertEqual(report["subset_occurrences_counted"], 3 * __import__("math").comb(15, order))
            self.assertTrue(any(row["observed_count"] > 1 for row in report["top_observed_subsets"]))

    def test_exact_uniform_hit_odds_match_combinatorial_rules(self) -> None:
        lotofacil = probability.exact_hit_distribution(domain.resolve_game("LOTOFACIL"))
        mega = probability.exact_hit_distribution(domain.resolve_game("MEGA_SENA"))
        for report in (lotofacil, mega):
            total = sum(
                probability.Fraction(row["numerator"], row["denominator"])
                for row in report["distribution"]
            )
            self.assertEqual(total, probability.Fraction(1, 1))
        self.assertEqual(lotofacil["full_match_denominator"], 3_268_760)
        self.assertEqual(mega["full_match_denominator"], 50_063_860)
        self.assertEqual(lotofacil["expected_hits_exact"]["value"], 9.0)
        self.assertAlmostEqual(mega["expected_hits_exact"]["value"], 0.6)
        expanded = probability.exact_hit_distribution(domain.resolve_game("LOTOFACIL"), ticket_size=16)
        self.assertEqual(expanded["ticket_size"], 16)
        self.assertEqual(sum(probability.Fraction(row["numerator"], row["denominator"]) for row in expanded["distribution"]), probability.Fraction(1, 1))
        self.assertTrue(all(row["numerator"] == 0 for row in expanded["distribution"][:6]))
        self.assertAlmostEqual(expanded["expected_hits_exact"]["value"], 9.6)
        self.assertEqual(expanded["probability_of_full_match_exact"], {
            "numerator": probability.Fraction(16, 3_268_760).numerator,
            "denominator": probability.Fraction(16, 3_268_760).denominator,
        })
        self.assertEqual(
            probability.Fraction(expanded["distribution"][-1]["numerator"], expanded["distribution"][-1]["denominator"]),
            probability.Fraction(16, 3_268_760),
        )
        with self.assertRaises(ValueError):
            probability.exact_hit_distribution(domain.resolve_game("LOTOFACIL"), ticket_size=14)
        cli_output = io.StringIO()
        with contextlib.redirect_stdout(cli_output):
            self.assertEqual(main(["--mode", "odds", "--game", "LOTOFACIL", "--ticket-size", "16"]), 0)
        self.assertEqual(json.loads(cli_output.getvalue())["ticket_size"], 16)
        self.assertEqual(probability.probability_at_least(domain.resolve_game("LOTOFACIL"), 0), 1.0)
        self.assertEqual(probability.probability_at_least(domain.resolve_game("LOTOFACIL"), 1), 1.0)


class EvaluationAndGovernanceCertification(unittest.TestCase):
    def test_walk_forward_only_exposes_past_and_emits_full_hit_histogram(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        records = lotofacil_records(6)
        observed_history_lengths: list[int] = []

        def predictor(history):
            observed_history_lengths.append(len(history))
            return history[-1].numbers

        result = evaluation.evaluate_walk_forward(
            spec, records, predictor, initial_train_size=3, baseline_replicates=100, seed=891,
        )
        self.assertEqual(observed_history_lengths, [3, 4, 5])
        self.assertEqual(result["test_draws"], 3)
        self.assertEqual(result["model"]["mean_hits"], 14.0)
        self.assertEqual(result["model"]["median_hits"], 14)
        self.assertIn("median_hits", result["uniform_ticket_baseline"])
        histogram = result["model"]["hit_distribution"]["counts"]
        self.assertEqual(sum(histogram.values()), 3)
        self.assertEqual(set(histogram), {str(i) for i in range(16)})
        self.assertAlmostEqual(sum(result["model"]["hit_distribution"]["proportions"].values()), 1.0)
        self.assertFalse(result["edge_proven"])
        self.assertFalse(result["temporal_stability"]["available"])
        self.assertFalse(result["confirmatory_holdout_selected"])
        self.assertAlmostEqual(result["uniform_ticket_baseline"]["mean_hits"], 9.0, delta=0.3)
        self.assertIn("p_value_two_sided", result["paired_comparison"]["permutation_test"])

    def test_walk_forward_temporal_stability_reports_short_and_long_windows(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        records = tuple(
            domain.DrawRecord(
                str(index + 1),
                f"2026-01-{index + 1:02d}",
                tuple(sorted(((index + offset) % 25) + 1 for offset in range(15))),
            )
            for index in range(16)
        )
        result = evaluation.evaluate_walk_forward(
            spec, records, lambda history: history[-1].numbers,
            initial_train_size=3, baseline_replicates=100, seed=881,
        )
        report = result["temporal_stability"]
        self.assertTrue(report["available"])
        self.assertGreaterEqual(report["window_count"], 2)
        self.assertEqual(sum(row["draw_count"] for row in report["windows"]), 13)
        self.assertTrue(0.0 <= report["positive_window_fraction"] <= 1.0)
        self.assertIsNotNone(report["last_minus_first_window_difference_change"])

    def test_megasena_hit_distribution_has_bins_zero_through_six(self) -> None:
        spec = domain.resolve_game("MEGA_SENA")
        records = tuple(
            domain.DrawRecord(str(i + 1), f"2026-02-{i + 1:02d}", tuple(range(i + 1, i + 7)))
            for i in range(4)
        )
        result = evaluation.evaluate_walk_forward(
            spec, records, lambda history: history[-1].numbers,
            initial_train_size=2, baseline_replicates=100, seed=99,
        )
        bins = result["model"]["hit_distribution"]["counts"]
        self.assertEqual(set(bins), {str(i) for i in range(7)})
        self.assertEqual(sum(bins.values()), 2)

    def test_bh_adjustment_is_monotone_and_protocol_hash_is_stable(self) -> None:
        self.assertEqual(evaluation.benjamini_hochberg([0.01, 0.04, 0.03]), [0.03, 0.04, 0.04])
        frozen = protocol.ExperimentProtocol(
            protocol_id="TECH-CERT-01", game="LOTOFACIL", dataset_sha256="a" * 64,
            hypothesis="candidate beats matched uniform", model_name="frequency",
            initial_train_size=3,
        )
        self.assertEqual(frozen.frozen_sha256(), frozen.frozen_sha256())
        with self.assertRaises(protocol.ProtocolError):
            protocol.ExperimentProtocol(
                protocol_id="bad", game="LOTOFACIL", dataset_sha256="a" * 64,
                hypothesis="confirm", model_name="x", initial_train_size=3,
                confirmatory_holdout=True,
            )

    def test_hash_chain_detects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            ledger.append_event(path, "test_event", {"run": 1})
            self.assertTrue(ledger.verify_ledger(path)["valid"])
            data = path.read_text(encoding="utf-8").replace('"run":1', '"run":2')
            path.write_text(data, encoding="utf-8")
            with self.assertRaises(ValueError):
                ledger.verify_ledger(path)

    def test_marginal_monte_carlo_is_reproducible_and_exploratory(self) -> None:
        rows = [row.numbers for row in lotofacil_records(6)]
        left = scientific_core.uniform_frequency_null_test("LOTOFACIL", rows, simulations=100, seed=71)
        right = scientific_core.uniform_frequency_null_test("LOTOFACIL", rows, simulations=100, seed=71)
        self.assertEqual(left["p_value_monte_carlo"], right["p_value_monte_carlo"])
        self.assertEqual(left["result_state"], "EXPLORATORY_ONLY")

    def test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed(self) -> None:
        spec = domain.resolve_game("LOTOFACIL")
        records = lotofacil_records(6)
        left = hypotheses.run_uniform_null_battery(spec, records, simulations=100, seed=191)
        right = hypotheses.run_uniform_null_battery(spec, records, simulations=100, seed=191)
        self.assertEqual(left["tests"], right["tests"])
        self.assertEqual(left["family_size"], 3)
        self.assertEqual({row["hypothesis_family_member"] for row in left["tests"]}, {"marginal", "pairs", "serial_overlap"})
        self.assertTrue(all(row["bh_q_value"] >= row["p_value_monte_carlo"] for row in left["tests"]))
        self.assertEqual(left["descriptive_effects"]["expected_mean_adjacent_overlap"], 9.0)
        self.assertFalse(left["scientific_edge_proven"])
        with self.assertRaises(ValueError):
            hypotheses.run_uniform_null_battery(spec, records, simulations=99, seed=191)

    def test_end_to_end_hypothesis_run_loads_data_and_appends_ledger(self) -> None:
        payload = {
            "game": "LOTOFACIL",
            "draws": [
                {"concurso": row.contest_id, "data": row.draw_date, "dezenas": list(row.numbers)}
                for row in lotofacil_records(6)
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dataset_path = root / "draws.json"
            ledger_path = root / "events.jsonl"
            dataset_path.write_text(json.dumps(payload), encoding="utf-8")
            result = EldoraResearchEngine().test_hypotheses(
                dataset_path, "LOTOFACIL", simulations=100, seed=21, ledger_path=ledger_path,
            )
            self.assertEqual(result["result_state"], "EXPLORATORY_ONLY")
            self.assertEqual(result["dataset"]["draw_count"], 6)
            recorded_event = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertEqual(recorded_event["event_type"], "exploratory_uniform_null_battery")
            self.assertEqual(ledger.verify_ledger(ledger_path)["events"], 1)

    def test_end_to_end_model_comparison_freezes_protocol_and_stores_result(self) -> None:
        payload = {
            "game": "LOTOFACIL",
            "draws": [
                {"concurso": row.contest_id, "data": row.draw_date, "dezenas": list(row.numbers)}
                for row in lotofacil_records(6)
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dataset_path = root / "draws.json"
            dataset_path.write_text(json.dumps(payload), encoding="utf-8")
            result = EldoraResearchEngine().compare_baselines(
                dataset_path, "LOTOFACIL", initial_train_size=3, baseline_replicates=100,
                seed=33, ledger_path=root / "runs.jsonl", storage_path=root / "research.sqlite",
            )
            self.assertEqual(result["run_state"], "EXPLORATORY_ONLY")
            self.assertEqual(len(result["protocols_frozen_before_scoring"]), 6)
            self.assertEqual(len(result["model_results"]), 6)
            board = result["leaderboard"]
            self.assertEqual(len(board["rows"]), 6)
            self.assertEqual([row["rank_by_exploratory_mean_hits"] for row in board["rows"]], list(range(1, 7)))
            self.assertEqual(board["status"], "EXPLORATORY_ONLY_NO_CHAMPION_SELECTED")
            self.assertIsNone(board["promoted_model"])
            self.assertTrue(all(not row["confirmatory_holdout_selected"] for row in result["model_results"]))
            self.assertEqual(ledger.verify_ledger(root / "runs.jsonl")["events"], 1)
            self.assertEqual(len(storage.EldoraStore(root / "research.sqlite").list_experiments()), 1)

    def test_hypothesis_proposals_are_contract_only(self) -> None:
        proposal = agents.HypothesisProposal(
            "H-001", "frequency model beats baseline", "LOTOFACIL", "frequency",
            "mean_hits", "uniform", "walk_forward", 10, 3, "a" * 64,
        )
        result = agents.validate_proposal(proposal)
        self.assertTrue(result["valid_for_protocol_review"])
        self.assertFalse(result["agent_can_promote_model"])


class CapabilityBoundaryCertification(unittest.TestCase):
    def test_catalog_has_all_requirements_but_does_not_claim_edge(self) -> None:
        state = capability_statuses()
        self.assertEqual(state["requirement_count"], 474)
        self.assertEqual(len(state["items"]), 474)
        self.assertEqual(state["technical_tested_requirement_count"], len(TECHNICAL_TEST_EVIDENCE))
        self.assertTrue(all(not item["certified"] for item in state["items"]))
        self.assertFalse(state["scientific_edge_proven"])

    def test_quantum_is_explicitly_disabled_and_cli_health_runs(self) -> None:
        self.assertFalse(quantum.quantum_status()["available"])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--mode", "health"]), 0)
        health = json.loads(output.getvalue())
        self.assertFalse(health["scientific_edge_proven"])
        self.assertFalse(health["production_prediction_enabled"])


if __name__ == "__main__":
    unittest.main()

