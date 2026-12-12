import argparse
import asyncio
import csv
import os
import sys
from datetime import date

from .store import PostgresBars
from .upstox import ReadOnlyUpstox


async def collect():
    parser = argparse.ArgumentParser(description="Export Upstox historical one-minute NSE cash equity candles")
    parser.add_argument("instrument")
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("--archive", action="store_true", help="Also write to DATABASE_URL")
    args = parser.parse_args()
    broker = ReadOnlyUpstox(os.environ.get("UPSTOX_READ_TOKEN", ""))
    bars = await asyncio.to_thread(broker.history, args.instrument, args.start, args.end)
    if args.archive:
        store = await asyncio.to_thread(PostgresBars, os.environ["DATABASE_URL"])
        await asyncio.to_thread(store.write, bars)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["timestamp", "instrument", "open", "close", "high", "low", "volume"])
    for bar in bars:
        out.writerow([bar.time.isoformat(), bar.instrument, bar.open / 100, bar.close / 100,
                      bar.high / 100, bar.low / 100, bar.volume])


if __name__ == "__main__":
    asyncio.run(collect())

