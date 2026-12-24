"""Regression tests for finite P2614 research equity. No broker access."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "app/runtime/p2614_real_fill_replay/montecarlo.py"
spec = importlib.util.spec_from_file_location("p2614_montecarlo", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
simulate = module.monte_carlo_from_trades


class MonteCarloFiniteTests(unittest.TestCase):
    def test_repeatable(self):
        args = dict(trades=[{"r": -1}, {"r": 2}], runs=20)
        self.assertEqual(simulate(**args), simulate(**args))

    def test_positive_overflow_rejected(self):
        with self.assertRaisesRegex(ValueError, "NONFINITE_MONTE_CARLO_EQUITY"):
            simulate([{"r": 1e308}], risk_pct=0.5, runs=3)

    def test_negative_overflow_rejected_before_floor(self):
        with self.assertRaisesRegex(ValueError, "NONFINITE_MONTE_CARLO_EQUITY"):
            simulate([{"r": -1e308}], initial_capital=1e308, risk_pct=1, runs=1)

    def test_unrepresentable_input_rejected(self):
        with self.assertRaisesRegex(ValueError, "INVALID_MONTE_CARLO_TRADE"):
            simulate([{"r": 10**1000}], runs=1)

    def test_nonfinite_capital_rejected(self):
        with self.assertRaisesRegex(ValueError, "INVALID_MONTE_CARLO_INPUT"):
            simulate([{"r": 1}], initial_capital=float("inf"), runs=1)

    def test_boolean_trade_rejected(self):
        with self.assertRaisesRegex(ValueError, "INVALID_MONTE_CARLO_TRADE"):
            simulate([{"r": True}], runs=1)

    def test_empty_preserves_contract(self):
        self.assertEqual(simulate([], runs=1)["runs"], 0)


if __name__ == "__main__":
    unittest.main()
