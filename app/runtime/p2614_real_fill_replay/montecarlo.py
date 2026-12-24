import math
import random


def _finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError):
        return False


def monte_carlo_from_trades(trades, initial_capital=100.0, risk_pct=0.01, runs=500):
    if not isinstance(trades, (list, tuple)) or isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
        raise ValueError('INVALID_MONTE_CARLO_INPUT')
    for value, positive in ((initial_capital, True), (risk_pct, True)):
        if not _finite_number(value) or (positive and value <= 0):
            raise ValueError('INVALID_MONTE_CARLO_INPUT')
    if risk_pct > 1:
        raise ValueError('INVALID_MONTE_CARLO_INPUT')
    rs=[]
    for t in trades:
        if not isinstance(t, dict) or not _finite_number(t.get('r')):
            raise ValueError('INVALID_MONTE_CARLO_TRADE')
        rs.append(float(t['r']))
    if not rs:
        return {'runs': 0, 'p50_final': initial_capital, 'p95_dd': 0}
    finals=[]
    dds=[]
    for k in range(runs):
        rng=random.Random(k)
        sample=[rs[rng.randrange(len(rs))] for _ in rs]
        cap=initial_capital
        peak=cap
        max_dd=0.0
        for r in sample:
            next_cap = cap + cap * risk_pct * r
            if not math.isfinite(next_cap):
                raise ValueError('NONFINITE_MONTE_CARLO_EQUITY')
            cap = max(0.01, next_cap)
            peak=max(peak,cap)
            max_dd=max(max_dd,(peak-cap)/peak*100)
        finals.append(cap)
        dds.append(max_dd)
    finals.sort()
    dds.sort()
    def pct(values, p):
        return round(values[min(len(values)-1, int((len(values)-1)*p))],6)
    return {'runs': runs, 'p05_final': pct(finals,.05), 'p50_final': pct(finals,.50), 'p95_final': pct(finals,.95), 'p50_dd': pct(dds,.50), 'p95_dd': pct(dds,.95)}
