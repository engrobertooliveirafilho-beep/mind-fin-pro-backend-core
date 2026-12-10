from app.runtime.p2376_de40_big_player_context_xray_engine import classify_event, context_window


def test_classify_event_detects_breakout():
    candles = []
    for i in range(160):
        price = 10000 + i * 0.5
        candles.append({
            "i": i,
            "time": f"2026-01-01 09:{i%60:02d}:00",
            "open": price,
            "high": price + 2,
            "low": price - 2,
            "close": price + 0.5,
            "tick_volume": 100,
        })

    candles[150]["open"] = 10080
    candles[150]["close"] = 10130
    candles[150]["high"] = 10135
    candles[150]["low"] = 10075
    candles[150]["tick_volume"] = 300

    closes = [x["close"] for x in candles]
    ev = classify_event(candles, closes, 150)

    assert ev is not None
    assert ev["institutional_footprint"] == "INFERRED_NOT_CONFIRMED"


def test_context_window_outputs_before_after():
    candles = []
    for i in range(100):
        price = 10000 + i
        candles.append({
            "i": i,
            "time": f"2026-01-01 09:{i%60:02d}:00",
            "open": price,
            "high": price + 3,
            "low": price - 3,
            "close": price,
            "tick_volume": 100,
        })

    event = {
        "event_index": 50,
        "time": candles[50]["time"],
        "event_type": "INSTITUTIONAL_DISPLACEMENT_UP",
        "direction": "BUY_INFERRED",
        "session": "EUROPE_OPEN",
        "atr14": 5,
    }

    ctx = context_window(candles, event)
    assert "post_mfe_atr" in ctx
    assert "post_mae_atr" in ctx
    assert ctx["reverse_engineering_label"].startswith("WHAT_HAPPENED")


def test_multiaset_dataset_discovery_uses_exact_symbol_and_timeframe(tmp_path):
    from app.runtime.p2376_de40_big_player_context_xray_engine import available_datasets, dataset_for_tf
    for name in ("MT5_EURUSD_M5_raw.csv", "MT5_GBPUSD_H1_raw.csv", "MT5_EURUSD_M2_raw.csv"):
        (tmp_path / name).write_text("time,open,high,low,close\\n2026-01-01 00:00,1,2,0.5,1.5\\n", encoding="utf-8")
    found = available_datasets(tmp_path)
    assert {(symbol, timeframe) for symbol, timeframe, _ in found} == {("EURUSD", "M5"), ("GBPUSD", "H1")}
    assert dataset_for_tf(tmp_path, "M5", "EURUSD").name == "MT5_EURUSD_M5_raw.csv"


def test_multiaset_dataset_discovery_rejects_ambiguous_exact_identity(tmp_path):
    from app.runtime.p2376_de40_big_player_context_xray_engine import dataset_for_tf
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    for folder in ("one", "two"):
        (tmp_path / folder / "MT5_EURUSD_M5_raw.csv").write_text("time,open,high,low,close\\n", encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="Expected exactly one RAW dataset"):
        dataset_for_tf(tmp_path, "M5", "EURUSD")
