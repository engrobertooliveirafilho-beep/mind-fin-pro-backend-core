import csv, io, unittest
from decimal import Decimal
from pathlib import Path
from mind_trader.app.backtest.financial_scenario import mt5_reference_profit
from mind_trader.app.backtest.causal_financial_authority import sealed_bytes
import json
from datetime import datetime, timezone

class ReferenceProfit(unittest.TestCase):
    def test_full_reference(self):
        root=Path(__file__).resolve().parents[2]/"reports/evidence/FTMO_MONETARY_20261130"
        grid=json.loads(sealed_bytes(root/"FTMO_REFERENCE_GRID.json","b9d525cedd0b31268460adbccf2310c36ad0ac468b4629123ef14404a075bc6a"))
        specs={x["symbol"]:x["spec"] for x in grid["rows"]}
        raw=sealed_bytes(root/"FTMO_MQL5_RATES.csv","424ea1dbe70f1fc74e386d707581d8db865fb9b7161c30f1529c722461421071")
        rows=list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
        self.assertEqual(len(rows),1044)
        for r in rows:
            s=specs[r["symbol"]]
            epoch=int(datetime.strptime(r["server_time"], "%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
            quote_epoch=int(r["fx_before_msc"])//1000
            q=dict(pair=r["fx_pair"],bid=r["fx_before_bid"],ask=r["fx_before_ask"],epoch=quote_epoch) if r["fx_pair"] else None
            with self.subTest(symbol=r["symbol"],side=r["side"],volume=r["volume"],exit=r["exit"]):
                actual=mt5_reference_profit(mode=s["trade_calc_mode"],symbol=r["symbol"],side=r["side"].removeprefix("ORDER_TYPE_"),lots=r["volume"],contract_size=s["trade_contract_size"],entry=r["entry"],exit=r["exit"],currency=s["currency_profit"],quote=q,epoch=epoch)
                self.assertLessEqual(abs(actual-Decimal(r["profit"])),Decimal("0.005001"))
