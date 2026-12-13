"""Traceability catalog for the 474 documented Eldora Loteria requirements."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import hashlib
import json


CATALOG_PATH = Path(__file__).with_name("capabilities_474.json")
CERTIFICATE_PATH = Path(__file__).with_name("certification_evidence.json")

# These IDs have code paths in this experimental foundation. This is not a
# certification list; every item remains uncertified until its gate evidence
# is attached to a project-specific execution.
IMPLEMENTED_EXPERIMENTAL = frozenset({
    1, 2, 11, 12, 13, 14, 15, 16, 17, 20, 22, 23, 24,
    27, 28, 29, 30, 31, 32, 34, 35, 36, 37, 38, 39, 40, 41, 42, 44, 45, 46, 56,
    50, 51, 52, 54, 55, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 72, 73, 74, 75, 76,
    77, 78, 79, 80, 81, 83, 84, 85, 86, 90, 91, 93, 94, 100, 102, 104, 108, 109, 110, 111, 112, 114, 116, 117, 118, 120, 121, 122, 123, 125, 126,
    165, 167, 168, 169, 170, 171, 172, 173, 193, 197,
    311, 312, 313, 314, 319,
    254, 255, 256, 260, 265, 266, 270, 271, 281, 293, 294, 295, 296, 297, 298, 299, 300, 301, 302, 303, 304, 305, 306, 307,
})

PARTIAL_EXPERIMENTAL = frozenset({
    9, 10, 43, 53, 119, 259, 273, 274, 279,
})

# Direct test-to-requirement links. These certify exercised software behavior
# on synthetic fixtures only; they do not certify official datasets, science,
# production readiness, or a predictive edge.
TECHNICAL_TEST_EVIDENCE = {
    1: "DomainCertification.test_validates_both_supported_game_rules",
    2: "DomainCertification.test_validates_both_supported_game_rules",
    11: "DomainCertification.test_validates_sequence_range_duplicates_normalization_and_gaps",
    12: "DomainCertification.test_validates_sequence_range_duplicates_normalization_and_gaps",
    13: "DomainCertification.test_validates_sequence_range_duplicates_normalization_and_gaps",
    14: "DatasetCertification.test_csv_ingestion_and_duplicate_contest_rejection",
    15: "DatasetCertification.test_json_ingestion_validation_and_sha256",
    16: "DatasetCertification.test_sqlite_persists_content_addressed_dataset_and_experiment_history",
    17: "DatasetCertification.test_sqlite_persists_content_addressed_dataset_and_experiment_history",
    22: "DatasetCertification.test_sqlite_persists_content_addressed_dataset_and_experiment_history",
    23: "DatasetCertification.test_sqlite_persists_content_addressed_dataset_and_experiment_history",
    20: "DomainCertification.test_validates_sequence_range_duplicates_normalization_and_gaps",
    27: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    28: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    29: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    30: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    31: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    32: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    34: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    35: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    36: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    37: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    38: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    39: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    40: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    41: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    42: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    44: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    45: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    46: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    50: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    51: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    54: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    56: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    55: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    57: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    58: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    59: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    60: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    61: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    62: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    63: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    64: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    65: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    66: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    67: "AnalysisAndModelCertification.test_general_cooccurrence_counter_supports_pairs_through_senas",
    68: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    72: "AnalysisAndModelCertification.test_portfolio_optimizer_selects_unique_candidates_and_disclaims_edge",
    73: "AnalysisAndModelCertification.test_portfolio_optimizer_selects_unique_candidates_and_disclaims_edge",
    74: "AnalysisAndModelCertification.test_portfolio_optimizer_selects_unique_candidates_and_disclaims_edge",
    75: "AnalysisAndModelCertification.test_portfolio_optimizer_selects_unique_candidates_and_disclaims_edge",
    76: "AnalysisAndModelCertification.test_portfolio_optimizer_selects_unique_candidates_and_disclaims_edge",
    77: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    78: "AnalysisAndModelCertification.test_temporal_complexity_metrics_are_defined_and_fail_closed",
    79: "AnalysisAndModelCertification.test_temporal_complexity_metrics_are_defined_and_fail_closed",
    80: "AnalysisAndModelCertification.test_temporal_complexity_metrics_are_defined_and_fail_closed",
    81: "AnalysisAndModelCertification.test_temporal_complexity_metrics_are_defined_and_fail_closed",
    83: "AnalysisAndModelCertification.test_information_theory_estimators_are_aligned_and_exploratory",
    84: "AnalysisAndModelCertification.test_information_theory_estimators_are_aligned_and_exploratory",
    85: "AnalysisAndModelCertification.test_information_theory_estimators_are_aligned_and_exploratory",
    86: "AnalysisAndModelCertification.test_information_theory_estimators_are_aligned_and_exploratory",
    90: "AnalysisAndModelCertification.test_permutation_entropy_is_compared_with_legal_uniform_histories",
    91: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    93: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    94: "AnalysisAndModelCertification.test_descriptive_statistics_have_expected_shapes",
    100: "AnalysisAndModelCertification.test_mean_change_point_uses_max_statistic_permutation_and_budget",
    102: "AnalysisAndModelCertification.test_mean_change_point_uses_max_statistic_permutation_and_budget",
    104: "EvaluationAndGovernanceCertification.test_walk_forward_temporal_stability_reports_short_and_long_windows",
    108: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    109: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    110: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    111: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    112: "AnalysisAndModelCertification.test_bayesian_posterior_updates_incrementally_and_matches_batch",
    114: "EvaluationAndGovernanceCertification.test_end_to_end_model_comparison_freezes_protocol_and_stores_result",
    116: "EvaluationAndGovernanceCertification.test_marginal_monte_carlo_is_reproducible_and_exploratory",
    120: "AnalysisAndModelCertification.test_all_registered_baselines_return_valid_tickets",
    121: "AnalysisAndModelCertification.test_all_registered_baselines_return_valid_tickets",
    122: "AnalysisAndModelCertification.test_permutation_entropy_is_compared_with_legal_uniform_histories",
    123: "AnalysisAndModelCertification.test_permutation_entropy_is_compared_with_legal_uniform_histories",
    125: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    126: "AnalysisAndModelCertification.test_exact_uniform_hit_odds_match_combinatorial_rules",
    165: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    167: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    168: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    169: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    170: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    171: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    172: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    173: "EvaluationAndGovernanceCertification.test_joint_null_battery_is_reproducible_adjusts_family_and_fails_closed",
    193: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    197: "AnalysisAndModelCertification.test_bayesian_and_markov_baselines_are_smoothed_and_valid",
    254: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    255: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    256: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    260: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    265: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    266: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    270: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    271: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    281: "EvaluationAndGovernanceCertification.test_bh_adjustment_is_monotone_and_protocol_hash_is_stable",
    293: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    294: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    295: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    296: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    297: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    298: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    299: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    300: "EvaluationAndGovernanceCertification.test_megasena_hit_distribution_has_bins_zero_through_six",
    301: "EvaluationAndGovernanceCertification.test_megasena_hit_distribution_has_bins_zero_through_six",
    302: "EvaluationAndGovernanceCertification.test_megasena_hit_distribution_has_bins_zero_through_six",
    303: "EvaluationAndGovernanceCertification.test_megasena_hit_distribution_has_bins_zero_through_six",
    304: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    305: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    306: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    307: "EvaluationAndGovernanceCertification.test_walk_forward_only_exposes_past_and_emits_full_hit_histogram",
    311: "EvaluationAndGovernanceCertification.test_walk_forward_temporal_stability_reports_short_and_long_windows",
    312: "EvaluationAndGovernanceCertification.test_walk_forward_temporal_stability_reports_short_and_long_windows",
    313: "EvaluationAndGovernanceCertification.test_end_to_end_model_comparison_freezes_protocol_and_stores_result",
    314: "EvaluationAndGovernanceCertification.test_end_to_end_model_comparison_freezes_protocol_and_stores_result",
    319: "EvaluationAndGovernanceCertification.test_end_to_end_model_comparison_freezes_protocol_and_stores_result",
}


def load_catalog(path: str | Path = CATALOG_PATH) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8") as stream:
        rows = json.load(stream)
    if not isinstance(rows, list) or len(rows) != 474:
        raise ValueError("capability_catalog_must_contain_474_requirements")
    ids = [row.get("id") for row in rows]
    if ids != list(range(1, 475)):
        raise ValueError("capability_catalog_ids_must_be_contiguous_1_to_474")
    return rows


def _technical_certificate_is_current() -> bool:
    try:
        certificate = json.loads(CERTIFICATE_PATH.read_text(encoding="utf-8"))
        if certificate.get("state") != "PASS_SYNTHETIC_TECHNICAL_CONTRACTS":
            return False
        recorded = certificate.get("source_sha256")
        if not isinstance(recorded, dict) or not recorded:
            return False
        package_root = Path(__file__).parent
        for relative, expected in recorded.items():
            source = (package_root / relative).resolve(strict=True)
            if package_root.resolve() not in source.parents and source != package_root.resolve():
                return False
            actual = hashlib.sha256(source.read_bytes()).hexdigest()
            if actual != expected:
                return False
        return True
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


def capability_statuses(path: str | Path = CATALOG_PATH) -> dict[str, object]:
    rows = load_catalog(path)
    certificate_current = _technical_certificate_is_current()
    result = []
    for row in rows:
        requirement_id = int(row["id"])
        if requirement_id in IMPLEMENTED_EXPERIMENTAL:
            state = (
                "TECHNICAL_TESTED_SYNTHETIC_SCIENCE_UNVALIDATED"
                if certificate_current and requirement_id in TECHNICAL_TEST_EVIDENCE
                else "EXPERIMENTAL_IMPLEMENTED_UNVALIDATED"
            )
        elif requirement_id in PARTIAL_EXPERIMENTAL:
            state = "PARTIAL_EXPERIMENTAL_UNVALIDATED"
        else:
            state = "NOT_IMPLEMENTED_IN_FOUNDATION"
        result.append({
            **row,
            "current_code_state": state,
            "technical_test_state": (
                "PASS_SYNTHETIC_CONTRACT"
                if certificate_current and requirement_id in TECHNICAL_TEST_EVIDENCE
                else "MAPPED_NOT_RUN_OR_CERTIFICATE_STALE"
                if requirement_id in TECHNICAL_TEST_EVIDENCE
                else "NO_ID_SPECIFIC_TECHNICAL_CERTIFICATE"
            ),
            "technical_test_reference": TECHNICAL_TEST_EVIDENCE.get(requirement_id),
            "scientific_or_production_certified": False,
            "certified": False,
            "historical_dossier_status_is_not_current_proof": True,
        })
    return {
        "catalog_version": "dossier-2026-09-15",
        "requirement_count": 474,
        "implementation_state": "EXPERIMENTAL_FOUNDATION_ONLY",
        "scientific_edge_proven": False,
        "technical_tested_requirement_count": len(TECHNICAL_TEST_EVIDENCE),
        "technical_certificate_current": certificate_current,
        "technical_certificate_scope": "synthetic_fixture_software_contracts_only",
        "items": result,
    }

