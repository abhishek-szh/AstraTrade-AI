from datetime import datetime
from pathlib import Path
from random import Random
from statistics import fmean, pstdev
from tempfile import TemporaryDirectory

from .engine import Engine
from .risk import STARTING_CASH


def metrics(equities):
    peak = STARTING_CASH
    drawdown = 0
    final = STARTING_CASH
    for final in equities:
        peak = max(peak, final)
        drawdown = max(drawdown, (peak - final) / peak)
    return {"net_return": final / STARTING_CASH - 1,
            "max_drawdown": drawdown, "final_equity_inr": final / 100}


def performance(rows, fills, *, confidence=False):
    by_day = {}
    from .features import IST

    for stamp, _, equity in rows:
        day = datetime.fromisoformat(stamp).astimezone(IST).date()
        by_day[day] = equity
    values = [STARTING_CASH, *by_day.values()]
    returns = [end / start - 1 for start, end in zip(values, values[1:]) if start > 0]
    mean = fmean(returns) if returns else 0
    down = fmean(min(r, 0) ** 2 for r in returns) ** 0.5 if returns else 0
    sigma = pstdev(returns) if returns else 0
    elapsed_days = (max(by_day) - min(by_day)).days if by_day else 0
    opening_cost = trades = winners = position = exposure = turnover = 0
    fills_by_stamp = {fill[0]: fill[1:] for fill in fills}
    for stamp, _, _ in rows:
        if stamp in fills_by_stamp:
            quantity, price, fee = fills_by_stamp[stamp]
            position += quantity
            turnover += abs(quantity) * price
            if quantity > 0:
                opening_cost = quantity * price + fee
            else:
                trades += 1
                winners += int(-quantity * price - fee > opening_cost)
        exposure += int(position > 0)
    result = {
        "net_pnl_inr": (values[-1] - STARTING_CASH) / 100,
        "cagr": (values[-1] / STARTING_CASH) ** (365.25 / elapsed_days) - 1 if elapsed_days >= 365 else None,
        "sharpe": mean * 252**0.5 / sigma if len(returns) >= 20 and sigma else None,
        "sortino": mean * 252**0.5 / down if len(returns) >= 20 and down else None,
        "win_rate": winners / trades if trades else None,
        "round_trips": trades, "turnover_inr": turnover / 100,
        "exposure_fraction": exposure / len(rows) if rows else 0,
    }
    if confidence and len(returns) >= 30:
        from math import prod

        rng = Random(0)
        block = 5
        outcomes = []
        for _ in range(500):
            sample = []
            while len(sample) < len(returns):
                offset = rng.randrange(len(returns) - block + 1)
                sample.extend(returns[offset:offset+block])
            outcomes.append(prod(1 + r for r in sample[:len(returns)]) - 1)
        outcomes.sort()
        result["block_bootstrap_return_interval_95"] = [outcomes[12], outcomes[487]]
    return result


def replay(bars, targets=None, risk=None):
    with TemporaryDirectory() as directory:
        engine = Engine(Path(directory) / "replay.sqlite", risk)
        events = ((bar, None) for bar in bars) if targets is None else zip(bars, targets, strict=True)
        for bar, target in events:
            if not engine.on_bar(bar, target):
                raise ValueError("Duplicate bar in historical dataset")
        state = engine.snapshot()
        if not state["bars"]:
            raise ValueError("No bars to replay")
        history = state["bars"]
        return (metrics(row[2] for row in history)
                | performance(history, engine.trade_history(), confidence=True)
                | {"fills": state["fill_count"]})

