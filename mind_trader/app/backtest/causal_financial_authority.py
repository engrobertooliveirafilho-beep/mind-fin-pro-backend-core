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

    if authority.get("schema") == "P11_MULTI_RESOLUTION_FX_AUTHORITY_V1":
        return load_multi_resolution_fx_candidates(
            authority,
            symbol=symbol,
            timeframe=timeframe,
            source_sha256=source_sha256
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
    observed_ask = quote.get("observed_ask")
    ask = bid + spread if observed_ask is None else observed_ask

    basis = quote.get(
        "quote_basis", "ORIGINAL_BAR_BID_OPEN"
    )

    return {
        "pnl_usd": convert_pnl_to_usd(
            pnl, bid, ask, authority["direction"]
        ),
        "target_epoch": target_epoch,
        "quote_epoch": quote["quote_epoch"],
        "bid": bid,
        "assumed_ask": ask if observed_ask is None else None,
        "observed_ask": observed_ask,
        "effective_ask": ask,
        "quote_epoch_ms": quote.get(
            "quote_epoch_ms", quote["quote_epoch"] * 1000
        ),
        "quote_basis": basis,
        "cost_basis": (
            "OBSERVED_TICK_RESEARCH_SCENARIO"
            if observed_ask is not None
            else "ASSUMED_ASK_RESEARCH_SCENARIO"
        ),
        "historical_conversion_certified": False,
        "promotion_allowed": False
    }


def load_multi_resolution_fx_candidates(
    authority, *, symbol, timeframe, source_sha256
):
    if (
        authority.get("schema")
        != "P11_MULTI_RESOLUTION_FX_AUTHORITY_V1"
        or authority.get("paper_only") is not True
        or authority.get("promotion_allowed") is not False
        or authority.get("historical_conversion_certified")
        is not False
        or authority.get("strictly_prior_quotes") is not True
        or authority.get("mixed_quote_basis") is not True
    ):
        raise ValueError("INVALID_MULTI_RESOLUTION_AUTHORITY")

    def valid_hash(value):
        return (
            isinstance(value,str)
            and len(value)==64
            and all(c in "0123456789abcdef" for c in value)
        )

    for field in (
        "parent_authority_sha256",
        "m1_supplement_sha256",
        "tick_supplement_sha256",
        "financial_authority_sha256"
    ):
        if not valid_hash(authority.get(field)):
            raise ValueError("INVALID_AUTHORITY_ANCESTRY_HASH")

    matches=[
        r for r in authority["links"]
        if r["symbol"]==symbol
        and r["timeframe"]==timeframe
    ]

    if (
        len(matches)!=1
        or matches[0]["target_source_sha256"]!=source_sha256
    ):
        raise ValueError("FX_DATASET_IDENTITY_MISMATCH")

    link=matches[0]

    if (
        link.get("promotion_allowed") is not False
        or link.get("historical_conversion_certified") is not False
    ):
        raise ValueError("INVALID_FX_LINK")

    expected_age={
        "M15":900,"M30":1800,"H1":3600,
        "H4":14400,"D1":86400
    }.get(timeframe)

    if (
        expected_age is None
        or link["maximum_quote_age_seconds"]!=expected_age
    ):
        raise ValueError("INVALID_FX_AGE_POLICY")

    routes={
        "JPY":("USDJPY","INVERSE"),
        "CHF":("USDCHF","INVERSE"),
        "CAD":("USDCAD","INVERSE"),
        "EUR":("EURUSD","DIRECT"),
        "GBP":("GBPUSD","DIRECT")
    }

    if (
        link["account_currency"]!="USD"
        or routes.get(link["profit_currency"])
        !=(link["fx_symbol"],link["direction"])
    ):
        raise ValueError("INVALID_CURRENCY_ROUTE")

    raw=sealed_bytes(
        link["rates_file"],link["rates_sha256"]
    )

    rows={}
    counts={}

    for row in csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"))
    ):
        target=int(row["target_epoch"])
        quote_ms=int(row["quote_epoch_ms"])

        age=validate_quote_time(
            target*1000,quote_ms,expected_age*1000
        )

        if age!=int(row["age_milliseconds"]):
            raise ValueError("FX_AGE_MISMATCH")

        bid=finite(float(row["bid"]))

        if bid<=0 or target in rows:
            raise ValueError("INVALID_FX_RECORD")

        basis=row["quote_basis"]

        if basis not in (
            "ORIGINAL_BAR_BID_OPEN",
            "M1_BID_OPEN",
            "OBSERVED_BID_ASK_TICK"
        ):
            raise ValueError("UNKNOWN_FX_QUOTE_BASIS")

        if row["historical_conversion_certified"].lower()!="false":
            raise ValueError("INVALID_HISTORICAL_CLAIM")

        hashes=row["source_sha256"].split(";")

        if not all(valid_hash(h) for h in hashes):
            raise ValueError("INVALID_SOURCE_HASH")

        ask=None

        if basis=="OBSERVED_BID_ASK_TICK":
            ask=finite(float(row["ask"]))

            if ask<bid:
                raise ValueError("INVALID_BID_ASK")

        else:
            if row["ask"]!="" or quote_ms%1000:
                raise ValueError("INVALID_BAR_QUOTE")

        if basis=="M1_BID_OPEN":
            if quote_ms+60000>target*1000:
                raise ValueError("M1_BAR_NOT_COMPLETED")

        counts[basis]=counts.get(basis,0)+1

        rows[target]={
            "quote_epoch":quote_ms//1000,
            "quote_epoch_ms":quote_ms,
            "bid":bid,
            "observed_ask":ask,
            "quote_basis":basis,
            "source_hashes":tuple(hashes)
        }

    total=link["target_rows"]

    if (
        type(total) is not int
        or total<=0
        or len(rows)>total
        or len(rows)!=link["matched_rows"]
        or total-len(rows)!=link["remaining_gaps"]
        or counts!=link["quote_basis_counts"]
        or link["full_coverage_candidate"]
        is not (len(rows)==total)
    ):
        raise ValueError("FX_COVERAGE_MISMATCH")

    return {
        "symbol":symbol,
        "timeframe":timeframe,
        "source_sha256":source_sha256,
        "direction":link["direction"],
        "rows":rows,
        "full_coverage_candidate":len(rows)==total,
        "bid_only":counts.get("OBSERVED_BID_ASK_TICK",0)==0,
        "historical_conversion_certified":False,
        "promotion_allowed":False
    }
