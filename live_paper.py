"""Read-only Upstox polling and persistent, conservative paper execution. No order API."""
import os, time, json, sqlite3, math
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
import requests
import pandas as pd
from dotenv import load_dotenv
from engine import signal_from_bars
from ai_observer import observe
from history_pipeline import COLUMNS
ROOT=Path(__file__).resolve().parent
class Feed:
    def __init__(self, token):
        self.session=requests.Session(); self.session.headers.update({'Authorization':'Bearer '+token,'Accept':'application/json'})
    def get(self,path,params=None):
        r=self.session.get('https://api.upstox.com'+path,params=params,timeout=15); r.raise_for_status(); p=r.json()
        if p.get('status')!='success': raise ValueError('Broker request unsuccessful')
        return p['data']
    def bars(self,key,now):
        rows=self.get('/v3/historical-candle/intraday/'+quote(key,safe='')+'/minutes/3')['candles']
        x=pd.DataFrame(rows,columns=COLUMNS); x['time']=pd.to_datetime(x.time,utc=True).dt.tz_convert('Asia/Kolkata'); x=x.set_index('time').sort_index(); x=x[~x.index.duplicated(keep='last')]; return x[x.index+pd.Timedelta(minutes=3)<=now]
    def chain(self,key,expiry): return self.get('/v2/option/chain',{'instrument_key':key,'expiry_date':expiry})
    def contracts(self,key,expiry): return self.get('/v2/option/contract',{'instrument_key':key,'expiry_date':expiry})
    def quotes(self,key): return self.get('/v2/market-quote/quotes',{'instrument_key':key})

def valid_quote(bid,ask): return all(math.isfinite(x) and x>0 for x in (bid,ask)) and ask>=bid and (ask-bid)/ask<=.02
class Ledger:
    def __init__(self,path,capital=5000):
        self.c=sqlite3.connect(path,timeout=10); self.c.execute('PRAGMA journal_mode=WAL'); self.c.execute('CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT)'); self.c.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, time TEXT, event TEXT, body TEXT)'); self.c.execute('INSERT OR IGNORE INTO state VALUES(1,?)',(json.dumps(dict(cash=capital,position=None,day=None,day_start=capital,count=0,last={},halted=False)),)); self.c.commit()
    def state(self): return json.loads(self.c.execute('SELECT body FROM state WHERE id=1').fetchone()[0])
    def update(self,fn):
        self.c.execute('BEGIN IMMEDIATE')
        try:
            s=self.state(); event,details=fn(s); self.c.execute('UPDATE state SET body=? WHERE id=1',(json.dumps(s),)); self.c.execute('INSERT INTO events(time,event,body) VALUES(?,?,?)',(datetime.now(timezone.utc).isoformat(),event,json.dumps(details))); self.c.commit(); return event
        except BaseException: self.c.rollback(); raise
    def snapshot(self): return dict(state=self.state(),events=[dict(time=t,event=e,details=json.loads(b)) for t,e,b in self.c.execute('SELECT time,event,body FROM events ORDER BY id DESC LIMIT 20')])
    def close(self): self.c.close()

def enter(s,now,name,bar,key,bid,ask,lot,stop,target,fee=20):
    day=str(now.date()); cost=ask*lot+2*fee
    if s['day']!=day:
        if s['position']: return 'REJECT',{'reason':'unresolved prior session'}
        s.update(day=day,day_start=s['cash'],count=0)
    if s['last'].get(name)==bar: return 'SKIP',{'reason':'duplicate bar'}
    s['last'][name]=bar
    if s['halted'] or s['position'] or s['count']>=2 or not valid_quote(bid,ask) or lot<1 or cost>min(s['cash'],s['cash']*.005,s['cash']-s['day_start']*.99): return 'REJECT',{'reason':'risk or liquidity gate','cost':cost}
    s['cash']-=ask*lot+fee; s['count']+=1; s['position']=dict(key=key,name=name,buy=ask,lot=lot,stop=stop,target=target,entry=now.isoformat()); return 'BUY_PAPER',s['position']

def exit_position(s,bid,reason,fee=20):
    p=s['position']
    if not p or not math.isfinite(bid) or bid<=0: return 'UNRESOLVED',{'reason':'missing executable bid'}
    pnl=(bid-p['buy'])*p['lot']-2*fee; s['cash']+=bid*p['lot']-fee; s['position']=None; return 'SELL_PAPER',dict(pnl=pnl,reason=reason,**p)

def main():
    load_dotenv(ROOT/'.env'); token=os.getenv('UPSTOX_ACCESS_TOKEN');
    if not token: raise SystemExit('Configure UPSTOX_ACCESS_TOKEN locally first.')
    feed=Feed(token); ledger=Ledger(ROOT/'live_paper.sqlite3'); keys={'SENSEX':os.getenv('SENSEX_KEY','BSE_INDEX|SENSEX'),'NIFTY':os.getenv('NIFTY_KEY','NSE_INDEX|Nifty 50')}
    # Live entries intentionally disabled until a genuine-data model and execution policy are validated.
    try:
        while True:
            now=pd.Timestamp.now(tz='Asia/Kolkata')
            if now.weekday()<5 and (9,15)<=(now.hour,now.minute)<(15,30):
                for name,key in keys.items():
                    try:
                        bars=feed.bars(key,now); observation=observe(bars,name); observation['entry_enabled']=False; observation['reason']='No validated live execution model'; ledger.update(lambda s:('OBSERVATION',observation))
                    except (requests.RequestException,ValueError,KeyError,TypeError): ledger.update(lambda s:('FEED_ERROR',{'index':name,'reason':'Broker data unavailable or malformed'}))
            time.sleep(30)
    finally: ledger.close()
if __name__=='__main__': main()
