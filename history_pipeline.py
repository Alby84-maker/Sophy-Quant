"""Download Upstox V3 historical 3-minute bars and train separate research models.
No broker orders. Never send tokens to anyone.
"""
import argparse
import os
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests
from dotenv import load_dotenv
from ai_observer import train_model

IST = 'Asia/Kolkata'
COLUMNS = ['time','open','high','low','close','volume','oi']


def download(key, start, end, token):
    if not key or '|' not in key:
        raise ValueError('Supply a verified Upstox instrument key, e.g. EXCHANGE_INDEX|index name')
    if start > end:
        raise ValueError('Start must be before end')
    rows = []
    cursor = start
    with requests.Session() as session:
        while cursor <= end:
            last = min(cursor + timedelta(days=24), end)
            url = ('https://api.upstox.com/v3/historical-candle/'
                   f'{quote(key, safe="")}/minutes/3/{last.isoformat()}/{cursor.isoformat()}')
            resp = session.get(url, headers={'Authorization': f'Bearer {token}', 'Accept':'application/json'}, timeout=30)
            if not resp.ok:
                raise RuntimeError(f'Upstox HTTP {resp.status_code}: {resp.text[:500]} (range {cursor} to {last})')
            payload = resp.json()
            if payload.get('status') != 'success':
                raise RuntimeError(f'Upstox rejected {cursor} to {last}: {str(payload)[:500]}')
            rows.extend(payload.get('data',{}).get('candles',[]))
            print(f'{cursor} to {last}: {len(payload.get("data",{}).get("candles",[]))} rows')
            cursor = last + timedelta(days=1)
            time.sleep(.25)
    if not rows:
        raise ValueError('No historical candles returned; check index key and date range')
    df = pd.DataFrame(rows)
    df = df.iloc[:,:min(len(df.columns),7)]
    df.columns = COLUMNS[:len(df.columns)]
    df['time'] = pd.to_datetime(df.time, utc=True).dt.tz_convert(IST)
    for col in ['open','high','low','close','volume']:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.drop_duplicates('time').sort_values('time')
    df = df[df.time.dt.date.between(start,end)]
    # Exclude non-session bars; no artificial interpolation over weekends or holidays.
    minutes = df.time.dt.hour * 60 + df.time.dt.minute
    df = df[(minutes >= 9*60+15) & (minutes < 15*60+30)]
    df = df.dropna(subset=['open','high','low','close'])
    df = df[(df.high >= df[['open','close','low']].max(axis=1)) & (df.low <= df[['open','close','high']].min(axis=1))]
    return df.reset_index(drop=True)


def main():
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument('--sensex-key', default=os.getenv('SENSEX_INSTRUMENT_KEY') or os.getenv('SENSEX_KEY'))
    p.add_argument('--nifty-key', default=os.getenv('NIFTY_INSTRUMENT_KEY') or os.getenv('NIFTY_KEY'))
    p.add_argument('--start', default='2026-07-15')
    p.add_argument('--end', default='2026-10-15')
    p.add_argument('--train', action='store_true')
    args = p.parse_args()
    token = os.getenv('UPSTOX_ACCESS_TOKEN')
    if not token:
        p.error('Set UPSTOX_ACCESS_TOKEN in .env locally; do not paste it in chat')
    if not args.sensex_key or not args.nifty_key:
        p.error('Supply verified --sensex-key and --nifty-key instrument keys')
    out = Path('data'); out.mkdir(exist_ok=True)
    for name,key in [('sensex',args.sensex_key),('nifty',args.nifty_key)]:
        df = download(key, date.fromisoformat(args.start),date.fromisoformat(args.end),token)
        path = out / f'{name}_3min_{args.start}_{args.end}.csv'
        df.to_csv(path,index=False)
        counts = df.groupby(df.time.dt.date).size()
        print(f'{name.upper()}: {len(df)} candles, {len(counts)} sessions, {sum(counts < 125)} sessions below 125 bars; saved {path}')
        if args.train:
            import joblib
            bars = df.set_index('time')[['open','high','low','close','volume']]
            model, metrics = train_model(bars)
            Path('models').mkdir(exist_ok=True)
            model_path = Path('models') / f'{name}_research_model.joblib'
            joblib.dump(model,model_path)
            print(f'{name.upper()} holdout: {metrics}; saved {model_path}')
    print('Historical downloads completed. Models are research-only and not connected to execution.')

if __name__ == '__main__':
    main()
