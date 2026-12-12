# Implementation status

Status reflects the current repository and the latest verification. For broker-dependent stages, **BLOCKED** means implementation and local tests exist but a real authenticated result is still required. See [verification](verification.md) and [blockers](integration-blockers.md).

| Order | Capability | Status | Evidence or next gate |
|---|---|---|---|
| 1 | Audit real, simulated and missing functionality | VERIFIED | Repository and runtime checks recorded |
| 2 | Upstox OAuth and session security | BLOCKED | Local and SDK contract tests pass. Account owner must authorize a registered Upstox app |
| 3 | Profile, funds, holdings, positions and orders | BLOCKED | SDK contract tests pass; real authorized reads pending |
| 4 | NSE search and persistent watchlist | BLOCKED | Local search filtering and watchlist mutation tested; Upstox response pending |
| 5 | Official historical and live market data | BLOCKED | Historical download path and V3 stream adapters exist; broker data not independently verified |
| 6 | Candle validation and replay | VERIFIED | Local normalization, ordering, malformed input and replay tests. Postgres/Redis deployment remains unverified |
| 7 | Baseline strategies and research | VERIFIED | Local synthetic walk-forward and causal feature tests |
| 8 | LightGBM/XGBoost with realistic market costs | BLOCKED | Synthetic cost sensitivity is executable; permitted datasets and complete broker/exchange cost inputs are still needed |
| 9 | Strategy, risk and paper execution | VERIFIED | Local simulation, reconciliation, concurrency and interruption tests. Remote execution lifecycle is separate |
| 10 | Sandbox submission and cancellation | BLOCKED | SDK transport contract tests only |
| 11 | Autonomous forward paper on real data | BLOCKED | Forward runner and freshness controls exist; no authorized market-hours run |
| 12 | Local reliability and decision latency | VERIFIED | Automated checks and durable local decision benchmark. Broker latency unmeasured |
| 13 | Live-readiness review | BLOCKED | Checklist exists; account-specific broker permission and segregation remain unverified |
| 14 | Disable live orders | VERIFIED | Disabled adapter test and runtime configuration guard |

## Earlier implementation inventory

The following table records the prior prototype's scope. Use the ordered tracker above for the current stage gates.

| Phase | What works | Remaining or unverified |
|---|---|---|
| 0 Repository and research | Upstream version/license and API review, architecture decision, SDK TLS inspection, npm audit and Python requirements audit | Deferred-package audit and Rust comparison |
| 1 Foundation | React/TypeScript/Tailwind, FastAPI, asyncio runner, CI, Windows launcher and Compose sources | Docker and CI remote execution unverified |
| 2 Terminal | Responsive authenticated terminal, candlesticks/equity, one-instrument watchlist, P&L, fills, risk, measured latency, audit, model reports | Browser rendering unverified. No editable watchlist or autonomous broker order view |
| 3 Security | Password and expiring session, strict same-origin mutations, login throttle, audit, TLS in broker adapters | External secret manager and encryption of data volumes depend on host configuration |
| 4 Upstox | Official SDK historical, quote, timing, instrument, holdings, position and order reads. Market V3 and portfolio stream adapters. Sandbox probe and cancellation | Authenticated broker calls, reconnect behavior with broker, broker reconciliation and partial fills unverified |
| 5 Market data | CSV and SDK candle normalization, validation, timezone-aware replay, Postgres archive and optional Redis heartbeat code | Archive and Redis integration unverified. Corporate actions and point-in-time universes depend on data source |
| 6 Features | Causal configurable lookbacks, OHLCV and time/regime indicators, leak regression test | Microstructure and richer market regimes |
| 7 Models | Logistic, LightGBM and XGBoost offline walk-forward. Four simple baselines, calibration diagnostics and reproducible run metadata | Licensed data evaluation, nested tuning, fitted calibration and deployable model registry |
| 8 Backtest | Event engine, intrabar timing separation, costs, position limits, performance metrics and seeded bootstrap | Partial fills, bid/ask depth, price bands, statutory fee schedules and settlement simulation |
| 9 Strategy | Deterministic baseline and expiry of forward intent after a market-data gap | Active model inference, confidence explanation, model-age fallback and configurable regime gates |
| 10 Risk | Cash-funded whole shares, configurable exposure, loss and drawdown stops, order throttle, idempotence and persistent reconciliation/halt | Cash settlement holds and partial-fill reservations |
| 11 Execution | Independent paper, sandbox and disabled-live paths. Durable paper fills and reservation before sandbox requests | Complete broker order lifecycle, reconciliation and restart recovery for uncertain remote orders |
| 12 Autonomous paper | Restart-safe replay without prompts, credential-gated forward runner, terminal, audit and daily report command | Forward broker operation unverified and report scheduling pending |
| 13 Improvement | Candidate reports, per-fold diagnostics and fixed threshold screen, manual review | Outcome-linked drift monitor, scheduled retraining, promotion and rollback |
| 14 Speed | Durable event, isolated feature and risk benchmarks, persisted runner percentiles and offline inference timings | Separate network ingestion and broker execution timings and comparative profiling |
| 15 Observability | Health endpoint, audit, paper metrics and read-feed state transitions | External alerting, structured tracing and authenticated feed smoke |
| 16 Tests | SQLite, concurrent duplicates, interrupted-fill rollback, property invariants, backend/API, causal features, token expiry and sandbox transport tests | Real browser end-to-end, Docker integration, and expanded network disconnect cases |
| 17 Deployment | Dockerfile, Compose, health check, resource limits, backup and Windows instructions | Container and infrastructure runtime verification |
| 18 Live-readiness | Broker and regulatory review checklist. Disabled-live adapter. | Written broker permission, account segregation, current account checks and separate user authorization |
| 19 Documentation | Architecture, setup, API, model, backtesting, risk, deployment, broker, troubleshooting and user guides | Maintain with implementation |
| 20 Validation | 23 tests, lint and type checks, frontend build, authenticated HTTP smoke, backups, three synthetic model runs, simulator and latency benchmarks | Broker credentials, Docker and a browser are required for remaining verification |

