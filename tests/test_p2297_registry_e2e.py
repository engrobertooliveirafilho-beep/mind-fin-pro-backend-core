import unittest
import hashlib,hmac,json
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from mind_trader.app.execution.gateway import ExecutionGateway
from app.runtime.p2297_strategy_registry import StrategyRegistry

class RegistryE2E(unittest.TestCase):
    def setUp(self):
        self.key=b"fixture-only-not-operational-key"*2
        now=datetime.now(timezone.utc)
        self.payload={"issued_at":(now-timedelta(minutes=1)).isoformat(),"expires_at":(now+timedelta(minutes=1)).isoformat(),"strategies":[{"strategy_id":"s1","symbol":"GER40","family":"VWAP_REVERSION","confirmation":"MTF_REQUIRED","execution_status":"PAPER_WATCH_ONLY"}]}
    def sign(self):
        return hmac.new(self.key,json.dumps(self.payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),hashlib.sha256).hexdigest()
    def registry(self):
        return StrategyRegistry(self.payload,self.sign(),self.key)
    def test_tamper(self):
        sig=self.sign()
        self.payload["strategies"][0]["execution_status"]="PAPER_EXECUTION_APPROVED"
        with self.assertRaises(ValueError):
            StrategyRegistry(self.payload,sig,self.key)
    def test_expired(self):
        self.payload["expires_at"]=self.payload["issued_at"]
        with self.assertRaises(ValueError): self.registry()
    def test_duplicate(self):
        self.payload["strategies"]*=2
        with self.assertRaises(ValueError): self.registry()
    def test_wrong_key(self):
        with self.assertRaises(ValueError):
            StrategyRegistry(self.payload,self.sign(),b"x"*32)
    def test_snapshot_isolation(self):
        registry=self.registry()
        registry("s1")["family"]="OTHER"
        self.assertEqual(registry("s1")["family"],"VWAP_REVERSION")
    def test_gateway_veto(self):
        g=ExecutionGateway.__new__(ExecutionGateway)
        g.ftmo=True
        g.ftmo_config_valid={"valid":True}
        g.ledger_path="unused"
        g.trusted_strategy_resolver=self.registry()
        with patch("mind_trader.app.execution.gateway.write_execution_ledger",side_effect=lambda event,path:event),patch("mind_trader.app.execution.gateway.paper_route_order") as route:
            for strategy in ("s1","unknown"):
                result=g.submit_order("PAPER",{"strategy_id":strategy,"symbol":"GER40"},{},{})
                self.assertEqual(result["decision"],"REJECT_ORDER")
            route.assert_not_called()
