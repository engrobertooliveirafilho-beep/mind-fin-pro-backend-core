"""Fail-closed causal financial research authority."""

import math
import hashlib
import json
import csv
import io
from pathlib import Path


def finite(value):
    if type(value) not in (int, float):
        raise ValueError("INVALID_NUMERIC_VALUE")

    if not math.isfinite(value):
        raise ValueError("NONFINITE_VALUE")

    return float(value)


def sealed_bytes(path, expected_sha256):
    raw = Path(path).read_bytes()

    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("AUTHORITY_HASH_MISMATCH")

    return raw


def convert_pnl_to_usd(
    pnl, bid, ask, direction
):
    pnl, bid, ask = map(
        finite, (pnl, bid, ask)
    )

    if bid <= 0 or ask < bid:
        raise ValueError("INVALID_BID_ASK")

    if direction == "DIRECT":
        rate = bid if pnl >= 0 else ask

    elif direction == "INVERSE":
        rate = 1 / ask if pnl >= 0 else 1 / bid

    else:
        raise ValueError("INVALID_FX_DIRECTION")

    result = pnl * rate

    if not math.isfinite(result):
        raise ValueError("CONVERSION_OVERFLOW")

    return result


def validate_quote_time(
    target_epoch, quote_epoch, max_age
):
    if any(
        type(v) is not int
        for v in (
            target_epoch, quote_epoch, max_age
        )
    ):
        raise ValueError("INVALID_EPOCH")

    age = target_epoch - quote_epoch

    if max_age <= 0:
        raise ValueError("INVALID_MAXIMUM_AGE")

    if age <= 0:
        raise ValueError("NONCAUSAL_FX_QUOTE")

    if age > max_age:
        raise ValueError("STALE_FX_QUOTE")

    return age


def load_fx_candidates(
    path, expected_sha256, *,
    symbol, timeframe, source_sha256
):
    authority = json.loads(
        sealed_bytes(path, expected_sha256)
    )

    if (
        authority.get("schema")
        != "P11_FX_QUOTE_AUTHORITY_CANDIDATE_V2"
        or authority.get("paper_only") is not True
        or authority.get("promotion_allowed") is not False
        or authority.get(
            "historical_conversion_certified"
        ) is not False
    ):
        raise ValueError("INVALID_FX_AUTHORITY")

    matches = [
        r for r in authority["links"]
        if r["symbol"] == symbol
        and r["timeframe"] == timeframe
        and r["target_source_sha256"] == source_sha256
    ]

    if len(matches) != 1:
        raise ValueError("FX_DATASET_IDENTITY_MISMATCH")

    link = matches[0]

    if (
        link.get("strictly_prior_quotes") is not True
        or link.get("bid_only_candidate") is not True
        or link.get("promotion_allowed") is not False
    ):
        raise ValueError("INVALID_FX_LINK")

    expected_age = {
        "M15": 900,
        "M30": 1800,
        "H1": 3600,
        "H4": 14400,
        "D1": 86400
    }[timeframe]

    if link["maximum_quote_age_seconds"] != expected_age:
        raise ValueError("INVALID_FX_AGE_POLICY")

    routes = {
        "JPY": ("USDJPY", "INVERSE"),
        "CHF": ("USDCHF", "INVERSE"),
        "CAD": ("USDCAD", "INVERSE"),
        "EUR": ("EURUSD", "DIRECT"),
        "GBP": ("GBPUSD", "DIRECT")
    }

    if (
        link["account_currency"] != "USD"
        or routes.get(link["profit_currency"])
        != (link["fx_symbol"], link["direction"])
    ):
        raise ValueError("INVALID_CURRENCY_ROUTE")

    raw = sealed_bytes(
        link["rates_file"],
        link["rates_sha256"]
    )

    rows = {}

    for row in csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"))
    ):
        target = int(row["target_epoch"])
        quote = int(row["fx_epoch"])

        age = validate_quote_time(
            target, quote, expected_age
        )

        if age != int(row["age_seconds"]):
            raise ValueError("FX_AGE_MISMATCH")

        bid = finite(float(row["fx_bid_open"]))

        if bid <= 0 or target in rows:
            raise ValueError("INVALID_FX_RECORD")

        hashes = row["source_hashes"].split(";")

        if not hashes or any(
            len(h) != 64
            or any(
                c not in "0123456789abcdef"
                for c in h.lower()
            )
            for h in hashes
        ):
            raise ValueError("INVALID_SOURCE_HASH")

        rows[target] = {
            "quote_epoch": quote,
            "bid": bid,
            "source_hashes": tuple(hashes)
        }

    if len(rows) != link["matched_rows"]:
        raise ValueError("FX_ROW_COUNT_MISMATCH")

    total = link["target_rows"]

    if (
        type(total) is not int
        or total <= 0
        or len(rows) > total
        or not math.isclose(
            link["coverage"], len(rows) / total
        )
    ):
        raise ValueError("FX_COVERAGE_MISMATCH")

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "source_sha256": source_sha256,
        "direction": link["direction"],
        "rows": rows,
        "full_coverage_candidate": len(rows) == total,
        "bid_only": True,
        "historical_conversion_certified": False,
        "promotion_allowed": False
    }


def convert_candidate_scenario(
    authority, target_epoch, pnl, *,
    assumed_ask_spread
):
    spread = finite(assumed_ask_spread)

    if spread < 0:
        raise ValueError("INVALID_ASSUMED_SPREAD")

    quote = authority["rows"].get(target_epoch)

    if quote is None:
        raise ValueError("FX_QUOTE_UNAVAILABLE")

    bid = quote["bid"]
    ask = bid + spread

    return {
        "pnl_usd": convert_pnl_to_usd(
            pnl, bid, ask, authority["direction"]
        ),
        "target_epoch": target_epoch,
        "quote_epoch": quote["quote_epoch"],
        "bid": bid,
        "assumed_ask": ask,
        "cost_basis": "ASSUMED_ASK_RESEARCH_SCENARIO",
        "historical_conversion_certified": False,
        "promotion_allowed": False
    }
