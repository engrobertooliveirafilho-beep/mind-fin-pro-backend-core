from pathlib import Path
import struct
import pytest
from mind_trader.app.execution.mt5_tick_authority import bind_ger40_archive

ARCHIVE = Path(__file__).parent / "fixtures" / "ger40_ticks.dat"

def test_original_archive_causal():
    raw = ARCHIVE.read_bytes()
    assert len(raw) == 123312
    provider = bind_ger40_archive(ARCHIVE)
    times = [struct.unpack_from("<q", raw, i+40)[0] for i in range(432,len(raw),60)]
    q = provider("GER40.cash", times[-1]+1)
    assert q["quote_epoch_ms"] == times[-1]
    assert q["age_ms"] == 1
    assert 0 < q["bid"] <= q["ask"]
    assert q["promotion_allowed"] is False
    with pytest.raises(ValueError):
        provider("GER40.cash", times[0])
    with pytest.raises(ValueError):
        provider("GER40.cash", times[-1]+8001)
    with pytest.raises(ValueError):
        provider("EURUSD", times[-1]+1)

def test_tamper(tmp_path):
    raw = bytearray(ARCHIVE.read_bytes())
    raw[-1] ^= 1
    p = tmp_path / "ticks.dat"
    p.write_bytes(raw)
    with pytest.raises(ValueError):
        bind_ger40_archive(p)
