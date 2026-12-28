# Security & Hygiene Checks

| File | What it is | Result |
| :--- | :--- | :--- |
| `round2_secret_scan.json` | Round 2 re-run of `scripts/secret_scan_v3.py` on the working tree (28 Dec 2026) | **PASS — 890 files scanned, 0 findings** (tracked + untracked text files excluding env/build/cache/data dirs; only pattern names/redacted prefixes would be stored) |
| `git_status_round2.txt` | `git status`, `git diff --stat`, recent commits, untracked sizes, `git check-ignore` for `.runtime` DB and `apps/web/.env.local` | Nothing staged; `README.md` modified; runtime append to `ml/models/threat_memory/threat_patterns.json` disclosed; `.runtime/` not staged |

**Earlier v3 tooling (18 Dec 2026, cited — originals in `docs/v3/evidence/`):** Bandit/Ruff SAST 0 findings; pip-audit 0; npm production audit 0; 21 dev-tool npm advisories remain; secret scan 0 findings (791 files, `2026-12-18-secret-scan-final.json`); SBOMs unsigned; **no** independent penetration test and **no** container image scan.

**Also relevant:** final MP4, raw clips and `.runtime/` were deliberately kept out of `git add` recommendations (see `12_GITHUB_READINESS_REPORT.md`). Demo credentials in docs belong to a synthetic local-only account created in the isolated SQLite DB.
