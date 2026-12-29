# Changelog

All notable build changes are recorded here. The format follows a simple approach of Added, Updated and Removed which are sorted Date-wise.

## 29-12-26

### Added

- Elliptic Bitcoin graph pipeline: loader, local and 1–2 hop neighbour features, temporal split, config, inference/batch/replay wiring and console dataset selection.
- Multi-entity graph import (accounts, devices, beneficiaries, labelled transfers) with CSV/JSON upload, persistence and evaluation.
- Bounded typed two-hop tenant graph with chronological replay and JSON/GraphML/GEXF export from the API and graph page.
- Live tenant cluster builder and graceful `/api/v1/ml/clusters` fallback to live SQL clusters when the inference service is offline.
- Realtime scoring enrichment from prior tenant transaction history when entity identifiers are present.
- Scam, fake-job and KYC behavioural signals, plus optional balance-free PaySim feature mode.
- FPR/calibration metrics surfaced in model metadata and benchmark panels.
- Consolidated `ml/` package: `signals.py`, `evaluation.py`, `graph.py`, `fusion.py`, `temporal.py`, `preprocessing.py`, `training.py` and `registry.py`.
- Environment audit and consolidation proposal in `docs/operations.md`.
- Container release workflow publishing images to GitHub Container Registry on version tags.

### Updated

- Single pinned Python dependency file (`requirements.txt`) shared by the inference service, gateway, workers, scripts and Docker images.
- Dockerfiles updated for Python 3.12, CPU PyTorch, non-root runtime users, health checks and the single requirements file.
- GitHub Actions split into backend, ML parity, PostgreSQL/Redis integration, frontend and Docker build jobs; duplicate ML lint/test setup removed.
- Imports in the gateway, scripts and tests updated to the consolidated `ml/` modules.
- Repository documentation reduced to `README.md`, `license.md` and `docs/architecture.md`, `docs/api.md`, `docs/operations.md`.

### Removed

- Separate dependency lock files (`requirements-ml.txt`, `requirements-optional.txt`, `apps/api/requirements.txt`).
- Historical documentation, generated reports/scripts and unused deployment configuration.
- Duplicate mock data modules and Electron packaging references.
