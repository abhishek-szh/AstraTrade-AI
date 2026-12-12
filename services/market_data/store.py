from collections.abc import Iterable, Iterator
from datetime import datetime

from astra.market import Bar


class PostgresBars:
    def __init__(self, dsn: str):
        import psycopg

        self._connect = lambda: psycopg.connect(dsn, connect_timeout=3)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS candles (
                    instrument text NOT NULL, closed_at timestamptz NOT NULL,
                    opening integer NOT NULL, closing integer NOT NULL,
                    high integer, low integer, volume bigint,
                    PRIMARY KEY (instrument, closed_at)
                )
            """)

    def write(self, bars: Iterable[Bar]) -> None:
        with self._connect() as db:
            for bar in bars:
                result = db.execute("""
                    INSERT INTO candles VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (instrument,closed_at) DO UPDATE SET opening=EXCLUDED.opening
                    WHERE (candles.opening,candles.closing,candles.high,candles.low,candles.volume)
                        IS NOT DISTINCT FROM
                          (EXCLUDED.opening,EXCLUDED.closing,EXCLUDED.high,EXCLUDED.low,EXCLUDED.volume)
                """, (bar.instrument, bar.time, bar.open, bar.close, bar.high, bar.low, bar.volume))
                if result.rowcount != 1:
                    raise ValueError("Conflicting archived candle")

    def replay(self, instrument: str, start: datetime, end: datetime) -> Iterator[Bar]:
        with self._connect() as db, db.cursor("astra_replay") as cursor:
            cursor.execute("""
                SELECT closed_at,instrument,opening,closing,high,low,volume
                FROM candles WHERE instrument=%s AND closed_at >= %s AND closed_at < %s
                ORDER BY closed_at
            """, (instrument, start, end))
            for row in cursor:
                yield Bar(*row)

