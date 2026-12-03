import tempfile, unittest
from pathlib import Path
import pandas as pd
from live_paper import Ledger,enter,exit_position,valid_quote
class TestPaper(unittest.TestCase):
 def test_persistence_and_duplicate(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'state.db'; l=Ledger(path,100000); now=pd.Timestamp('2026-12-03 10:00',tz='Asia/Kolkata'); args=(now,'NIFTY','bar','key',9.95,10,10,100,120)
   self.assertEqual(l.update(lambda s:enter(s,*args)),'BUY_PAPER'); l.close(); l=Ledger(path); self.assertEqual(l.state()['cash'],99880); self.assertEqual(l.update(lambda s:exit_position(s,12,'target')),'SELL_PAPER'); self.assertEqual(l.state()['cash'],99980); self.assertEqual(l.update(lambda s:enter(s,*args)),'SKIP'); l.close()
 def test_risk(self):
  with tempfile.TemporaryDirectory() as d:
   l=Ledger(Path(d)/'state.db'); now=pd.Timestamp('2026-12-03 10:00',tz='Asia/Kolkata'); self.assertEqual(l.update(lambda s:enter(s,now,'NIFTY','bar','key',9.95,10,10,100,120)),'REJECT'); l.close()
 def test_quote(self):
  self.assertFalse(valid_quote(float('nan'),10)); self.assertFalse(valid_quote(8,10)); self.assertTrue(valid_quote(9.95,10))
