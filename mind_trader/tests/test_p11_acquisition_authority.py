
import copy
import hashlib
import json
import os
from pathlib import Path

import pytest

from mind_trader.app.p11_data_coverage_engine.acquisition_authority import (
    load_acquisition_authority,
    bind_coverage_matrix,
)
from mind_trader.app.p11_data_coverage_engine.engine import (
    build_coverage_matrix,
)

@pytest.fixture
def evidence():
    path=Path(os.environ["P11_ACQUISITION_AUTHORITY"])
    digest=os.environ["P11_ACQUISITION_AUTHORITY_SHA256"]
    return path,digest

def write_authority(tmp_path,data):
    p=tmp_path/"authority.json"
    p.write_text(json.dumps(data),encoding="utf-8")
    return p,hashlib.sha256(p.read_bytes()).hexdigest()

def test_real_authority_65(evidence):
    records=load_acquisition_authority(*evidence)
    assert len(records)==65
    assert sum(r["acquisition_rows"] for r in records.values())==253500

def test_runtime_exact_20(evidence):
    matrix=build_coverage_matrix()
    assert len(matrix)==136
    matched=[s for s in matrix if s["acquisition_traceable"]]
    assert len(matched)==20
    assert all(
        s["symbol"] in {"EURUSD","GBPUSD","USDJPY","XAUUSD"}
        for s in matched
    )

def test_no_promotion(evidence):
    matrix=build_coverage_matrix()
    assert all(
        s["external_provenance_certified"] is False
        and s["acquisition_promotion_allowed"] is False
        for s in matrix
    )

def test_wrong_authority_hash(evidence):
    with pytest.raises(ValueError,match="AUTHORITY_DIGEST"):
        load_acquisition_authority(evidence[0],"0"*64)

@pytest.mark.parametrize("field,value,reason",[
    ("broker_symbol","FAKE","BROKER_SYMBOL"),
    ("source_sha256","0"*64,"SOURCE_DIGEST"),
    ("external_provenance_certified",True,"UNSUPPORTED_PROVENANCE"),
    ("promotion_allowed",True,"PROMOTION_FORBIDDEN"),
    ("rows",1,"INVALID_ROWS"),
    ("server","","SERVER_REQUIRED"),
    ("p11_registry_match",False,"REGISTRY_MISMATCH"),
])
def test_resealed_invalid_claim(evidence,tmp_path,field,value,reason):
    data=json.loads(evidence[0].read_text(encoding="utf-8-sig"))
    record=next(
        r for r in data["datasets"]
        if r["symbol"]=="EURUSD"
    )
    record[field]=value

    with pytest.raises(ValueError,match=reason):
        load_acquisition_authority(*write_authority(tmp_path,data))

def test_duplicate_slot(evidence,tmp_path):
    data=json.loads(evidence[0].read_text(encoding="utf-8-sig"))
    data["datasets"][-1]=copy.deepcopy(data["datasets"][0])

    with pytest.raises(ValueError,match="DUPLICATE_SLOT"):
        load_acquisition_authority(*write_authority(tmp_path,data))

def test_missing_authority(monkeypatch):
    monkeypatch.delenv("P11_ACQUISITION_AUTHORITY",raising=False)
    monkeypatch.delenv("P11_ACQUISITION_AUTHORITY_SHA256",raising=False)
    assert load_acquisition_authority()=={}

def test_partial_configuration(monkeypatch):
    monkeypatch.delenv("P11_ACQUISITION_AUTHORITY_SHA256",raising=False)
    with pytest.raises(ValueError,match="AUTHORITY_CONFIGURATION"):
        load_acquisition_authority()

def test_unmapped_symbol_not_promoted(evidence):
    matrix=[{"symbol":"US100","timeframe":"H1"}]
    result=bind_coverage_matrix(matrix)
    assert result[0]["acquisition_traceable"] is False

def test_tampered_raw_file(evidence,tmp_path):
    data=json.loads(evidence[0].read_text(encoding="utf-8-sig"))
    raw=tmp_path/"tampered.csv"
    raw.write_text("tampered",encoding="utf-8")
    data["datasets"][0]["source_file"]=str(raw)

    with pytest.raises(ValueError,match="SOURCE_DIGEST"):
        load_acquisition_authority(*write_authority(tmp_path,data))
