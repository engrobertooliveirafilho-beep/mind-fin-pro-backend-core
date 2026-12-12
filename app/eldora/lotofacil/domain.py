"""Domain types and fail-closed game rules for Eldora Loteria."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, Sequence
import unicodedata


class LotteryDomainError(ValueError):
    """Invalid game or draw data."""


class UnsupportedGameError(LotteryDomainError):
    """The game has no certified ruleset/dataset adapter."""


@dataclass(frozen=True)
class GameSpec:
    key: str
    pool_size: int
    draw_size: int
    aliases: tuple[str, ...]
    certified_dataset_required: bool = True


@dataclass(frozen=True)
class DrawRecord:
    contest_id: str
    draw_date: str
    numbers: tuple[int, ...]


GAME_SPECS = {
    "LOTOFACIL": GameSpec("LOTOFACIL", 25, 15, ("lotofacil", "lf", "lotof�cil")),
    "MEGA_SENA": GameSpec("MEGA_SENA", 60, 6, ("megasena", "mega sena", "mega-sena", "mega")),
}


def _key(value: object) -> str:
    normalized = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return "".join(c for c in normalized.casefold() if c.isalnum())


def resolve_game(game: str) -> GameSpec:
    key = _key(game)
    for spec in GAME_SPECS.values():
        if key in {_key(spec.key), *(_key(a) for a in spec.aliases)}:
            return spec
    if key in {"powerball", "pb"}:
        raise UnsupportedGameError("powerball_blocked_until_official_dataset_and_rules_are_certified")
    raise UnsupportedGameError("unsupported_game_ruleset")


def parse_date(value: str) -> date:
    value = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise LotteryDomainError("unsupported_draw_date_format")


def normalize_numbers(spec: GameSpec, raw: Iterable[object]) -> tuple[int, ...]:
    if isinstance(raw, (str, bytes)):
        raise LotteryDomainError("draw_numbers_must_be_a_sequence")
    values: list[int] = []
    for value in raw:
        if isinstance(value, bool):
            raise LotteryDomainError("boolean_is_not_a_number")
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise LotteryDomainError("draw_contains_non_integer") from exc
        if isinstance(value, float) and not value.is_integer():
            raise LotteryDomainError("draw_contains_fractional_number")
        values.append(number)
    if len(values) != spec.draw_size:
        raise LotteryDomainError(f"draw_must_contain_exactly_{spec.draw_size}_numbers")
    if len(set(values)) != spec.draw_size:
        raise LotteryDomainError("duplicate_number_within_draw")
    if any(n < 1 or n > spec.pool_size for n in values):
        raise LotteryDomainError("number_out_of_range")
    return tuple(sorted(values))


def validate_records(spec: GameSpec, records: Sequence[DrawRecord]) -> dict[str, object]:
    if not records:
        raise LotteryDomainError("dataset_has_no_draws")
    ids: list[int] = []
    dates: list[date] = []
    for record in records:
        try:
            ids.append(int(record.contest_id))
        except (TypeError, ValueError) as exc:
            raise LotteryDomainError("contest_id_must_be_an_integer") from exc
        dates.append(parse_date(record.draw_date))
        normalize_numbers(spec, record.numbers)
    if len(ids) != len(set(ids)):
        raise LotteryDomainError("duplicate_contest_id")
    if ids != sorted(ids):
        raise LotteryDomainError("contests_must_be_in_ascending_id_order")
    if dates != sorted(dates):
        raise LotteryDomainError("draw_dates_must_be_in_chronological_order")
    gaps = [right - left for left, right in zip(ids, ids[1:]) if right - left > 1]
    return {
        "valid": True,
        "game": spec.key,
        "draw_count": len(records),
        "contest_id_check": "UNIQUE_ASCENDING",
        "date_order_check": "CHRONOLOGICAL",
        "contest_gaps": len(gaps),
        "gap_ranges": [[ids[i], ids[i + 1]] for i in range(len(ids) - 1) if ids[i + 1] - ids[i] > 1],
    }
