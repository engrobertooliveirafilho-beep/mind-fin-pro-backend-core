"""SQLite persistence for content-addressed dataset versions and experiment history."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
import hashlib
import json
import sqlite3
import uuid

from .datasets import DatasetSnapshot


class EldoraStore:
    """Local append-oriented store; it is not signed or WORM-certified."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=15.0)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 15000")
            yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS dataset_versions (
                    sha256 TEXT PRIMARY KEY CHECK(length(sha256) = 64),
                    game TEXT NOT NULL,
                    byte_size INTEGER NOT NULL CHECK(byte_size > 0),
                    draw_count INTEGER NOT NULL CHECK(draw_count > 0),
                    source_path TEXT NOT NULL,
                    source_url TEXT,
                    parser_version TEXT NOT NULL,
                    generated_at TEXT,
                    validation_json TEXT NOT NULL,
                    raw_bytes BLOB NOT NULL,
                    stored_at_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS experiment_runs (
                    run_id TEXT PRIMARY KEY,
                    created_at_utc TEXT NOT NULL,
                    game TEXT NOT NULL,
                    dataset_sha256 TEXT NOT NULL,
                    protocol_sha256 TEXT,
                    result_state TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    FOREIGN KEY(dataset_sha256) REFERENCES dataset_versions(sha256)
                );
                CREATE INDEX IF NOT EXISTS idx_experiments_dataset
                    ON experiment_runs(dataset_sha256, created_at_utc);
                """
            )

    def store_dataset(self, snapshot: DatasetSnapshot) -> dict[str, object]:
        """Persist the exact bytes behind a validated snapshot once per hash."""
        try:
            raw = Path(snapshot.source_path).read_bytes()
        except OSError as exc:
            raise ValueError("dataset_source_unavailable_for_persistence") from exc
        actual_hash = hashlib.sha256(raw).hexdigest()
        if actual_hash != snapshot.sha256 or len(raw) != snapshot.byte_size:
            raise ValueError("dataset_changed_after_validation")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """INSERT OR IGNORE INTO dataset_versions
                    (sha256, game, byte_size, draw_count, source_path, source_url,
                     parser_version, generated_at, validation_json, raw_bytes, stored_at_utc)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        snapshot.sha256,
                        snapshot.spec.key,
                        snapshot.byte_size,
                        len(snapshot.records),
                        snapshot.source_path,
                        snapshot.source_url,
                        snapshot.parser_version,
                        snapshot.generated_at,
                        json.dumps(dict(snapshot.validation), sort_keys=True, separators=(",", ":")),
                        sqlite3.Binary(raw),
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                row = connection.execute(
                    "SELECT game, byte_size FROM dataset_versions WHERE sha256 = ?",
                    (snapshot.sha256,),
                ).fetchone()
                if row is None or row["game"] != snapshot.spec.key or row["byte_size"] != len(raw):
                    raise ValueError("dataset_hash_collision_or_metadata_conflict")
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return {
            "dataset_sha256": snapshot.sha256,
            "game": snapshot.spec.key,
            "byte_size": len(raw),
            "draw_count": len(snapshot.records),
            "deduplicated_by_content_hash": True,
        }

    def read_dataset_bytes(self, sha256: str) -> bytes:
        if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256.lower()):
            raise ValueError("dataset_sha256_must_be_64_hex_chars")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT raw_bytes FROM dataset_versions WHERE sha256 = ?", (sha256.lower(),)
            ).fetchone()
        if row is None:
            raise KeyError("dataset_version_not_found")
        raw = bytes(row["raw_bytes"])
        if hashlib.sha256(raw).hexdigest() != sha256.lower():
            raise ValueError("stored_dataset_integrity_failure")
        return raw

    def store_experiment(self, report: dict[str, Any], *, dataset_sha256: str) -> dict[str, object]:
        """Append one immutable JSON report tied to a previously stored dataset."""
        run_id = str(uuid.uuid4())
        game = str(report.get("game") or "UNKNOWN")
        result_state = str(report.get("run_state") or report.get("result_state") or "UNSPECIFIED")
        protocols = report.get("protocols_frozen_before_scoring")
        protocol_hash = None
        if isinstance(protocols, list) and protocols:
            protocol_hash = str(protocols[0].get("sha256") or "") or None
        payload = json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                if connection.execute(
                    "SELECT 1 FROM dataset_versions WHERE sha256 = ?", (dataset_sha256,)
                ).fetchone() is None:
                    raise KeyError("dataset_must_be_persisted_before_experiment")
                connection.execute(
                    """INSERT INTO experiment_runs
                    (run_id, created_at_utc, game, dataset_sha256, protocol_sha256, result_state, report_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (run_id, datetime.now(timezone.utc).isoformat(), game, dataset_sha256, protocol_hash, result_state, payload),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return {"run_id": run_id, "dataset_sha256": dataset_sha256, "result_state": result_state}

    def list_experiments(self, limit: int = 100) -> list[dict[str, object]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit_must_be_a_positive_integer")
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT run_id, created_at_utc, game, dataset_sha256,
                          protocol_sha256, result_state
                   FROM experiment_runs ORDER BY created_at_utc, run_id LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
