# Test results

23 November 2026, Windows workspace.

| Check | Outcome |
|---|---|
| `python -m pytest -q` | 33 passed. One upstream Starlette TestClient deprecation warning |
| `python -m mypy` | Passed across 21 source files |
| `python -m ruff check astra services packages tests scripts` | Passed |
| `npm --prefix apps/web run lint` | Passed |
| `npm --prefix apps/web run build` | TypeScript and Vite build passed |
| `python -m scripts.smoke` | Passed over real loopback HTTP. Served the built frontend, checked local authentication, OAuth start, invalid callback and paper controls. Checked console output for callback query redaction |
| `python -m astra bench` | 500 events. Durable p50/p95/p99 4.065/5.295/6.370 ms. Isolated features p95 174.82 µs and risk p95 7.00 µs |

No real broker session was executed. Upstox OAuth, account, market and sandbox tests are local HTTP or mocked SDK transport checks. See [verification](verification.md) for the stage ledger.

## Synthetic cost sensitivity

Ran LightGBM and XGBoost via `python -m astra research --model <model> --fee-bps 50 --slip-bps 30`. Both completed with 225 held-out predictions. LightGBM Brier score was 0.04334 and XGBoost Brier score was 0.02593. Neither passed the research screen. These runs used generated candles and assumed costs, so the scores are pipeline evidence only.

