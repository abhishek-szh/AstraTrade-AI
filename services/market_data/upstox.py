"""Read-only Upstox SDK adapters. No order submission client is exposed."""
import asyncio
import json
import ssl
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from astra.market import EQUITY, Bar, paise
from packages.shared.upstox_config import isolated_configuration

TIMEOUT = (3, 10)


class BrokerReadError(RuntimeError):
    pass


class Reauthorize(BrokerReadError):
    pass


class BrokerThrottle(BrokerReadError):
    pass


@dataclass(frozen=True)
class Tick:
    instrument: str
    time: datetime
    price: int


def candles(instrument: str, rows: list, now: datetime) -> list[Bar]:
    if not EQUITY.fullmatch(instrument) or now.utcoffset() is None:
        raise ValueError("Expected an NSE equity and zoned clock")
    complete: dict[datetime, Bar] = {}
    for timestamp, opening, high, low, closing, volume, *_ in rows:
        start = datetime.fromisoformat(timestamp)
        if start.utcoffset() is None:
            raise ValueError("Upstox candle timestamp must include an offset")
        closed = start + timedelta(minutes=1)
        if closed <= now:
            bar = Bar(closed, instrument, paise(opening), paise(closing), paise(high), paise(low), int(volume))
            if complete.setdefault(closed, bar) != bar:
                raise ValueError("Conflicting Upstox candles")
    return [complete[t] for t in sorted(complete)]


