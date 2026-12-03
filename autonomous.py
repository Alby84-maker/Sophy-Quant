"""Chronological, paper-only multi-index option agent. No broker order endpoint."""
import argparse, json, math
from pathlib import Path
import pandas as pd
from simulate import load_bars
from options_replay import load_contracts
from ai_observer import train_model, observe
from engine import signal_from_bars


def run(bars, contracts, capital=5000., risk=.005, daily=.01, limit=2, fee=20., slip=.002, ai=True, confidence=.55, synthetic=False):
    if not (capital>0 and 0<risk<=daily<1 and limit>=1 and fee>=0 and 0<=slip<1 and .5<=confidence<=1): raise ValueError('Invalid risk settings')
    models={}; metrics={}; starts={}; book=[]; events=[]; trades=[]
    for name,x in bars.items():
        starts[name]=x.index[int(len(x)*.7)]
        if ai:
            try:
                m,report=train_model(x.loc[x.index<starts[name]])
                metrics[name]=report
                if report['accuracy']>report['majority_baseline']: models[name]=m
            except ValueError as e: metrics[name]={'error':str(e)}
    for _,c in contracts.iterrows():
        if c.underlying in bars:
            if not math.isfinite(float(c.lot_size)) or int(c.lot_size)!=float(c.lot_size) or int(c.lot_size)<1: raise ValueError('Invalid lot size')
            book.append((c,load_bars(c.csv_path)))
    clock=sorted(set().union(*(set(x.index[x.index>=starts[n]]) for n,x in bars.items())))
    cash=capital; position=None; pending=None; day=None; day_start=capital; count=0; halted=False
    def log(t,event,**kw): events.append(dict(time=str(t),event=event,**kw))
    for t in clock:
        if day!=t.date():
            day=t.date(); day_start=cash; count=0
            if position: halted=True; log(t,'HALT',reason='Unresolved position across sessions')
            pending=None
        if position is None and pending is not None:
            n,s,when=pending; pending=None
            if t==when+pd.Timedelta(minutes=3) and t in bars[n].index and not halted:
                x=bars[n].loc[t]; candidates=[]
                for c,opt in book:
                    if c.underlying!=n or c['type']!=s.direction or pd.Timestamp(c.expiry).date()<t.date(): continue
                    # Select using signal-time known strike distance and previous completed premium, not future quotes.
                    if when not in opt.index or t not in opt.index: continue
                    candidates.append((abs(float(c.strike)-s.trigger),str(c.instrument_key),c,opt))
                if candidates:
                    _,_,c,opt=min(candidates,key=lambda z:z[:2]); lot=int(c.lot_size); buy=float(opt.loc[t,'open'])*(1+slip); cost=buy*lot+2*fee
                    side=1 if s.direction=='CE' else -1; distance=side*(float(x.open)-s.stop)
                    remaining=daily*day_start+cash-day_start
                    if distance>0 and cost<=min(cash,cash*risk,remaining) and count<limit:
                        position=dict(n=n,c=c,opt=opt,entry=t,buy=buy,lot=lot,stop=s.stop,target=float(x.open)+side*2*distance,side=side,held=0); count+=1
                        log(t,'BUY_PAPER',contract=str(c.symbol),premium=buy,lot=lot,max_loss=cost)
                    else: log(t,'REJECT',reason='Risk budget or invalid entry')
                else: log(t,'REJECT',reason='No aligned option contract')
        if position:
            p=position; n=p['n']; opt=p['opt']; side=p['side']
            if t in bars[n].index and t>=p['entry']:
                if t not in opt.index:
                    halted=True; log(t,'HALT',reason='Missing option bar; position unresolved')
                else:
                    b=bars[n].loc[t]; p['held']+=1
                    stop=b.low<=p['stop'] if side==1 else b.high>=p['stop']; target=b.high>=p['target'] if side==1 else b.low<=p['target']
                    reason='STOP' if stop else 'TARGET' if target else 'TIME' if p['held']>=15 else 'SESSION_END' if (t.hour,t.minute)>=(15,24) else None
                    if reason:
                        # OHLC approximation: adverse low on stop; close otherwise. No guaranteed fill.
                        sell=float(opt.loc[t,'low' if stop else 'close'])*(1-slip); pnl=(sell-p['buy'])*p['lot']-2*fee; cash+=pnl
                        trade=dict(contract=str(p['c'].symbol),entry=str(p['entry']),exit=str(t),buy=p['buy'],sell=sell,net_pnl=pnl,reason=reason,cash=cash); trades.append(trade); log(t,'SELL_PAPER',**trade); position=None
        if halted or position or pending or count>=limit or cash<=day_start*(1-daily) or (t.hour,t.minute)>=(15,21): continue
        for n,x in sorted(bars.items()):
            if t not in x.index or t<starts[n]: continue
            history=x.loc[:t]; s=signal_from_bars(history,n)
            if not s: continue
            if ai:
                if n not in models: log(t,'ABSTAIN',index=n,reason='Model failed baseline gate'); continue
                probs=observe(history,n,models[n]).get('model_probabilities',{}); prob=probs.get('UP' if s.direction=='CE' else 'DOWN',0)
                if prob<confidence: log(t,'ABSTAIN',index=n,reason='Low confidence',probability=prob); continue
            pending=(n,s,t); log(t,'SIGNAL',index=n,direction=s.direction); break
    return trades,events,dict(mode='SYNTHETIC_TEST' if synthetic else 'USER_SUPPLIED_HISTORICAL_PAPER',starting_cash=capital,realized_cash=cash,closed_trades=len(trades),open_position=position is not None,halted=halted,model_metrics=metrics,warning='OHLC fills are estimates; no live execution, provenance or profitability verified. Open position is not included in realized cash.')


def main():
    p=argparse.ArgumentParser(); p.add_argument('--sensex'); p.add_argument('--nifty'); p.add_argument('--contracts',required=True); p.add_argument('--capital',type=float,default=5000); p.add_argument('--risk',type=float,default=.005); p.add_argument('--rules-only',action='store_true'); p.add_argument('--synthetic',action='store_true'); p.add_argument('--out',default='agent_results'); a=p.parse_args()
    bars={n:load_bars(v) for n,v in [('SENSEX',a.sensex),('NIFTY',a.nifty)] if v};
    if not bars: p.error('Provide index CSV')
    trades,events,report=run(bars,load_contracts(a.contracts),capital=a.capital,risk=a.risk,ai=not a.rules_only,synthetic=a.synthetic)
    out=Path(a.out); out.mkdir(exist_ok=True,parents=True); pd.DataFrame(trades).to_csv(out/'trades.csv',index=False); (out/'events.jsonl').write_text('\n'.join(map(json.dumps,events))); (out/'report.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
