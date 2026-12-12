# Deployment

From the repository root, inject `ASTRA_PASSWORD` and use `docker compose -f infra/compose.yaml up --build -d api`. Run a demo pass with `docker compose -f infra/compose.yaml exec api python -m services.trading_engine.runner`. The API maps to loopback and the paper volume persists across restarts. Optional `--profile data` services provision PostgreSQL and Redis on the internal network. Set a distinct PostgreSQL password before starting the data profile. Docker was unavailable in the Windows verification environment.

For ongoing forward paper, run the upstream read-only runner under a dedicated service account with restart backoff. Stop automatic restarts when credentials require reauthorization. Keep the API private or use a TLS reverse proxy and `ASTRA_PUBLIC_ORIGIN` with the exact external HTTPS origin. Use a single API worker, restrict access to data volumes, and inject secrets from the host secret store. Plan for host reboots, provider downtime and exchange closures.

Back up SQLite consistently with `python scripts/backup.py paper.sqlite backup.sqlite`. Stop ledger writers before selecting a backup as the replacement. Open the backup at a separate path, verify integrity and reconcile before pointing processes to it. Back up archive data separately with PostgreSQL tools and protect exports using OS-level access controls.

