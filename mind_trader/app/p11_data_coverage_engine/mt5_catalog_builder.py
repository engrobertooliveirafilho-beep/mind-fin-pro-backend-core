"""Build a hash-verified PAPER candidate catalog from P13.10 MT5 evidence."""
from __future__ import annotations
import argparse, csv, hashlib, json, math, re
from datetime import datetime
from pathlib import Path

SCHEMA = "P11_MT5_CANDIDATE_CATALOG_V1"
TIMEFRAME_SECONDS = {"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}

def _sha256(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):
            h.update(block)
    return h.hexdigest()

def _validate(path, record):
    m=re.fullmatch(r"MT5_([A-Z0-9]+)_([A-Z0-9]+)\.csv",Path(path).name)
    if not m: raise ValueError("INVALID_P13_10_FILENAME")
    symbol,timeframe=m.groups()
    if timeframe not in TIMEFRAME_SECONDS: raise ValueError("UNSUPPORTED_TIMEFRAME")
    actual=_sha256(path)
    if actual!=record.get("sha256"): raise ValueError("P13_10_SOURCE_HASH_MISMATCH")
    required={"time","open","high","low","close","tick_volume"}
    count=0; previous=None; first_ts=last_ts=None
    with Path(path).open("r",encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError("INVALID_MT5_SCHEMA")
        for line,row in enumerate(reader,start=2):
            stamp=(row.get("time") or "").strip()
            try: current=datetime.fromisoformat(stamp.replace("Z","+00:00"))
            except ValueError as exc: raise ValueError(f"INVALID_TIMESTAMP_LINE_{line}") from exc
            if previous is not None and current<=previous: raise ValueError(f"NON_MONOTONIC_TIMESTAMP_LINE_{line}")
            vals={}
            for key in ("open","high","low","close","tick_volume"):
                try: value=float(row[key])
                except (TypeError,ValueError) as exc: raise ValueError(f"INVALID_{key.upper()}_LINE_{line}") from exc
                if not math.isfinite(value): raise ValueError(f"NONFINITE_{key.upper()}_LINE_{line}")
                vals[key]=value
            o,h,lo,c,v=(vals[k] for k in ("open","high","low","close","tick_volume"))
            if h<max(o,c) or lo>min(o,c) or h<lo or v<0 or not v.is_integer():
                raise ValueError(f"INVALID_OHLCV_LINE_{line}")
            first_ts=first_ts or stamp; last_ts=stamp; previous=current; count+=1
    if count!=record.get("rows") or count<500: raise ValueError("P13_10_ROW_COUNT_MISMATCH")
    return {"dataset_id":f"{symbol}_{timeframe}_{actual[:16]}","symbol":symbol,"timeframe":timeframe,
            "path":str(Path(path).resolve()),"sha256":actual,"rows":count,"first_ts":first_ts,
            "last_ts":last_ts,"structural_pass":True,"p13_10_historical_structural_certification":True,
            "external_provenance_certified":False,"acquisition_traceable":False,
            "promotion_allowed":False,"source":"MT5"}

def build_catalog(manifest_path=None,output_path=None):
    root=Path(__file__).resolve().parents[2]
    manifest_path=Path(manifest_path) if manifest_path else root/"reports/P13.10_MT5_NORMALIZED_DATASET_CERTIFICATION/certified_mt5_datasets.json"
    if not manifest_path.is_absolute(): manifest_path=root/manifest_path
    output_path=Path(output_path) if output_path else root/"reports/P11.4_DATA_COVERAGE_ENGINE/mt5_candidate_catalog.json"
    if not output_path.is_absolute(): output_path=root/output_path
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest,list) or len(manifest)!=42: raise ValueError("P13_10_MANIFEST_CARDINALITY_MISMATCH")
    datasets=[]
    for record in manifest:
        if record.get("certified") is not True or record.get("source")!="MT5": raise ValueError("P13_10_CERTIFICATION_RECORD_INVALID")
        relative=str(record["path"]).replace("\\","/")
        path=(root/relative).resolve(strict=True)
        datasets.append(_validate(path,record))
    if len({(x["symbol"],x["timeframe"]) for x in datasets})!=len(datasets):
        raise ValueError("DUPLICATE_P13_10_SLOT")
    catalog={"schema":SCHEMA,"paper_only":True,"promotion_allowed":False,
             "external_provenance_certified":0,"historical_manifest":str(manifest_path.resolve()),
             "datasets":datasets}
    output_path.parent.mkdir(parents=True,exist_ok=True)
    output_path.write_text(json.dumps(catalog,indent=2,ensure_ascii=False),encoding="utf-8")
    return {"status":"PASS_STRUCTURAL_CANDIDATE_CATALOG","files_total":42,"files_verified":len(datasets),
            "symbols":len({x["symbol"] for x in datasets}),"external_provenance_certified":0,
            "promotion_allowed":False,"catalog_path":str(output_path.resolve())}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--manifest"); parser.add_argument("--output",required=True)
    args=parser.parse_args()
    print(json.dumps(build_catalog(args.manifest,args.output),indent=2))
