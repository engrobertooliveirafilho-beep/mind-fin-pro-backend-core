"""Causal extraction from preserved P2286B and P1871-P1875 sources."""
from datetime import datetime
from app.runtime.p2342_candle_contract import validate_candles

def sma(vals,p,i):
    if i<p-1:return None
    return sum(vals[i-p+1:i+1])/p

def atr(rows,p,i):
    if i<p:return None
    trs=[]
    for k in range(i-p+1,i+1):
        prev=rows[k-1]["close"] if k>0 else rows[k]["close"]
        tr=max(rows[k]["high"]-rows[k]["low"],abs(rows[k]["high"]-prev),abs(rows[k]["low"]-prev))
        trs.append(tr)
    return sum(trs)/p

def session(hour):
    if 0<=hour<7:return "ASIA"
    if 7<=hour<13:return "LONDON"
    if 13<=hour<21:return "NY"
    return "AFTER"


def session_from_hour(h):
    if 0 <= h < 7:
        return "ASIA"
    if 7 <= h < 12:
        return "LONDON"
    if 12 <= h < 17:
        return "NY"
    if 17 <= h < 21:
        return "NY_CLOSE"
    return "OFF_HOURS"

def add_features(df):
    import pandas as pd
    df = df.copy()
    df["time"] = pd.to_datetime(df["time"], errors="coerce", utc=True)
    df = df.dropna(subset=["time","open","high","low","close"]).sort_values("time").reset_index(drop=True)

    for c in ["open","high","low","close"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    if "volume" not in df.columns:
        df["volume"] = 0
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)

    df["body_pct"] = ((df["close"] - df["open"]).abs() / df["open"]).fillna(0)
    df["range_pct"] = ((df["high"] - df["low"]) / df["open"]).fillna(0)
    df["upper_wick_pct"] = ((df["high"] - df[["open","close"]].max(axis=1)) / df["open"]).fillna(0)
    df["lower_wick_pct"] = ((df[["open","close"]].min(axis=1) - df["low"]) / df["open"]).fillna(0)
    df["close_position"] = ((df["close"] - df["low"]) / (df["high"] - df["low"]).replace(0, pd.NA)).fillna(0.5)

    prev_close = df["close"].shift(1)
    tr = pd.concat([
        (df["high"] - df["low"]).abs(),
        (df["high"] - prev_close).abs(),
        (df["low"] - prev_close).abs()
    ], axis=1).max(axis=1)

    df["atr14"] = tr.rolling(14).mean()
    df["atr_pct"] = (df["atr14"] / df["close"]).fillna(0)
    df["atr_slope"] = df["atr14"].pct_change().fillna(0)
    df["atr_percentile_252"] = df["atr_pct"].rolling(252).rank(pct=True).fillna(0.5)

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, pd.NA)
    df["rsi14"] = (100 - (100 / (1 + rs))).fillna(50)
    df["rsi_slope"] = df["rsi14"].diff().fillna(0)

    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df["ema200"] = df["close"].ewm(span=200, adjust=False).mean()
    df["ema20_50_state"] = (df["ema20"] > df["ema50"]).astype(int)
    df["ema50_200_state"] = (df["ema50"] > df["ema200"]).astype(int)

    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = ((up_move > down_move) & (up_move > 0)) * up_move
    minus_dm = ((down_move > up_move) & (down_move > 0)) * down_move
    atr = tr.rolling(14).mean().replace(0, pd.NA)
    plus_di = 100 * plus_dm.rolling(14).mean() / atr
    minus_di = 100 * minus_dm.rolling(14).mean() / atr
    dx = ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, pd.NA)) * 100
    df["adx14"] = dx.rolling(14).mean().fillna(0)

    ma20 = df["close"].rolling(20).mean()
    sd20 = df["close"].rolling(20).std()
    df["bb_width"] = ((4 * sd20) / ma20).fillna(0)

    df["donchian_high_20"] = df["high"].rolling(20).max().shift(1)
    df["donchian_low_20"] = df["low"].rolling(20).min().shift(1)

    df["prev_low_sweep"] = ((df["low"] < df["donchian_low_20"]) & (df["close"] > df["donchian_low_20"])).astype(int)
    df["prev_high_sweep"] = ((df["high"] > df["donchian_high_20"]) & (df["close"] < df["donchian_high_20"])).astype(int)
    df["breakout_up"] = (df["close"] > df["donchian_high_20"]).astype(int)
    df["breakout_down"] = (df["close"] < df["donchian_low_20"]).astype(int)

    df["trend_regime"] = "RANGE"
    df.loc[(df["ema20"] > df["ema50"]) & (df["ema50"] > df["ema200"]), "trend_regime"] = "TREND_UP"
    df.loc[(df["ema20"] < df["ema50"]) & (df["ema50"] < df["ema200"]), "trend_regime"] = "TREND_DOWN"

    df["volatility_regime"] = "NORMAL_VOL"
    df.loc[df["atr_percentile_252"] >= 0.75, "volatility_regime"] = "HIGH_VOL"
    df.loc[df["atr_percentile_252"] <= 0.25, "volatility_regime"] = "LOW_VOL"

    df["market_physics_energy"] = (
        df["atr_percentile_252"].fillna(0.5) * 40 +
        df["adx14"].fillna(0) * 0.6 +
        df["bb_width"].expanding().rank(pct=True).fillna(0.5) * 30
    ).clip(0, 100)

    df["market_entropy_proxy"] = (1 - df["close_position"].sub(0.5).abs() * 2).clip(0, 1)

    df["hour"] = df["time"].dt.hour
    df["weekday"] = df["time"].dt.day_name()
    df["weekday_num"] = df["time"].dt.weekday
    df["month"] = df["time"].dt.month
    df["session"] = df["hour"].apply(session_from_hour)

    return df


