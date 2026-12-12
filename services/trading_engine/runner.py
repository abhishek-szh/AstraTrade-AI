import asyncio
import argparse
import os
from datetime import datetime, timedelta, timezone
from time import perf_counter_ns

from astra.engine import Engine
from astra.features import IST
from astra.market import demo_bars
from astra.risk import configured_risk
from services.market_data.upstox import BrokerReadError, BrokerThrottle, ReadOnlyUpstox, Reauthorize


async def process(engine, bar, forward=False):
    started = perf_counter_ns()
    if await asyncio.to_thread(engine.on_bar, bar, forward=forward):
        await asyncio.to_thread(engine.record_latency, (perf_counter_ns() - started) / 1000)


def latest_fresh(bars, windows, now):
    if not bars:
        return None
    bar = bars[-1]
    if not timedelta(0) <= now - bar.time <= timedelta(seconds=45):
        return None
    for window in windows:
        if (window.exchange == "NSE" and window.start_time < bar.time.timestamp() * 1000
                <= now.timestamp() * 1000 < window.end_time):
            return bar
    return None


async def forward_loop(engine, instrument):
    broker = ReadOnlyUpstox(os.environ.get("UPSTOX_READ_TOKEN", ""))
    redis_url = os.environ.get("REDIS_URL")
    cache = None
    if redis_url:
        from redis.asyncio import Redis

        cache = Redis.from_url(redis_url, socket_timeout=2)
    day = windows = last_status = None
    try:
        while True:
            delay = 15
            try:
                now = datetime.now(timezone.utc)
                today = now.astimezone(IST).date()
                if day != today:
                    windows = await asyncio.to_thread(broker.exchange_timings, today)
                    day = today
                if any(row.exchange == "NSE" and row.start_time <= now.timestamp() * 1000 < row.end_time
                       for row in windows):
                    bars = await asyncio.to_thread(broker.intraday, instrument)
                    now = datetime.now(timezone.utc)
                    bar = latest_fresh(bars, windows, now)
                    if bar is not None:
                        await process(engine, bar, forward=True)
                        if cache is not None:
                            try:
                                await cache.set("astra:feed:" + instrument, bar.time.isoformat(), ex=120)
                            except Exception:
                                await asyncio.to_thread(engine.audit, "redis_heartbeat", "unavailable")
                    status = "fresh" if bar is not None else "stale"
                else:
                    status, delay = "market_closed", 60
            except Reauthorize:
                await asyncio.to_thread(engine.audit, "upstox_feed", "reauthorize")
                raise
            except BrokerThrottle:
                status, delay = "rate_limited", 60
            except BrokerReadError:
                status, delay = "disconnected", 30
            if status != last_status:
                await asyncio.to_thread(engine.audit, "upstox_feed", status)
                last_status = status
            await asyncio.sleep(delay)
    finally:
        if cache is not None:
            await cache.aclose()


async def run(instrument=None):
    if os.environ.get("LIVE_TRADING", "false").lower() != "false":
        raise RuntimeError("Live execution is disabled")
    engine = Engine(os.environ.get("ASTRA_DB", "paper.sqlite"), configured_risk())
    if not await asyncio.to_thread(engine.reconcile):
        raise RuntimeError("Paper reconciliation failed")
    if instrument:
        await forward_loop(engine, instrument)
    else:
        for bar in demo_bars():
            await process(engine, bar)
            await asyncio.sleep(0.1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstox", metavar="NSE_INSTRUMENT",
                        help="Forward paper using read-only one-minute candles")
    args = parser.parse_args()
    asyncio.run(run(args.upstox))