def bind_sealed_spread_provider(
    path, expected_sha256, *,
    symbol, timeframe, source_sha256, point
):
    import csv
    import io
    import json
    import math
    from datetime import datetime, timezone

    point = finite(point)

    if point <= 0:
        raise ValueError("INVALID_INSTRUMENT_POINT")

    frames = {
        "M15": 900,
        "M30": 1800,
        "H1": 3600,
        "H4": 14400,
        "D1": 86400
    }

    if timeframe not in frames:
        raise ValueError("INVALID_SPREAD_TIMEFRAME")

    doc = json.loads(
        sealed_bytes(path, expected_sha256)
    )

    if doc.get("schema") != "P11_PRIOR_BAR_SPREAD_SCENARIO_V1":
        raise ValueError("INVALID_SPREAD_AUTHORITY")

    matches = [
        row for row in doc["datasets"]
        if row["symbol"] == symbol
        and row["timeframe"] == timeframe
        and row["source_sha256"] == source_sha256
    ]

    if len(matches) != 1:
        raise ValueError("SPREAD_DATASET_IDENTITY_MISMATCH")

    link = matches[0]

    if (
        link.get("promotion_allowed") is not False
        or link.get("historical_execution_costs_verified") is not False
        or link.get("point_basis") != "CURRENT_METADATA"
        or link.get("spread_basis") != "STRICTLY_PRIOR_BAR"
    ):
        raise ValueError("INVALID_SPREAD_LINK")

    raw = sealed_bytes(
        link["scenario_file"],
        link["scenario_sha256"]
    )

    rows = {}

    for row in csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"))
    ):
        target = int(row["target_epoch"])
        previous = int(row["prior_bar_epoch"])

        points = finite(
            float(row["prior_spread_points"])
        )

        spread = finite(
            float(row["scenario_spread_price"])
        )

        if (
            target in rows
            or target - previous != frames[timeframe]
            or points < 0
            or not points.is_integer()
            or spread < 0
            or not math.isclose(
                spread, points * point,
                rel_tol=1e-10,
                abs_tol=1e-12
            )
        ):
            raise ValueError("INVALID_CAUSAL_SPREAD_RECORD")

        rows[target] = (previous, points, spread)

    if (
        type(link["target_rows"]) is not int
        or link["target_rows"] <= 0
        or len(rows) != link["available_rows"]
        or len(rows) > link["target_rows"]
    ):
        raise ValueError("SPREAD_ROW_COUNT_MISMATCH")

    events = []

    def provider(timestamp, phase):
        if phase not in (
            "ENTRY_OPEN", "EXIT_OPEN", "BAR_CLOSE"
        ):
            raise ValueError("INVALID_SPREAD_PHASE")

        if not isinstance(timestamp, str):
            raise ValueError("INVALID_SPREAD_TIMESTAMP")

        dt = datetime.fromisoformat(
            timestamp.replace("Z", "+00:00")
        )

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        if dt.microsecond:
            raise ValueError("INVALID_SPREAD_TIMESTAMP")

        epoch = int(dt.timestamp())

        if epoch not in rows:
            raise ValueError("SPREAD_QUOTE_UNAVAILABLE")

        previous, points, spread = rows[epoch]

        events.append({
            "phase": phase,
            "target_epoch": epoch,
            "prior_bar_epoch": previous,
            "spread_points": points,
            "spread_price": spread,
            "source_sha256": source_sha256,
            "authority_sha256": expected_sha256,
            "cost_basis": "PRIOR_BAR_SPREAD_SCENARIO",
            "historical_execution_costs_verified": False
        })

        return spread

    return provider, events


