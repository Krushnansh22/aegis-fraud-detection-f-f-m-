"""Snapshot the freshly seeded demo SQLite database (WAL checkpoint + copy).

The snapshot lets retakes restore the exact deterministic starting state in
seconds without rebuilding the fixture or restarting the web/ML services.

    .venv\\Scripts\\python.exe docs\\incursion2027\\round2\\demo\\snapshot_seed.py
"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RUNTIME = REPO / ".runtime" / "round2_demo"
DB = RUNTIME / "aegis_demo.db"
SNAP_DIR = RUNTIME / "seed_snapshot"
SNAP = SNAP_DIR / "aegis_demo_seeded.db"

SNAP_DIR.mkdir(parents=True, exist_ok=True)
con = sqlite3.connect(str(DB))
con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
con.commit()
con.close()
# checkpoint leaves -wal/-shm possibly present but empty; copy only the main file
shutil.copy2(DB, SNAP)
print(f"snapshot written: {SNAP} ({SNAP.stat().st_size} bytes)")
