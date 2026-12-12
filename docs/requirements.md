# Requirements

AstraTrade is a personal NSE cash-equity trading application. Build on the existing FastAPI, React, SQLite ledger, and official Upstox SDK. Separate paper replay, sandbox transactions, account reads, and production orders in the UI, credentials, and execution paths.

## Verification gates

- **OAuth:** The registered callback uses one-time state, a browser-bound handshake, the official authorization-code exchange, and an expiring local session. Only Upstox handles broker sign-in. Local evidence exercises the full control flow with the exchange mocked. Broker evidence requires the account owner completing authorization and a successful authenticated response.
- **Account:** Display broker-sourced profile, reported cash, NSE holdings, positions, and orders. Missing, unauthorized, and unavailable responses must surface explicitly.
- **Watchlist and data:** Search official NSE cash equity instruments and persist watchlist entries. Export broker historical candles with explicit timestamps and provenance. Confirm actual market data and streaming separately.
- **Research and simulation:** Replay an authorized dataset with chronological, causal features and time-series validation. Compare strategies after modeled costs. Do not use synthetic model results as market evidence.
- **Execution and risk:** Maintain the ₹1,000 paper ledger, no leverage or short sales, emergency stop, reconciliation, duplicate protection, and separately scoped sandbox submissions. Verify real market paper runs with a permitted authenticated feed.
- **Live gate:** Real orders stay disabled pending verified regulatory and broker requirements, account-specific unattended purchase and delivery sale permission, enforceable strategy capital, and separate activation authorization.

Completion evidence belongs in [verification](verification.md), [test results](test-results.md), and [implementation status](implementation-status.md).