def resolve_execution_spread(
    constant, provider, timestamp, phase
):
    if provider is not None and not callable(provider):
        raise ValueError("INVALID_SPREAD_PROVIDER")

    value = (
        constant if provider is None
        else provider(timestamp, phase)
    )

    value = finite(value)

    if value < 0:
        raise ValueError("INVALID_EXECUTION_SPREAD")

    return value


def load_monetary_contract(path, expected_sha256, *, symbol, account_currency):
    """Bind a same-currency, fixed-commission research contract to trusted bytes.

    The expected digest must originate independently from the caller's
    trusted evidence ledger. Integrity alone does not certify broker origin.
    """
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("DUPLICATE_CONTRACT_FIELD")
            result[key] = value
        return result

    raw = sealed_bytes(path, expected_sha256)
    contract = json.loads(raw, object_pairs_hook=unique_pairs)
    if not isinstance(contract, dict) or (
        contract.get("schema") != "P11_MONETARY_CONTRACT_V1"
        or contract.get("paper_only") is not True
        or contract.get("symbol") != symbol
        or not isinstance(symbol, str) or not symbol
        or not isinstance(account_currency, str) or not account_currency
        or contract.get("account_currency") != account_currency
        or contract.get("profit_currency") != account_currency
    ):
        raise ValueError("MONETARY_CONTRACT_IDENTITY_MISMATCH")
    multiplier = finite(contract.get("contract_multiplier"))
    commission = finite(contract.get("commission_per_side"))
    if multiplier <= 0 or commission < 0:
        raise ValueError("INVALID_MONETARY_CONTRACT_COST")
    return multiplier, commission


FTMO_METADATA_SHA256 = "971e6f5fb27286a45ad8f923b96279388cb9052619beb103bef8cd523c0cd5ee"


def load_ftmo_contract_metadata(path, *, symbol):
    """Current FTMO specification, not historical cost authority."""
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("DUPLICATE_FTMO_FIELD")
            result[key] = value
        return result

    doc = json.loads(sealed_bytes(path, FTMO_METADATA_SHA256),
                     object_pairs_hook=unique_pairs)
    if (doc.get("schema") != "MT5_RAW_CONTRACT_METADATA_V1"
            or doc.get("server") != "FTMO-Server3"
            or doc.get("account_currency") != "USD"
            or doc.get("paper_only") is not True
            or doc.get("collection_policy") != "READ_ONLY_AUTHORIZED"
            or doc.get("real_orders") != "FORBIDDEN"):
        raise ValueError("INVALID_FTMO_METADATA_IDENTITY")
    rows = doc["symbols"]
    names = [row["name"] for row in rows]
    if (len(rows) != 167 or len(set(names)) != len(rows)
            or doc["symbols_collected"] != len(rows)
            or doc["symbols_available"] != len(rows)
            or doc["symbols_failed"] != []):
        raise ValueError("INVALID_FTMO_CATALOG")
    if symbol not in names:
        raise ValueError("FTMO_SYMBOL_NOT_FOUND")
    row = rows[names.index(symbol)]
    if type(row["trade_calc_mode"]) is not int or row["trade_calc_mode"] not in (0, 4):
        raise ValueError("UNSUPPORTED_FTMO_CALCULATION_MODE")
    values = {key: finite(row[key]) for key in (
        "trade_contract_size", "point", "trade_tick_size",
        "volume_min", "volume_max", "volume_step")}
    if min(values.values()) <= 0 or values["volume_min"] > values["volume_max"]:
        raise ValueError("INVALID_FTMO_SPECIFICATION")
    currency = row["currency_profit"]
    if not isinstance(currency, str) or not currency:
        raise ValueError("INVALID_FTMO_PROFIT_CURRENCY")
    return dict(values, symbol=symbol, profit_currency=currency,
                account_currency="USD", trade_calc_mode=row["trade_calc_mode"],
                captured_at=doc["captured_at"], source_sha256=FTMO_METADATA_SHA256,
                metadata_integrity_verified=True, paper_only=True,
                historical_costs_verified=False, monetary_authority_verified=False,
                promotion_allowed=False)
