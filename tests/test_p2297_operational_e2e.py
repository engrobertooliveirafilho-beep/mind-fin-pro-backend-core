import unittest, tempfile, os, json, hashlib, hmac, secrets
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from mind_trader.app.execution.gateway import ExecutionGateway
from mind_trader.app.risk.ftmo_ruleset import default_ftmo_config

class OperationalE2E(unittest.TestCase):
    def test_real_paper_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            key=secrets.token_bytes(32)
            now=datetime.now(timezone.utc)
            payload={"issued_at":(now-timedelta(seconds=5)).isoformat(),"expires_at":(now+timedelta(minutes=5)).isoformat(),"strategies":[{"strategy_id":"fixture","symbol":"EURUSD","family":"TEST_ONLY","confirmation":"TEST_ONLY","execution_status":"PAPER_EXECUTION_APPROVED"}]}
            raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            envelope=json.dumps({"payload":payload,"signature":hmac.new(key,raw,hashlib.sha256).hexdigest()}).encode()
            path=root/"registry.json"
            path.write_bytes(envelope)
            cfg=default_ftmo_config()
            cfg.update(spread=0.0001,slippage=0.00001,commission=0.01)
            (root/"config.json").write_text(json.dumps(cfg))
            env={"MIND_STRATEGY_MIN_ISSUED_AT":payload["issued_at"],"MIND_STRATEGY_KEY_HEX":key.hex(),"MIND_STRATEGY_REGISTRY_PATH":str(path),"MIND_STRATEGY_REGISTRY_SHA256":hashlib.sha256(envelope).hexdigest()}
            cwd=os.getcwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ,env):
                    def gateway():
                        return ExecutionGateway(ledger_path=str(root/"execution.jsonl"),ftmo_config_path=str(root/"config.json"),paper_session_path=str(root/"session.json"),paper_day_ledger_path=str(root/"day.jsonl"),paper_broker_ledger_path=str(root/"broker.jsonl"))
                    g=gateway()
                    self.assertEqual(g.paper.open_session()["decision"],"SESSION_OPENED")
                    trade={"strategy_id":"fixture","symbol":"EURUSD","side":"BUY","entry":1.1,"stop":1.09,"target":1.12,"risk_amount":10}
                    regime={"regime":"TREND_UP","trade_allowed":True}
                    genome={"genome_id":"fixture","regime":"TREND_UP","edge_claim":"NONE"}
                    result=g.submit_order("PAPER",trade,regime,genome)
                    self.assertEqual(result["decision"],"ACCEPT_SIMULATED_ORDER",result)
                    self.assertEqual(result["paper_broker"]["decision"],"PAPER_ORDER_ACCEPTED")
                    self.assertEqual(result["production"],"BLOCKED")
                    self.assertEqual(g.submit_order("PAPER",dict(trade,strategy_id="unknown"),regime,genome)["decision"],"REJECT_ORDER")
                    with patch.dict(os.environ,{"MIND_STRATEGY_MIN_ISSUED_AT":now.isoformat()}):
                        self.assertEqual(gateway().submit_order("PAPER",trade,regime,genome)["decision"],"REJECT_ORDER")
                    path.write_bytes(envelope+b" ")
                    self.assertEqual(gateway().submit_order("PAPER",trade,regime,genome)["decision"],"REJECT_ORDER")
                    self.assertEqual(len((root/"broker.jsonl").read_text().splitlines()),1)
            finally:
                os.chdir(cwd)
