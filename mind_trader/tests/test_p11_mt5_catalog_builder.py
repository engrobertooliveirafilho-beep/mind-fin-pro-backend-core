import json
from pathlib import Path
from app.p11_data_coverage_engine.mt5_catalog_builder import build_catalog

def test_p13_10_manifest_revalidates_all_42_mt5_datasets(tmp_path):
    root=Path(__file__).resolve().parents[1]
    output=tmp_path/"p11_catalog.json"
    result=build_catalog(root/"reports/P13.10_MT5_NORMALIZED_DATASET_CERTIFICATION/certified_mt5_datasets.json",output)
    catalog=json.loads(output.read_text(encoding="utf-8"))
    assert result["status"]=="PASS_STRUCTURAL_CANDIDATE_CATALOG"
    assert result["files_total"]==42 and result["files_verified"]==42
    assert result["symbols"]==6 and len(catalog["datasets"])==42
    assert all(x["structural_pass"] is True for x in catalog["datasets"])
    assert all(x["external_provenance_certified"] is False for x in catalog["datasets"])
    assert catalog["promotion_allowed"] is False
