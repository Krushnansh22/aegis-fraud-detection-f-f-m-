"""AEGIS Round 2 local demo - outbox consumer loop.

The distributed deployment drains the transactional outbox with a Celery beat
task (``aegis.consume_event_outbox`` -> ``consume_event_outbox`` in
``app.worker.outbox_consumer``). The Round 2 demo host has no Redis broker, so
this runner calls the *same* application function in a plain asyncio loop.
It is the local-profile stand-in for Celery beat/worker only: it does not
create, alter or fake any domain data. Every projection (event ledger,
monitoring evidence, continuous ML scoring through the real ML inference
service, analyst-review alert creation) is produced by the application's own
``consume_outbox`` code path.

Usage (from repo root, with the demo profile env exported):
    .venv\\Scripts\\python.exe docs\\incursion2027\\round2\\demo\\outbox_runner.py
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
API_DIR = ROOT / "apps" / "api"
for _p in (str(ROOT), str(API_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.core.config import settings  # noqa: E402
from app.db.database import engine  # noqa: E402
from app.worker.outbox_consumer import consume_event_outbox  # noqa: E402

_STOP = False
_LOG_PATH = Path(os.getenv("DEMO_OUTBOX_LOG", str(ROOT / ".runtime" / "round2_demo" / "outbox_runner.log")))


def _handle_stop(*_args: object) -> None:
    global _STOP
    _STOP = True


def _log(entry: dict) -> None:
    _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, default=str) + "\n")


async def main() -> int:
    interval = float(os.getenv("DEMO_OUTBOX_INTERVAL", "1.0"))
    batch = int(os.getenv("DEMO_OUTBOX_BATCH", "200"))
    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)
    start = {"event": "runner_started", "at": datetime.now(timezone.utc).isoformat(),
             "database": settings.DATABASE_URL.split(":///")[-1],
             "outbox_enabled": settings.EVENT_OUTBOX_ENABLED,
             "continuous_ml_enabled": settings.CONTINUOUS_ML_ENABLED,
             "dataset": settings.CONTINUOUS_ML_DATASET,
             "alert_enabled": settings.CONTINUOUS_ML_ALERT_ENABLED,
             "alert_threshold": settings.CONTINUOUS_ML_ALERT_THRESHOLD}
    print(json.dumps(start), flush=True)
    _log(start)
    drained_total = 0
    while not _STOP:
        try:
            result = await consume_event_outbox(limit=batch)
        except Exception as exc:  # noqa: BLE001 - keep the loop alive; error is logged
            err = {"event": "consume_error", "at": datetime.now(timezone.utc).isoformat(),
                   "error": type(exc).__name__, "detail": str(exc)[:400]}
            print(json.dumps(err), flush=True)
            _log(err)
            await asyncio.sleep(interval)
            continue
        if not result.get("skipped") and (result.get("claimed") or 0) > 0:
            drained_total += int(result.get("published", 0))
            entry = {"event": "batch", "at": datetime.now(timezone.utc).isoformat(), **{
                k: result.get(k) for k in ("claimed", "published", "duplicates", "failed",
                                           "dead_lettered", "retries_scheduled", "errors")
            }, "drained_total": drained_total}
            print(json.dumps(entry), flush=True)
            _log(entry)
            # keep draining immediately while work is flowing
            if int(result.get("claimed", 0)) >= batch:
                continue
        await asyncio.sleep(interval)
    await engine.dispose()
    _log({"event": "runner_stopped", "at": datetime.now(timezone.utc).isoformat(), "drained_total": drained_total})
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