def verified_features(payload, expected_sha256, symbol, timeframe, as_of):
    import pandas as pd
    verified = validate_candles(payload, expected_sha256, symbol, timeframe, as_of)
    rows = verified["candles"]
    if len(rows) < 265:
        raise ValueError("INSUFFICIENT_WARMUP")
    closes = [x["close"] for x in rows]
    i = len(rows)-1
    r = rows[i]
    rng=r["high"]-r["low"]
    body=abs(r["close"]-r["open"])
    upper=r["high"]-max(r["open"],r["close"])
    lower=min(r["open"],r["close"])-r["low"]
    s9=sma(closes,9,i); s21=sma(closes,21,i); s55=sma(closes,55,i); s200=sma(closes,200,i)
    a14=atr(rows,14,i)
    atr_pct=(a14/r["close"]*100) if a14 and r["close"] else None
    trend_9_21="UP" if s9 and s21 and s9>s21 else ("DOWN" if s9 and s21 and s9<s21 else "NA")
    trend_21_55="UP" if s21 and s55 and s21>s55 else ("DOWN" if s21 and s55 and s21<s55 else "NA")
    trend_55_200="UP" if s55 and s200 and s55>s200 else ("DOWN" if s55 and s200 and s55<s200 else "NA")
    vol_state="HIGH" if atr_pct and atr_pct>0.08 else ("LOW" if atr_pct and atr_pct<0.02 else "NORMAL")


    frame = pd.DataFrame([{**{k: x[k] for k in ("open", "high", "low", "close")}, "time": x["open_time"]} for x in rows])
    result = add_features(frame)
    return {"symbol": symbol, "timeframe": timeframe, "sha256": verified["sha256"],
            "as_of": verified["as_of"], "last_close": r["close_time"],
            "p2286b": {"sma_9": s9, "sma_21": s21, "sma_55": s55, "sma_200": s200,
                       "atr_14": a14, "atr_pct": atr_pct, "trend_9_21": trend_9_21,
                       "trend_21_55": trend_21_55, "trend_55_200": trend_55_200,
                       "volatility_state": vol_state,
                       "session": session(datetime.fromisoformat(r["open_time"]).hour)},
            "dna": result.iloc[-1].to_dict()}


def authenticated_features(payload, manifest, signature, trusted_keys, symbol, timeframe, as_of):
    """Verify producer identity before extracting causal OHLC features."""
    from app.runtime.p2342_manifest_auth import authenticate_candles
    authenticate_candles(payload, manifest, signature, trusted_keys, symbol, timeframe, as_of)
    return verified_features(payload, manifest["sha256"], symbol, timeframe, as_of)
