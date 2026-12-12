"""Fail-closed readers for certified Eldora Loteria dataset snapshots.

The loader reads local bytes only.  ``source_url`` is provenance metadata and
is never fetched by this module.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
import csv
import hashlib
import io
import json
import re
import unicodedata

from .domain import (
    DrawRecord,
    GameSpec,
    LotteryDomainError,
    normalize_numbers,
    parse_date,
    resolve_game,
    validate_records,
)


PARSER_VERSION = "eldora-loteria-datasets/1.0.0"


class DatasetLoadError(ValueError):
    """The input file is unsupported, malformed, or ambiguous."""


@dataclass(frozen=True)
class DatasetSnapshot:
    """Immutable identity and validated records for one local dataset file."""

    spec: GameSpec
    records: tuple[DrawRecord, ...]
    sha256: str
    byte_size: int
    source_path: str
    source_url: str | None
    parser_version: str
    generated_at: str | None
    validation: Mapping[str, object]

    def to_dict(self) -> dict[str, object]:
        """Serialize provenance and validation without embedding full draws."""
        return {
            "game": self.spec.key,
            "draw_count": len(self.records),
            "sha256": self.sha256,
            "byte_size": self.byte_size,
            "source_path": self.source_path,
            "source_url": self.source_url,
            "parser_version": self.parser_version,
            "generated_at": self.generated_at,
            "validation": dict(self.validation),
        }


_CONTEST_ALIASES = frozenset(
    {"contestid", "contest", "concurso", "idconcurso", "numeroconcurso", "drawid"}
)
_DATE_ALIASES = frozenset(
    {"drawdate", "date", "data", "datasorteio", "drawingdate"}
)
_NUMBER_ALIASES = frozenset(
    {
        "numbers",
        "numberlist",
        "dezenas",
        "dezenassorteadas",
        "numeros",
        "bolas",
        "balls",
        "winningnumbers",
        "drawnnumbers",
    }
)
_GAME_ALIASES = frozenset({"game", "jogo", "gametype", "lottery"})
_GENERATED_AT_ALIASES = frozenset({"generatedat", "generated", "createdat"})


def _key(value: object) -> str:
    normalized = unicodedata.normalize("NFKD", str(value))
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", ascii_value.casefold())


def _json_pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in pairs:
        if name in result:
            raise DatasetLoadError("json_contains_duplicate_object_key")
        result[name] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise DatasetLoadError(f"json_non_finite_number_not_allowed:{value}")


def _load_json(raw: bytes) -> Any:
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise DatasetLoadError("json_must_be_utf8") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_json_pairs_no_duplicates,
            parse_constant=_reject_json_constant,
        )
    except DatasetLoadError:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise DatasetLoadError("invalid_json_dataset") from exc


def _single_field(
    record: Mapping[str, Any], aliases: frozenset[str], field_name: str
) -> tuple[str, Any]:
    matches = [(str(name), value) for name, value in record.items() if _key(name) in aliases]
    if not matches:
        raise DatasetLoadError(f"missing_{field_name}_field")
    if len(matches) != 1:
        raise DatasetLoadError(f"ambiguous_{field_name}_fields")
    return matches[0]


def _optional_single_field(
    record: Mapping[str, Any], aliases: frozenset[str], field_name: str
) -> tuple[str, Any] | None:
    matches = [(str(name), value) for name, value in record.items() if _key(name) in aliases]
    if len(matches) > 1:
        raise DatasetLoadError(f"ambiguous_{field_name}_fields")
    return matches[0] if matches else None


def _parse_generated_at(value: object | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise DatasetLoadError("generated_at_must_be_nonempty_iso8601_text")
    text = value.strip()
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise DatasetLoadError("generated_at_must_be_iso8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DatasetLoadError("generated_at_must_include_timezone")
    return text


def _parse_contest_id(value: object) -> str:
    if isinstance(value, bool) or value is None:
        raise DatasetLoadError("contest_id_must_be_a_positive_integer")
    text = str(value).strip()
    if not re.fullmatch(r"\d+", text):
        raise DatasetLoadError("contest_id_must_be_a_positive_integer")
    number = int(text)
    if number <= 0:
        raise DatasetLoadError("contest_id_must_be_a_positive_integer")
    return str(number)


def _parse_number_sequence(value: object) -> tuple[object, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(value)
    if not isinstance(value, str):
        raise DatasetLoadError("numbers_must_be_a_list_or_delimited_text")
    text = value.strip()
    if not text:
        raise DatasetLoadError("numbers_field_is_empty")
    # JSON-looking text is not silently evaluated or guessed as a list.
    if text.startswith(("[", "{")) or text.endswith(("]", "}")):
        raise DatasetLoadError("numbers_text_has_ambiguous_container_syntax")
    pieces = re.split(r"(?:\s*[,;|]\s*|\s+)", text)
    if not pieces or any(not re.fullmatch(r"\d+", piece) for piece in pieces):
        raise DatasetLoadError("numbers_text_must_contain_delimited_integers")
    return tuple(pieces)


def _record_from_mapping(
    spec: GameSpec, raw_record: object
) -> tuple[DrawRecord, tuple[str, str, str]]:
    if not isinstance(raw_record, Mapping):
        raise DatasetLoadError("each_draw_must_be_an_object_with_named_fields")
    game_field = _optional_single_field(raw_record, _GAME_ALIASES, "game")
    if game_field:
        try:
            record_spec = resolve_game(str(game_field[1]))
        except LotteryDomainError as exc:
            raise DatasetLoadError("draw_declares_unsupported_game") from exc
        if record_spec.key != spec.key:
            raise DatasetLoadError("requested_game_does_not_match_draw_game")
    contest_name, contest_value = _single_field(raw_record, _CONTEST_ALIASES, "contest_id")
    date_name, date_value = _single_field(raw_record, _DATE_ALIASES, "draw_date")
    numbers_name, numbers_value = _single_field(raw_record, _NUMBER_ALIASES, "numbers")
    if not isinstance(date_value, (str, int)) or isinstance(date_value, bool):
        raise DatasetLoadError("draw_date_must_be_text")
    try:
        canonical_date = parse_date(str(date_value)).isoformat()
        numbers = normalize_numbers(spec, _parse_number_sequence(numbers_value))
    except LotteryDomainError as exc:
        raise DatasetLoadError(str(exc)) from exc
    record = DrawRecord(
        contest_id=_parse_contest_id(contest_value),
        draw_date=canonical_date,
        numbers=numbers,
    )
    return record, (_key(contest_name), _key(date_name), _key(numbers_name))


def _json_records(
    spec: GameSpec, root: object
) -> tuple[tuple[DrawRecord, ...], str | None, str]:
    generated_at: str | None = None
    declared_game: object | None = None
    if isinstance(root, Mapping):
        game_field = _optional_single_field(root, _GAME_ALIASES, "game")
        generated_field = _optional_single_field(root, _GENERATED_AT_ALIASES, "generated_at")
        if game_field:
            declared_game = game_field[1]
        if generated_field:
            generated_at = _parse_generated_at(generated_field[1])
        collection_fields = [
            (name, root[name])
            for name in ("draws", "records", "sorteios")
            if name in root
        ]
        if len(collection_fields) != 1:
            raise DatasetLoadError("json_must_have_one_draws_records_or_sorteios_collection")
        collection_name, raw_records = collection_fields[0]
        if _key(collection_name) != collection_name:
            raise DatasetLoadError("json_draw_collection_name_is_ambiguous")
        if collection_name == "draws" and {
            "game",
            "generated_at",
            "draws",
        }.issubset(root):
            schema_version = "r4_official_json_v1"
        else:
            schema_version = f"simple_json_{collection_name}_v1"
    elif isinstance(root, list):
        raw_records = root
        schema_version = "simple_json_record_list_v1"
    else:
        raise DatasetLoadError("json_root_must_be_an_object_or_array")

    if declared_game is not None:
        try:
            actual_spec = resolve_game(str(declared_game))
        except LotteryDomainError as exc:
            raise DatasetLoadError("dataset_declares_unsupported_game") from exc
        if actual_spec.key != spec.key:
            raise DatasetLoadError("requested_game_does_not_match_dataset_game")

    if not isinstance(raw_records, list):
        raise DatasetLoadError("draw_collection_must_be_an_array")
    if not raw_records:
        raise DatasetLoadError("dataset_has_no_draws")

    parsed: list[DrawRecord] = []
    signature: tuple[str, str, str] | None = None
    for raw_record in raw_records:
        record, fields = _record_from_mapping(spec, raw_record)
        if signature is None:
            signature = fields
        elif fields != signature:
            raise DatasetLoadError("draw_records_use_inconsistent_field_names")
        parsed.append(record)
    return tuple(parsed), generated_at, schema_version


def _csv_delimiter(text: str) -> str:
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error as exc:
        raise DatasetLoadError("csv_delimiter_is_ambiguous_or_unsupported") from exc
    if dialect.delimiter not in {",", ";", "\t", "|"}:
        raise DatasetLoadError("csv_delimiter_is_unsupported")
    return dialect.delimiter


def _wide_number_fields(field_names: Sequence[str], draw_size: int) -> list[str] | None:
    indexed: dict[int, str] = {}
    saw_candidate = False
    pattern = re.compile(r"(?:n|num|number|dezena|bola|ball|drawnnumber)(\d{1,2})")
    for name in field_names:
        match = pattern.fullmatch(_key(name))
        if not match:
            continue
        saw_candidate = True
        index = int(match.group(1))
        if index in indexed:
            raise DatasetLoadError("ambiguous_wide_number_columns")
        indexed[index] = name
    if not saw_candidate:
        return None
    if set(indexed) != set(range(1, draw_size + 1)):
        raise DatasetLoadError("wide_number_columns_must_be_contiguous_and_match_game")
    return [indexed[index] for index in range(1, draw_size + 1)]


def _csv_records(
    spec: GameSpec, raw: bytes
) -> tuple[tuple[DrawRecord, ...], str | None, str]:
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise DatasetLoadError("csv_must_be_utf8") from exc
    if not text.strip():
        raise DatasetLoadError("csv_dataset_is_empty")
    delimiter = _csv_delimiter(text)
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        headers = reader.fieldnames
        if not headers or any(not str(h).strip() for h in headers):
            raise DatasetLoadError("csv_headers_must_be_nonempty")
        if len(headers) != len(set(headers)):
            raise DatasetLoadError("csv_contains_duplicate_headers")
        normalized_headers = [_key(h) for h in headers]
        if len(normalized_headers) != len(set(normalized_headers)):
            raise DatasetLoadError("csv_contains_ambiguous_normalized_headers")

        # The game column is optional because ``game`` is also an explicit
        # function argument.  If present, every non-empty value must agree.
        game_columns = [h for h in headers if _key(h) in _GAME_ALIASES]
        if len(game_columns) > 1:
            raise DatasetLoadError("ambiguous_game_columns")
        generated_columns = [h for h in headers if _key(h) in _GENERATED_AT_ALIASES]
        if len(generated_columns) > 1:
            raise DatasetLoadError("ambiguous_generated_at_columns")

        contest_columns = [h for h in headers if _key(h) in _CONTEST_ALIASES]
        date_columns = [h for h in headers if _key(h) in _DATE_ALIASES]
        number_columns = [h for h in headers if _key(h) in _NUMBER_ALIASES]
        if len(contest_columns) != 1 or len(date_columns) != 1:
            raise DatasetLoadError("csv_requires_one_contest_id_and_one_draw_date_column")
        if len(number_columns) > 1:
            raise DatasetLoadError("ambiguous_numbers_columns")
        wide_fields = _wide_number_fields(headers, spec.draw_size)
        if len(number_columns) == 1 and wide_fields is not None:
            raise DatasetLoadError("csv_has_both_list_and_wide_number_columns")
        if not number_columns and wide_fields is None:
            raise DatasetLoadError("csv_requires_numbers_list_or_complete_wide_columns")

        generated_values: set[str] = set()
        records: list[DrawRecord] = []
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise DatasetLoadError("csv_rows_have_inconsistent_column_count")
            if game_columns:
                raw_game = str(row[game_columns[0]]).strip()
                if not raw_game:
                    raise DatasetLoadError("csv_game_column_contains_empty_value")
                try:
                    declared = resolve_game(raw_game)
                except LotteryDomainError as exc:
                    raise DatasetLoadError("csv_declares_unsupported_game") from exc
                if declared.key != spec.key:
                    raise DatasetLoadError("requested_game_does_not_match_dataset_game")
            if generated_columns:
                value = row[generated_columns[0]].strip()
                if value:
                    generated_values.add(_parse_generated_at(value) or "")

            raw_record: dict[str, object] = {
                contest_columns[0]: row[contest_columns[0]],
                date_columns[0]: row[date_columns[0]],
            }
            if number_columns:
                raw_record[number_columns[0]] = row[number_columns[0]]
            else:
                raw_record.update({name: row[name] for name in wide_fields or []})
                # Wide columns are mapped into the same list field after
                # canonical order checks; this avoids guessing header order.
                raw_record["numbers"] = [row[name] for name in wide_fields or []]
                for name in wide_fields or []:
                    raw_record.pop(name, None)
            record, _ = _record_from_mapping(spec, raw_record)
            records.append(record)
        if not records:
            raise DatasetLoadError("dataset_has_no_draws")
        if len(generated_values) > 1:
            raise DatasetLoadError("csv_generated_at_values_are_inconsistent")
        generated_at = next(iter(generated_values), None)
        schema_version = "simple_csv_wide_v1" if wide_fields else "simple_csv_records_v1"
    except DatasetLoadError:
        raise
    except (csv.Error, UnicodeError) as exc:
        raise DatasetLoadError("malformed_csv_dataset") from exc
    return tuple(records), generated_at, schema_version


def load_dataset(
    path: str | Path,
    game: str,
    source_url: str | None = None,
) -> DatasetSnapshot:
    """Load and validate one local JSON or CSV dataset without network access.

    Accepted JSON schemas are the official R4 object and clearly named simple
    record collections.  CSV requires named contest/date fields plus either a
    delimited numbers column or a complete ordered set of number columns.
    Ambiguous schemas, inconsistent fields, unsupported formats, and invalid
    records are rejected.
    """
    try:
        spec = resolve_game(game)
    except LotteryDomainError as exc:
        raise DatasetLoadError(str(exc)) from exc

    file_path = Path(path)
    try:
        resolved_path = file_path.resolve(strict=True)
        if not resolved_path.is_file():
            raise DatasetLoadError("dataset_path_is_not_a_file")
        raw = resolved_path.read_bytes()
    except FileNotFoundError as exc:
        raise DatasetLoadError("dataset_file_not_found") from exc
    except OSError as exc:
        raise DatasetLoadError("dataset_file_could_not_be_read") from exc
    if not raw:
        raise DatasetLoadError("dataset_file_is_empty")
    if source_url is not None and not isinstance(source_url, str):
        raise DatasetLoadError("source_url_must_be_text_or_none")

    suffix = resolved_path.suffix.casefold()
    raw_sha256 = hashlib.sha256(raw).hexdigest()
    if suffix == ".json":
        parsed = _load_json(raw)
        records, generated_at, schema_version = _json_records(spec, parsed)
    elif suffix == ".csv":
        records, generated_at, schema_version = _csv_records(spec, raw)
    else:
        raise DatasetLoadError("only_json_and_csv_datasets_are_supported")

    try:
        validation = validate_records(spec, records)
    except LotteryDomainError as exc:
        raise DatasetLoadError(str(exc)) from exc
    validation = {**validation, "schema_version": schema_version}
    normalized_source_url = source_url.strip() if isinstance(source_url, str) else None
    if normalized_source_url == "":
        normalized_source_url = None

    return DatasetSnapshot(
        spec=spec,
        records=tuple(records),
        sha256=raw_sha256,
        byte_size=len(raw),
        source_path=str(resolved_path),
        source_url=normalized_source_url,
        parser_version=PARSER_VERSION,
        generated_at=generated_at,
        validation=validation,
    )
