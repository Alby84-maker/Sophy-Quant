import argparse, json, os, time
from pathlib import Path
from datetime import datetime
import pandas as pd
import requests
from dotenv import load_dotenv
from engine import signal_from_bars, RiskGate
from ai_observer import observe, save_observation, train_model

load_dotenv()
KEYS={'SENSEX':os.getenv('SENSEX_KEY','BSE_INDEX|SENSEX'), 'NIFTY':os.getenv('NIFTY_KEY','NSE_INDEX|Nifty 50')}
LOG=Path('logs/signals.jsonl')

def fetch_intraday(key, token):
    from urllib.parse import quote
    url=f'https://api.upstox.com/v3/historical-candle/intraday/{quote(key,safe="")}/minutes/1'
    r=requests.get(url, headers={'Authorization':f'Bearer {token}', 'Accept':'application/json'}, timeout=12)
    r.raise_for_status()
    payload=r.json()
    candles=payload.get('data',{}).get('candles',[])
    if not candles: return pd.DataFrame()
    df=pd.DataFrame(candles).iloc[:,:6]
    df.columns=['time','open','high','low','close','volume']
    df['time']=pd.to_datetime(df.time,utc=True).dt.tz_convert('Asia/Kolkata')
    df=df.drop_duplicates('time').set_index('time').sort_index()
    return df

def complete_three_minute(df):
    if df.empty: return df
    agg=df.resample('3min',origin='start_day',label='left',closed='left').agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'}).dropna()
    # Drop the currently forming 3m bucket, using wall clock in exchange timezone.
    now=pd.Timestamp.now(tz='Asia/Kolkata')
    counts=df.close.resample('3min',origin='start_day').count()
    return agg[(agg.index + pd.Timedelta(minutes=3) <= now) & (counts.reindex(agg.index)==3)]

def emit(s):
    LOG.parent.mkdir(exist_ok=True)
    data=s.__dict__
    with LOG.open('a') as f: f.write(json.dumps(data)+'\n')
    print('SIGNAL',json.dumps(data))

def demo():
    import numpy as np
    rng=np.random.default_rng(9)
    n=45
    c=73000+np.cumsum(rng.normal(4,3,n))
    c[-1]=max(c[-21:-1])+30
    o=pd.Series(c).shift(1).fillna(c[0]).to_numpy()
    df=pd.DataFrame({'open':o,'high':np.maximum(o,c)+2,'low':np.minimum(o,c)-2,'close':c,'volume':[100]*44+[300]},index=pd.date_range('2026-10-15 09:15',periods=n,freq='3min',tz='Asia/Kolkata'))
    s=signal_from_bars(df,'SENSEX')
    print('DEMO (synthetic data, not a real market signal):',s)
    gate=RiskGate(capital=float(os.getenv('PAPER_CAPITAL','5000')))
    print('Risk check for sample 1-lot option premium ₹100 x 20:',gate.allow_option_buy(100,20))


def live_data():
    token=os.getenv('UPSTOX_ACCESS_TOKEN')
    if not token: raise SystemExit('Set UPSTOX_ACCESS_TOKEN in .env (do not share it).')
    seen=set()
    observed=set()
    model=None
    model_path=os.getenv("AI_MODEL_PATH")
    if model_path:
        import joblib
        model=joblib.load(model_path)  # Load only models you trained locally; joblib files can execute code.
    print('READ-ONLY MARKET DATA. No broker orders will be placed.')
    while True:
        for name,key in KEYS.items():
            try:
                bars=complete_three_minute(fetch_intraday(key,token))
                if len(bars) and (name,str(bars.index[-1])) not in observed:
                    observed.add((name,str(bars.index[-1])))
                    state=observe(bars,name,model)
                    save_observation(state)
                    print("AI OBSERVER",json.dumps(state))
                sig=signal_from_bars(bars,name)
                if sig and (sig.index,sig.timestamp,sig.direction) not in seen:
                    seen.add((sig.index,sig.timestamp,sig.direction))
                    emit(sig)
                elif len(bars):
                    print(datetime.now().isoformat(timespec='seconds'),name,'latest completed close',bars.close.iloc[-1], 'NO NEW SIGNAL')
            except Exception as exc:
                print('DATA ERROR; NO TRADING:',name,str(exc))
        time.sleep(max(10,int(os.getenv('POLL_SECONDS','15'))))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--demo',action='store_true')
    group.add_argument('--live-data',action='store_true')
    group.add_argument('--train-ai',metavar='CSV',help='Train offline on historical OHLCV CSV; never places orders')
    args=p.parse_args()
    if args.demo: demo()
    elif args.live_data: live_data()
    else:
        import joblib
        df=pd.read_csv(args.train_ai,parse_dates=['time']).set_index('time').sort_index()
        model,metrics=train_model(df)
        Path('models').mkdir(exist_ok=True)
        joblib.dump(model,'models/market_model.joblib')
        print(json.dumps(metrics,indent=2))
        print('Saved models/market_model.joblib; set AI_MODEL_PATH=models/market_model.joblib to use read-only inference')
