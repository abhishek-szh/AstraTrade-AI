import os
import sqlite3
import uuid
from contextlib import closing

from packages.shared.upstox_config import isolated_configuration

from .market import EQUITY
from .risk import Costs, STARTING_CASH

HOST = "https://api-sandbox.upstox.com"


def _client(token):
    token = token or os.environ.get("UPSTOX_SANDBOX_TOKEN")
    if not token or any(character.isspace() for character in token):
        raise ValueError("Set a valid UPSTOX_SANDBOX_TOKEN")

    import upstox_client
    from urllib3.util import Retry

    config = isolated_configuration(upstox_client, sandbox=True)
    if not config.sandbox or config.host != HOST or config.order_host != HOST:
        raise RuntimeError("Unexpected SDK sandbox hosts")
    config.access_token = token
    client = upstox_client.ApiClient(config)
    client.rest_client.pool_manager.connection_pool_kw["retries"] = Retry(total=0, redirect=0)
    return upstox_client, client


def place_probe(path, instrument, limit, token=None):
    if not EQUITY.fullmatch(instrument) or type(limit) is not int or not 0 < limit:
        raise ValueError("Expected an NSE equity and positive limit in paise")
    _, fee = Costs(slip_bps=0).terms(limit, 1, True)
    if limit + fee > STARTING_CASH:
        raise ValueError("Expected an affordable limit")
    upstox_client, client = _client(token)
    body = upstox_client.PlaceOrderV3Request(
        quantity=1, product="D", validity="DAY", price=limit / 100,
        tag=uuid.uuid4().hex, instrument_token=instrument, order_type="LIMIT",
        transaction_type="BUY", disclosed_quantity=0, trigger_price=0.0,
        is_amo=False, slice=False,
    )
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS sandbox_probe "
                       "(id INTEGER PRIMARY KEY CHECK(id=1), tag TEXT, instrument TEXT, "
                       "limit_paise INTEGER, broker_ids TEXT)")
            cursor = db.execute("INSERT OR IGNORE INTO sandbox_probe VALUES (1, ?, ?, ?, NULL)",
                                (body.tag, instrument, limit))
            if cursor.rowcount != 1:
                raise ValueError("This sandbox ledger already has a submission attempt")
        try:
            response = upstox_client.OrderApiV3(client).place_order(body, _request_timeout=(3, 10))
            ids = response.data.order_ids
            if not ids:
                raise RuntimeError("Missing order IDs")
        except Exception:
            raise RuntimeError("Sandbox acknowledgment unavailable. Review the reserved tag in the "
                               "ledger and reconcile with Upstox before any further test.") from None
        with db:
            db.execute("UPDATE sandbox_probe SET broker_ids=?", (",".join(ids),))
        return {"tag": body.tag, "sandbox_order_ids": ids}


def cancel_probe(path, order_id, token=None):
    from pathlib import Path

    if not Path(path).is_file():
        raise ValueError("Sandbox reservation ledger is missing")
    sdk, client = _client(token)
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT broker_ids FROM sandbox_probe WHERE id=1").fetchone()
            if not row or not row[0] or order_id not in row[0].split(","):
                raise ValueError("Order ID was not acknowledged in this sandbox ledger")
            db.execute("CREATE TABLE IF NOT EXISTS sandbox_cancel (id TEXT PRIMARY KEY, state TEXT)")
            attempt = db.execute("INSERT OR IGNORE INTO sandbox_cancel VALUES (?, 'uncertain')",
                                 (order_id,))
            if not attempt.rowcount:
                raise ValueError("Cancellation already attempted. Reconcile in Upstox.")
        try:
            response = sdk.OrderApiV3(client).cancel_order(order_id, _request_timeout=(3, 10))
            if response.status != "success":
                raise RuntimeError("Missing sandbox cancellation acknowledgment")
        except Exception:
            raise RuntimeError("Cancellation acknowledgment unavailable. Reconcile in Upstox.") from None
        with db:
            db.execute("UPDATE sandbox_cancel SET state='acknowledged' WHERE id=?", (order_id,))
    return {"sandbox_order_id": order_id, "cancellation": "acknowledged"}

