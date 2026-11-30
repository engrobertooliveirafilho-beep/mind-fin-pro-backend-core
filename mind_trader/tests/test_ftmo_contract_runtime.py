import unittest
from unittest.mock import patch
from pathlib import Path
from mind_trader.app.backtest.financial_scenario import scheduled_rollovers, bind_contract_providers
from mind_trader.app.backtest.market_core import backtest_sma_cross

ROOT = Path(__file__).resolve().parents[2] / "reports/evidence/FTMO_MONETARY_20261130"
META = ROOT / "FTMO_CONTRACT_METADATA.json"
RATES = ROOT / "FTMO_MQL5_RATES.csv"

def config():
    return dict(leverage=100, margin_rate=1, margin_fx=lambda a,c,t:a,
                swap_fx=lambda a,c,t:a, ftmo_rates_path=RATES)

class ContractIntegration(unittest.TestCase):
    def test_calendar_boundary(self):
        f=scheduled_rollovers(timezone_name="UTC",hour=22,minute=0,weekdays=[1,2,3,4,5],price_at=lambda t:1)
        self.assertEqual(list(f("2026-11-30T22:00:00Z","2026-12-02T22:00:00Z")),[(2,1),(3,1)])
    def test_rate_binding(self):
        margin,_=bind_contract_providers(META,symbol="EURUSD",lots=".01",rollover_events=lambda a,b:[],**config())
        self.assertEqual(margin(1.1,"2026-11-30T00:00:00Z"),10)
    def test_rate_mismatch(self):
        c=config(); c["margin_rate"]=2
        with self.assertRaisesRegex(ValueError,"FTMO_RATE_MISMATCH"):
            bind_contract_providers(META,symbol="EURUSD",lots=".01",rollover_events=lambda a,b:[],**c)
    def test_backtest_binding(self):
        c=config()
        c["calendar"]=dict(timezone_name="UTC",hour=22,minute=0,weekdays=[1,2,3,4,5],price_at=lambda t:1)
        prices=[1]*5+[2]*5+[1]*8
        bars=[dict(ts=f"2026-11-30T{i:02d}:00:00Z",open=p,high=p,low=p,close=p,volume=1) for i,p in enumerate(prices)]
        with patch("mind_trader.app.backtest.market_core.load_ohlcv",return_value=bars):
            report=backtest_sma_cross("EURUSD","H1",fast=2,slow=3,ftmo_metadata_path=META,ftmo_volume_lots=.01,ftmo_commission_per_side=0,ftmo_provider_config=c)
        self.assertTrue(report["financial_reconciliation"]["margin_events"])
        self.assertEqual(report["financial_reconciliation"]["margin_events"][0]["required"],10)
        self.assertFalse(report["promotion_allowed"])
    def test_fx_required(self):
        with self.assertRaisesRegex(ValueError,"FTMO_CAUSAL_FX_REQUIRED"):
            backtest_sma_cross("EURJPY","H1",ftmo_metadata_path=META,ftmo_volume_lots=.01,ftmo_commission_per_side=0)
