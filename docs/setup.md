# Local setup on Windows

Use Python 3.13, PowerShell 7 and Node 22.12+.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt -r requirements-sandbox.txt -r requirements-models.txt
./scripts/dev.ps1 web
./scripts/dev.ps1 api
```

In a second terminal run `./scripts/dev.ps1 paper`. Open the [terminal](http://127.0.0.1:8766) and sign in with the password you set when starting the API. Run `./scripts/dev.ps1 test` or `./scripts/dev.ps1 bench` from a separate terminal.

The API and paper runner use `ASTRA_DB`, defaulting to `paper.sqlite`. Set the same value and risk variables in both shells. Choose a new ledger for a separate session or instrument. Values in `.env.example` describe the environment. The Windows script reads these values from the process environment.

## Optional Upstox read-only inputs

### View your real Upstox account

1. In [Upstox Developer Apps](https://account.upstox.com/developer/apps), create an app and register the exact callback `http://127.0.0.1:8767/api/upstox/oauth/callback` if accepted by the console. [Upstox OAuth requirements](https://upstox.com/developer/api-documentation/authentication/)
2. In the repository folder run `./Start-AstraTrade.cmd --broker`. Set a local terminal password and enter your Upstox API key and secret at the hidden prompts.
3. Open [broker mode](http://127.0.0.1:8767/), sign in with the local terminal password, then click **Connect Upstox**. Complete login on Upstox. After the browser returns, select **Load broker account**.
4. Search for a company, add it to the watchlist, and download closed historical candles for a date range. The downloaded CSV can be replayed with the paper controls.

The OAuth token is stored in server memory for the associated local session. Disconnect or sign out to discard it. Authorization is required again after restart or expiry. For the legacy read-only Analytics Token path, use `./Start-AstraTrade.cmd --analytics`. Upstox requires a registered static IP for account-specific reads with that token. [Analytics Token instructions](https://upstox.com/developer/api-documentation/analytics-token/)

Account mode displays NSE holdings and positions plus Upstox's reported cash available to trade. The displayed cash is not an authorization or an isolated allocation. Deposits go through Upstox.

For local paper trading without a password, run `Start-AstraTrade.cmd`. It binds to Windows loopback only. The direct API command above still uses password authentication.

For credentials, use [Upstox authorization](https://upstox.com/developer/api-documentation/authentication/). Inject `UPSTOX_READ_TOKEN` into the collector or forward runner process. Keep it separate from the CLI sandbox token. Use a fresh ledger with the forward runner and set `ASTRA_DB` in both the runner and API shells.

```powershell
.venv/Scripts/python.exe -m services.market_data.collect 'NSE_EQ|INE669E01016' 2026-10-01 2026-10-15 > candles.csv
.venv/Scripts/python.exe -m services.trading_engine.runner --upstox 'NSE_EQ|INE669E01016'
```

Pass `--archive` with `DATABASE_URL` if PostgreSQL is configured. The forward runner checks official exchange timings and polls recent V3 one-minute OHLCV, then submits software-only simulated fills. The V3 tick stream and portfolio updates are separate read adapters. Their authenticated operation remains unverified.

