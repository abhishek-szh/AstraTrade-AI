from dataclasses import replace
from datetime import datetime, timedelta, timezone
from time import monotonic, sleep
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings, strategies as st

from astra.engine import Engine
from astra.features import Features
from astra.market import demo_bars
from astra.risk import Costs, Limits, Risk
from services.api.app import create_app
from services.execution.adapters import DisabledLive
from services.market_data.upstox import candles
from services.trading_engine.runner import latest_fresh

URL = "http://127.0.0.1:8766"
HEADERS = {"Origin": URL, "X-Astra-Control": "1"}
PASSWORD = "testing-only-strong-password"


def test_passwordless_launcher_accepts_only_local_requests(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTRA_LOCAL_NO_PASSWORD", "1")
    app = create_app(tmp_path / "local.sqlite", origin=URL)
    with TestClient(app, base_url=URL, client=("127.0.0.1", 43001)) as client:
        state = client.get("/api/state")
        assert state.status_code == 200
        assert state.json()["password_required"] is False
        assert client.get("/api/upstox/account").status_code == 403
        assert client.post("/api/halt").status_code == 403
        assert client.post("/api/halt", headers=HEADERS).json()["halted"]
    with TestClient(app, base_url=URL, client=("192.0.2.10", 43001)) as client:
        assert client.get("/api/state").status_code == 403


def test_terminal_end_to_end(tmp_path):
    path = tmp_path / "paper.sqlite"
    engine = Engine(path)
    bars = list(demo_bars(3))
    engine.on_bar(bars[0], True)
    engine.on_bar(bars[1], True)
    engine.record_latency(100)
    engine.record_latency(200)
    with TestClient(create_app(path, PASSWORD), base_url=URL) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/state").status_code == 401
        assert client.post("/api/login", json={"password": PASSWORD}).status_code == 403
        assert client.post("/api/login", headers=HEADERS, json={"password": "wrong"}).status_code == 401
        login = client.post("/api/login", headers=HEADERS, json={"password": PASSWORD})
        assert login.status_code == 200
        assert "HttpOnly" in login.headers["set-cookie"]
        assert "SameSite=strict" in login.headers["set-cookie"]
        data = client.get("/api/state").json()
        assert data["fill_count"] == 1
        assert data["latency"]["p50_us"] == 150
        assert len(data["candles"]) == 2
        assert data["realized"] == 0
        assert client.post("/api/halt", headers={**HEADERS, "Origin": "https://example.com"}).status_code == 403
        assert client.post("/api/reconcile", headers=HEADERS).json() == {"matches": True}
        assert client.post("/api/halt", headers=HEADERS).json() == {"halted": True}
        engine.on_bar(bars[2], False)
        assert client.get("/api/state").json()["fill_count"] == 1
        assert client.post("/api/logout", headers=HEADERS).status_code == 200
        assert client.get("/api/state").status_code == 401


def test_login_throttle(tmp_path):
    with TestClient(create_app(tmp_path / "limited.sqlite", PASSWORD), base_url=URL) as client:
        for _ in range(8):
            assert client.post("/api/login", headers=HEADERS, json={"password": "wrong"}).status_code == 401
        assert client.post("/api/login", headers=HEADERS, json={"password": PASSWORD}).status_code == 429


def test_broker_account_requires_session_and_search_filters_to_nse(tmp_path, monkeypatch):
    from services.api import app as module

    monkeypatch.setenv("UPSTOX_READ_TOKEN", "fake")
    monkeypatch.setattr(module, "ReadOnlyUpstox", lambda _token: SimpleNamespace(
        equity_account=lambda: {"available_cash_inr": 500, "holdings": [], "positions": []},
        search=lambda _query: [
            {"instrument_key": "NSE_EQ|INE009A01021", "trading_symbol": "INFY", "name": "Infosys"},
            {"instrument_key": "NSE_FO|1234", "trading_symbol": "INFY FUT"},
        ],
    ))
    with TestClient(create_app(tmp_path / "broker.sqlite", PASSWORD), base_url=URL) as client:
        assert client.get("/api/upstox/account").status_code == 401
        client.post("/api/login", headers=HEADERS, json={"password": PASSWORD}).raise_for_status()
        assert client.get("/api/upstox/account").json()["available_cash_inr"] == 500
        assert [row["symbol"] for row in client.get("/api/upstox/search?q=INFY").json()] == ["INFY"]


def test_dashboard_can_replay_uploaded_bars(tmp_path):
    path = tmp_path / "initial.sqlite"
    rows = ["timestamp,instrument,open,close"]
    for bar in demo_bars(55):
        rows.append(f"{bar.time.isoformat()},{bar.instrument},{bar.open/100},{bar.close/100}")
    with TestClient(create_app(path, PASSWORD), base_url=URL) as client:
        client.post("/api/login", headers=HEADERS, json={"password": PASSWORD}).raise_for_status()
        assert client.post("/api/paper-run", headers=HEADERS, json={"csv": "bad"}).status_code == 422
        assert client.post("/api/paper-run", headers=HEADERS, json={"csv": "\n".join(rows)}).status_code == 202
        assert client.post("/api/paper-run", headers=HEADERS, json={}).status_code == 409
        deadline = monotonic() + 12
        while monotonic() < deadline:
            state = client.get("/api/state").json()
            if state["paper_run"]["status"] != "running":
                break
            sleep(.05)
        assert state["paper_run"] == {"status": "complete", "processed": 55, "total": 55}
        assert state["fill_count"] > 0
        assert Engine(path).snapshot()["fill_count"] == 0


@given(cash=st.integers(0, 1_000_000), price=st.integers(1, 1_000_000),
       fee=st.integers(0, 9999), slip=st.integers(0, 9999), floor=st.integers(0, 9999))
@settings(suppress_health_check=[HealthCheck.too_slow])
def test_approved_share_count_never_overdraws(cash, price, fee, slip, floor):
    costs = Costs(fee, slip, floor)
    qty = Risk(costs).approve(cash, 0, False, True, price)
    assert qty >= 0
    if qty:
        paid, commission = costs.terms(price, qty, True)
        assert qty * paid + commission <= cash


def test_causal_feature_prefix():
    bars = list(demo_bars(80))
    prefix, whole = Features(), Features()
    expected = [prefix.update(bar) for bar in bars[:40]]
    modified = bars[:40] + [replace(bar, close=100) for bar in bars[40:]]
    assert any(feature is not None for feature in expected)
    assert [whole.update(bar) for bar in modified][:40] == expected


def test_forward_executes_with_only_arrived_price_and_separate_ledger(tmp_path):
    engine = Engine(tmp_path / "forward.sqlite")
    first, second = list(demo_bars(2))
    second = replace(second, time=first.time + timedelta(minutes=1))
    assert second.open != second.close
    engine.on_bar(first, True, forward=True)
    engine.on_bar(second, forward=True)
    assert engine.snapshot()["fills"][0][2] == Costs().terms(second.close, 1, True)[0]
    with pytest.raises(ValueError):
        engine.on_bar(second)


def test_loss_circuit_breaker_latches(tmp_path):
    engine = Engine(tmp_path / "loss.sqlite", Risk(limits=Limits(drawdown_bps=100)))
    first, second, third = list(demo_bars(3))
    engine.on_bar(first, True)
    engine.on_bar(second, True)
    engine.on_bar(replace(third, open=100, close=100), True)
    assert engine.snapshot()["halted"]


def test_upstox_candle_normalization():
    start = datetime(2026, 1, 2, 9, 15, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    row = (start.isoformat(), 100, 102, 99, 101, 17)
    upcoming = ((start + timedelta(minutes=1)).isoformat(), *row[1:])
    result = candles("NSE_EQ|INE669E01016", [upcoming, row, row], start + timedelta(seconds=75))
    assert len(result) == 1
    assert result[0].volume == 17
    assert result[0].time == start + timedelta(minutes=1)


def test_disabled_live_has_no_submission_path():
    with pytest.raises(RuntimeError, match="disabled"):
        DisabledLive().submit()


def test_forward_expires_intent_across_market_gap(tmp_path):
    engine = Engine(tmp_path / "gap.sqlite")
    first, second = list(demo_bars(2))
    engine.on_bar(first, True, forward=True)
    engine.on_bar(second, forward=True)
    assert engine.snapshot()["fill_count"] == 0


def test_stale_prices_and_exchange_closures_do_not_reach_engine():
    bar = next(demo_bars())
    now = bar.time + timedelta(seconds=10)
    opening = (bar.time - timedelta(hours=1)).timestamp() * 1000
    end = (bar.time + timedelta(hours=1)).timestamp() * 1000
    active = [SimpleNamespace(exchange="NSE", start_time=opening, end_time=end)]
    assert latest_fresh([bar], active, now) == bar
    assert latest_fresh([bar], [], now) is None
    assert latest_fresh([bar], active, now + timedelta(minutes=2)) is None


def test_interrupted_fill_rolls_back_and_replays_once(tmp_path, monkeypatch):
    path = tmp_path / "interrupted.sqlite"
    engine = Engine(path)
    first, second = list(demo_bars(2))
    engine.on_bar(first, True)
    execution = engine.execution.fill

    def interrupted(*args):
        execution(*args)
        raise RuntimeError("interrupted before commit")

    monkeypatch.setattr(engine.execution, "fill", interrupted)
    with pytest.raises(RuntimeError, match="interrupted"):
        engine.on_bar(second)
    reopened = Engine(path)
    assert reopened.snapshot()["fill_count"] == 0
    assert reopened.snapshot()["cash"] == 100000
    reopened.on_bar(second)
    assert reopened.snapshot()["fill_count"] == 1
    assert reopened.reconcile()

