from collections import deque
from dataclasses import dataclass
from math import log1p
from statistics import fmean, pstdev
from zoneinfo import ZoneInfo

from .market import Bar

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class FeatureConfig:
    fast: int = 5
    slow: int = 20
    period: int = 14

    def __post_init__(self) -> None:
        if not 1 <= self.fast < self.slow or not 2 <= self.period:
            raise ValueError("Use 1 <= fast < slow and period >= 2")


class Features:
    def __init__(self, config: FeatureConfig = FeatureConfig()) -> None:
        self.config = config
        self.bars: deque[Bar] = deque(maxlen=max(config.slow + 1, config.period + 1, 26))
        self.ema12: float | None = None
        self.ema26: float | None = None

    def update(self, bar: Bar) -> tuple[float, ...] | None:
        if self.bars and (bar.instrument != self.bars[-1].instrument or bar.time <= self.bars[-1].time):
            raise ValueError("Features require ordered bars for one instrument")
        self.bars.append(bar)
        self.ema12 = bar.close if self.ema12 is None else self.ema12 + 2 / 13 * (bar.close - self.ema12)
        self.ema26 = bar.close if self.ema26 is None else self.ema26 + 2 / 27 * (bar.close - self.ema26)
        if len(self.bars) < self.bars.maxlen:  # type: ignore[operator]
            return None
        window = list(self.bars)
        c = self.config
        closes = [item.close for item in window]
        returns = [right / left - 1 for left, right in zip(closes, closes[1:])]
        recent = window[-c.period-1:]
        ranges = []
        gains = []
        losses = []
        for previous, current in zip(recent, recent[1:]):
            high = current.high if current.high is not None else max(current.open, current.close)
            low = current.low if current.low is not None else min(current.open, current.close)
            ranges.append(max(high-low, abs(high-previous.close), abs(low-previous.close)))
            gains.append(max(0, current.close - previous.close))
            losses.append(max(0, previous.close - current.close))
        direction = sum(gains) + sum(losses)
        fast, slow = fmean(closes[-c.fast:]), fmean(closes[-c.slow:])
        current_volume = bar.volume
        previous_volume = window[-2].volume
        volume_change = (log1p(current_volume) - log1p(previous_volume)
                         if current_volume is not None and previous_volume is not None else 0.0)
        local = bar.time.astimezone(IST)
        return (returns[-1], closes[-1] / closes[-1-c.fast] - 1,
                closes[-1] / closes[-1-c.slow] - 1, pstdev(returns[-c.period:]),
                fmean(ranges) / bar.close, sum(gains) / direction if direction else .5,
                (self.ema12 - self.ema26) / bar.close, fast / slow - 1,
                volume_change, log1p(bar.close * current_volume) if current_volume is not None else 0.,
                float(fast > slow), (local.hour * 60 + local.minute) / 1440,
                float(bar.high is not None and bar.low is not None), float(current_volume is not None))

