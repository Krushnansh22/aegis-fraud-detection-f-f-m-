"""AEGIS Round 2 demo seeder (real API calls only; SYNTHETIC data only).

Run AFTER start_stack.ps1 is healthy and the demo user exists:

    .venv\\Scripts\\python.exe docs\\incursion2027\\round2\\demo\\seed_demo.py

What it does (every step is an ordinary authenticated API call, nothing is
written directly into the database and nothing is faked):
  1. POST /api/v1/upload              baseline synthetic ledger (deep pipeline)
  2. POST /api/v1/simulator/runs      prior-day legitimate stream (12 payments)
     POST .../tick  x1-2              driven to COMPLETED so Live Monitoring has
                                      real captured events, monitoring evidence
                                      and account timelines BEFORE recording.
                                      The real continuous-ML path must flag 0.
  3. POST /api/v1/simulator/runs      the day-of wave run, left RUNNING at 0/24;
                                      the recording advances it with "Tick now".

The day-of ticks, ML alerts, case creation, investigation and analyst decision
are performed in the UI during the recording.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
BASE = os.getenv("AEGIS_DEMO_API", "http://127.0.0.1:8000")
EMAIL = os.getenv("AEGIS_DEMO_EMAIL", "analyst@aegis-demo.local")
PASSWORD = os.getenv("AEGIS_DEMO_PASSWORD", "AegisDemo#Round2-2026")
PRIOR_NAME = "SYN Prior Day - legitimate stream (synthetic)"
RUN_NAME = "SYN Wave - mule cash-out burst (synthetic)"


def wait_ready(client: httpx.Client, timeout: float = 90.0) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            r = client.get("/health/ready")
            if r.status_code == 200:
                return
            last = (r.status_code, r.text[:200])
        except Exception as exc:  # noqa: BLE001
            last = str(exc)[:200]
        time.sleep(2)
    raise SystemExit(f"API not ready after {timeout}s: {last}")


def continuous(client: httpx.Client, H: dict, min_decisions: int, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    st: dict = {}
    while time.time() < deadline:
        st = client.get("/api/v1/ml/continuous/status", headers=H).json()
        if int(st.get("total_decisions", 0)) >= min_decisions:
            return st
        time.sleep(0.5)
    raise SystemExit(f"continuous ML did not reach {min_decisions} decisions: {json.dumps(st)[:400]}")


def main() -> int:
    for name in ("demo_fixture.csv", "demo_prior_day_records.json", "demo_stream_records.json"):
        if not (FIXTURES / name).exists():
            raise SystemExit(f"Fixture missing: {name}. Run build_fixture.py first.")
    prior_records = json.loads((FIXTURES / "demo_prior_day_records.json").read_text(encoding="utf-8"))
    stream_records = json.loads((FIXTURES / "demo_stream_records.json").read_text(encoding="utf-8"))

    with httpx.Client(base_url=BASE, timeout=300.0) as c:
        wait_ready(c)
        tok = c.post("/api/v1/auth/login", data={"username": EMAIL, "password": PASSWORD}).json()["access_token"]
        H = {"Authorization": f"Bearer {tok}"}

        overview = c.get("/api/v1/analytics/overview", headers=H).json()
        print("overview before:", json.dumps(overview))
        if overview.get("total_transactions", 0) == 0:
            with (FIXTURES / "demo_fixture.csv").open("rb") as fh:
                r = c.post("/api/v1/upload", headers=H,
                           files={"file": ("demo_fixture.csv", fh, "text/csv")})
            if r.status_code != 200:
                print("upload failed:", r.status_code, r.text[:800])
                return 1
            body = r.json()
            print("baseline upload:", body.get("summary"))
            print("metrics:", json.dumps(body.get("metrics")))
        else:
            print("baseline already present; skipping upload")

        # ---- prior-day legitimate stream (seeded before recording) ----------
        runs = c.get("/api/v1/simulator/runs", headers=H).json().get("items", [])
        prior = next((r for r in runs if r.get("name") == PRIOR_NAME), None)
        if prior is None:
            r = c.post("/api/v1/simulator/runs", headers=H, json={
                "name": PRIOR_NAME,
                "mode": "historical",
                "batch_size": len(prior_records),
                "total_events": len(prior_records),
                "tps": 6.0,
                "speed": 1.0,
                "fixture_records": prior_records,
            })
            if r.status_code not in (200, 201):
                print("prior-day run creation failed:", r.status_code, r.text[:800])
                return 1
            prior = r.json()["run"]
            print("prior-day run created:", prior["id"], prior["status"])
        if prior.get("status") == "RUNNING":
            for _ in range(4):
                t = c.post(f"/api/v1/simulator/runs/{prior['id']}/tick", headers=H)
                j = t.json()
                print("prior-day tick:", t.status_code, j.get("status"), "accepted", j.get("accepted"))
                if j.get("status") in ("COMPLETED", "STOPPED", "FAILED"):
                    break
        st = continuous(c, H, len(prior_records))
        print("continuous after prior-day stream:", json.dumps({k: st.get(k) for k in
              ("status", "dataset", "counts", "total_decisions", "flagged", "alerts_created")}))
        if int(st.get("flagged", 0)) != 0:
            print("WARNING: prior-day legitimate stream was flagged; inspect before recording")
        # let outbox/audit settle
        time.sleep(float(os.getenv("AEGIS_SEED_SETTLE_SECONDS", "3")))

        # ---- day-of wave run, left RUNNING at 0/24 --------------------------
        runs = c.get("/api/v1/simulator/runs", headers=H).json().get("items", [])
        existing = [r for r in runs if r.get("name") == RUN_NAME and r.get("status") == "RUNNING"]
        if existing:
            print("wave run already present:", existing[0]["id"], existing[0]["status"])
        else:
            r = c.post("/api/v1/simulator/runs", headers=H, json={
                "name": RUN_NAME,
                "mode": "historical",
                "batch_size": 12,
                "total_events": len(stream_records),
                "tps": 6.0,
                "speed": 1.0,
                "fixture_records": stream_records,
            })
            if r.status_code not in (200, 201):
                print("wave run creation failed:", r.status_code, r.text[:800])
                return 1
            run = r.json()["run"]
            print("wave run created:", run["id"], run["status"],
                  f"batch={run['batch_size']} total={run['total_events']}")

        time.sleep(2)
        overview = c.get("/api/v1/analytics/overview", headers=H).json()
        print("overview after:", json.dumps(overview))
        snap = c.get("/api/v1/live/snapshot", headers=H).json()
        print("outbox after:", json.dumps(snap.get("outbox", {}).get("counts")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
