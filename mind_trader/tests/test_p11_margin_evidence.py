import unittest
from pathlib import Path
from mind_trader.app.p11_global_research_certification.monetary_evidence import margin_evidence

class MarginEvidence(unittest.TestCase):
    def test_reference_grid(self):
        root=Path(__file__).resolve().parents[2]
        result=margin_evidence(root/"reports/evidence/FTMO_MONETARY_20261130/FTMO_MARGIN_FX.csv")
        self.assertEqual(result["reference_math_pass"],186)
        self.assertFalse(result["promotion_allowed"])
        self.assertFalse(result["historical_authority"])
