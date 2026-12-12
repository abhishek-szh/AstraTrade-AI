# Architecture and technology selection

| Project | License and integration assessment | Decision |
|---|---|---|
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | LGPL-3.0, with documented deterministic event replay, Rust core and Python bindings. Native wheels and adapter semantics add deployment and testing work. Upstox support was not established. | Preferred candidate if tick replay or multiple venues justify the integration. |
| [QuantConnect LEAN](https://github.com/QuantConnect/Lean) | Apache-2.0, documented C# engine and Python strategy API. Adds .NET or Docker, LEAN data contracts and brokerage integration work. Review data entitlements separately. | Defer. |
| [Upstox Python SDK](https://github.com/upstox/upstox-python) | MIT, broker-owned docs and release channel. Generated client depends on urllib3, websocket-client and protobuf among others. Version 2.31.0 was published on 17 November 2026 and PyPI shows no provenance attestation. | Adopt the official sandbox order client. Keep credentials local, validate the host and test the installed SDK contract. |
| [Freqtrade](https://github.com/freqtrade/freqtrade) | GPL-3.0, maintained crypto trading bot with documented dry-run and FreqAI workflows. Its exchange abstraction and timeframe assumptions center on crypto. | Reference for separating research, dry run and execution. No code copied. |
| [VectorBT](https://github.com/polakowo/vectorbt) | Apache-2.0 with Commons Clause, source available with commercial restrictions. NumPy/pandas/Numba vectorization works for exploratory strategy sweeps. Vectorized research and event fills require explicit parity tests. | Defer. |
| [LightGBM](https://github.com/lightgbm-org/LightGBM) | MIT, C++ core with Python wheel and OpenMP/native runtime considerations. Upstream documentation and releases cover supported platforms and parameters. | Optional challenger. |
| [XGBoost](https://github.com/dmlc/xgboost) | Apache-2.0, C++ core and Python wheels. Native wheel size and optional GPU dependencies increase operational cost. | Optional challenger. |
| [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) | Apache-2.0 with upstream notice and public attribution. Canvas rendering and versioned API fit a small React dashboard. | Adopt with visible attribution. |
| [PyTorch](https://github.com/pytorch/pytorch) | BSD-style license. Native CPU/GPU dependencies increase installation size and model complexity. | Defer until simpler models show a reproducible shortcoming. |

Checked on 22 November 2026. Upstream release references include [NautilusTrader 1.231.0](https://pypi.org/project/nautilus-trader/), [LEAN latest GitHub tag](https://github.com/QuantConnect/Lean/releases/latest), [Freqtrade 2026.10](https://github.com/freqtrade/freqtrade/releases/tag/2026.10), [VectorBT 1.2.1](https://github.com/polakowo/vectorbt/releases/tag/v1.2.1), [LightGBM 4.7.0](https://github.com/lightgbm-org/LightGBM/releases/tag/v4.7.0), [XGBoost 3.4.2 upstream](https://github.com/dmlc/xgboost/releases/tag/v3.4.2), [PyTorch 2.15.0](https://github.com/pytorch/pytorch/releases/tag/v2.15.0) and [Lightweight Charts 5.3.0](https://github.com/tradingview/lightweight-charts/releases/tag/v5.3.0). The terminal retains its tested chart pin and research uses the verified Windows XGBoost wheel pin. Deferred packages are absent from the runtime.

The pinned Upstox SDK's generated WebSocket feeders explicitly disable peer certificate and hostname checks. The read-only adapter uses SDK authorization and its V3 protobuf types, with a separate verified TLS transport. Broker secrets stay out of frontend sessions. [Upstox SDK](https://github.com/upstox/upstox-python) · [Feed authorization](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/)

The review used upstream documentation, release listings and published license terms. Compare concrete resolved versions with advisories and supported runtimes before adding deferred packages. The terminal npm audit reported zero known advisories after updating its build and lint tooling. The pip-audit scan reported no known vulnerabilities for the API, sandbox and model requirement sets. Those scans do not establish the safety of upstream helper behavior, container images, or deferred packages.

## Execution path

The account path starts with local terminal authentication and an Upstox OAuth redirect. A five-minute one-use handshake binds the returned state and cookie to that terminal session. The backend SDK exchanges the code over HTTPS. OAuth tokens stay in process memory, scoped to the session and bounded by the broker's 03:30 IST cutoff. The API strips callback query parameters from the server access log and emits a clean redirect. The authenticated account adapter exposes approved GET reads. The only Upstox POST in this OAuth path exchanges the authorization code. [Upstox authentication](https://upstox.com/developer/api-documentation/authentication/) · [Token expiry](https://upstox.com/developer/api-documentation/get-token/)

The watchlist is persisted in the initial terminal ledger even when a new paper replay is opened. Adding an instrument verifies its identifier against Upstox search. Historical CSV downloads label candles by close time and remain separate from the paper strategy and sandbox order paths.

```mermaid
flowchart LR
    Upstox[Upstox read APIs] --> Data[Market data adapter]
    Replay[Historical replay] --> Runner[Async paper runner]
    Data --> Runner
    Runner --> Risk[Risk service]
    Risk --> Execution[Paper execution]
    Execution --> Ledger[(Transactional paper ledger)]
    Ledger --> API[FastAPI]
    API --> Web[React terminal]
    Research[Offline walk-forward research] --> Reports[Versioned reports]
    Reports --> API
```

```text
Closed-bar file, stream or synthetic replay
  → Event coordinator → independent risk service → paper execution service
          ↕                                          ↕
                      SQLite transaction and fill ledger
                                    ↓
                        Local JSON API → React dashboard

Historical bars → isolated walk-forward training and scoring → replay and metrics
Sandbox CLI → reservation ledger → official Upstox HTTPS SDK → acknowledgment
```

The independent risk and paper execution services are Python modules within one process. SQLite provides the atomic boundary for risk decisions, fills, cash, positions and accepted events. Keeping them in-process avoids distributed state coordination for the single-account prototype. The bar timestamp is normalized to UTC and serves as the unique order and event identity within a ledger. Reconciliation compares the paper account with its fill ledger and latches the stop on mismatch.

The small coordinator provides strategy-specific cash accounting and event ordering using Python and SQLite. It leverages scikit-learn for pipelines and time-series folds, the official broker SDK, React and Lightweight Charts. The initial benchmark measures bar processing and durable commit on a local disk. Rust adoption requires a comparable replay benchmark with equivalent fees, next-open fills, checks, and durability. There is no benchmark evidence yet of a proposed Rust advantage on this workload.

Model features use closed-bar returns through time t. The labels compare the next two opens, so two observations are purged between training and evaluation. Model preprocessing is fitted within each fold. Out-of-sample predictions are stitched chronologically and routed through the same risk and fill logic as the baseline. Training runs offline and the engine uses the moving-average baseline. There is no LLM on the execution path.

## Upstox live-deployment gate

Reviewed 22 November 2026. Upstox's announced April 2026 changes require API order operations to originate from a registered static IP. Upstox documents regular-algo combined order limits of 10 requests per second, 500 per minute and 2,000 per 30 minutes, and exchange registration and an Algo ID for higher-rate algorithms. Confirm exact counting, tagging, change approval and broker-specific configuration for the selected app. [Upstox announcement](https://upstox.com/developer/api-documentation/announcements/algo-trading-circular/) · [Upstox rate limits](https://upstox.com/developer/api-documentation/rate-limiting/)

Confirm approved authorization and renewal for unattended operation, required approvals and delivery-sell authorization with Upstox before considering a live adapter. The supported login and authorization flows determine which steps require a person. Preserve broker confirmations. [Upstox authentication](https://upstox.com/developer/api-documentation/authentication/) · [Upstox app configuration](https://upstox.com/developer/api-documentation/appendix/my-apps-support-for-algo-trading-circular/)

Sandbox support is endpoint-specific. The current probe rehearses order submission with explicit user intent and no live endpoint. A live rollout would require independently verified positions and fills, a durable order state machine for partial fills and uncertain acknowledgments, stale-data checks, and tested emergency cancellation. [Upstox sandbox coverage](https://upstox.com/developer/api-documentation/sandbox/)

