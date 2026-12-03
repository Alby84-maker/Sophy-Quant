"""Deterministic synthetic fixtures, never actual market history."""
import numpy as np
import pandas as pd
from pathlib import Path

def generate(name='SENSEX', seed=42):
    rng=np.random.default_rng(seed)
    idx=pd.DatetimeIndex([t for d in pd.bdate_range('2026-09-01',periods=12) for t in pd.date_range(d.strftime('%Y-%m-%d')+' 09:15',periods=125,freq='3min',tz='Asia/Kolkata')])
    n=len(idx); base=73000 if name=='SENSEX' else 24000
    moves=rng.normal(0,base*.00035,n)+np.sin(np.arange(n)/25)*base*.00012
    close=base+np.cumsum(moves); op=np.r_[base,close[:-1]]; spread=rng.uniform(1,base*.0002,n)
    return pd.DataFrame(dict(open=op,high=np.maximum(op,close)+spread,low=np.minimum(op,close)-spread,close=close,volume=np.zeros(n)),index=idx.rename('time'))

if __name__=='__main__':
    Path('demo_data').mkdir(exist_ok=True)
    for name in ['SENSEX','NIFTY']: generate(name).to_csv(f'demo_data/{name.lower()}_SYNTHETIC.csv')
