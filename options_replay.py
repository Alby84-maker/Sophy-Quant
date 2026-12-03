"""Historical option-premium replay. Requires genuine timestamp-aligned option OHLCV CSVs.
No invented option prices, no live orders. Conservative next-bar execution.
"""
import argparse, json
from pathlib import Path
import pandas as pd
from simulate import load_bars
from engine import signal_from_bars


def load_contracts(path):
    contracts = pd.read_csv(path)
    required={'instrument_key','symbol','underlying','expiry','strike','type','lot_size','csv_path'}
    missing=required-set(contracts.columns)
    if missing: raise ValueError(f'Missing contract columns: {sorted(missing)}')
    if not contracts['type'].isin(['CE','PE']).all(): raise ValueError('Invalid option type')
    if (contracts['lot_size']<=0).any(): raise ValueError('Invalid lot size')
    return contracts


def replay_options(index_bars, contracts, name, wallet=5000., fee_per_order=20., slippage_pct=.002, max_hold=15, risk_fraction=.01):
    """Trade actual historical option candles only; never synthesize option prices.
    Signal on index candle i; enter option at i+1 open; exit at max_hold close or underlying stop/target.
    Option exit uses same timestamp option close (conservative fill estimate with slippage).
    """
    if wallet<=0 or fee_per_order<0 or not 0<=slippage_pct<1 or not 0<risk_fraction<=1 or max_hold<1: raise ValueError('Invalid wallet/cost inputs')
    bars=index_bars.sort_index()
    book={}
    for _, c in contracts[contracts.underlying==name].iterrows():
        p=Path(str(c.csv_path))
        if not p.exists(): continue
        opt=load_bars(p)
        book[str(c.instrument_key)]=(c,opt)
    trades=[]; cash=float(wallet); i=50
    while i<len(bars)-max_hold-1:
        signal=signal_from_bars(bars.iloc[:i+1],name)
        if signal is None: i+=1; continue
        entry_time=bars.index[i+1]
        if entry_time-bars.index[i]!=pd.Timedelta(minutes=3): i+=1; continue
        underlying_entry=float(bars.open.iloc[i+1])
        candidates=[]
        for c,opt in book.values():
            if c['type']!=signal.direction or pd.Timestamp(c.expiry).date()<entry_time.date(): continue
            if entry_time not in opt.index: continue
            premium=float(opt.loc[entry_time,'open'])
            if premium<=0: continue
            lot=int(c.lot_size)
            cost=premium*(1+slippage_pct)*lot+2*fee_per_order
            if cost>cash*risk_fraction: continue
            candidates.append((abs(float(c.strike)-underlying_entry),cost,c,opt,premium))
        if not candidates: i+=1; continue
        _,_,c,opt,raw_entry=min(candidates,key=lambda x:(x[0],x[1]))
        lot=int(c.lot_size); buy=raw_entry*(1+slippage_pct)
        side=1 if signal.direction=='CE' else -1
        risk=side*(underlying_entry-float(signal.stop))
        if risk<=0: i+=1; continue
        side=1 if signal.direction=='CE' else -1
        target=underlying_entry+side*2*risk
        exit_i=None; reason='TIME'
        for j in range(i+1,min(i+1+max_hold,len(bars))):
            if bars.index[j].date()!=entry_time.date(): break
            if bars.index[j] not in opt.index: continue
            b=bars.iloc[j]
            stop_hit=b.low<=signal.stop if side==1 else b.high>=signal.stop
            target_hit=b.high>=target if side==1 else b.low<=target
            exit_i=j
            if stop_hit: reason='STOP'; break
            if target_hit: reason='TARGET'; break
        if exit_i is None: i+=1; continue
        sell=float(opt.loc[bars.index[exit_i],'close'])*(1-slippage_pct)
        gross=(sell-buy)*lot
        net=gross-2*fee_per_order
        # Reject trades whose maximum premium-at-risk exceeds the per-trade risk budget.
        # A long option can lose its entire premium.
        if buy*lot+2*fee_per_order>cash*risk_fraction:
            i+=1; continue
        cash+=net
        trades.append(dict(index=name,contract=str(c.symbol),instrument_key=str(c.instrument_key),type=signal.direction,strike=float(c.strike),expiry=str(c.expiry),lot_size=lot,entry_time=str(entry_time),exit_time=str(bars.index[exit_i]),buy_premium=round(buy,2),sell_premium=round(sell,2),gross_pnl=round(gross,2),fees=2*fee_per_order,net_pnl=round(net,2),wallet=round(cash,2),exit_reason=reason))
        i=exit_i+1
    return trades,dict(starting_wallet=wallet,ending_wallet=round(cash,2),net_pnl=round(cash-wallet,2),trades=len(trades),warning='Historical OHLC approximation; spread, actual bid/ask, taxes and execution availability not captured. No future information used to choose contract.')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--index-csv',required=True);p.add_argument('--contracts',required=True)
    p.add_argument('--index',choices=['SENSEX','NIFTY'],required=True)
    p.add_argument('--wallet',type=float,default=5000)
    p.add_argument('--risk-fraction',type=float,default=.01)
    p.add_argument('--out',default='options_simulation')
    a=p.parse_args()
    trades,report=replay_options(load_bars(a.index_csv),load_contracts(a.contracts),a.index,a.wallet,risk_fraction=a.risk_fraction)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(trades).to_csv(out/'trades.csv',index=False)
    (out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
