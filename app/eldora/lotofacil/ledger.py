"""Append-only, hash-chained local research ledger (not signed/WORM storage)."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Iterator
import hashlib
import json
import os
import uuid


_thread_lock = RLock()


@contextmanager
def _exclusive_lock(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _thread_lock, lock_path.open("a+b") as lock_file:
        if os.name == "nt":
            import msvcrt
            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verify_ledger(path: str | Path) -> dict[str, object]:
    ledger_path = Path(path)
    previous = "0" * 64
    count = 0
    if not ledger_path.exists():
        return {"valid": True, "events": 0, "last_hash": previous}
    with ledger_path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            event = json.loads(line)
            supplied = event.pop("event_hash", None)
            if event.get("previous_hash") != previous:
                raise ValueError(f"ledger_chain_break_at_line_{line_number}")
            calculated = hashlib.sha256(_canonical(event)).hexdigest()
            if supplied != calculated:
                raise ValueError(f"ledger_hash_mismatch_at_line_{line_number}")
            previous = supplied
            count += 1
    return {"valid": True, "events": count, "last_hash": previous}


def append_event(path: str | Path, event_type: str, payload: dict[str, Any]) -> dict[str, object]:
    ledger_path = Path(path)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = ledger_path.with_suffix(ledger_path.suffix + ".lock")
    with _exclusive_lock(lock_path):
        state = verify_ledger(ledger_path)
        event = {
            "event_id": str(uuid.uuid4()),
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "event_type": str(event_type),
            "previous_hash": state["last_hash"],
            "payload": payload,
        }
        event_hash = hashlib.sha256(_canonical(event)).hexdigest()
        line = _canonical({**event, "event_hash": event_hash}) + b"\n"
        descriptor = os.open(ledger_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        try:
            remaining = memoryview(line)
            while remaining:
                written = os.write(descriptor, remaining)
                if written <= 0:
                    raise OSError("ledger_append_made_no_progress")
                remaining = remaining[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    return {"event_id": event["event_id"], "event_hash": event_hash, "ledger_path": str(ledger_path)}
