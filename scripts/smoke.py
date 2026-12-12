import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep

import httpx
import uvicorn

from astra.engine import Engine
from astra.market import demo_bars
from services.api.app import create_app


def main():
    with TemporaryDirectory() as location:
        db = Path(location) / "paper.sqlite"
        os.environ["ASTRA_REPORTS"] = str(Path(location) / "reports")
        os.environ["UPSTOX_CLIENT_ID"] = "smoke-test-app"
        os.environ["UPSTOX_CLIENT_SECRET"] = "smoke-test-secret"
        engine = Engine(db)
        for bar in demo_bars(55):
            engine.on_bar(bar)
        password = secrets.token_urlsafe(24)
        origin = "http://127.0.0.1:18766"
        app = create_app(db, password, origin)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18766, log_level="info"))
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.05)
            assert server.started, "API failed to start"
            headers = {"Origin": origin, "X-Astra-Control": "1"}
            with httpx.Client(base_url=origin, trust_env=False) as client:
                index = client.get("/").raise_for_status()
                assert "AstraTrade Terminal" in index.text
                asset = index.text.split('src="')[1].split('"')[0]
                assert "Connect Upstox" in client.get(asset).raise_for_status().text
                assert client.get("/api/state").status_code == 401
                client.post("/api/login", json={"password": password}, headers=headers).raise_for_status()
                state = client.get("/api/state").raise_for_status().json()
                assert state["fill_count"] and len(state["candles"]) == 55
                assert state["upstox_oauth_enabled"] and not state["upstox_oauth_connected"]
                start = client.post("/api/upstox/oauth/start", headers=headers).raise_for_status()
                assert start.json()["authorization_url"].startswith("https://api.upstox.com/v2/login/")
                assert "smoke-test-secret" not in start.text
                rejected = client.get("/api/upstox/oauth/callback?code=redaction-test-code&state=wrong")
                assert rejected.headers["location"] == "/?upstox=invalid"
                assert client.post("/api/reconcile", headers=headers).json()["matches"]
                assert client.post("/api/halt", headers=headers).json()["halted"]
                assert client.get("/api/state").json()["halted"]
                client.get("/api/research").raise_for_status()
            print("Local terminal HTTP smoke passed")
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    main()

