
"""Local MT5 acquisition evidence; never external certification."""

import hashlib
import json
import os
import re
from pathlib import Path

EXPECTED_SYMBOLS = {
    "EURUSD","GBPUSD","USDJPY","USDCHF",
    "AUDUSD","NZDUSD","USDCAD","XAUUSD",
    "US100","US500","GER40","UK100","JP225"
}

EXPECTED_FRAMES = {"M15","M30","H1","H4","D1"}

P11_COMPATIBLE = {
    "EURUSD","GBPUSD","USDJPY","XAUUSD"
}

ALIASES = {
    "US100":{"USTEC","NAS100","NAS100.cash","US100.cash"},
    "US500":{"SPX500","SP500","US500.cash"},
    "GER40":{"GER30","DE40","DAX40","GER40.cash"},
    "UK100":{"FTSE100","UK100.cash"},
    "JP225":{"JPN225","NIKKEI","JP225.cash"}
}

def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):
            h.update(block)
    return h.hexdigest()

def require(condition,message):
    if not condition:
        raise ValueError(message)

def load_acquisition_authority(path=None,expected_sha256=None):
    path=path or os.getenv("P11_ACQUISITION_AUTHORITY")
    expected_sha256=expected_sha256 or os.getenv(
        "P11_ACQUISITION_AUTHORITY_SHA256"
    )

    if not path and not expected_sha256:
        return {}

    require(path and expected_sha256,"AUTHORITY_CONFIGURATION")
    require(
        re.fullmatch(r"[0-9a-fA-F]{64}",expected_sha256),
        "INVALID_AUTHORITY_DIGEST"
    )

    payload=Path(path).read_bytes()

    require(
        hashlib.sha256(payload).hexdigest()
        ==expected_sha256.lower(),
        "AUTHORITY_DIGEST_MISMATCH"
    )

    data=json.loads(payload.decode("utf-8-sig"))

    require(
        data.get("schema")=="P11_ACQUISITION_AUTHORITY_V1",
        "AUTHORITY_SCHEMA"
    )

    require(data.get("paper_only") is True,"PAPER_REQUIRED")
    require(data.get("promotion_allowed") is False,"PROMOTION_FORBIDDEN")
    require(
        data.get("external_provenance_certified")==0,
        "UNSUPPORTED_CERTIFICATION"
    )

    records=data["datasets"]
    require(isinstance(records,list),"INVALID_DATASETS")
    require(len(records)==65,"INCOMPLETE_AUTHORITY")

    seen={}
    hashes=set()

    for record in records:
        symbol=record["symbol"]
        frame=record["timeframe"]
        key=(symbol,frame)

        require(symbol in EXPECTED_SYMBOLS,"UNKNOWN_SYMBOL")
        require(frame in EXPECTED_FRAMES,"UNKNOWN_TIMEFRAME")
        require(key not in seen,"DUPLICATE_SLOT")

        require(
            record["broker_symbol"] in
            {symbol,*ALIASES.get(symbol,set())},
            "BROKER_SYMBOL_MISMATCH"
        )

        require(
            record.get("acquisition_evidence_verified") is True,
            "UNVERIFIED_ACQUISITION"
        )

        require(
            record.get("external_provenance_certified") is False,
            "UNSUPPORTED_PROVENANCE"
        )

        require(
            record.get("promotion_allowed") is False,
            "PROMOTION_FORBIDDEN"
        )

        require(
            record.get("p11_registry_match")
            is (symbol in P11_COMPATIBLE),
            "REGISTRY_MISMATCH"
        )

        require(
            isinstance(record["server"],str)
            and bool(record["server"].strip()),
            "SERVER_REQUIRED"
        )

        require(
            type(record["rows"]) is int
            and record["rows"]>=500,
            "INVALID_ROWS"
        )

        require(
            type(record["first_bar_epoch"]) is int
            and type(record["last_bar_epoch"]) is int
            and record["first_bar_epoch"]<record["last_bar_epoch"],
            "INVALID_PERIOD"
        )

        source=Path(record["source_file"]).resolve(strict=True)
        source_hash=record["source_sha256"]

        require(
            digest(source)==source_hash,
            "SOURCE_DIGEST_MISMATCH"
        )

        require(source_hash not in hashes,"DUPLICATE_SOURCE")
        hashes.add(source_hash)

        seen[key]={
            "acquisition_traceable":True,
            "acquisition_source_sha256":source_hash,
            "acquisition_rows":record["rows"],
            "acquisition_server":record["server"],
            "acquisition_broker_symbol":record["broker_symbol"],
            "acquisition_first_bar_epoch":record["first_bar_epoch"],
            "acquisition_last_bar_epoch":record["last_bar_epoch"],
            "external_provenance_certified":False,
            "acquisition_promotion_allowed":False
        }

    require(
        set(seen)=={
            (s,t) for s in EXPECTED_SYMBOLS
            for t in EXPECTED_FRAMES
        },
        "INCOMPLETE_SLOT_SET"
    )

    return seen

def bind_coverage_matrix(matrix):
    authority=load_acquisition_authority()

    require(isinstance(matrix,list),"COVERAGE_MATRIX_TYPE")

    for slot in matrix:
        require(isinstance(slot,dict),"COVERAGE_SLOT_TYPE")

        key=(
            str(slot["symbol"]).upper(),
            str(slot["timeframe"]).upper()
        )

        slot["acquisition_traceable"]=False
        slot["external_provenance_certified"]=False
        slot["acquisition_promotion_allowed"]=False

        if key[0] in P11_COMPATIBLE and key in authority:
            slot.update(authority[key])

    return matrix
