"""Repeatable technical certificate for the executable foundation only."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import hashlib
import re
import subprocess
import sys

from .capabilities import TECHNICAL_TEST_EVIDENCE


def run_technical_certification(output_path: str | Path | None = None) -> dict[str, object]:
    """Run the synthetic software-contract suite and hash the exercised source.

    This deliberately cannot mark a capability scientifically validated or
    establish an edge. Official-data and independent-replication gates are
    reported separately as pending.
    """
    package_root = Path(__file__).resolve().parent
    project_root = package_root.parent
    test_dir = package_root / "tests"
    command = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(test_dir),
        "-p",
        "test_certification.py",
        "-v",
    ]
    completed = subprocess.run(
        command,
        cwd=project_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    test_output = (completed.stdout or "") + (completed.stderr or "")
    match = re.search(r"Ran\s+(\d+)\s+tests?", test_output)
    tests_run = int(match.group(1)) if match else 0
    source_files = sorted(
        path for path in package_root.rglob("*.py")
        if "__pycache__" not in path.parts
    )
    catalog_path = package_root / "capabilities_474.json"
    if catalog_path.is_file():
        source_files.append(catalog_path)
    source_hashes = {
        str(path.relative_to(package_root)).replace("\\", "/"):
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in source_files
    }
    report_state = "PASS_SYNTHETIC_TECHNICAL_CONTRACTS" if completed.returncode == 0 and tests_run else "FAIL_OR_INCOMPLETE"
    report: dict[str, object] = {
        "schema_version": "eldora-technical-certificate/1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "state": report_state,
        "run_state": "CERTIFICATION_PASS_TECHNICAL_ONLY" if report_state.startswith("PASS") else "CERTIFICATION_FAIL_OR_INCOMPLETE",
        "test_command": "python -m unittest discover -s <package>/tests -p test_certification.py -v",
        "python_version": sys.version,
        "tests_run": tests_run,
        "process_exit_code": completed.returncode,
        "technical_tested_requirement_count": len(TECHNICAL_TEST_EVIDENCE),
        "technical_tested_requirement_ids": sorted(TECHNICAL_TEST_EVIDENCE),
        "scope": "synthetic_fixture_software_contracts_only",
        "source_sha256": source_hashes,
        "limitations": {
            "official_dataset_validation_current": False,
            "predictive_edge_proven": False,
            "independent_replication_complete": False,
            "production_certified": False,
            "quantum_execution_proven": False,
            "all_474_capabilities_certified": False,
        },
        "test_output": test_output[-12000:],
    }
    from .reporting import write_json_report

    certificate_path = package_root / "certification_evidence.json"
    write_json_report(certificate_path, report)
    if output_path is not None and Path(output_path).resolve() != certificate_path.resolve():
        write_json_report(output_path, report)
    return report
