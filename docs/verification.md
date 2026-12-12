# Verification evidence

Run date: 23 November 2026. Browser-facing assets and the FastAPI app were served together over a real loopback HTTP socket. Tests that used mock Upstox transport never contacted an authenticated broker endpoint.

- `GET /` and the built JavaScript bundle returned 200. The bundle contained **Connect Upstox**.
- `GET /api/state` returned 401 before local login and 200 afterward.
- `POST /api/upstox/oauth/start` returned 200 and produced the official authorization URL. No app secret was present in the response.
- A deliberately invalid callback returned 303. Its query string, including the synthetic code, was absent from the Uvicorn access log. This was a local test, and did not exchange a broker code.
- Reconciliation, emergency halt and research API reads returned 200.
- Environment checks found no Upstox app key, app secret, read token or sandbox token. No broker login, authenticated broker response, or sandbox transaction has been verified.

## Stage ledger

| Stage | Files changed in this pass | Tests run and outcome | Limitations and next stage |
|---|---|---|---|
| 1 Audit | requirements, architecture, status and blocker docs | Inspected source, checked environment, ran combined HTTP smoke | Prior account panel was a manual read-token viewer. Paper fills and demo data were simulated; current account values require broker responses. Continue OAuth. |
| 2 OAuth | `services/api/upstox_oauth.py`, API routes, launcher, React, OAuth tests | Local login/start/callback/disconnect, state mismatch, replay rejection, expiry cutoff, official SDK token POST contract and access log redaction passed | Broker accepts redirect and account owner approves before authenticated verification. Continue local account contract. |
| 3 Account | Upstox adapter, API wiring, React account panel, SDK tests | Mocked installed SDK retrieved profile, cash, NSE holdings, positions and orders. Session guards passed | No real figures observed. Continue search/watchlist. |
| 4 Search/watchlist | API, SQLite ledger, React, OAuth integration tests | Matched NSE cash instrument saved, listed and removed; derivative rejected | Upstox search still needs authenticated evidence. Continue historical data. |
| 5 Historical and live data | API downloadable CSV, React, integration tests. Existing SDK stream retained | Authenticated-local history CSV return tested with mocked bars; existing TLS dispatch contract passed | Verify broker OHLCV, live feed and reconnect. Continue source validation. |
| 6 Market pipeline | Existing code reused | Candle timestamp normalization, stale feed and expiry tests ran in full suite | Verify operational PostgreSQL/Redis and source data. Continue baselines. |
| 7 Baselines and ML | Existing causal feature, replay and research code reused | Walk-forward pipeline and causal feature regression passed in full suite | Synthetic evidence. Continue cost sensitivity and licensed dataset work. |
| 8 Model and cost evaluation | Existing model CLI reused | See test results for sensitivity evaluation | Actual broker fees, exchange charges and a permitted historical dataset are required for realistic evaluation. |
| 9 Strategy, risk and paper execution | Existing services reused | Cash invariants, duplicate attempts, fill rollback and reconciliation passed | Broker-specific execution remains separate. Continue sandbox. |
| 10 Sandbox | Existing official SDK placement/cancel paths reused | Mocked SDK tests for sandbox-only routing, cancellation and uncertain acknowledgement passed | No outbound sandbox order. Requires a sandbox app token. |
| 11 Forward paper | Existing forward runner reused | Exchange-window, stale-data and intent-gap tests passed | No market-hours broker run without a permitted authenticated feed. |
| 12 Reliability and latency | Existing benchmark reused | 500 events, durable event p50 4.065 ms, p95 5.295 ms, p99 6.370 ms | Local SQLite benchmark; external latency and outages unmeasured. |
| 13–14 Readiness and disabled live | Readiness, requirements, status and blockers docs | Existing disabled-adapter test passed | Verify account permissions, delivery sell and capital enforcement before seeking separate activation. |

