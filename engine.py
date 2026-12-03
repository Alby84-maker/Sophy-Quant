from dataclasses import dataclass
from datetime import datetime
from typing import Optional
import pandas as pd

@dataclass
class Signal:
    index: str
    direction: str
    timestamp: str
    trigger: float
    stop: float
    target: float
    risk_points: float
    rationale: str


def signal_from_bars(df: pd.DataFrame, index: str) -> Optional[Signal]:
    """Only COMPLETED chronological OHLCV 3-minute bars, no lookahead."""
    if len(df) < 25:
        return None
    x = df.copy().sort_index()
    for c in ('open','high','low','close'):
        x[c] = pd.to_numeric(x[c], errors='coerce')
    if x[['open','high','low','close']].isna().any().any():
        return None
    close = x.close
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    last = x.iloc[-1]
    prev = x.iloc[-21:-1]
    hi, lo = float(prev.high.max()), float(prev.low.min())
    vol_ok = True
    if 'volume' in x and pd.to_numeric(prev.volume, errors='coerce').fillna(0).sum() > 0:
        vol_ok = float(last.volume) > 1.2 * float(prev.volume.mean())
    bullish = last.close > hi and ema9.iloc[-1] > ema21.iloc[-1] and last.close > ema9.iloc[-1]
    bearish = last.close < lo and ema9.iloc[-1] < ema21.iloc[-1] and last.close < ema9.iloc[-1]
    if not vol_ok or not (bullish or bearish):
        return None
    if bullish:
        stop = float(x.low.iloc[-6:-1].min())
        risk = float(last.close) - stop
        direction = 'CE'
        target = float(last.close) + 2*risk
    else:
        stop = float(x.high.iloc[-6:-1].max())
        risk = stop - float(last.close)
        direction = 'PE'
        target = float(last.close) - 2*risk
    if risk <= 0 or risk > float(last.close)*0.015:
        return None
    return Signal(index, direction, str(x.index[-1]), round(float(last.close),2), round(stop,2), round(target,2), round(risk,2), '20-bar momentum breakout; EMA alignment; 2R structural target')

@dataclass
class RiskGate:
    capital: float = 5000
    risk_pct: float = .005
    daily_loss_pct: float = .01
    max_trades: int = 2
    realized_pnl: float = 0
    trades_today: int = 0
    halted: bool = False

    def allow_option_buy(self, premium: float, lot_size: int, lots: int=1):
        if self.halted or self.trades_today >= self.max_trades:
            return False, 'HALTED or daily trade limit'
        if self.realized_pnl <= -self.capital*self.daily_loss_pct:
            return False, 'Daily loss limit'
        if premium <= 0 or lot_size <= 0 or lots <= 0:
            return False, 'Invalid contract price/lot size'
        cost = premium * lot_size * lots
        if cost > self.capital:
            return False, 'Insufficient capital'
        if cost > self.capital*self.risk_pct:
            return False, 'Worst-case premium loss exceeds risk budget'
        return True, 'APPROVED PAPER ONLY'
