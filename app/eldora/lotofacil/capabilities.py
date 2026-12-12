"""Traceability catalog for the 474 documented Eldora Loteria requirements."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import json


CATALOG_PATH = Path(__file__).with_name("capabilities_474.json")

# These IDs have code paths in this experimental foundation. This is not a
# certification list; every item remains uncertified until its gate evidence
# is attached to a project-specific execution.
IMPLEMENTED_EXPERIMENTAL = frozenset({
    1, 2, 11, 12, 13, 14, 15, 20, 24,
    27, 28, 29, 30, 34, 35, 36, 37, 39, 40, 41, 42, 43, 44,
    51, 52, 54, 57, 58, 77, 116, 117, 118, 120, 121, 125, 126,
    254, 255, 256, 260, 265, 266, 270, 271, 281, 293, 294, 300, 304, 306, 307,
})

PARTIAL_EXPERIMENTAL = frozenset({
    9, 10, 16, 22, 23, 31, 32, 45, 46, 53, 55, 59, 60, 61, 62, 63, 65, 66,
    91, 93, 119, 259, 273, 274, 279,
})


def load_catalog(path: str | Path = CATALOG_PATH) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8") as stream:
        rows = json.load(stream)
    if not isinstance(rows, list) or len(rows) != 474:
        raise ValueError("capability_catalog_must_contain_474_requirements")
    ids = [row.get("id") for row in rows]
    if ids != list(range(1, 475)):
        raise ValueError("capability_catalog_ids_must_be_contiguous_1_to_474")
    return rows


def capability_statuses(path: str | Path = CATALOG_PATH) -> dict[str, object]:
    rows = load_catalog(path)
    result = []
    for row in rows:
        requirement_id = int(row["id"])
        if requirement_id in IMPLEMENTED_EXPERIMENTAL:
            state = "EXPERIMENTAL_IMPLEMENTED_UNVALIDATED"
        elif requirement_id in PARTIAL_EXPERIMENTAL:
            state = "PARTIAL_EXPERIMENTAL_UNVALIDATED"
        else:
            state = "NOT_IMPLEMENTED_IN_FOUNDATION"
        result.append({
            **row,
            "current_code_state": state,
            "certified": False,
            "historical_dossier_status_is_not_current_proof": True,
        })
    return {
        "catalog_version": "dossier-2026-09-15",
        "requirement_count": 474,
        "implementation_state": "EXPERIMENTAL_FOUNDATION_ONLY",
        "scientific_edge_proven": False,
        "items": result,
    }
