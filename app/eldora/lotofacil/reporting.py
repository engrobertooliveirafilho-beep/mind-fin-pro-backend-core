"""Reproducible, atomic JSON report writer."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import os
import tempfile


def write_json_report(path: str | Path, report: dict[str, Any]) -> dict[str, object]:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    descriptor, temporary_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, target)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
    return {"path": str(target), "bytes": target.stat().st_size, "format": "json", "atomic_replace": True}
