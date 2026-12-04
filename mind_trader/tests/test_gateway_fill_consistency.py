import unittest
from unittest.mock import Mock, patch
from mind_trader.app.execution.gateway import ExecutionGateway

class GatewayFillTest(unittest.TestCase):
    def test_broker_rejection_is_not_acceptance(self):
        for broker in (
            {"decision":"PAPER_ORDER_REJECTED_FILL","fill":{"filled":False}},
            {"decision":"PAPER_ORDER_ACCEPTED","order_status":"PAPER_FILLED_SIMULATED","fill":{"filled":False}},
            None,
            {"decision":"PAPER_ORDER_ACCEPTED","order_status":"PAPER_FILLED_SIMULATED","fill":{"filled":True}},
        ):
            with self.subTest(broker=broker), patch("mind_trader.app.execution.gateway.TradeIntent") as intent, patch("mind_trader.app.execution.gateway.audit_rule_application",return_value={"decision":"ALLOW_FTMO_SIMULATION"}), patch("mind_trader.app.execution.gateway.require_defined_regime",return_value=(True,"OK")), patch("mind_trader.app.execution.gateway.paper_route_order",return_value=broker), patch("mind_trader.app.execution.gateway.write_execution_ledger",side_effect=lambda event,path:event):
                g=ExecutionGateway.__new__(ExecutionGateway)
                g.ftmo=Mock()
                g.ftmo.validate.return_value=(True,"OK")
                g.ftmo_config_valid={"valid":True}
                g.ftmo_ruleset={}
                g.risk=Mock()
                g.risk.validate.return_value=(True,"OK")
                g.paper=Mock()
                g.paper.pre_trade_check.return_value={"allowed":True,"decision":"OK"}
                g.adv=Mock()
                g.adv.review_trade.return_value={"adversarial_passed":True,"decision":"OK"}
                g.ledger_path="unused"
                g.paper_broker_ledger_path="unused"
                result=g.submit_order("PAPER",{"symbol":"GER40","strategy_id":"test","entry":100,"stop":99,"target":102,"risk_amount":1},{"regime":"TREND"},{})
                accepted=bool(broker and broker.get("fill",{}).get("filled"))
                self.assertEqual(result["decision"],"ACCEPT_SIMULATED_ORDER" if accepted else "REJECT_ORDER")
                self.assertEqual(result["real_broker_routing"],"DISABLED")
