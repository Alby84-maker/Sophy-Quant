"""Read-only market observer and offline-trained ML. Never places orders."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

FEATURES = ['ret3','ret12','ema_gap','range_pct','range_z','close_location','breakout20','vol_z']


def features(bars):
    x = bars.copy().sort_index()
    c = x.close.astype(float)
    r = (x.high - x.low).astype(float).clip(lower=1e-9)
    mean_range = r.rolling(30, min_periods=20).mean()
    std_range = r.rolling(30, min_periods=20).std().clip(lower=1e-9)
    v = x.volume.astype(float) if 'volume' in x else pd.Series(0.,index=x.index)
    vm = v.rolling(30,min_periods=20).mean()
    vs = v.rolling(30,min_periods=20).std().clip(lower=1e-9)
    ema9 = c.ewm(span=9,adjust=False).mean()
    ema21 = c.ewm(span=21,adjust=False).mean()
    f = pd.DataFrame(index=x.index)
    f['ret3'] = c.pct_change(3)
    f['ret12'] = c.pct_change(12)
    f['ema_gap'] = (ema9-ema21)/c
    f['range_pct'] = r/c
    f['range_z'] = (r-mean_range)/std_range
    f['close_location'] = (c-x.low)/r
    f['breakout20'] = (c-x.high.shift(1).rolling(20).max())/c
    f['vol_z'] = ((v-vm)/vs).where(vm>0,0)
    return f.replace([np.inf,-np.inf],np.nan)


def observe(bars, name='SENSEX', model=None):
    """One observation per completed candle. No forward-looking features."""
    if len(bars)<35:
        return {'index':name,'status':'WARMING_UP','bars':len(bars)}
    f = features(bars)
    row = f.iloc[-1]
    if row[FEATURES].isna().any():
        return {'index':name,'status':'INSUFFICIENT_DATA'}
    gap = row['ema_gap']
    trend = 'UP' if gap>0.0003 else 'DOWN' if gap < -0.0003 else 'RANGE'
    volatility = 'EXPANDING' if row['range_z']>1.5 else 'NORMAL'
    state = {'index':name,'timestamp':str(bars.index[-1]),'status':'OBSERVING',
             'close':round(float(bars.close.iloc[-1]),2), 'trend':trend,
             'volatility':volatility,'breakout20':bool(row['breakout20']>0),
             'features':{k:round(float(row[k]),6) for k in FEATURES}}
    if model is not None:
        probs = model.predict_proba(pd.DataFrame([row[FEATURES]]))[0]
        state['model_probabilities']={str(cls):round(float(p),3) for cls,p in zip(model.classes_,probs)}
        state['model_warning']='Historical estimates; not calibrated or validated for live trading'
    return state


def train_model(bars, horizon=5, threshold=0.001, min_rows=250):
    """Chronological holdout; label is future return over horizon completed bars.
    Training rows are purged before test by horizon to avoid overlapping labels.
    Returns model, holdout accuracy and naive-majority baseline.
    """
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score
    if horizon<1: raise ValueError('horizon must be positive')
    f = features(bars)
    future = bars.close.astype(float).shift(-horizon)/bars.close.astype(float)-1
    labels = pd.Series(np.where(future>threshold,'UP',np.where(future < -threshold,'DOWN','FLAT')),index=f.index)
    data = f[FEATURES].copy()
    data['label']=labels
    data = data.iloc[:-horizon].dropna()
    if len(data)<min_rows: raise ValueError(f'Need at least {min_rows} usable historical bars; got {len(data)}')
    split=int(len(data)*.8)
    train=data.iloc[:max(0,split-horizon)]
    test=data.iloc[split:]
    if train.label.nunique()<2: raise ValueError('Training period has fewer than two outcome classes')
    model=RandomForestClassifier(n_estimators=120,max_depth=5,min_samples_leaf=12,random_state=42,n_jobs=1,class_weight='balanced_subsample')
    model.fit(train[FEATURES],train.label)
    pred=model.predict(test[FEATURES])
    accuracy=float(accuracy_score(test.label,pred))
    baseline=float(test.label.value_counts(normalize=True).max())
    return model,{'train_rows':len(train),'test_rows':len(test),'accuracy':round(accuracy,4),
                  'majority_baseline':round(baseline,4),'horizon_bars':horizon,
                  'warning':'Single chronological holdout; not proof of profitability. Test transaction costs, drift, calibration and multiple sessions.'}


def save_observation(observation, path='logs/observations.jsonl'):
    target=Path(path)
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('a',encoding='utf8') as out:
        out.write(json.dumps(observation)+'\n')
