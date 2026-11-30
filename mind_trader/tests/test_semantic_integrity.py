import csv
import hashlib
import sqlite3
import pytest
from contextlib import closing
from datetime import datetime,timedelta

from mind_trader.app.backtest.market_core import (
    ingest_ohlcv_csv,
    backtest_sma_cross
)
from mind_trader.app.data.ingestion_adapters import quality_report
from mind_trader.app.data.data_catalog import register_dataset
from mind_trader.app.data.dataset_lineage import create_dataset_lineage
from mind_trader.app.data.dataset_lineage_gate import require_dataset_with_lineage


def write_csv(path, rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["ts","open","high","low","close","volume"])
        w.writerows(rows)


@pytest.fixture
def seed(tmp_path):
    source=tmp_path/"source.csv"
    database=tmp_path/"market.sqlite"
    catalog=tmp_path/"catalog.json"
    lineage=tmp_path/"lineage.json"

    rows=[]

    for i in range(120):
        ts=(datetime(2026,1,1)+timedelta(minutes=i)).isoformat()
        p=100+i%15
        rows.append((ts,p,p+2,p-2,p+1,1000))

    write_csv(source,rows)
    ingest_ohlcv_csv(source,"TEST","1m",str(database))

    return source,database,catalog,lineage,rows


def seal(seed, declared_rows=120):
    source,database,catalog,lineage,rows=seed

    digest=hashlib.sha256(source.read_bytes()).hexdigest()

    ds=register_dataset(
        "TEST","1m",digest,declared_rows,True,str(catalog)
    )

    create_dataset_lineage(
        ds,{
            "file_path":str(source),
            "file_checksum":digest,
            "db_path":str(database)
        },str(lineage)
    )

    return require_dataset_with_lineage(
        ds["dataset_id"],str(catalog),str(lineage)
    )


def test_real_semantic_equivalence(seed):
    r=seal(seed)
    assert r["allowed"] is True
    assert r["semantic_integrity_verified"] is True
    assert r["provenance_certified"] is False


def test_idempotent_ingestion(seed):
    source,database,*_=seed
    r=ingest_ohlcv_csv(source,"TEST","1m",str(database))
    assert r["semantic_integrity_verified"] is True


def test_conflicting_bar_rejected(seed):
    source,database,_,_,rows=seed
    changed=list(rows)
    ts,o,h,l,c,v=changed[10]
    changed[10]=(ts,o,h,l,c+0.5,v)
    write_csv(source,changed)

    with pytest.raises(ValueError,match="CONFLICTING_EXISTING_BAR"):
        ingest_ohlcv_csv(source,"TEST","1m",str(database))


def test_resealed_database_tamper_rejected(seed):
    _,database,*_=seed

    with closing(sqlite3.connect(database)) as con,con:
        con.execute("UPDATE ohlcv SET close=close+0.1")

    assert seal(seed)["allowed"] is False


def test_resealed_missing_bar_rejected(seed):
    _,database,*_=seed

    with closing(sqlite3.connect(database)) as con,con:
        con.execute("DELETE FROM ohlcv WHERE id=1")

    assert seal(seed)["allowed"] is False


def test_false_row_count_rejected(seed):
    assert seal(seed,999)["allowed"] is False


def test_unordered_csv_rejected(seed):
    source,_,_,_,rows=seed
    write_csv(source,list(reversed(rows)))
    assert quality_report(source)["quality_passed"] is False


def test_nonfinite_values_rejected(seed):
    source,_,_,_,rows=seed
    changed=list(rows)
    ts,o,h,l,c,v=changed[0]
    changed[0]=(ts,o,h,l,float("nan"),v)
    write_csv(source,changed)
    assert quality_report(source)["quality_passed"] is False


def test_negative_volume_rejected(seed):
    source,_,_,_,rows=seed
    changed=list(rows)
    ts,o,h,l,c,v=changed[0]
    changed[0]=(ts,o,h,l,c,-1)
    write_csv(source,changed)
    assert quality_report(source)["quality_passed"] is False


def test_sma_returns_observed_trades(seed):
    _,database,*_=seed

    r=backtest_sma_cross(
        "TEST","1m",fast=3,slow=8,db_path=str(database)
    )

    assert isinstance(r["trades"],list)
    assert len(r["trades"]) == r["metrics"]["trades"]
    assert len(r["trades"]) > 0
    assert sum(t["pnl"] for t in r["trades"]) == pytest.approx(
        r["metrics"]["net_profit"]
    )
