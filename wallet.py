"""Replay-only INR wallet. Underlying point P&L is a synthetic 1 INR/point proxy, NOT option P&L."""
from dataclasses import dataclass

@dataclass(frozen=True)
class WalletSnapshot:
    deposited: float
    realized: float
    reserved: float
    available: float
    equity: float
    executed: int
    rejected: int


def wallet_at(trades, now, deposited: float, stake: float = 1000.0, rupees_per_point: float = 1.0):
    """Recompute deterministically on seek; fund one proxy position at a time.

    Entry requires free cash >= stake. Stake is released at exit; P&L uses
    underlying index points, so results MUST NOT be called option profits.
    """
    if deposited < 0 or stake <= 0 or rupees_per_point <= 0:
        raise ValueError('Invalid wallet parameters')
    events = []
    for t in trades:
        if t['entry_time'] <= now:
            events.append((t['entry_time'], 1, t))
        if t['exit_time'] <= now:
            events.append((t['exit_time'], 0, t))
    events.sort(key=lambda x: (x[0], x[1]))
    realized = 0.0
    active = {}
    accepted = set()
    rejected = 0
    for _, kind, t in events:
        tid = (str(t['entry_time']), str(t['exit_time']), str(t['direction']))
        if kind == 1:
            if deposited + realized - len(active) * stake >= stake:
                active[tid] = t
                accepted.add(tid)
            else:
                rejected += 1
        elif tid in active:
            realized += float(t['net_underlying_points']) * rupees_per_point
            del active[tid]
    reserved = len(active) * stake
    equity = deposited + realized
    return WalletSnapshot(deposited, realized, reserved, equity - reserved, equity, len(accepted), rejected)
