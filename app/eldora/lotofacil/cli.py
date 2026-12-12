"""Command-line entry point for local Eldora lottery research."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .research_engine import EldoraResearchEngine
from .reporting import write_json_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eldora-loteria", description="Reproducible exploratory lottery research")
    parser.add_argument("--mode", choices=("health", "capabilities", "quantum", "describe", "compare", "portfolio"), default="health")
    parser.add_argument("--game", help="LOTOFACIL or MEGA_SENA")
    parser.add_argument("--dataset", help="Local official JSON/CSV file; network retrieval is not performed")
    parser.add_argument("--source-url", help="Provenance URL recorded in the output; not fetched by this CLI")
    parser.add_argument("--initial-train-size", type=int)
    parser.add_argument("--baseline-replicates", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--ledger", help="Optional local append-only JSONL ledger")
    parser.add_argument("--candidate-file", help="JSON array of candidate tickets for portfolio diversification")
    parser.add_argument("--ticket-count", type=int, help="Number of tickets to select in portfolio mode")
    parser.add_argument("--objective", choices=("number_coverage", "pair_coverage"), default="pair_coverage")
    parser.add_argument("--output", help="Optional JSON report path; otherwise writes JSON to stdout")
    args = parser.parse_args(argv)
    engine = EldoraResearchEngine()
    try:
        if args.mode == "health":
            result = engine.health()
        elif args.mode == "capabilities":
            result = engine.capabilities()
        elif args.mode == "quantum":
            result = engine.quantum()
        elif args.mode == "portfolio":
            if not args.game or not args.candidate_file or args.ticket_count is None:
                parser.error("--game, --candidate-file and --ticket-count are required for portfolio")
            candidates = json.loads(Path(args.candidate_file).read_text(encoding="utf-8"))
            if not isinstance(candidates, list):
                parser.error("candidate file must contain a JSON array")
            result = engine.diversify_portfolio(args.game, candidates, args.ticket_count, objective=args.objective)
        else:
            if not args.dataset or not args.game:
                parser.error("--dataset and --game are required for describe/compare")
            if args.mode == "describe":
                result = engine.describe_dataset(args.dataset, args.game, source_url=args.source_url)
            else:
                if args.initial_train_size is None:
                    parser.error("--initial-train-size is required for compare")
                result = engine.compare_baselines(
                    args.dataset,
                    args.game,
                    initial_train_size=args.initial_train_size,
                    baseline_replicates=args.baseline_replicates,
                    seed=args.seed,
                    source_url=args.source_url,
                    ledger_path=args.ledger,
                )
    except (ValueError, NotImplementedError, OSError) as exc:
        print(json.dumps({"error": str(exc), "state": "BLOCKED_FAIL_CLOSED"}, ensure_ascii=False), file=sys.stderr)
        return 2
    if args.output:
        write_json_report(args.output, result)
        print(json.dumps({"saved": args.output, "state": result.get("run_state", "HEALTH")}, ensure_ascii=False))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
