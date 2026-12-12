import sqlite3
from collections import deque
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from statistics import quantiles
from typing import Any
from zoneinfo import ZoneInfo

from packages.shared.contracts import Latency, paper_decision

from .execution import PaperExecution
from .risk import Risk, STARTING_CASH

IST = ZoneInfo("Asia/Kolkata")


class Engine:
    def __init__(self, path, risk=None):
        self.path = str(path)
        self.risk = risk or Risk()
        self.execution = PaperExecution()
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS account "
                       "(id INTEGER PRIMARY KEY CHECK(id=1), cash INTEGER CHECK(cash>=0), "
                       "qty INTEGER CHECK(qty>=0), halted INTEGER, instrument TEXT, target INTEGER)")
            db.execute("INSERT OR IGNORE INTO account VALUES (1, ?, 0, 0, NULL, 0)",
                       (STARTING_CASH,))
            db.execute("CREATE TABLE IF NOT EXISTS fills "
                       "(id TEXT PRIMARY KEY, qty INTEGER, price INTEGER, fee INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS bars "
                       "(time TEXT PRIMARY KEY, open INTEGER, close INTEGER, equity INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, costs TEXT)")
            db.execute("INSERT OR IGNORE INTO settings VALUES (1, ?)", (repr(self.risk.costs),))
            if db.execute("SELECT costs FROM settings").fetchone()[0] != repr(self.risk.costs):
                raise ValueError("Trading costs differ from the persisted session")
            db.execute("CREATE TABLE IF NOT EXISTS candle_details "
                       "(time TEXT PRIMARY KEY, high INTEGER, low INTEGER, volume INTEGER)")
            db.execute("CREATE INDEX IF NOT EXISTS bars_by_equity ON bars(equity)")
            db.execute("CREATE TABLE IF NOT EXISTS audit "
                       "(id INTEGER PRIMARY KEY, time TEXT DEFAULT CURRENT_TIMESTAMP, "
                       "event TEXT NOT NULL, result TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS latency (id INTEGER PRIMARY KEY, micros REAL NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS watchlist "
                       "(instrument TEXT PRIMARY KEY, symbol TEXT NOT NULL, name TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS paper_mode (id INTEGER PRIMARY KEY, forward INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS account_limits (id INTEGER PRIMARY KEY, policy TEXT)")
            db.execute("INSERT OR IGNORE INTO account_limits VALUES (1, ?)", (repr(self.risk.limits),))
            if db.execute("SELECT policy FROM account_limits").fetchone()[0] != repr(self.risk.limits):
                raise ValueError("Risk limits differ from the persisted session")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def on_bar(self, bar, target=None, *, forward=False):
        stamp = bar.time.astimezone(timezone.utc).isoformat(timespec="microseconds")
        with self.transaction() as db:
            existing = db.execute("SELECT forward FROM paper_mode").fetchone()
            if existing is None:
                if forward and db.execute("SELECT 1 FROM bars LIMIT 1").fetchone():
                    raise ValueError("Use a new ledger for forward simulation")
                db.execute("INSERT INTO paper_mode VALUES (1, ?)", (forward,))
            elif bool(existing[0]) != forward:
                raise ValueError("Forward and replay modes require separate ledgers")
            cash, position, halted, instrument, pending = db.execute(
                "SELECT cash, qty, halted, instrument, target FROM account").fetchone()
            if instrument is not None and instrument != bar.instrument:
                raise ValueError("Use one NSE equity per session")
            prior = db.execute("SELECT time,open,close,equity FROM bars ORDER BY time DESC LIMIT 20").fetchall()
            if prior and stamp <= prior[0][0]:
                recorded = db.execute("SELECT open, close FROM bars WHERE time=?", (stamp,)).fetchone()
                detail = db.execute("SELECT high, low, volume FROM candle_details WHERE time=?",
                                    (stamp,)).fetchone() or (None, None, None)
                if recorded == (bar.open, bar.close) and detail == (bar.high, bar.low, bar.volume):
                    return False
                raise ValueError("Conflicting or out-of-order bar")
            expired = bool(forward and prior and
                           bar.time - datetime.fromisoformat(prior[0][0]) > timedelta(seconds=90))
            if expired:
                db.execute("INSERT INTO audit(event,result) VALUES ('market_gap','intent_expired')")
            day = bar.time.astimezone(IST)
            midnight = day.replace(hour=0, minute=0, second=0, microsecond=0)
            boundary = midnight.astimezone(timezone.utc).isoformat(timespec="microseconds")
            since = (datetime.fromisoformat(stamp) - timedelta(minutes=1)).isoformat(timespec="microseconds")
            day_row = db.execute("SELECT equity FROM bars WHERE time<? ORDER BY time DESC LIMIT 1",
                                 (boundary,)).fetchone()
            day_start = day_row[0] if day_row else STARTING_CASH
            peak = db.execute("SELECT MAX(equity) FROM bars").fetchone()[0] or STARTING_CASH
            peak = max(STARTING_CASH, peak)
            fill_price = bar.close if forward else bar.open
            if not halted and self.risk.limits.breached(
                    self.liquidation_value(cash, position, fill_price), day_start, peak):
                halted = True
                self._halt(db, "risk_limit")
            recent_fills = db.execute("SELECT COUNT(*) FROM fills WHERE id>=?", (since,)).fetchone()[0]
            quantity = self.risk.approve(cash, position, halted or expired or pending is None or recent_fills >=
                                         self.risk.limits.orders_per_minute, bool(pending), fill_price)
            if quantity:
                self.execution.fill(db, stamp, quantity, fill_price, self.risk.costs)
                db.execute("INSERT INTO audit(event,result) VALUES ('paper_fill',?)", (stamp,))
            if forward:
                prior = [row for row in prior if row[0] >= boundary]
            closes = deque((row[2] for row in reversed(prior)), maxlen=20)
            closes.append(bar.close)
            if target is None and len(closes) == 20:
                target = sum(list(closes)[-5:]) * 4 > sum(closes)
            pending_target = bool(target) if target is not None and not halted else None
            db.execute("UPDATE account SET instrument=?, target=?", (bar.instrument, pending_target))
            cash, position = db.execute("SELECT cash, qty FROM account").fetchone()
            equity = self.liquidation_value(cash, position, bar.close)
            if not halted and self.risk.limits.breached(equity, day_start, peak):
                self._halt(db, "risk_limit")
            db.execute("INSERT INTO bars VALUES (?, ?, ?, ?)", (stamp, bar.open, bar.close, equity))
            db.execute("INSERT INTO candle_details VALUES (?, ?, ?, ?)",
                       (stamp, bar.high, bar.low, bar.volume))
            return True

    def liquidation_value(self, cash, position, raw):
        if not position:
            return cash
        price, fee = self.risk.costs.terms(raw, position, False)
        return cash + max(0, position * price - fee)

    @staticmethod
    def _halt(db, event):
        db.execute("UPDATE account SET halted=1, target=0")
        db.execute("INSERT INTO audit(event,result) VALUES (?,'halted')", (event,))

    def halt(self):
        with self.transaction() as db:
            self._halt(db, "emergency_stop")

    def reconcile(self):
        with self.transaction() as db:
            actual = db.execute("SELECT cash, qty FROM account").fetchone()
            spent, qty = db.execute(
                "SELECT COALESCE(SUM(qty*price+fee),0), COALESCE(SUM(qty),0) FROM fills").fetchone()
            matches = actual == (STARTING_CASH - spent, qty)
            if not matches:
                db.execute("UPDATE account SET halted=1, target=0")
            db.execute("INSERT INTO audit(event,result) VALUES ('reconcile',?)",
                       ("matched" if matches else "mismatch",))
            return matches

    def snapshot(self, limit=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN")
            return self._snapshot(db, limit)

    def _snapshot(self, db, limit):
        cash, qty, halted, instrument, target = db.execute(
            "SELECT cash, qty, halted, instrument, target FROM account").fetchone()
        bars = db.execute("SELECT time, close, equity FROM bars ORDER BY time DESC LIMIT ?",
                          (-1 if limit is None else limit,)).fetchall()[::-1]
        fills = db.execute("SELECT id, qty, price, fee FROM fills ORDER BY id DESC LIMIT 50").fetchall()
        return {"cash": cash, "quantity": qty, "halted": bool(halted), "instrument": instrument,
                "bars": bars, "fills": fills, "target_long": bool(target),
                "fill_count": db.execute("SELECT COUNT(*) FROM fills").fetchone()[0]}

    def check_storage(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("SELECT cash FROM account").fetchone()

    def watchlist(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [{"instrument": instrument, "symbol": symbol, "name": name}
                    for instrument, symbol, name in db.execute(
                        "SELECT instrument,symbol,name FROM watchlist ORDER BY symbol,instrument")]

    def set_watch(self, instrument, symbol=None, name=None):
        with self.transaction() as db:
            if symbol is None:
                db.execute("DELETE FROM watchlist WHERE instrument=?", (instrument,))
            else:
                if (db.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0] >= 50
                        and not db.execute("SELECT 1 FROM watchlist WHERE instrument=?", (instrument,)).fetchone()):
                    raise ValueError("The watchlist holds up to 50 instruments")
                db.execute("INSERT OR REPLACE INTO watchlist VALUES (?,?,?)",
                           (instrument, symbol, name or ""))

    def trade_history(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT id,qty,price,fee FROM fills ORDER BY id").fetchall()

    def daily_report(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN")
            days = {}
            last_equity = STARTING_CASH
            for stamp, equity in db.execute("SELECT time,equity FROM bars ORDER BY time"):
                day = datetime.fromisoformat(stamp).astimezone(IST).date().isoformat()
                entry = days.setdefault(day, {"date": day, "opening": last_equity,
                                              "ending": equity, "fills": 0, "fees": 0})
                entry["ending"] = last_equity = equity
            for stamp, fee in db.execute("SELECT id,fee FROM fills ORDER BY id"):
                day = datetime.fromisoformat(stamp).astimezone(IST).date().isoformat()
                days[day]["fills"] += 1
                days[day]["fees"] += fee
            return [{**entry, "net_pnl": entry["ending"] - entry["opening"]}
                    for entry in days.values()]

    def audit(self, event, result):
        with self.transaction() as db:
            db.execute("INSERT INTO audit(event,result) VALUES (?,?)", (event, result))

    def record_latency(self, micros):
        with self.transaction() as db:
            db.execute("INSERT INTO latency(micros) VALUES (?)", (micros,))
            db.execute("DELETE FROM latency WHERE id <= (SELECT MAX(id)-500 FROM latency)")

    def terminal_snapshot(self) -> dict[str, Any]:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN")
            state = self._snapshot(db, 300)
            state["equity_history"] = db.execute(
                "SELECT time,close,equity FROM bars ORDER BY time").fetchall()
            state["candles"] = db.execute(
                "SELECT b.time,b.open,COALESCE(c.high,MAX(b.open,b.close)),"
                "COALESCE(c.low,MIN(b.open,b.close)),b.close,c.volume "
                "FROM bars b LEFT JOIN candle_details c USING(time) ORDER BY b.time DESC LIMIT 300"
            ).fetchall()[::-1]
            state["audit"] = db.execute(
                "SELECT id,time,event,result FROM audit ORDER BY id DESC LIMIT 30").fetchall()
            samples = [row[0] for row in db.execute("SELECT micros FROM latency")]
            percentiles = quantiles(samples, n=100, method="inclusive") if len(samples) >= 2 else []
            latency: Latency = {"samples": len(samples),
                                "p50_us": percentiles[49] if percentiles else None,
                                "p95_us": percentiles[94] if percentiles else None,
                                "p99_us": percentiles[98] if percentiles else None}
            state["latency"] = latency
            basis = db.execute(
                "SELECT qty*price+fee FROM fills WHERE qty>0 ORDER BY id DESC LIMIT 1").fetchone()
            cost_basis = basis[0] if state["quantity"] and basis else 0
            equity = state["bars"][-1][2] if state["bars"] else state["cash"]
            state["realized"] = state["cash"] + cost_basis - STARTING_CASH
            state["unrealized"] = equity - state["cash"] - cost_basis
            state["open_orders"] = []
            state["starting_cash"] = STARTING_CASH
            state["risk_limits"] = asdict(self.risk.limits)
            mode = db.execute("SELECT forward FROM paper_mode").fetchone()
            state["mode"] = "forward" if mode and mode[0] else "replay"
            recent = state["bars"]
            ready = len(recent) >= 20
            if ready and state["mode"] == "forward":
                end = datetime.fromisoformat(recent[-1][0]).astimezone(IST).date()
                ready = datetime.fromisoformat(recent[-20][0]).astimezone(IST).date() == end
            state["decision"] = paper_decision(state["halted"], ready, state["target_long"])
            connection = db.execute(
                "SELECT result FROM audit WHERE event='upstox_feed' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            state["feed_status"] = connection[0] if connection else None
            return state

