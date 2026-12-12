# Troubleshooting

- **Terminal unavailable** — build `apps/web` first, then start FastAPI at port 8766. Check `/health`. The earlier prototype used port 8765.
- **No trades** — confirm API and runner use the same ledger, instrument and risk settings. The baseline needs 20 bars. A halted ledger stays halted across restarts.
- **Read-only feed stops** — check NSE timings, feed status and the audit log. Use the broker's documented authorization flow when the token expires.
- **Sandbox result uncertain** — preserve the ledger and correlate its tag with Upstox. The reservation prevents submitting again against the same ledger.
- **Windows dependency error** — activate a workspace virtual environment rather than putting an SDK `--target` directory before the standard library.
- **Training has no usable folds** — supply a longer sorted dataset with both positive and nonpositive next-open returns in every training fold.

