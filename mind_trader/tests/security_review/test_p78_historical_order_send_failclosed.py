"""Offline regressions for the historical P78 MT5 order-send entrypoints."""
import ast
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TARGETS = (
    ROOT / "mind_trader/reports/P78_DEMO_ORDER_SEND_SINGLE_CONTROLLED/p78_demo_order_send.py",
    ROOT / "products/eldora_trader/mind_trader/reports/P78_DEMO_ORDER_SEND_SINGLE_CONTROLLED/p78_demo_order_send.py",
)
FORBIDDEN_MT5_CALLS = {"initialize", "order_check", "order_send", "shutdown"}


def test_p78_entrypoints_have_no_mt5_import_or_order_calls():
    for path in TARGETS:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name != "MetaTrader5" for alias in node.names), path
            elif isinstance(node, ast.ImportFrom):
                assert node.module != "MetaTrader5", path
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in FORBIDDEN_MT5_CALLS, path


def test_p78_entrypoints_emit_blocked_reports_without_mt5(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for path in TARGETS:
        module = runpy.run_path(str(path))
        report = module["run"]("EURUSD", 0.01)
        assert report["STATUS"] == "P78_BLOCKED_INSTITUTIONAL"
        assert report["ORDER_SENT"] is False
        assert report["LIVE"] == "FORBIDDEN"
        assert report["REAL_ORDERS"] == "FORBIDDEN"
        assert report["FTMO_REAL"] == "FORBIDDEN"
        assert report["MT5_REAL"] == "FORBIDDEN"
        assert (tmp_path / "reports/P78_DEMO_ORDER_SEND_SINGLE_CONTROLLED/p78_report.json").is_file()
