import unittest
from unittest.mock import patch
from app.runtime import p2353_signal_precheck_institutional_score as engine

class TestPostLossVeto(unittest.TestCase):
    def evaluate(self, status, regime=True, early="EARLY_ENTRY_APPROVED", payoff=3, other=True):
        with patch.object(engine, "approve_strategy_for_regime", return_value={"approved": regime}), patch.object(engine, "detect_early_move", return_value={"decision": early}), patch.object(engine, "post_loss_gate", return_value={"status": status}) as gate:
            result = engine.institutional_signal_score(
                {"symbol":"EURUSD","side":"BUY","expected_payoff":payoff},
                {"last_loss":True,"correlation_ok":other,"governance_ok":other})
            gate.assert_called_once()
            return result

    def test_veto_at_maximum_remaining_score(self):
        result = self.evaluate("BLOCKED")
        self.assertEqual(result["institutional_score"],80)
        self.assertEqual(result["decision"],"BLOCK")
        self.assertEqual(result["lot_multiplier"],0.0)

    def test_veto_at_low_score(self):
        result = self.evaluate("BLOCKED",False,"BLOCK",0,False)
        self.assertEqual(result["decision"],"BLOCK")
        self.assertEqual(result["lot_multiplier"],0.0)

    def test_unknown_status_fails_closed(self):
        result = self.evaluate("UNKNOWN")
        self.assertEqual(result["decision"],"BLOCK")
        self.assertEqual(result["lot_multiplier"],0.0)

    def test_approved_preserves_priority(self):
        result = self.evaluate("APPROVED")
        self.assertEqual(result["institutional_score"],100)
        self.assertEqual(result["decision"],"PRIORITY")
        self.assertEqual(result["lot_multiplier"],1.5)

    def test_approved_preserves_low_score_block(self):
        result = self.evaluate("APPROVED",False,"BLOCK",0,False)
        self.assertEqual(result["decision"],"BLOCK")

    def test_paper_only_preserved(self):
        for status in ("APPROVED","BLOCKED"):
            result = self.evaluate(status)
            self.assertEqual(result["mode"],"PAPER_ONLY")
            self.assertEqual(result["real_orders"],"FORBIDDEN")
            self.assertEqual(result["ftmo_real"],"FORBIDDEN")

if __name__ == "__main__":
    unittest.main()
