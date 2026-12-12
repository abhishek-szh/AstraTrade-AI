import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from astra.engine import Engine
from astra.market import demo_bars, paise
from astra.replay import replay
from astra.risk import Costs, Risk


class EngineTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "paper.sqlite"
        self.engine = Engine(self.path)
        self.bars = list(demo_bars(6))

    def test_fills_at_next_open_and_reserves_costs(self):
        self.engine.on_bar(self.bars[0], True)
        self.assertEqual(self.engine.snapshot()["fill_count"], 0)
        self.engine.on_bar(self.bars[1], False)
        state = self.engine.snapshot()
        _, quantity, price, fee = state["fills"][0]
        self.assertEqual((price, fee), Costs().terms(self.bars[1].open, quantity, True))
        self.assertEqual(state["cash"], 100000 - price * quantity - fee)
        self.engine.on_bar(self.bars[2], False)
        self.assertEqual(self.engine.snapshot()["quantity"], 0)
        self.assertTrue(self.engine.reconcile())

    def test_restart_concurrent_duplicates_and_conflicting_data(self):
        self.engine.on_bar(self.bars[0], True)
        reopened = Engine(self.path)
        with ThreadPoolExecutor(4) as pool:
            result = list(pool.map(reopened.on_bar, [self.bars[1]] * 8))
        self.assertEqual(sum(result), 1)
        self.assertEqual(reopened.snapshot()["fill_count"], 1)
        with self.assertRaises(ValueError):
            reopened.on_bar(replace(self.bars[1], close=1))

    def test_halt_is_persistent_and_cancels_pending_intent(self):
        self.engine.on_bar(self.bars[0], True)
        self.engine.halt()
        reopened = Engine(self.path)
        reopened.on_bar(self.bars[1], True)
        reopened.on_bar(self.bars[2], False)
        self.assertTrue(reopened.snapshot()["halted"])
        self.assertEqual(reopened.snapshot()["fill_count"], 0)

    def test_reconciliation_halts_on_disagreement(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE account SET qty=1")
        self.assertFalse(self.engine.reconcile())
        self.assertTrue(self.engine.snapshot()["halted"])

    def test_rejects_derivatives_and_unaffordable_order(self):
        with self.assertRaises(ValueError):
            replace(self.bars[0], instrument="NSE_FO|234")
        self.engine.on_bar(self.bars[0], True)
        self.engine.on_bar(replace(self.bars[1], open=100000), False)
        self.assertEqual(self.engine.snapshot()["fill_count"], 0)
        with self.assertRaises(ValueError):
            paise("NaN")

    def test_cost_settings_are_sticky(self):
        with self.assertRaises(ValueError):
            Engine(self.path, Risk(Costs(15, 10, 100)))

    def test_replay_is_deterministic_and_no_cash_baseline_cost(self):
        bars = list(demo_bars())
        self.assertEqual(replay(bars), replay(bars))
        self.assertEqual(replay(bars, [False] * len(bars))["net_return"], 0)

