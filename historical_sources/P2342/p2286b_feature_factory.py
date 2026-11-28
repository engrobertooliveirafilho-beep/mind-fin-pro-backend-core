from pathlib import Path
import csv,json,math

ROOT=Path(r"C:\Users\MindFin\Desktop\mind-fin-pro-backend-core")
DATA=ROOT/"mind_trader/data/deep_mt5"
OUT=ROOT/"mind_trader/data/features_mt5"
EV=Path(r"C:\\Users\\MindFin\\Desktop\\mind-fin-pro-backend-core\\_evidence\\P2286B_FEATURE_ENGINEERING_FACTORY_20260621_220001")
OUT.mkdir(parents=True,exist_ok=True)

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

files=list(DATA.glob("MT5_*_DEEP_raw.csv"))
manifest=[]
total_rows=0

for file in files:
    rows=[]
    with file.open(newline="",encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                h=int((r["time"].split(" ")[1]).split(":")[0])
                rows.append({
                    "time":r["time"],
                    "open":float(r["open"]),
                    "high":float(r["high"]),
                    "low":float(r["low"]),
                    "close":float(r["close"]),
                    "tick_volume":float(r.get("tick_volume",0) or 0),
                    "spread":float(r.get("spread",0) or 0),
                    "hour":h
                })
            except: pass

    if len(rows)<100:
        manifest.append([file.name,"SKIPPED_INSUFFICIENT_ROWS",len(rows),""])
        continue

    closes=[x["close"] for x in rows]
    out=file.name.replace("_DEEP_raw.csv","_features.csv")
    outpath=OUT/out

    with outpath.open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow([
            "time","open","high","low","close","tick_volume","spread",
            "range","body","body_pct","upper_wick","lower_wick",
            "sma_9","sma_21","sma_55","sma_200",
            "atr_14","atr_pct",
            "trend_9_21","trend_21_55","trend_55_200",
            "session","volatility_state","spread_state"
        ])

        written=0
        for i,r in enumerate(rows):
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
            spread_state="HIGH" if r["spread"]>30 else "NORMAL"

            w.writerow([
                r["time"],r["open"],r["high"],r["low"],r["close"],r["tick_volume"],r["spread"],
                rng,body,(body/rng if rng else 0),upper,lower,
                s9,s21,s55,s200,
                a14,atr_pct,
                trend_9_21,trend_21_55,trend_55_200,
                session(r["hour"]),vol_state,spread_state
            ])
            written+=1

    total_rows+=written
    manifest.append([file.name,"FEATURES_SAVED",written,str(outpath)])

with (EV/"p2286b_feature_manifest.csv").open("w",newline="",encoding="utf-8") as f:
    w=csv.writer(f)
    w.writerow(["source_file","status","rows","feature_file"])
    w.writerows(manifest)

summary={
 "program":"P2286B_FEATURE_ENGINEERING_FACTORY",
 "mode":"PAPER_ONLY",
 "real_orders":"FORBIDDEN",
 "source_files":len(files),
 "feature_files":sum(1 for x in manifest if x[1]=="FEATURES_SAVED"),
 "feature_rows":total_rows,
 "features_created":[
  "range","body","body_pct","upper_wick","lower_wick",
  "sma_9","sma_21","sma_55","sma_200","atr_14","atr_pct",
  "trend_9_21","trend_21_55","trend_55_200","session","volatility_state","spread_state"
 ],
 "next":"P2286C_MASSIVE_STRATEGY_GENERATION"
}
(EV/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
print(json.dumps(summary,indent=2))
