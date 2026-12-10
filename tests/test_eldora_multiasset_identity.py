import importlib.util,pathlib,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
mods=[]
for n in (2377,2380):
    p=next(ROOT.glob(f"app/runtime/p{n}_*.py")); spec=importlib.util.spec_from_file_location(f"p{n}",p); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); mods.append(m)
a,b=mods
class MultiAssetIdentity(unittest.TestCase):
    def test_exact_symbol_dataset_selection_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            for symbol in ("GER40","EURUSD","GER40x"): (root/f"MT5_{symbol}_H1_raw.csv").touch()
            for motor in mods:
                self.assertEqual(motor.dataset_for_tf(root,"H1","GER40").name,"MT5_GER40_H1_raw.csv")
                self.assertEqual(motor.dataset_for_tf(root,"H1","EURUSD").name,"MT5_EURUSD_H1_raw.csv")
                with self.assertRaises(ValueError): motor.dataset_for_tf(root,"H4","GER40")
            (root/"dup").mkdir(); (root/"dup/MT5_GER40_H1_raw.csv").touch()
            for motor in mods:
                with self.assertRaises(ValueError): motor.dataset_for_tf(root,"H1","GER40")
    def test_invalid_identity_rejected(self):
        for motor in mods:
            for symbol in ("../GER40","GER40/abc","GER40\\abc","GER40 cash",""):
                with self.assertRaises(ValueError): motor.identity({"symbol":symbol,"timeframe":"H1"})
    def test_p2377_context_identity_separated(self):
        x={"symbol":"GER40","timeframe":"H1","time":"t","event_index":1,"event_type":"SWEEP"}
        self.assertEqual(len(a.build_context_lookup([x,dict(x,symbol="EURUSD")])),2)
        with self.assertRaises(ValueError): a.build_context_lookup([x,x])
    def test_p2380_aggregate_separated_by_symbol(self):
        x={"symbol":"GER40","timeframe":"H1","family":"A","realized_r":1,"feedback_status":"EVALUATED"}
        y=dict(x,symbol="EURUSD",realized_r=-1)
        self.assertEqual(len(b.aggregate([x,y],["family"])),2)
    def test_timestamp_anchor_is_exact(self):
        candles=[{"time":str(i)} for i in range(100)]
        signal={"symbol":"EURUSD","timeframe":"H1","time":"30"}
        self.assertEqual(b.index_for_signal(signal,candles),30)
        with self.assertRaises(ValueError): b.index_for_signal(dict(signal,time="missing"),candles)
if __name__=="__main__": unittest.main()
