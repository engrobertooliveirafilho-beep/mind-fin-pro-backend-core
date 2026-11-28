import unittest
from unittest.mock import patch
from types import SimpleNamespace
from mind_trader.app.execution.gateway import ExecutionGateway
from app.runtime.p2297_approval_guard import segment_pass

class AuthorityTests(unittest.TestCase):
    def setUp(self):
        self.g=ExecutionGateway.__new__(ExecutionGateway)
        self.g.ftmo=True
        self.g.ftmo_config_valid={"valid":True}
        self.g.ledger_path="unused"
        self.trade={"strategy_id":"s1","symbol":"GER40"}
        self.record=dict(self.trade,family="VWAP_REVERSION",confirmation="MTF_REQUIRED",execution_status="PAPER_EXECUTION_APPROVED")
        self.g.trusted_strategy_resolver=lambda _:self.record

    def test_four_candidates(self):
        for family in ("VWAP_REVERSION","LIQUIDITY_SWEEP_REVERSAL"):
            for confirmation in ("MTF_REQUIRED","VOLATILITY_REQUIRED"):
                self.record.update(family=family,confirmation=confirmation)
                self.assertFalse(self.g._strategy_check(self.trade)["ok"])

    def test_no_registry(self):
        self.g.trusted_strategy_resolver=None
        self.assertFalse(self.g._strategy_check(self.trade)["ok"])

    def test_wrong_symbol(self):
        self.record.update(symbol="EURUSD")
        self.assertFalse(self.g._strategy_check(self.trade)["ok"])

    def test_other_approved(self):
        self.record.update(family="OTHER")
        self.assertTrue(self.g._strategy_check(self.trade)["ok"])

    def test_other_unapproved(self):
        self.record.update(family="OTHER",execution_status="QUEUED")
        self.assertFalse(self.g._strategy_check(self.trade)["ok"])

    def test_reject_before_routing(self):
        with patch("mind_trader.app.execution.gateway.write_execution_ledger",side_effect=lambda event,path:event), patch("mind_trader.app.execution.gateway.paper_route_order") as route:
            result=self.g.submit_order("PAPER",self.trade,{}, {})
            self.assertEqual(result["decision"],"REJECT_ORDER")
            route.assert_not_called()

    def test_invalid_metrics(self):
        for pf in (float("nan"),float("inf"),True,"2"):
            self.assertFalse(segment_pass({"trades":10,"pf":pf,"netprofit":1}))
        self.assertTrue(segment_pass({"trades":10,"pf":1.15,"netprofit":1}))
