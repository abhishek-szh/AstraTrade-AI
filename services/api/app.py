import asyncio
import hashlib
import hmac
import io
import csv
import os
import secrets
from collections import deque
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool

from astra.engine import Engine
from astra.market import EQUITY, demo_bars, parse_bars
from astra.replay import metrics
from astra.risk import configured_risk
from services.trading_engine.runner import process
from services.market_data.upstox import BrokerReadError, BrokerThrottle, ReadOnlyUpstox, Reauthorize
from services.api.upstox_oauth import CALLBACK, ExchangeFailed, OAuthConfig, RedactCallbackQuery, expiration

ROOT = Path(__file__).resolve().parents[2]
SESSION_TTL = 8 * 3600
OAUTH_TTL = 300


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class PaperRequest(BaseModel):
    csv: str | None = Field(default=None, max_length=1_000_000)


class WatchRequest(BaseModel):
    instrument: str = Field(max_length=40)
    symbol: str = Field(min_length=1, max_length=80)


def digest(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


def create_app(db=None, password=None, origin=None):
    origin = origin or os.environ.get("ASTRA_PUBLIC_ORIGIN", "http://127.0.0.1:8766")
    public = urlsplit(origin)
    if public.scheme not in {"http", "https"} or not public.hostname or public.path or public.query or public.fragment:
        raise ValueError("ASTRA_PUBLIC_ORIGIN must be an HTTP(S) origin")
    secure = public.scheme == "https"
    local_mode = os.environ.get("ASTRA_LOCAL_NO_PASSWORD") == "1"
    client_id = os.environ.get("UPSTOX_CLIENT_ID")
    secret = os.environ.get("UPSTOX_CLIENT_SECRET")
    oauth = OAuthConfig(client_id, secret, origin + CALLBACK) if client_id and secret and not local_mode else None
    if local_mode and origin != "http://127.0.0.1:8766":
        raise ValueError("Passwordless mode requires the local launcher origin")
    if not secure and public.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Non-loopback terminal origins require HTTPS")

    @asynccontextmanager
    async def lifespan(app):
        secret = password if password is not None else os.environ.get("ASTRA_PASSWORD", "")
        if not local_mode and len(secret) < 12:
            raise RuntimeError("Set ASTRA_PASSWORD to at least 12 characters")
        if os.environ.get("LIVE_TRADING", "false").lower() != "false":
            raise RuntimeError("Live execution is disabled")
        app.state.engine = Engine(db or os.environ.get("ASTRA_DB", "paper.sqlite"), configured_risk())
        app.state.account_store = app.state.engine
        app.state.salt = secrets.token_bytes(16)
        app.state.password_digest = digest(secret, app.state.salt)
        app.state.sessions = {}
        app.state.upstox_tokens = {}
        app.state.oauth_flows = {}
        app.state.oauth_pending = {}
        app.state.oauth_attempts = deque()
        app.state.attempts = deque()
        app.state.paper_task = None
        app.state.paper_status = {"status": "idle", "processed": 0, "total": 0}
        app.state.paper_lock = asyncio.Lock()
        try:
            yield
        finally:
            if app.state.paper_task and not app.state.paper_task.done():
                app.state.paper_task.cancel()
                await asyncio.gather(app.state.paper_task, return_exceptions=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RedactCallbackQuery)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[public.hostname, "localhost", "127.0.0.1"])

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_request, _error):
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    @app.middleware("http")
    async def security(request: Request, call_next):
        if local_mode and (not request.client or request.client.host != "127.0.0.1"
                           or request.headers.get("host") != "127.0.0.1:8766"):
            return Response(status_code=403)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get("origin") != origin or request.headers.get("x-astra-control") != "1":
                return Response(status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'"
        )
        return response

    def require_session(request: Request) -> str:
        if local_mode:
            return ""
        token = request.cookies.get("astra_session", "")
        expiry = app.state.sessions.get(token, 0)
        if expiry <= monotonic():
            app.state.sessions.pop(token, None)
            app.state.upstox_tokens.pop(token, None)
            raise HTTPException(401, "Sign in to continue")
        return token

    @app.get("/health")
    async def health():
        try:
            await run_in_threadpool(app.state.engine.check_storage)
        except Exception:
            raise HTTPException(503, "Storage unavailable") from None
        return {"status": "ready", "mode": "paper", "live_trading": False}

    @app.post("/api/login")
    async def login(payload: Login, request: Request, response: Response):
        if local_mode:
            raise HTTPException(404)
        now = monotonic()
        attempts = app.state.attempts
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 8:
            raise HTTPException(429, "Too many attempts", headers={"Retry-After": "60"})
        attempts.append(now)
        candidate = await run_in_threadpool(digest, payload.password, app.state.salt)
        matches = hmac.compare_digest(candidate, app.state.password_digest)
        await run_in_threadpool(app.state.engine.audit, "login", "success" if matches else "denied")
        if not matches:
            raise HTTPException(401, "Invalid credentials")
        sessions = app.state.sessions
        old = request.cookies.get("astra_session")
        app.state.sessions = {key: value for key, value in sessions.items() if value > now and key != old}
        app.state.upstox_tokens = {key: value for key, value in app.state.upstox_tokens.items()
                                   if key in app.state.sessions}
        app.state.oauth_pending = {key: value for key, value in app.state.oauth_pending.items()
                                   if key in app.state.sessions}
        token = secrets.token_urlsafe(32)
        app.state.sessions[token] = now + SESSION_TTL
        response.set_cookie("astra_session", token, max_age=SESSION_TTL, secure=secure,
                            httponly=True, samesite="strict")
        return {"signed_in": True}

    @app.post("/api/logout")
    async def logout(request: Request, response: Response):
        if local_mode:
            raise HTTPException(404)
        session_id = require_session(request)
        app.state.sessions.pop(session_id, None)
        app.state.upstox_tokens.pop(session_id, None)
        app.state.oauth_pending.pop(session_id, None)
        response.delete_cookie("astra_session", secure=secure, httponly=True, samesite="strict")
        return {"signed_in": False}

    @app.get("/api/state")
    async def state(request: Request):
        session_id = require_session(request)
        engine = app.state.engine
        result = await run_in_threadpool(engine.terminal_snapshot)
        result["password_required"] = not local_mode
        token = app.state.upstox_tokens.get(session_id)
        connected = bool(token and token[1] > datetime.now(timezone.utc))
        result["upstox_oauth_enabled"] = oauth is not None
        result["upstox_oauth_connected"] = connected
        result["upstox_account_configured"] = not local_mode and (
            connected if oauth else bool(os.environ.get("UPSTOX_READ_TOKEN")))
        result["paper_run"] = dict(app.state.paper_status)
        result["broker"] = result["feed_status"] or "No Upstox feed connected"
        if result["broker"] == "fresh" and result["bars"]:
            observed = datetime.fromisoformat(result["bars"][-1][0])
            if datetime.now(timezone.utc) - observed > timedelta(seconds=90):
                result["broker"] = "No recent feed data"
        result["analytics"] = metrics(row[2] for row in result["equity_history"])
        del result["equity_history"]
        return result

    def account_reader(request):
        session_id = require_session(request)
        if local_mode:
            raise HTTPException(403, "Start AstraTrade in authenticated broker mode")
        if oauth:
            grant = app.state.upstox_tokens.get(session_id)
            if not grant or grant[1] <= datetime.now(timezone.utc):
                app.state.upstox_tokens.pop(session_id, None)
                raise HTTPException(403, "Connect your Upstox account again")
            token = grant[0]
        else:
            token = os.environ.get("UPSTOX_READ_TOKEN")
        if not token:
            raise HTTPException(503, "Set the Upstox read-only token in the backend")
        try:
            return ReadOnlyUpstox(token)
        except ValueError:
            raise HTTPException(503, "Invalid broker token configuration") from None

    @app.post("/api/upstox/oauth/start")
    async def oauth_start(request: Request, response: Response):
        session_id = require_session(request)
        if not oauth:
            raise HTTPException(503, "Upstox OAuth is not configured")
        now = monotonic()
        attempts = app.state.oauth_attempts
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 8:
            raise HTTPException(429, "Too many authorization requests. Try again shortly.")
        attempts.append(now)
        app.state.oauth_flows = {
            key: flow for key, flow in app.state.oauth_flows.items()
            if flow[2] > now and flow[0] != session_id
        }
        cookie, state = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        app.state.oauth_flows[cookie] = (session_id, state, now + OAUTH_TTL, datetime.now(timezone.utc))
        app.state.oauth_pending[session_id] = cookie
        response.set_cookie("astra_upstox_flow", cookie, max_age=OAUTH_TTL, path=CALLBACK,
                            secure=secure, httponly=True, samesite="lax")
        return {"authorization_url": oauth.authorize(state)}

    @app.get(CALLBACK)
    async def oauth_callback(request: Request):
        def finish(status):
            redirect = RedirectResponse("/?upstox=" + status, status_code=303)
            redirect.delete_cookie("astra_upstox_flow", path=CALLBACK, secure=secure,
                                   httponly=True, samesite="lax")
            return redirect

        if not oauth:
            raise HTTPException(404)
        cookie = request.cookies.get("astra_upstox_flow", "")
        flow = app.state.oauth_flows.pop(cookie, None)
        params = request.query_params
        code, state = params.getlist("code"), params.getlist("state")
        if not flow or flow[2] <= monotonic() or len(state) != 1 or not state[0].isascii():
            return finish("invalid")
        session_id, expected, _, started = flow
        if not hmac.compare_digest(state[0], expected) or app.state.sessions.get(session_id, 0) <= monotonic():
            return finish("invalid")
        if "error" in params:
            return finish("denied")
        if len(code) != 1 or not code[0] or len(code[0]) > 2048:
            return finish("invalid")
        try:
            token = await run_in_threadpool(oauth.exchange, code[0])
        except ExchangeFailed:
            return finish("failed")
        cutoff = expiration(started)
        if (app.state.sessions.get(session_id, 0) <= monotonic()
                or app.state.oauth_pending.get(session_id) != cookie
                or cutoff <= datetime.now(timezone.utc)):
            return finish("invalid")
        app.state.oauth_pending.pop(session_id, None)
        app.state.upstox_tokens[session_id] = (token, cutoff)
        await run_in_threadpool(app.state.engine.audit, "upstox_oauth", "connected")
        return finish("connected")

    @app.post("/api/upstox/oauth/disconnect")
    async def oauth_disconnect(request: Request):
        session_id = require_session(request)
        if not oauth:
            raise HTTPException(404)
        app.state.upstox_tokens.pop(session_id, None)
        app.state.oauth_pending.pop(session_id, None)
        app.state.oauth_flows = {key: flow for key, flow in app.state.oauth_flows.items()
                                if flow[0] != session_id}
        return {"connected": False}

    async def broker_read(action, *args):
        try:
            return await run_in_threadpool(action, *args)
        except Reauthorize:
            raise HTTPException(403, "Upstox denied this read. Check the token and registered static IP.") from None
        except BrokerThrottle:
            raise HTTPException(429, "Upstox rate limit reached") from None
        except BrokerReadError:
            raise HTTPException(502, "The Upstox read could not be completed") from None

    @app.get("/api/upstox/account")
    async def upstox_account(request: Request):
        return await broker_read(account_reader(request).equity_account)

    @app.get("/api/upstox/search")
    async def upstox_search(request: Request, q: str = Query(min_length=1, max_length=80)):
        query = q.strip()
        if not query:
            raise HTTPException(422, "Enter a company name or NSE symbol")
        rows = await broker_read(account_reader(request).search, query)
        return [{"instrument": row["instrument_key"], "name": row.get("name"),
                 "symbol": row.get("trading_symbol")}
                for row in rows if EQUITY.fullmatch(row.get("instrument_key") or "")][:20]

    @app.get("/api/upstox/watchlist")
    async def watchlist(request: Request):
        account_reader(request)
        return await run_in_threadpool(app.state.account_store.watchlist)

    @app.post("/api/upstox/watchlist")
    async def add_watch(payload: WatchRequest, request: Request):
        if not EQUITY.fullmatch(payload.instrument):
            raise HTTPException(422, "Select an NSE cash equity")
        rows = await broker_read(account_reader(request).search, payload.symbol.strip())
        match = next((item for item in rows if item.get("instrument_key") == payload.instrument), None)
        if match is None:
            raise HTTPException(404, "Upstox did not return this instrument")
        try:
            await run_in_threadpool(app.state.account_store.set_watch, payload.instrument,
                                    match.get("trading_symbol") or payload.instrument, match.get("name"))
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        return await run_in_threadpool(app.state.account_store.watchlist)

    @app.delete("/api/upstox/watchlist")
    async def remove_watch(request: Request, instrument: str = Query(max_length=40)):
        account_reader(request)
        if not EQUITY.fullmatch(instrument):
            raise HTTPException(422, "Select an NSE cash equity")
        await run_in_threadpool(app.state.account_store.set_watch, instrument)
        return await run_in_threadpool(app.state.account_store.watchlist)

    @app.get("/api/upstox/history")
    async def history(request: Request, instrument: str, start: date, end: date):
        reader = account_reader(request)
        if not EQUITY.fullmatch(instrument) or not timedelta(0) <= end - start <= timedelta(days=7):
            raise HTTPException(422, "Select an NSE cash equity and up to eight inclusive dates")
        bars = await broker_read(reader.history, instrument, start, end)
        if not bars:
            raise HTTPException(404, "Upstox returned no closed candles for these dates")
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(("timestamp", "instrument", "open", "close", "high", "low", "volume"))
        for bar in bars:
            writer.writerow((bar.time.isoformat(), bar.instrument, bar.open / 100, bar.close / 100,
                             bar.high / 100 if bar.high is not None else "",
                             bar.low / 100 if bar.low is not None else "", bar.volume))
        return Response(buffer.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="upstox-candles.csv"'})

    async def run_replay(engine, bars):
        try:
            for count, bar in enumerate(bars, 1):
                await process(engine, bar)
                app.state.paper_status["processed"] = count
                await asyncio.sleep(0.025)
            matched = await run_in_threadpool(engine.reconcile)
            app.state.paper_status["status"] = "complete" if matched else "failed"
        except Exception:
            app.state.paper_status["status"] = "failed"
            await run_in_threadpool(engine.halt)

    @app.post("/api/paper-run", status_code=202)
    async def start_paper_run(payload: PaperRequest, request: Request):
        require_session(request)
        async with app.state.paper_lock:
            running = app.state.paper_task
            if running and not running.done():
                raise HTTPException(409, "A paper replay is already running")
            try:
                bars = list(demo_bars()) if payload.csv is None else list(parse_bars(io.StringIO(payload.csv)))
                if not 1 <= len(bars) <= 5000:
                    raise ValueError
                if any(a.instrument != b.instrument or a.time >= b.time for a, b in zip(bars, bars[1:])):
                    raise ValueError
            except (ValueError, ArithmeticError, KeyError, TypeError):
                raise HTTPException(422, "Use 1 to 5,000 ordered CSV bars for one NSE equity") from None
            current = Path(app.state.engine.path).resolve().parent
            engine = await run_in_threadpool(Engine, current / f"paper-run-{uuid4().hex}.sqlite",
                                             configured_risk())
            app.state.engine = engine
            app.state.paper_status = {"status": "running", "processed": 0, "total": len(bars)}
            app.state.paper_task = asyncio.create_task(run_replay(engine, bars))
            return {"status": "running"}

    @app.post("/api/halt")
    async def halt(request: Request):
        require_session(request)
        await run_in_threadpool(app.state.engine.halt)
        return {"halted": True}

    @app.post("/api/reconcile")
    async def reconcile(request: Request):
        require_session(request)
        return {"matches": await run_in_threadpool(app.state.engine.reconcile)}

    @app.get("/api/research")
    async def research(request: Request):
        require_session(request)
        from astra.registry import reports

        return await run_in_threadpool(reports, Path(os.environ.get("ASTRA_REPORTS", "artifacts")))

    dist = ROOT / "apps" / "web" / "dist"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/")
    async def index():
        if not (dist / "index.html").is_file():
            raise HTTPException(503, "Build apps/web before starting the API")
        return FileResponse(dist / "index.html")

    return app


app = create_app()

