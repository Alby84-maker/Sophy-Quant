"""Research-only candle replay. Underlying-point outcomes, NOT executable option P&L."""
import argparse, json
from pathlib import Path
import pandas as pd
import numpy as np
from engine import signal_from_bars
from ai_observer import train_model, observe


def load_bars(path):
    x = pd.read_csv(path)
    t = 'time' if 'time' in x else 'timestamp'
    if t not in x: raise ValueError('CSV needs time or timestamp column')
    x[t] = pd.to_datetime(x[t], utc=True).dt.tz_convert("Asia/Kolkata")
    x = x.set_index(t).sort_index()
    if x.index.has_duplicates: raise ValueError('Duplicate timestamps')
    if not {'open','high','low','close'}.issubset(x.columns): raise ValueError('Missing OHLC')
    for c in ['open','high','low','close','volume']:
        if c not in x: x[c] = 0.0
        x[c] = pd.to_numeric(x[c], errors='raise')
    if not np.isfinite(x[['open','high','low','close','volume']]).all().all() or (x[['open','high','low','close']]<=0).any().any() or (x.volume<0).any() or (x.high<x[['open','close','low']].max(axis=1)).any() or (x.low>x[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid OHLCV')
    return x


def replay(bars, name, ai=False, max_hold=15, cost_points=0.0, start_fraction=.65):
    """Signal on completed bar; enter next bar OPEN; bracket from next bar onward.
    If target and stop touch in one candle, assume STOP first (conservative).
    One position at a time; no overnight holds. Results in underlying points only.
    """
    if len(bars)<300: raise ValueError('Need at least 300 candles')
    start = max(50, int(len(bars)*start_fraction))
    model, metrics = None, None
    if ai:
        model, metrics = train_model(bars.iloc[:start], min_rows=250)
    trades=[]; i=start
    while i < len(bars)-1:
        signal = signal_from_bars(bars.iloc[:i+1], name)
        if signal is None:
            i+=1; continue
        if model is not None:
            obs=observe(bars.iloc[:i+1],name,model)
            probs=obs.get('model_probabilities',{})
            side='UP' if signal.direction=='CE' else 'DOWN'
            if probs.get(side,0)<.45:
                i+=1; continue
        side=1 if signal.direction=='CE' else -1
        entry_i=i+1
        if bars.index[entry_i]-bars.index[i] != pd.Timedelta(minutes=3):
            i+=1; continue
        entry=float(bars.open.iloc[entry_i])
        stop=float(signal.stop)
        risk=side*(entry-stop)
        if risk<=0 or risk>entry*.015:
            i+=1; continue
        target=entry+side*2*risk
        day=bars.index[entry_i].date()
        last=entry_i
        for j in range(entry_i,min(len(bars),entry_i+max_hold)):
            if bars.index[j].date()!=day: break
            last=j
            bar=bars.iloc[j]
            stop_hit=(bar.low<=stop) if side==1 else (bar.high>=stop)
            target_hit=(bar.high>=target) if side==1 else (bar.low<=target)
            if stop_hit:
                # Adverse gaps at entry/open fill worse than stop
                exit_price=min(stop,float(bar.open)) if side==1 else max(stop,float(bar.open))
                reason='STOP'; break
            if target_hit:
                exit_price=target; reason='TARGET'; break
        else:
            j=last
            exit_price=float(bars.close.iloc[j]); reason='TIME'
        if 'reason' not in locals():
            exit_price=float(bars.close.iloc[last]); reason='SESSION_END'
        points=side*(exit_price-entry)-cost_points
        trades.append(dict(index=name,signal_time=str(bars.index[i]),entry_time=str(bars.index[entry_i]),exit_time=str(bars.index[last]),direction=signal.direction,entry=round(entry,2),stop=round(stop,2),target=round(target,2),exit=round(exit_price,2),exit_reason=reason,net_underlying_points=round(points,2),r_multiple=round(points/risk,3)))
        del reason
        i=last+1
    total=sum(t['net_underlying_points'] for t in trades)
    return trades,dict(index=name,mode='AI_GATED' if ai else 'RULES_ONLY',candles=len(bars),test_candles=len(bars)-start,trades=len(trades),wins=sum(t['net_underlying_points']>0 for t in trades),win_rate=round(sum(t['net_underlying_points']>0 for t in trades)/len(trades),4) if trades else None,net_underlying_points=round(total,2),mean_r=round(sum(t['r_multiple'] for t in trades)/len(trades),3) if trades else None,model_training_metrics=metrics,warning='Underlying-point research simulation only. NOT option premium returns. No spreads, IV, theta, exchange fees, taxes or realistic option fills. AI holdout metrics are not trading validation.' )


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--sensex',help='SENSEX 3-minute OHLCV CSV')
    p.add_argument('--nifty',help='NIFTY 3-minute OHLCV CSV')
    p.add_argument('--ai',action='store_true',help='Train on early history, gate signals on later unseen history')
    p.add_argument('--cost-points',type=float,default=0,help='Roundtrip underlying-point cost assumption, not option cost')
    p.add_argument('--out',default='simulation_results')
    args=p.parse_args()
    if not args.sensex and not args.nifty: p.error('Provide --sensex and/or --nifty CSV')
    if args.cost_points<0: p.error('cost-points must be nonnegative')
    out=Path(args.out); out.mkdir(parents=True,exist_ok=True)
    for name,path in [('SENSEX',args.sensex),('NIFTY',args.nifty)]:
        if not path: continue
        trades,report=replay(load_bars(path),name,ai=args.ai,cost_points=args.cost_points)
        pd.DataFrame(trades).to_csv(out/f'{name.lower()}_trades.csv',index=False)
        (out/f'{name.lower()}_report.json').write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))

if __name__=='__main__': main()
