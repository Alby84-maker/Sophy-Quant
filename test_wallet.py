import unittest
from datetime import datetime, timedelta, timezone
from wallet import wallet_at

class WalletTests(unittest.TestCase):
    def test_topup_and_seek(self):
        a=datetime(2026,1,1,tzinfo=timezone.utc)
        trades=[dict(entry_time=a,exit_time=a+timedelta(minutes=3),direction='CE',net_underlying_points=20)]
        self.assertEqual(wallet_at(trades,a,0).rejected,1)
        self.assertEqual(wallet_at(trades,a,1000).reserved,1000)
        self.assertEqual(wallet_at(trades,a+timedelta(minutes=3),1000).equity,1020)
        self.assertEqual(wallet_at(trades,a,1000).equity,1000)

if __name__=='__main__':unittest.main()
