import unittest, io
from demo_data import generate
from simulate import load_bars,replay
from main import complete_three_minute
import pandas as pd
class UpgradeTests(unittest.TestCase):
    def test_replay(self):
        b=load_bars(io.StringIO(generate().to_csv()))
        for ai in [False,True]:
            trades,report=replay(b,'SENSEX',ai=ai)
            for t in trades:
                self.assertEqual(pd.Timestamp(t['entry_time'])-pd.Timestamp(t['signal_time']),pd.Timedelta(minutes=3))
                self.assertEqual(pd.Timestamp(t['entry_time']).date(),pd.Timestamp(t['exit_time']).date())
            self.assertEqual(report['trades'],len(trades))
    def test_bad_prices(self):
        b=generate().iloc[:10].copy();b.iloc[0,b.columns.get_loc('high')]=1
        with self.assertRaises(ValueError):load_bars(io.StringIO(b.to_csv()))
    def test_incomplete_bucket(self):
        b=generate().iloc[:2].copy();self.assertTrue(complete_three_minute(b).empty)
