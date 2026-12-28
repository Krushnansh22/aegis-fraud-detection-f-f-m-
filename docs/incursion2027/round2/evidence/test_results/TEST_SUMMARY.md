# Test & Static-Check Summary (Round 2 re-run, 28 Dec 2026)

Host: same Windows 11 laptop, working tree on branch `fix/audit-findings-v1` (tests ran before the commit; the same working tree was committed as `ee63b82` and merged to `main` as `c6dbc5e`). Commands were run from the repo root unless noted. Raw logs sit next to this file.

## Frontend (`apps/web`, Node / npm)

| Check | Command | Result | Log |
| :--- | :--- | :--- | :--- |
| TypeScript | `npx tsc --noEmit` | **exit 0** (no output) | `frontend_tsc.log` (empty = clean) |
| Unit tests (Vitest) | `npx vitest run` | **13 files passed, 69 tests passed** (13.08 s) | `frontend_vitest.log` |
| ESLint | `npx eslint .` | **exit 0 — 0 errors, 15 pre-existing warnings** | `frontend_eslint.log` |

## Backend / gateway (system Python 3.13, matching CI interpreter)

| Command | Result | Time | Log |
| :--- | :--- | ---: | :--- |
| `pytest -q --tb=short --timeout=45 tests/test_continuous_ml.py tests/test_event_outbox_scoring.py tests/test_event_outbox.py` | **19 passed** | 69.96 s | `backend_focused_pytest.log` |
| `pytest -q --tb=short --timeout=40 tests/test_ml_cases_integration.py tests/test_audit_and_jobs.py tests/test_event_outbox_ingestion.py` | **21 passed** | 85.53 s | `backend_focused_pytest_extra.log` |
| `pytest -q --tb=short --timeout=40 tests/test_live_monitoring.py` | **4 passed** | 40.29 s | `backend_live_monitoring_pytest.log` |
| `pytest -q --tb=line --timeout=45 tests/test_simulator_stream.py` | **TIMED OUT on this host** — the first async test hits the 45 s per-test limit in the Windows asyncio selector loop (log truncated at timeout; not counted as passed) | > 45 s | `backend_simulator_stream_pytest.log` |

**Total counted backend tests in the Round 2 re-run: 44 passed (7 of 8 selected files).** The eighth file (`tests/test_simulator_stream.py`) was excluded after a 10-minute combined run hung and an isolated run hit the per-test timeout; it is reported as *not verified on this host in Round 2*. The simulator HTTP path itself worked in the recorded demo (ticks 12/24 and 24/24, run COMPLETED). Earlier v3 local-CI evidence (Dec 18) recorded a broader backend run of 83 passed / 11 skipped for the focused suite — see `docs/v3/FINAL_RELEASE_READINESS.md` (H-14); that number is not reused as a Round 2 result.

Note: pytest was invoked with `-p no:cacheprovider` and per-test `--timeout` guards because this laptop is shared with the running demo stack.

## Security / hygiene checks run alongside

| Check | Command | Result | Log |
| :--- | :--- | :--- | :--- |
| Secret scan | `python scripts/secret_scan_v3.py docs/incursion2027/round2/evidence/security_checks/round2_secret_scan.json` | **PASS — 918 files scanned, 0 findings** | `../security_checks/round2_secret_scan.json` |

## Not run in Round 2

- Hosted GitHub Actions workflows (no push / no remote run).
- Docker / Compose profile tests (no container runtime on this host).
- `npm run build` (the existing production standalone build from 19 Dec was used for the demo; no frontend code changed in Round 2).
- Full backend suite (91 files) — only the focused subset above was run.
