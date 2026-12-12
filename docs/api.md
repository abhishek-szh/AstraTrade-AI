# Terminal API

| Route | Purpose |
|---|---|
| GET /health | Local database readiness and disabled-live state |
| POST /api/login | Exchange a JSON password for an HttpOnly session cookie |
| POST /api/logout | Revoke this session |
| GET /api/state | Current positions, P&L, candles, fills, ledger controls, audit and latency |
| GET /api/research | Recent offline training reports |
| POST /api/reconcile | Check ledger balances and halt on mismatch |
| POST /api/halt | Persistently stop new paper fills |
| POST /api/paper-run | Start a fresh paper replay. Send an empty JSON object for demo data, or a `csv` string for historical candles |
| POST /api/upstox/oauth/start | Return the official authorization URL and set a short-lived callback cookie |
| GET /api/upstox/oauth/callback | Consume the session-bound state and exchange the code on the server |
| POST /api/upstox/oauth/disconnect | Drop the current browser session's broker credential locally |
| GET /api/upstox/account | Retrieve broker profile, cash, NSE holdings, positions and orders |
| GET /api/upstox/search | Search NSE cash equity instruments through Upstox |
| GET, POST, DELETE /api/upstox/watchlist | View, add, or remove persisted NSE watchlist entries |
| GET /api/upstox/history | Download a bounded date range of broker OHLCV data |

The frontend uses the same origin as FastAPI. POST requests require the configured Origin and the `X-Astra-Control: 1` header. All account and research data routes require a session. Cookies use SameSite Strict and become Secure with an HTTPS origin. Sessions expire after eight hours or on process restart. The process-wide authentication throttle limits password attempts. Use a single API worker. Never put a broker token in a browser or build argument.

