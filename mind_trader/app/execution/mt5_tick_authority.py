"""Historical PAPER quote authority; folder provenance is not broker attestation."""
import bisect
import struct
from mind_trader.app.backtest.causal_financial_authority import sealed_bytes, finite, validate_quote_time

GER40_SHA256 = "2edaae73db48d51d681c8b23cccf5d527ab62601305ac201ab4929fb58c6d019"
GER40_SYMBOL = "GER40.cash"

def bind_ger40_archive(path):
    raw = sealed_bytes(path, GER40_SHA256)
    if len(raw) != 123312 or struct.unpack_from("<I", raw)[0] != 508:
        raise ValueError("INVALID_TICK_ARCHIVE")
    rows = []
    for offset in range(432, len(raw), 60):
        seconds, bid, ask, _, _, millis, _, _ = struct.unpack_from("<qdddqqIQ", raw, offset)
        bid, ask = finite(bid), finite(ask)
        if seconds != millis // 1000 or bid <= 0 or ask < bid or (rows and millis < rows[-1][0]):
            raise ValueError("INVALID_TICK_RECORD")
        rows.append((millis, bid, ask))
    if len(rows) != 2048:
        raise ValueError("INVALID_TICK_COUNT")
    times = tuple(row[0] for row in rows)
    def quote(symbol, target_epoch_ms):
        if symbol != GER40_SYMBOL or type(target_epoch_ms) is not int:
            raise ValueError("QUOTE_IDENTITY_MISMATCH")
        index = bisect.bisect_left(times, target_epoch_ms)-1
        if index < 0:
            raise ValueError("QUOTE_UNAVAILABLE")
        millis, bid, ask = rows[index]
        age = validate_quote_time(target_epoch_ms, millis, 8000)
        return dict(symbol=symbol, bid=bid, ask=ask, quote_epoch_ms=millis,
                    age_ms=age, source_sha256=GER40_SHA256,
                    paper_only=True, promotion_allowed=False,
                    broker_origin_verified=False, symbol_basis="DRIVE_PARENT_FOLDER")
    return quote
