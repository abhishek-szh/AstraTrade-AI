import importlib.util
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from astra.market import demo_bars
from astra.sandbox import HOST, cancel_probe, place_probe


@unittest.skipUnless(importlib.util.find_spec("upstox_client"), "Install sandbox requirements")
class SandboxTests(unittest.TestCase):
    def test_read_only_account_uses_official_sdk_for_cash_and_positions(self):
        import upstox_client

        from services.market_data.upstox import ReadOnlyUpstox

        rows = [{"instrument_token": "NSE_EQ|INE009A01021", "trading_symbol": "INFY", "quantity": 2},
                {"instrument_token": "NSE_FO|1234", "trading_symbol": "FUT", "quantity": 10}]

        def transport(method, url, **kwargs):
            self.assertEqual(method, "GET")
            if url.endswith("/v3/user/get-funds-and-margin"):
                self.assertEqual(kwargs["headers"]["Api-Version"], "3.0")
                data = {"available_to_trade": {"cash_available_to_trade": {"total": 506.25},
                                               "pledge_available_to_trade": {"total": 9000}}}
            elif url.endswith("/v2/user/profile"):
                data = {"user_name": "Test user"}
            else:
                data = rows
            return SimpleNamespace(data=json.dumps({"status": "success", "data": data}).encode())

        with patch.object(upstox_client.ApiClient, "request", side_effect=transport) as request:
            account = ReadOnlyUpstox("fake").equity_account()
        self.assertEqual(request.call_count, 5)
        self.assertEqual(account["available_cash_inr"], 506.25)
        self.assertEqual([row["symbol"] for row in account["holdings"]], ["INFY"])
        self.assertEqual(len(account["positions"]), 1)
        self.assertEqual(account["profile"], {"name": "Test user"})
        self.assertEqual(len(account["orders"]), 1)

    def test_real_sdk_dispatches_only_to_sandbox_and_never_resubmits(self):
        import upstox_client

        with TemporaryDirectory() as directory:
            path = Path(directory) / "sandbox.sqlite"
            answer = SimpleNamespace(data=SimpleNamespace(order_ids=["ack"]))
            with patch.object(upstox_client.ApiClient, "request", return_value=answer) as transport:
                with patch.object(upstox_client.ApiClient, "deserialize", side_effect=lambda response, _: response):
                    result = place_probe(path, "NSE_EQ|INE669E01016", 500, "fake")
                    with self.assertRaises(ValueError):
                        place_probe(path, "NSE_EQ|INE669E01016", 500, "fake")
                self.assertEqual(result["sandbox_order_ids"], ["ack"])
                transport.assert_called_once()
                self.assertEqual(transport.call_args.args[1], HOST + "/v3/order/place")
                self.assertEqual(transport.call_args.kwargs["body"]["product"], "D")
            canceled = SimpleNamespace(status="success")
            with patch.object(upstox_client.ApiClient, "request", return_value=canceled) as transport:
                with patch.object(upstox_client.ApiClient, "deserialize", side_effect=lambda response, _: response):
                    with self.assertRaises(ValueError):
                        cancel_probe(path, "unrelated", "fake")
                    self.assertEqual(cancel_probe(path, "ack", "fake")["cancellation"], "acknowledged")
                    with self.assertRaises(ValueError):
                        cancel_probe(path, "ack", "fake")
                transport.assert_called_once()
                self.assertEqual(transport.call_args.args[1], HOST + "/v3/order/cancel")

    def test_ambiguous_result_leaves_reservation(self):
        import upstox_client

        with TemporaryDirectory() as directory:
            path = Path(directory) / "sandbox.sqlite"
            with patch.object(upstox_client.ApiClient, "request", side_effect=TimeoutError):
                with self.assertRaises(RuntimeError):
                    place_probe(path, "NSE_EQ|INE669E01016", 500, "fake")
            with closing(sqlite3.connect(path)) as db:
                self.assertIsNone(db.execute("SELECT broker_ids FROM sandbox_probe").fetchone()[0])

    def test_market_authorization_uses_verified_tls_and_no_bearer_on_redirect(self):
        import upstox_client

        from services.market_data.upstox import BrokerReadError, ReadOnlyUpstox

        broker = ReadOnlyUpstox("fake")
        response = SimpleNamespace(data=b'{"data":{"authorized_redirect_uri":"wss://feed.upstox.com/demo"}}')
        with patch.object(upstox_client.ApiClient, "request", return_value=response):
            with patch("websocket.create_connection") as socket:
                broker._connection(True)
                self.assertEqual(socket.call_args.args, ("wss://feed.upstox.com/demo",))
                self.assertTrue(socket.call_args.kwargs["sslopt"]["check_hostname"])
                self.assertNotIn("header", socket.call_args.kwargs)
            with self.assertRaises(BrokerReadError):
                broker._client.request("POST", "https://api.upstox.com/v3/order/place")

    def test_expired_read_token_requires_explicit_reauthorization(self):
        import upstox_client
        from upstox_client.rest import ApiException

        from services.market_data.upstox import ReadOnlyUpstox, Reauthorize

        broker = ReadOnlyUpstox("fake")
        with patch.object(upstox_client.ApiClient, "request", side_effect=ApiException(status=401)):
            with self.assertRaises(Reauthorize):
                broker.quote("NSE_EQ|INE669E01016")


@unittest.skipUnless(importlib.util.find_spec("sklearn"), "Install research requirements")
class ResearchTests(unittest.TestCase):
    def test_walk_forward_produces_metrics(self):
        from astra.research import evaluate

        report = evaluate(demo_bars())
        self.assertGreater(report["holdout_predictions"], 0)
        self.assertTrue(0 <= report["brier_score"] <= 1)
        self.assertGreater(report["inference_us_p95"], 0)
        self.assertEqual(report["cash_baseline"]["net_return"], 0)

