import unittest
from app.runtime.p2352_early_move_trade_management import detect_early_move, manage_trade
from app.runtime.p2366_institutional_targeting_engine import institutional_targets
from app.runtime.p2353_signal_precheck_institutional_score import institutional_signal_score
from app.runtime.p2362_full_signal_decision_pipeline import decide_signal
from unittest.mock import patch

class Safety(unittest.TestCase):
    def test_spread_required(self):
        ctx = dict(adx=30, breakout=True, atr_expansion=True, volume_impulse=True, m1_confirm=True, m5_confirm=True, h1_bias=True)
        for value in (None, False, "true", 1):
            self.assertEqual(detect_early_move(dict(ctx, spread_ok=value))["decision"], "BLOCK")
        self.assertEqual(detect_early_move(ctx)["decision"], "BLOCK")
        self.assertEqual(detect_early_move(dict(ctx, spread_ok=True))["decision"], "EARLY_ENTRY_APPROVED")

    def test_no_rebuild_loser(self):
        for r in (-2, -0.01, 0):
            self.assertNotIn("REBUILD_POSITION_SMALL_SIZE", manage_trade(dict(r_multiple=r, trend_continues=True, pullback_valid=True))["actions"])
        self.assertIn("REBUILD_POSITION_SMALL_SIZE", manage_trade(dict(r_multiple=1, trend_continues=True, pullback_valid=True))["actions"])

    def test_invalid_target_inputs(self):
        base = dict(side="BUY", entry=100, stop=99, atr=2)
        self.assertTrue(institutional_targets(base)["approved"])
        for change in (dict(side="UNKNOWN"), dict(stop=101), dict(entry=float("nan")), dict(atr=float("inf")), dict(atr=-1), dict(swing_high=90,swing_low=110)):
            self.assertFalse(institutional_targets(dict(base, **change))["approved"], change)

    def test_no_rounding_promotion(self):
        self.assertFalse(institutional_targets(dict(side="BUY",entry=100,stop=99,atr=0.999))["approved"])

    def test_governance_and_correlation_veto(self):
        signal = dict(symbol="EURUSD",side="BUY",strategy="SCALP",expected_payoff=4)
        ctx = dict(timeframe="M1",adx=30,atr=2,spread=1,spread_ok=True,breakout=True,atr_expansion=True,volume_impulse=True,m1_confirm=True,m5_confirm=True,h1_bias=True,governance_ok=True,correlation_ok=True)
        self.assertNotEqual(institutional_signal_score(signal,ctx)["decision"],"BLOCK")
        for field in ("governance_ok","correlation_ok"):
            for value in (None,False,"true",1):
                self.assertEqual(institutional_signal_score(signal,dict(ctx,**{field:value}))["decision"],"BLOCK")

    def test_payoff_cannot_be_inflated(self):
        with patch("app.runtime.p2362_full_signal_decision_pipeline.precheck_before_mt5_emit",return_value={"emit_allowed":False,"institutional_score":0}) as pre:
            decide_signal(dict(side="BUY",entry=100,stop=99,expected_payoff=999),dict(atr=1.1))
            self.assertAlmostEqual(pre.call_args.args[0]["expected_payoff"],2.2)
