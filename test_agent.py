import unittest, tempfile
from pathlib import Path
import pandas as pd
from autonomous import run
from simulate import load_bars

class AgentTests(unittest.TestCase):
    def test_no_contract_no_trade(self):
        x=load_bars('demo_data/sensex_SYNTHETIC.csv'); c=pd.DataFrame(columns=['underlying','csv_path'])
        trades,events,r=run({'SENSEX':x},c,ai=False,synthetic=True)
        self.assertFalse(trades); self.assertEqual(r['realized_cash'],5000); self.assertTrue(any(e['event']=='REJECT' for e in events))
    def test_ai_abstains(self):
        x=load_bars('demo_data/sensex_SYNTHETIC.csv'); c=pd.DataFrame(columns=['underlying','csv_path'])
        trades,events,r=run({'SENSEX':x},c,synthetic=True)
        self.assertFalse(trades); self.assertTrue(any(e['event']=='ABSTAIN' for e in events))
    def test_execution_and_budget(self):
        x=load_bars('demo_data/sensex_SYNTHETIC.csv')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'option.csv'; opt=x.copy(); opt[['open','high','low','close']]=1.; opt.to_csv(p)
            c=pd.DataFrame([dict(underlying='SENSEX',csv_path=str(p),type=s,expiry='2027-01-01',strike=73000,lot_size=1,instrument_key=s,symbol=s) for s in ['CE','PE']])
            t,e,r=run({'SENSEX':x},c,ai=False,synthetic=True); self.assertFalse(t)
            t,e,r=run({'SENSEX':x},c,ai=False,synthetic=True,capital=100000); self.assertTrue(t); self.assertFalse(r['open_position']); self.assertAlmostEqual(r['realized_cash'],100000+sum(z['net_pnl'] for z in t))
if __name__=='__main__': unittest.main()
