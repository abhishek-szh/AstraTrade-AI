# AstraTrade AI

An event-driven **paper-trading and research workbench for NSE cash equities**. Replay a strategy against a ₹1,000 simulated account, inspect each fill in the dashboard, and compare model signals against deterministic baselines.

**Stack** · Python · FastAPI · React · TypeScript · SQLite · Upstox SDK · scikit-learn · LightGBM · XGBoost

[Run the demo](#run-the-demo) · [Architecture](docs/architecture.md) · [Verification](docs/verification.md) · [Broker integration status](docs/implementation-status.md)

## Choose a workflow

| Goal | Starting point |
| --- | --- |
| Replay a simulated session | [Demo setup](#run-the-demo) |
| Understand fees, fills and limits | [Risk controls](docs/risk-controls.md) and [API](docs/api.md) |
| Evaluate results on historical data | [Backtesting](docs/backtesting.md) and [model training](docs/model-training.md) |
| Reproduce the automated checks | [CI workflow](.github/workflows/ci.yml) |

## Run the demo

From the repository root on Windows, in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run build
.\Start-AstraTrade.cmd
```

Open [the local terminal](http://127.0.0.1:8766/) and select **Run demo**. The dashboard shows the equity curve, simulated fills, fees, and an audit log. **Replay CSV** starts a separate run from your own candle data. See the [user guide](docs/user-guide.md) and [Upstox setup](docs/setup.md) for other modes.

## Engineering highlights

| Area | Implementation |
| --- | --- |
| **Deterministic execution** | Closed-bar decisions fill at the next bar open in replay. Cash, positions, and the fill ledger update in one SQLite transaction. |
| **Risk controls** | Cash-funded whole shares, configurable exposure and loss limits, duplicate protection, reconciliation, and a persistent emergency stop. |
| **Broker integration** | Official Upstox OAuth, read-only account calls, NSE search and historical downloads. Sandbox order placement is separately scoped. |
| **Model evaluation** | Causal features, walk-forward validation, cost assumptions, calibration diagnostics, and comparison against simpler baselines. |

The [recorded local run](docs/test-results.md) passed **33 tests** and served the frontend and FastAPI API together over HTTP. The local replay benchmark processed 500 events at **5.3 ms p95**, including the durable SQLite commit. Broker tests used mocked transport. Real authenticated broker verification is pending, synthetic research results provide no evidence of profitability, and live order execution is disabled.

## Repository layout

```text
astra/
  __main__.py           CLI and latency benchmark
  market.py            Bar validation, CSV input and demo data
  engine.py            Event coordination and SQLite ledger
  risk.py              Cash and position limits
  execution.py         Paper fill service
  sandbox.py           Official Upstox order probe
  replay.py            Historical simulation and performance metrics
  research.py          Offline walk-forward training and evaluation
  server.py            Loopback dashboard and session controls
apps/web/              Current React and TypeScript terminal
services/api/           FastAPI, sessions and Upstox OAuth
services/market_data/   Read-only Upstox adapters and candle handling
dashboard/             Legacy loopback dashboard
docs/                  Architecture, broker requirements and licenses
tests/                 Engine, research and SDK integration tests
```

## Legacy dashboard and CLI setup

Use Python 3.13 (tested), Node 22.12+ or 26, and npm. From the project root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-research.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-sandbox.txt
npm.cmd --prefix dashboard ci
npm.cmd --prefix dashboard run build
```

The engine uses the Python standard library. Install research and sandbox dependencies only for the corresponding commands. Keep the SDK in a virtual environment. Its transitive legacy `uuid` package can shadow the standard library if installed into a directory prepended to `PYTHONPATH`.

## Run

In one terminal, open the [local dashboard](http://127.0.0.1:8765) after running:

```powershell
.\.venv\Scripts\python.exe -m astra serve
```

In a second terminal:

```powershell
.\.venv\Scripts\python.exe -m astra paper --interval 0.15
.\.venv\Scripts\python.exe -m astra reconcile
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m astra bench
```

Without a CSV the commands generate deterministic synthetic bars. Use a distinct database for each session or instrument. Replaying the same data into a session is idempotent. The dashboard polls the account and offers an emergency stop and ledger reconciliation. Emergency stop cancels queued paper intent and blocks subsequent fills, while retaining existing holdings and continuing to mark equity. A new session starts with a new database.

## Historical backtest and model evaluation

```csv
timestamp,instrument,open,close
2025-07-01T15:30:00+05:30,NSE_EQ|INE669E01016,125.15,126.20
2025-07-02T15:30:00+05:30,NSE_EQ|INE669E01016,126.25,127.50
```

Supply closed bars with their close timestamps, chronological order, one instrument, and prices in INR. Use a consistent validated data source. The loader does not normalize exchange holidays, splits or dividends. Use a new database if changing instruments or testing a different dataset.

```powershell
.\.venv\Scripts\python.exe -m astra backtest --csv candles.csv
.\.venv\Scripts\python.exe -m astra research --csv candles.csv
Get-Content candles.csv | .\.venv\Scripts\python.exe -m astra paper --stdin --db imported.sqlite
```

The CSV stream can come from a separate producer that emits each closed bar as it arrives. The paper engine simulates the prior signal at the next bar's recorded open when it receives that bar. This models bar replay. Real-time execution, spread, volume, liquidity, queue position and partial fills require separate market data and fill modeling. The Upstox SDK is used for the sandbox order probe only.

The default strategy compares 5- and 20-bar means. Research fits logistic regression, compares it with the moving average and cash baselines on the same out-of-sample window, and reports return, drawdown, Brier score, reliability bins, and single-row inference latency. It needs at least 100 bars and both label classes in every training fold. Optional challengers can be installed in the research environment and selected with `--model lightgbm` or `--model xgboost`. Use them after establishing a baseline and keep a final untouched dataset when selecting a model or threshold.

Default costs are a combined 25 bps per side, with a ₹1 minimum fee, plus 10 bps of adverse slippage. These are simulation assumptions. The CLI accepts `--fee-bps`, `--slip-bps` and `--min-fee-paise`. For a custom paper ledger, pass the same settings to the dashboard, stop, and reconciliation commands. Before drawing conclusions, calibrate assumptions for brokerage, exchange and regulatory fees, STT, GST, stamp duty and delivery sell charges, and use conservative sensitivity runs. Outstanding holdings are valued at estimated net liquidation proceeds. Synthetic results demonstrate plumbing and carry no evidence of profitability.

## Upstox sandbox

Create an app and generate a sandbox token using the official [Upstox sandbox instructions](https://upstox.com/developer/api-documentation/sandbox/). Use a sandbox-supported instrument and tick-aligned limit. Pass the credential through the session environment without recording it in source or shell history. For PowerShell 7+:

```powershell
$env:UPSTOX_SANDBOX_TOKEN = Read-Host -MaskInput 'Upstox sandbox token'
.\.venv\Scripts\python.exe -m astra sandbox --instrument 'NSE_EQ|INE669E01016' --limit-inr 120.00 --submit
Remove-Item Env:UPSTOX_SANDBOX_TOKEN
```

The explicit probe submits a single cash-delivery limit buy, reserves it in a separate SQLite ledger before sending, and records broker order IDs on acknowledgment. Acknowledgment means acceptance of the request. Verify the order outcome in the sandbox. A timeout leaves the ledger reserved and the command blocks further submissions against it. Sandbox order state is separate from the simulated paper account. Automated tests dispatch the real SDK through a mocked transport. Broker round-trip verification requires a valid sandbox credential.

See [architecture and broker requirements](docs/architecture.md) and the [dependency inventory](docs/dependencies.md).
