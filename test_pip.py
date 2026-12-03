import tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch
from pip_agent import Pip
class TestPip(unittest.TestCase):
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); a=Pip(p/'db',p); a.ask('/status'); self.assertEqual(len(Pip(p/'db',p).history()),2)
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'report.json').write_text(json.dumps({'closed_trades':3})); self.assertEqual(json.loads(Pip(p/'db',p).ask('/performance'))['closed_trades'],3)
    def test_offline(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ',{},clear=True):
            p=Path(d); self.assertIn('offline',Pip(p/'db',p).ask('trade now'))
