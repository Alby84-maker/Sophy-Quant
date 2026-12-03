import unittest
from engine import RiskGate,signal_from_bars
import pandas as pd
class EngineTests(unittest.TestCase):
    def test_risk_rejects_oversized_contract(self):
        self.assertFalse(RiskGate().allow_option_buy(100,20)[0])
    def test_halted(self):
        self.assertFalse(RiskGate(halted=True).allow_option_buy(1,1)[0])
    def test_insufficient_bars(self):
        self.assertIsNone(signal_from_bars(pd.DataFrame({'open':[1],'high':[2],'low':[1],'close':[2]}),'NIFTY'))
    def test_small_paper_order(self):
        self.assertTrue(RiskGate().allow_option_buy(1,20)[0])
if __name__=='__main__': unittest.main()