class ReadOnlyUpstox:
    def __init__(self, token: str) -> None:
        import upstox_client as sdk
        from urllib3.util import Retry

        if not token or any(c.isspace() for c in token):
            raise ValueError("Set UPSTOX_READ_TOKEN to an externally authorized token")
        config = isolated_configuration(sdk, sandbox=False)
        if config.host != "https://api.upstox.com" or not config.verify_ssl:
            raise RuntimeError("Unexpected Upstox read environment")
        config.access_token = token
        class ReadClient(sdk.ApiClient):
            def request(self, method, url, *args, **kwargs):
                address = urlsplit(url)
                if (method != "GET" or address.scheme != "https"
                        or address.netloc not in {"api.upstox.com", "api-hft.upstox.com"}):
                    raise BrokerReadError("Only approved Upstox reads are permitted")
                if address.path == "/v3/user/get-funds-and-margin":
                    kwargs["headers"] = {**kwargs.get("headers", {}), "Api-Version": "3.0"}
                return super().request(method, url, *args, **kwargs)

            def deserialize(self, response, response_type):
                if response_type == "WebsocketAuthRedirectResponse":
                    return sdk.WebsocketAuthRedirectResponse(
                        data=sdk.WebsocketAuthRedirectResponseData(
                            authorized_redirect_uri=self.redirect_uri(response)
                        )
                    )
                return super().deserialize(response, response_type)

            @staticmethod
            def redirect_uri(response):
                data = json.loads(response.data)["data"]
                return data.get("authorized_redirect_uri") or data.get("authorizedRedirectUri")

        self._client = ReadClient(config)
        self._client.rest_client.pool_manager.connection_pool_kw["retries"] = Retry(total=0, redirect=0)
        self._sdk = sdk

    def _read(self, call, *args, **kwargs) -> Any:
        from upstox_client.rest import ApiException

        try:
            return call(*args, _request_timeout=TIMEOUT, **kwargs).data
        except ApiException as exc:
            if exc.status in (401, 403):
                raise Reauthorize("Upstox authorization expired or access is restricted") from None
            if exc.status == 429:
                raise BrokerThrottle("Upstox rate limit reached") from None
            raise BrokerReadError("Upstox read failed") from None
        except Exception:
            raise BrokerReadError("Upstox transport or response failed") from None

    @staticmethod
    def _equity(instrument: str) -> None:
        if not EQUITY.fullmatch(instrument):
            raise ValueError("Only NSE cash equities are supported")

    def search(self, query: str) -> list:
        if not 1 <= len(query.strip()) <= 80:
            raise ValueError("Expected a short instrument query")
        api = self._sdk.InstrumentsApi(self._client)
        return self._read(api.search_instrument, query, segments="NSE_EQ")

    def history(self, instrument: str, start: date, end: date) -> list[Bar]:
        self._equity(instrument)
        if not timedelta(0) <= end - start <= timedelta(days=28):
            raise ValueError("Fetch up to 29 inclusive dates per request")
        api = self._sdk.HistoryV3Api(self._client)
        data = self._read(api.get_historical_candle_data1, instrument, "minutes", "1",
                          end.isoformat(), start.isoformat())
        return candles(instrument, data.candles, datetime.now(timezone.utc))

    def intraday(self, instrument: str) -> list[Bar]:
        self._equity(instrument)
        api = self._sdk.HistoryV3Api(self._client)
        data = self._read(api.get_intra_day_candle_data, instrument, "minutes", "1")
        return candles(instrument, data.candles, datetime.now(timezone.utc))

    def quote(self, instrument: str) -> dict:
        self._equity(instrument)
        api = self._sdk.MarketQuoteV3Api(self._client)
        return self._read(api.get_ltp, instrument_key=instrument)

    def portfolio(self) -> dict:
        api = self._sdk.PortfolioApi(self._client)
        return {"holdings": self._read(api.get_holdings, "2.0"),
                "positions": self._read(api.get_positions, "2.0")}

    def orders(self) -> list:
        return self._read(self._sdk.OrderApi(self._client).get_order_book, "2.0")

    def equity_account(self) -> dict:
        portfolio = self.portfolio()
        funds = self._read(self._sdk.UserApi(self._client).get_user_fund_margin_v3)
        profile = self._read(self._sdk.UserApi(self._client).get_profile, "2.0")
        orders = self.orders()

        def equities(rows):
            return [{"instrument": row.instrument_token,
                     "symbol": getattr(row, "trading_symbol", None) or getattr(row, "tradingsymbol", None),
                     "quantity": row.quantity}
                    for row in rows if EQUITY.fullmatch(row.instrument_token or "")]

        try:
            cash = funds.available_to_trade.cash_available_to_trade.total
        except AttributeError:
            raise BrokerReadError("Missing cash balance in the Upstox response") from None
        return {"available_cash_inr": cash, "profile": {"name": profile.user_name},
                "orders": [{"symbol": order.trading_symbol or order.instrument_token,
                            "quantity": order.quantity, "side": order.transaction_type,
                            "status": order.status, "order_id": order.order_id}
                           for order in orders if EQUITY.fullmatch(order.instrument_token or "")],
                "holdings": equities(portfolio["holdings"]),
                "positions": equities(portfolio["positions"]),
                "as_of": datetime.now(timezone.utc).isoformat()}

    def exchange_timings(self, day: date) -> list:
        api = self._sdk.MarketHolidaysAndTimingsApi(self._client)
        return self._read(api.get_exchange_timings, day.isoformat())

    def _connection(self, market: bool):
        import websocket

        api = self._sdk.WebsocketApi(self._client)
        data = (self._read(api.get_market_data_feed_authorize_v3) if market
                else self._read(api.get_portfolio_stream_feed_authorize, "2.0"))
        url = data.authorized_redirect_uri
        if not url:
            raise BrokerReadError("Missing Upstox WebSocket authorization URL")
        address = urlsplit(url)
        if (address.scheme != "wss" or not address.hostname
                or not (address.hostname == "upstox.com" or address.hostname.endswith(".upstox.com"))
                or address.username or address.password or address.port not in (None, 443)):
            raise BrokerReadError("Unexpected Upstox WebSocket authorization host")
        return websocket.create_connection(url, timeout=20, redirect_limit=0,
                                           sslopt={"cert_reqs": ssl.CERT_REQUIRED, "check_hostname": True})

    async def _messages(self, instrument: str | None) -> AsyncIterator[bytes | str]:
        import websocket

        for attempt in range(5):
            ws = None
            try:
                ws = await asyncio.to_thread(self._connection, instrument is not None)
                if instrument:
                    request = {"guid": uuid4().hex, "method": "sub",
                               "data": {"mode": "ltpc", "instrumentKeys": [instrument]}}
                    await asyncio.to_thread(ws.send_binary, json.dumps(request).encode())
                while True:
                    message = await asyncio.to_thread(ws.recv)
                    if not message:
                        break
                    yield message
            except Reauthorize:
                raise
            except (BrokerReadError, OSError, websocket.WebSocketException):
                pass
            finally:
                if ws is not None:
                    await asyncio.to_thread(ws.close, timeout=1)
            if attempt < 4:
                await asyncio.sleep(min(2 ** attempt, 15))
        raise BrokerReadError("Upstox stream unavailable after reconnect attempts")

    async def ticks(self, instrument: str) -> AsyncIterator[Tick]:
        from upstox_client.feeder.proto.MarketDataFeedV3_pb2 import FeedResponse

        self._equity(instrument)
        previous = None
        async for message in self._messages(instrument):
            if not isinstance(message, bytes):
                continue
            update = FeedResponse.FromString(message)
            if instrument not in update.feeds or not update.feeds[instrument].HasField("ltpc"):
                continue
            quote = update.feeds[instrument].ltpc
            if quote.ltt <= 0 or quote.ltp <= 0:
                continue
            timestamp = datetime.fromtimestamp(quote.ltt / 1000, timezone.utc)
            if not timedelta(0) <= datetime.now(timezone.utc) - timestamp <= timedelta(seconds=30):
                continue
            tick = Tick(instrument, timestamp, paise(quote.ltp))
            if previous and (tick.time < previous.time or tick == previous):
                continue
            previous = tick
            yield tick

    async def order_updates(self) -> AsyncIterator[dict]:
        async for message in self._messages(None):
            value = json.loads(message)
            if isinstance(value, dict) and value.get("update_type") == "order":
                yield value

