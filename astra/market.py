import csv
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

EQUITY = re.compile(r"NSE_EQ\|INE[A-Z0-9]{9}", re.ASCII)


def paise(value):
    number = Decimal(str(value))
    if not number.is_finite() or not 0 < number <= 1_000_000:
        raise ValueError("Expected a positive, finite INR price")
    result = int((number * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if not result:
        raise ValueError("Price rounds to zero")
    return result


@dataclass(frozen=True)
class Bar:
    time: datetime
    instrument: str
    open: int
    close: int
    high: int | None = None
    low: int | None = None
    volume: int | None = None

    def __post_init__(self):
        if self.time.utcoffset() is None or not EQUITY.fullmatch(self.instrument):
            raise ValueError("Expected a zoned timestamp and NSE equity instrument")
        if any(type(price) is not int or not 0 < price <= 100_000_000
               for price in (self.open, self.close)):
            raise ValueError("Expected positive integer paise")
        if self.high is not None and (type(self.high) is not int or not max(self.open, self.close) <= self.high <= 100_000_000):
            raise ValueError("Invalid high")
        if self.low is not None and (type(self.low) is not int or not 0 < self.low <= min(self.open, self.close)):
            raise ValueError("Invalid low")
        if self.volume is not None and (type(self.volume) is not int or not 0 <= self.volume <= 2**63 - 1):
            raise ValueError("Invalid volume")


def read_bars(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        yield from parse_bars(source)


def parse_bars(source):
    for row in csv.DictReader(source):
        volume = row.get("volume")
        yield Bar(datetime.fromisoformat(row["timestamp"]), row["instrument"],
                  paise(row["open"]), paise(row["close"]),
                  paise(row["high"]) if row.get("high") else None,
                  paise(row["low"]) if row.get("low") else None,
                  int(volume) if volume else None)


def demo_bars(count=300):
    start = datetime(2024, 1, 1, 10, tzinfo=timezone.utc)
    previous = 12500
    for i in range(count):
        close = round(12500 + i * 4 + 550 * math.sin(i / 8) + 220 * math.sin(i / 3))
        yield Bar(start + timedelta(days=i), "NSE_EQ|INE669E01016", previous, close)
        previous = close

