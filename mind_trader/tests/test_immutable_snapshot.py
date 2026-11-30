import csv
import hashlib
import sqlite3
import pytest

from contextlib import closing
from dataclasses import FrozenInstanceError
from datetime import datetime,timedelta

from mind_trader.app.backtest.market_core import (
    ResearchSnapshot,
    capture_research_snapshot,
    ingest_ohlcv_csv,
    load_ohlcv,
    backtest_sma_cross
)

from mind_trader.app.data.data_catalog import register_dataset
from mind_trader.app.data.dataset_lineage import create_dataset_lineage
from mind_trader.app.backtest import massive_cluster as cluster


@pytest.fixture
def seed(tmp_path):
    source=tmp_path/"source.csv"
    database=tmp_path/"market.sqlite"
    catalog=tmp_path/"catalog.json"
    lineage=tmp_path/"lineage.json"

    with source.open("w",newline="",encoding="utf-8") as f:
        writer=csv.writer(f)
        writer.writerow(["ts","open","high","low","close","volume"])

        for i in range(220):
            ts=(datetime(2026,1,1)+timedelta(minutes=i)).isoformat()
            p=100+i%20
            writer.writerow([ts,p,p+2,p-2,p+1,1000])

    ingest_ohlcv_csv(source,"TEST","1m",str(database))

    digest=hashlib.sha256(source.read_bytes()).hexdigest()

    ds=register_dataset(
        "TEST","1m",digest,220,True,str(catalog)
    )

    create_dataset_lineage(
        ds,{
            "file_path":str(source),
            "file_checksum":digest,
            "db_path":str(database)
        },str(lineage)
    )

    dbhash=hashlib.sha256(database.read_bytes()).hexdigest()

    return database,dbhash,ds["dataset_id"],catalog,lineage


def capture(seed):
    database,digest,dataset_id,*_=seed

    return capture_research_snapshot(
        database,digest,dataset_id,"TEST","1m"
    )


def test_snapshot_exact_hash(seed):
    snapshot=capture(seed)
    assert hashlib.sha256(snapshot.payload).hexdigest()==seed[1]


def test_snapshot_exact_rows(seed):
    snapshot=capture(seed)
    assert load_ohlcv("TEST","1m",snapshot)==load_ohlcv(
        "TEST","1m",seed[0]
    )


def test_snapshot_frozen(seed):
    snapshot=capture(seed)

    with pytest.raises(FrozenInstanceError):
        snapshot.symbol="OTHER"


def test_snapshot_wrong_hash_rejected(seed):
    with pytest.raises(ValueError,match="SNAPSHOT_SOURCE_HASH_MISMATCH"):
        capture_research_snapshot(
            seed[0],"0"*64,seed[2],"TEST","1m"
        )


def test_snapshot_wrong_symbol_rejected(seed):
    snapshot=capture(seed)

    with pytest.raises(ValueError,match="SNAPSHOT_SERIES_MISMATCH"):
        load_ohlcv("OTHER","1m",snapshot)


def test_snapshot_wrong_timeframe_rejected(seed):
    snapshot=capture(seed)

    with pytest.raises(ValueError,match="SNAPSHOT_SERIES_MISMATCH"):
        load_ohlcv("TEST","H1",snapshot)


def test_snapshot_tampered_payload_rejected(seed):
    snapshot=capture(seed)

    with pytest.raises(ValueError,match="SNAPSHOT_HASH_MISMATCH"):
        ResearchSnapshot(
            snapshot.payload+b"changed",
            snapshot.sha256,
            snapshot.dataset_id,
            snapshot.symbol,
            snapshot.timeframe
        )


def test_operational_database_mutation_isolated(seed):
    snapshot=capture(seed)
    before=load_ohlcv("TEST","1m",snapshot)

    with closing(sqlite3.connect(seed[0])) as con,con:
        con.execute("UPDATE ohlcv SET close=close+0.1")

    assert load_ohlcv("TEST","1m",snapshot)==before
    assert load_ohlcv("TEST","1m",seed[0])!=before


def test_snapshot_survives_source_deletion(seed):
    snapshot=capture(seed)
    seed[0].unlink()

    assert len(load_ohlcv("TEST","1m",snapshot))==220


def test_read_only_loader_does_not_create_database(tmp_path):
    path=tmp_path/"missing.sqlite"

    with pytest.raises(FileNotFoundError):
        load_ohlcv("TEST","1m",path)

    assert not path.exists()


def test_read_only_loader_preserves_database(seed):
    before=seed[0].read_bytes()
    load_ohlcv("TEST","1m",seed[0])
    assert seed[0].read_bytes()==before


def test_sma_snapshot_equivalence(seed):
    snapshot=capture(seed)

    expected=backtest_sma_cross(
        "TEST","1m",fast=3,slow=8,db_path=seed[0]
    )

    actual=backtest_sma_cross(
        "TEST","1m",fast=3,slow=8,db_path=snapshot
    )

    assert actual==expected


def test_cluster_consumes_snapshot(seed,monkeypatch):
    database,digest,dataset_id,catalog,lineage=seed
    original=cluster.backtest_sma_cross
    observed=[]

    def probe(*args,**kwargs):
        snapshot=kwargs["db_path"]
        assert isinstance(snapshot,ResearchSnapshot)
        assert snapshot.sha256==digest
        observed.append(snapshot.sha256)
        return original(*args,**kwargs)

    monkeypatch.setattr(cluster,"backtest_sma_cross",probe)
    monkeypatch.setattr(
        cluster,"validate_genome",lambda g:(True,"OK")
    )

    genome={
        "genome_id":"snapshot-security-fixture",
        "symbol":"TEST",
        "timeframe":"1m",
        "strategy_type":"SMA_CROSS",
        "params":{"fast":3,"slow":8}
    }

    result=cluster.run_genome_backtest(
        genome,str(database),dataset_id,str(catalog),str(lineage)
    )

    assert result["status"]=="TESTED",result
    assert observed==[digest]
    assert result["snapshot"]["sha256"]==digest
    assert result["snapshot"]["provenance_certified"] is False
    assert result["production"]=="BLOCKED"


def test_cluster_rejects_concurrent_source_mutation(seed,monkeypatch):
    database,digest,dataset_id,catalog,lineage=seed
    original=cluster.backtest_sma_cross

    def mutate(*args,**kwargs):
        assert isinstance(kwargs["db_path"],ResearchSnapshot)

        with closing(sqlite3.connect(database)) as con,con:
            con.execute("UPDATE ohlcv SET close=close+0.1")

        return original(*args,**kwargs)

    monkeypatch.setattr(cluster,"backtest_sma_cross",mutate)
    monkeypatch.setattr(
        cluster,"validate_genome",lambda g:(True,"OK")
    )

    genome={
        "genome_id":"concurrent-mutation-fixture",
        "symbol":"TEST",
        "timeframe":"1m",
        "strategy_type":"SMA_CROSS",
        "params":{"fast":3,"slow":8}
    }

    result=cluster.run_genome_backtest(
        genome,str(database),dataset_id,str(catalog),str(lineage)
    )

    assert result["status"]=="BLOCKED_DATASET_LINEAGE",result
    assert "backtest" not in result
