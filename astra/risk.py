from dataclasses import dataclass
import os

STARTING_CASH = 100_000


@dataclass(frozen=True)
class Costs:
    fee_bps: int = 25
    slip_bps: int = 10
    minimum_fee: int = 100

    def __post_init__(self):
        if any(type(value) is not int or not 0 <= value < 10_000
               for value in (self.fee_bps, self.slip_bps, self.minimum_fee)):
            raise ValueError("Invalid trading costs")

    def terms(self, raw, quantity, buy):
        slip = (raw * self.slip_bps + 9999) // 10000
        price = raw + slip if buy else max(1, raw - slip)
        notional = price * quantity
        fee = max(self.minimum_fee, (notional * self.fee_bps + 9999) // 10000)
        return price, fee


@dataclass(frozen=True)
class Limits:
    exposure_bps: int = 10000
    daily_loss_bps: int = 10000
    drawdown_bps: int = 10000
    orders_per_minute: int = 10

    def __post_init__(self):
        if any(type(value) is not int or not 1 <= value <= 10000
               for value in (self.exposure_bps, self.daily_loss_bps, self.drawdown_bps,
                             self.orders_per_minute)):
            raise ValueError("Invalid risk limits")

    def breached(self, equity, day_start, peak):
        return ((day_start - equity) * 10000 >= day_start * self.daily_loss_bps
                or (peak - equity) * 10000 >= peak * self.drawdown_bps)


class Risk:
    def __init__(self, costs=None, limits=None):
        self.costs = costs or Costs()
        self.limits = limits or Limits()

    def approve(self, cash, position, halted, want_long, raw):
        if halted:
            return 0
        if want_long and position == 0:
            price, _ = self.costs.terms(raw, 1, True)
            quantity = min(cash // price, (cash * 10000) //
                           (price * (10000 + self.costs.fee_bps)),
                           max(0, cash - self.costs.minimum_fee) // price,
                           cash * self.limits.exposure_bps // (price * 10000))
            if quantity:
                _, fee = self.costs.terms(raw, quantity, True)
                if price * quantity + fee <= cash:
                    return quantity
        if not want_long and position:
            price, fee = self.costs.terms(raw, position, False)
            if cash + position * price >= fee:
                return -position
        return 0


def configured_risk(costs=None):
    default = Limits()
    settings = {
        key: int(os.environ.get(f"ASTRA_{key.upper()}", getattr(default, key)))
        for key in ("exposure_bps", "daily_loss_bps", "drawdown_bps", "orders_per_minute")
    }
    return Risk(costs, Limits(**settings))

