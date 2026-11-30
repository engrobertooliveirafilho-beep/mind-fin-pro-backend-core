import csv, math
from pathlib import Path
from mind_trader.app.data.market_data_connector import market_data_connector
from mind_trader.app.data.data_catalog import load_catalog

def write_csv(path, rows=120):
    price=100
    with open(path,"w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["ts","open","high","low","close","volume"])
        for i in range(rows):
            price += math.sin(i/8)*0.2 + 0.03
            w.writerow([f"2026-01-01T{i//60+9:02d}:{i%60:02d}:00",price-0.1,price+0.2,price-0.2,price,1000+i])

def test_connector_registers_dataset_when_quality_passes(tmp_path):
    p=tmp_path/"data.csv"
    dbp=tmp_path/"m.sqlite"
    catalog=tmp_path/"catalog.json"
    write_csv(p,120)

    r=market_data_connector("GENERIC_OHLCV_CSV",p,"TEST","1m",str(dbp),str(catalog))

    assert r["decision"]=="DATA_CONNECTED_CATALOGED_LINEAGED"
    assert r["dataset"]["status"]=="APPROVED_FOR_RESEARCH"
    assert len(load_catalog(str(catalog)))==1
    assert r["production"]=="BLOCKED"

def test_connector_blocks_and_does_not_catalog_bad_file(tmp_path):
    p=tmp_path/"bad.csv"
    p.write_text("x,y\n1,2\n",encoding="utf-8")
    dbp=tmp_path/"m.sqlite"
    catalog=tmp_path/"catalog.json"

    r=market_data_connector("GENERIC_OHLCV_CSV",p,"TEST","1m",str(dbp),str(catalog))

    assert r["decision"]=="DATA_BLOCKED"
    assert r["dataset"] is None
    assert load_catalog(str(catalog))==[]

def test_connector_manifest_written(tmp_path, monkeypatch):
    import json
    import hashlib
    from mind_trader.app.data.dataset_lineage_gate import require_dataset_with_lineage

    monkeypatch.chdir(tmp_path)

    p=tmp_path/"data.csv"
    write_csv(p)

    db=tmp_path/"market.sqlite"
    catalog=tmp_path/"catalog.json"
    lineage=tmp_path/"lineage.json"

    result=market_data_connector(
        "GENERIC_OHLCV_CSV",p,"TEST","1m",
        str(db),str(catalog),str(lineage)
    )

    manifest=Path(
        "mind_trader/reports/"
        "P8.65_market_data_connector_lineage_manifest.json"
    )

    assert manifest.is_file()

    saved=json.loads(manifest.read_text(encoding="utf-8"))

    assert saved==result
    assert saved["decision"]=="DATA_CONNECTED_CATALOGED_LINEAGED"
    assert saved["source_type"]=="GENERIC_OHLCV_CSV"
    assert saved["symbol"]=="TEST"
    assert saved["timeframe"]=="1m"
    assert saved["file_checksum"]==hashlib.sha256(p.read_bytes()).hexdigest()
    assert saved["production"]=="BLOCKED"
    assert saved["live"]=="FORBIDDEN"
    assert saved["edge_claim"]=="NONE"

    gate=require_dataset_with_lineage(
        saved["dataset_id"],
        str(catalog),
        str(lineage),
        expected_symbol="TEST",
        expected_timeframe="1m",
        expected_db_path=str(db)
    )

    assert gate["allowed"],gate
    assert gate["semantic_integrity_verified"] is True
    assert gate["database_integrity_verified"] is True
    assert gate["provenance_certified"] is False

