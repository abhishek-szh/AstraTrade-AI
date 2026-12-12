# Dependency and license inventory

| Dependency | Role | License |
|---|---|---|
| CPython / SQLite | Engine runtime and durable paper ledger | PSF / public domain |
| upstox-python-sdk 2.31.0 | Sandbox adapter | MIT |
| urllib3 / six / certifi / python-dateutil | SDK transport and support | MIT / MIT / MPL-2.0 / dual Apache-2.0 and BSD-3-Clause |
| websocket-client / uuid / protobuf / tzdata | SDK transitive dependencies | Apache-2.0 / PSF / BSD-3-Clause / Python package and IANA data notices |
| NumPy 2.3.5 / scikit-learn 1.7.2 | Offline research | BSD-3-Clause / BSD-3-Clause |
| SciPy / joblib / threadpoolctl | Research transitive dependencies | BSD-3-Clause |
| React / React DOM 19.2.0 | Dashboard rendering | MIT |
| Lightweight Charts 5.0.9 | Equity series | Apache-2.0 with attribution |
| Vite 7.3.8 | Build tooling | MIT |
| LightGBM / XGBoost | Optional offline experiments, disabled by default | MIT / Apache-2.0 |
| FastAPI / Uvicorn / Starlette | Local API and ASGI runtime | MIT / BSD-3-Clause / BSD-3-Clause |
| Tailwind CSS / TypeScript / ESLint / typescript-eslint | Terminal styling and static checks | MIT / Apache-2.0 / MIT / MIT |
| psycopg / Redis Python client | Optional data archive and heartbeat | LGPL-3.0 / MIT |
| pytest / Hypothesis / Ruff / mypy | Testing and static checks | MIT / MPL-2.0 / MIT / MIT |

The npm lockfile records the resolved dashboard dependency tree, including platform packages. Review installed license and NOTICE files when redistributing bundles. Python requirement files pin the selected direct packages. Record transitive resolutions for each target virtual environment with `python -m pip inspect` before packaging. Native wheels can carry third-party notices beyond the package's headline license.

Refresh the inventory and audit after updates. The SDK brings a legacy `uuid` distribution, and the isolated virtual environment keeps the standard-library module ahead of it. The optional research packages are imported only by explicitly chosen experiments. No upstream trading engine code is vendored.

