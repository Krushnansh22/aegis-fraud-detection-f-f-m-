# Security & Hygiene Checks

| File | What it is | Result |
| :--- | :--- | :--- |
| `round2_secret_scan.json` | Round 2 re-run of `scripts/secret_scan_v3.py` on the working tree (28 Dec 2026; refreshed post-push) | **PASS — 918 files scanned, 0 findings** (tracked + untracked text files excluding env/build/cache/data dirs; only pattern names/redacted prefixes would be stored) |
| `git_status_round2.txt` | Post-push capture (28 Dec 2026): `git status`, recent commits on `main`, file counts in the pushed Round 2 tree, `git check-ignore` for `.runtime`, raw clips and `apps/web/.env.local` | Working tree clean except untracked `--output`; `.runtime/` and `video/raw_clips/` ignored; pushed via commit `ee63b82` / PR #4 merge `c6dbc5e` |

**Earlier v3 tooling (18 Dec 2026, cited — originals in `docs/v3/evidence/`):** Bandit/Ruff SAST 0 findings; pip-audit 0; npm production audit 0; 21 dev-tool npm advisories remain; secret scan 0 findings (791 files, `2026-12-18-secret-scan-final.json`); SBOMs unsigned; **no** independent penetration test and **no** container image scan.

**Also relevant:** the final MP4 was committed (57.49 MiB, >50 MiB warning only); the raw clips and `.runtime/` stay out of git and are listed in `.gitignore` (see `12_GITHUB_READINESS_REPORT.md`). Demo credentials in docs belong to a synthetic local-only account created in the isolated SQLite DB.
