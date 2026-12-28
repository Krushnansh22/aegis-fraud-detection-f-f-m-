"""AEGIS Round 2 demo fixture builder (SYNTHETIC data, fully deterministic).

Outputs (written next to this file under fixtures/):
  demo_fixture.csv          baseline ledger imported through the deep multi-layer pipeline
  demo_stream_records.json  day-of streaming wave fed through the simulator -> unified
                            ingestion -> transactional outbox -> continuous ML fast path

Every identifier is prefixed SYN- so synthetic rows can never be mistaken for
real customer data. No randomness, no external data, no network: all amounts,
account ids and timestamps are fixed constants in this file. Re-running the
builder reproduces byte-identical outputs.

Usage:
    .venv\\Scripts\\python.exe docs\\incursion2027\\round2\\demo\\build_fixture.py
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
FIXTURES.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Part 1 - baseline ledger (Data Import, deep multi-layer pipeline)
# ---------------------------------------------------------------------------
BASE = datetime(2026, 12, 10, 8, 0, 0, tzinfo=timezone.utc)


def ts(day: int, hour: int, minute: int) -> str:
    return (BASE + timedelta(days=day - 1, hours=hour, minutes=minute)).strftime(
        "%Y-%m-%dT%H:%M:%S+00:00"
    )


rows: list[dict] = []


def add(tx, sender, receiver, amount, typ, when, channel="mobile", device="SYN-DEV-CUST",
        ip="10.20.0.10", country="US", location="New York", balance=None):
    rows.append({
        "transaction_id": tx,
        "sender_account_id": sender,
        "receiver_account_id": receiver,
        "amount": round(float(amount), 2),
        "currency": "USD",
        "transaction_type": typ,
        "timestamp": when,
        "channel": channel,
        "device_id": device,
        "ip_address": ip,
        "country": country,
        "location": location,
        **({"account_balance": balance} if balance is not None else {}),
    })


# 1) Legitimate synthetic customers: salary in, rent/utilities/groceries out
legit = [f"SYN-ACC-LEGIT-{i:03d}" for i in range(1, 9)]
for idx, acct in enumerate(legit, start=1):
    salary = 4200 + idx * 350
    add(f"SYN-TX-L{idx:02d}-SAL-01", "SYN-ACC-EMPLOYER-PAYROLL", acct, salary, "SALARY",
        ts(idx % 4 + 1, 9, idx * 3), channel="ach", device=f"SYN-DEV-LEGIT-{idx:03d}",
        ip=f"10.20.1.{idx}", balance=salary)
    add(f"SYN-TX-L{idx:02d}-RENT-01", acct, "SYN-ACC-LANDLORD-001", 1450 + idx * 25, "RENT",
        ts(idx % 4 + 2, 10, idx * 2), channel="ach", device=f"SYN-DEV-LEGIT-{idx:03d}",
        ip=f"10.20.1.{idx}", balance=salary - (1450 + idx * 25))
    add(f"SYN-TX-L{idx:02d}-GROC-01", acct, "SYN-ACC-GROCERY-CHAIN", 120 + idx * 11.5, "PAYMENT",
        ts(idx % 4 + 5, 18, idx * 4), channel="card", device=f"SYN-DEV-LEGIT-{idx:03d}",
        ip=f"10.20.1.{idx}", balance=salary * 0.6)
    add(f"SYN-TX-L{idx:02d}-UTIL-01", acct, "SYN-ACC-UTILITY-CO", 85 + idx * 4.25, "PAYMENT",
        ts(idx % 4 + 9, 12, idx * 5), channel="web", device=f"SYN-DEV-LEGIT-{idx:03d}",
        ip=f"10.20.1.{idx}", balance=salary * 0.55)
    add(f"SYN-TX-L{idx:02d}-P2P-01", acct, legit[(idx + 2) % len(legit)], 60 + idx * 7, "TRANSFER",
        ts(idx % 4 + 13, 20, idx * 6), channel="mobile", device=f"SYN-DEV-LEGIT-{idx:03d}",
        ip=f"10.20.1.{idx}", balance=salary * 0.5)
    add(f"SYN-TX-L{idx:02d}-GROC-02", acct, "SYN-ACC-GROCERY-CHAIN", 95 + idx * 9.75, "PAYMENT",
        ts(idx % 4 + 20, 19, idx * 3), channel="card", device=f"SYN-DEV-LEGIT-{idx:03d}",
        ip=f"10.20.1.{idx}", balance=salary * 0.4)

# 2) Mule network A: fan-in (collectors) -> HUB -> fan-out (cash-out)
MULE_DEV, MULE_IP = "SYN-DEV-MULE-77", "10.99.1.23"
HUB = "SYN-ACC-MULE-HUB-01"
collectors = [f"SYN-ACC-MULE-COL-{i:02d}" for i in range(1, 6)]
cashouts = [f"SYN-ACC-MULE-CASH-{i:02d}" for i in range(1, 4)]
for i, col in enumerate(collectors, start=1):
    inflow = 38000 + i * 7000
    add(f"SYN-TX-MC{i:02d}-IN", f"SYN-ACC-EXTERNAL-SRC-{i:02d}", col, inflow, "TRANSFER",
        ts(16, 9, i * 7), channel="wire", device=MULE_DEV, ip=MULE_IP, balance=inflow)
    out = round(inflow * 0.94, 2)
    add(f"SYN-TX-MC{i:02d}-PASS", col, HUB, out, "TRANSFER", ts(16, 9, i * 7 + 22),
        channel="mobile", device=MULE_DEV, ip=MULE_IP, balance=inflow - out)
for i, chunk in enumerate([12000, 18500, 15000, 24000, 21000, 9500]):
    add(f"SYN-TX-HUB-OUT-{i+1:02d}", HUB, cashouts[i % 3], chunk, "TRANSFER",
        ts(17, 10 + i, 5 + i * 9), channel="mobile", device=MULE_DEV, ip=MULE_IP)
for i, c in enumerate(cashouts, start=1):
    add(f"SYN-TX-CASH-{i:02d}-OUT-01", c, "SYN-ACC-ATM-POOL-01", 30000 + i * 2500, "CASH_OUT",
        ts(18, 11, i * 14), channel="atm", device=MULE_DEV, ip=MULE_IP)
    add(f"SYN-TX-CASH-{i:02d}-OUT-02", c, "SYN-ACC-ATM-POOL-01", 15000 + i * 1000, "CASH_OUT",
        ts(19, 15, i * 11), channel="atm", device=MULE_DEV, ip=MULE_IP)

# 3) Mule network B: three-node cycle, same amount, same device
cyc = ["SYN-ACC-CYCLE-A", "SYN-ACC-CYCLE-B", "SYN-ACC-CYCLE-C"]
for i in range(3):
    add(f"SYN-TX-CYCLE-{i+1:02d}", cyc[i], cyc[(i + 1) % 3], 24800.00, "TRANSFER",
        ts(21, 13, 10 + i * 25), channel="mobile", device=MULE_DEV, ip=MULE_IP)

# 4) Structuring: four transfers just under 10,000 USD in 48h
for i, amt in enumerate((9600.00, 9700.00, 9800.00, 9900.00), start=1):
    add(f"SYN-TX-STRUCT-{i:02d}", "SYN-ACC-STRUCT-01", f"SYN-ACC-STRUCT-DEST-{i:02d}", amt,
        "TRANSFER", ts(22, 8 + i * 3, i * 12), channel="web", device="SYN-DEV-STRUCT-01",
        ip="10.99.2.40")

csv_fields = ["transaction_id", "sender_account_id", "receiver_account_id", "amount", "currency",
              "transaction_type", "timestamp", "channel", "device_id", "ip_address", "country",
              "location", "account_balance"]
with (FIXTURES / "demo_fixture.csv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=csv_fields)
    w.writeheader()
    for row in rows:
        w.writerow({k: row.get(k, "") for k in csv_fields})

# ---------------------------------------------------------------------------
# Part 2 - day-of streaming wave (Simulator, historical fixture mode)
# 24 records: 12 legit (tick 1 -> zero flags), then 12 including 6 full-drain
# rows (tick 2 -> 6 flagged CRITICAL alerts via the real continuous-ML path).
# ---------------------------------------------------------------------------
START = datetime(2026, 12, 28, 9, 0, 0, tzinfo=timezone.utc)
STEP_BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)
DEV_M, IP_M = "SYN-DEV-WAVE-91", "10.99.3.51"
records: list[dict] = []
hub_balance = 64000.0   # hub already holds funds from the baseline ledger
cash_balance = 12000.0
atm_balance = 400000.0


def stream(idx, sender, receiver, amount, typ, minute, old_o, new_o, old_d, new_d,
           channel="mobile", device="SYN-DEV-STREAM", ip="10.30.0.5"):
    t = START + timedelta(minutes=minute)
    step = 1 + int((t - STEP_BASE).total_seconds() // 3600) % 744
    records.append({
        "transaction_id": f"SYN-STR-{idx:03d}",
        "sender_account_id": sender,
        "receiver_account_id": receiver,
        "amount": round(float(amount), 2),
        "currency": "USD",
        "transaction_type": typ,
        "occurred_at": t.isoformat(),
        "source": "simulator",
        "channel": channel,
        "device_id": device,
        "ip_address": ip,
        "country": "US",
        "type": typ,
        "step": step,
        "nameOrig": sender,
        "nameDest": receiver,
        "oldbalanceOrg": round(float(old_o), 2),
        "newbalanceOrig": round(float(new_o), 2),
        "oldbalanceDest": round(float(old_d), 2),
        "newbalanceDest": round(float(new_d), 2),
    })


# --- tick 1: 12 legitimate payments (never a full drain) --------------------
for i in range(1, 9):
    cust, old, amt = f"SYN-ACC-STREAM-CUST-{i:02d}", 3000.0 + i * 450.0, 45.0 + i * 17.25
    stream(i, cust, "SYN-ACC-GROCERY-CHAIN" if i % 2 else "SYN-ACC-UTILITY-CO", amt, "PAYMENT",
           minute=2 + i * 4, old_o=old, new_o=old - amt, old_d=18000.0, new_d=18000.0 + amt,
           channel="card" if i % 2 else "web", device=f"SYN-DEV-STREAM-{i:02d}", ip=f"10.30.1.{i}")
for i in range(1, 5):
    old, amt = 1500.0, 310.0 + i * 30.0
    stream(8 + i, f"SYN-ACC-STREAM-SAL-{i:02d}", "SYN-ACC-GROCERY-CHAIN", amt, "PAYMENT",
           minute=4 + i * 5, old_o=old, new_o=old - amt, old_d=90000.0, new_d=90000.0 + amt,
           channel="branch", device=f"SYN-DEV-STREAM-SAL-{i:02d}", ip=f"10.30.2.{i}")

# --- tick 2: 4 full-drain victim transfers into the hub ---------------------
for i in range(1, 5):
    amt = 11250.0 + i * 1250.0
    hub_before = hub_balance
    hub_balance += amt
    stream(12 + i, f"SYN-ACC-WAVE-VICTIM-{i:02d}", HUB, amt, "TRANSFER", minute=30 + i * 6,
           old_o=amt, new_o=0.0, old_d=hub_before, new_d=hub_balance,
           device=DEV_M, ip=IP_M)

# --- hub sweeps the pooled balance into one cash-out account (full drain) ---
sweep = round(hub_balance, 2)
stream(17, HUB, "SYN-ACC-WAVE-CASH-01", sweep, "TRANSFER", minute=58,
       old_o=sweep, new_o=0.0, old_d=cash_balance, new_d=cash_balance + sweep,
       device=DEV_M, ip=IP_M)
cash_balance += sweep

# --- the cash-out account withdraws the full balance (full drain) -----------
stream(18, "SYN-ACC-WAVE-CASH-01", "SYN-ACC-ATM-POOL-01", cash_balance, "CASH_OUT", minute=64,
       old_o=cash_balance, new_o=0.0, old_d=atm_balance, new_d=atm_balance + cash_balance,
       channel="atm", device=DEV_M, ip=IP_M)

# --- 4 partial transfers from a structuring account (below 10k) -------------
sold = 40000.0
for i in range(1, 5):
    amt = 9500.0 + i * 100.0
    stream(18 + i, "SYN-ACC-STRUCT-01", f"SYN-ACC-STRUCT-DEST-0{i}", amt, "TRANSFER",
           minute=70 + i * 7, old_o=sold, new_o=sold - amt, old_d=1000.0, new_d=1000.0 + amt,
           channel="web", device="SYN-DEV-STRUCT-01", ip="10.99.2.40")
    sold -= amt

# --- 2 small legit transfers between customers -------------------------------
stream(23, "SYN-ACC-STREAM-CUST-01", "SYN-ACC-STREAM-CUST-02", 60.0, "TRANSFER", minute=86,
       old_o=2400.0, new_o=2340.0, old_d=5100.0, new_d=5160.0,
       device="SYN-DEV-STREAM-01", ip="10.30.1.1")
stream(24, "SYN-ACC-STREAM-CUST-03", "SYN-ACC-STREAM-CUST-04", 140.0, "TRANSFER", minute=88,
       old_o=2600.0, new_o=2460.0, old_d=5300.0, new_d=5440.0,
       device="SYN-DEV-STREAM-03", ip="10.30.1.3")

assert len(records) == 24
(FIXTURES / "demo_stream_records.json").write_text(json.dumps(records, indent=1), encoding="utf-8")

accounts = sorted({r["sender_account_id"] for r in rows} | {r["receiver_account_id"] for r in rows}
                  | {r["sender_account_id"] for r in records} | {r["receiver_account_id"] for r in records})
# ---------------------------------------------------------------------------
# Part 3 - prior-day legitimate stream (seeded once, before recording starts)
# 12 ordinary payments/transfers already processed on 2026-12-27. Seeding this
# run gives Live Monitoring real captured events, monitoring evidence and an
# account risk timeline before the day-of wave is ticked during the recording.
# None of them drains an account, so the real continuous-ML path must flag 0.
# ---------------------------------------------------------------------------
PRE = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone.utc)
pre_records: list[dict] = []


def pre(idx, sender, receiver, amount, typ, minute, old_o, new_o, old_d, new_d,
        channel="card", device="SYN-DEV-CUST", ip="10.20.0.5"):
    t = PRE + timedelta(minutes=minute)
    step = 1 + int((t - STEP_BASE).total_seconds() // 3600) % 744
    pre_records.append({
        "transaction_id": f"SYN-PRE-{idx:03d}",
        "sender_account_id": sender,
        "receiver_account_id": receiver,
        "amount": round(float(amount), 2),
        "currency": "USD",
        "transaction_type": typ,
        "occurred_at": t.isoformat(),
        "source": "simulator",
        "channel": channel,
        "device_id": device,
        "ip_address": ip,
        "country": "US",
        "type": typ,
        "step": step,
        "nameOrig": sender,
        "nameDest": receiver,
        "oldbalanceOrg": round(float(old_o), 2),
        "newbalanceOrig": round(float(new_o), 2),
        "oldbalanceDest": round(float(old_d), 2),
        "newbalanceDest": round(float(new_d), 2),
    })


for i in range(1, 7):
    cust = f"SYN-ACC-LEGIT-{i:03d}"
    dest = "SYN-ACC-GROCERY-CHAIN" if i % 2 else "SYN-ACC-UTILITY-CO"
    old = 2500.0 + i * 300.0
    amt = 60.0 + i * 7.5
    pre(i, cust, dest, amt, "PAYMENT", minute=5 + i * 4, old_o=old, new_o=old - amt,
        old_d=50000.0 if i % 2 else 42000.0, new_d=(50000.0 if i % 2 else 42000.0) + amt,
        channel="card" if i % 2 else "web", device=f"SYN-DEV-LEGIT-{i:03d}", ip=f"10.20.1.{i}")
for j, (cust, amt) in enumerate([("SYN-ACC-LEGIT-007", 1500.0), ("SYN-ACC-LEGIT-008", 1600.0),
                                 ("SYN-ACC-LEGIT-001", 1525.0), ("SYN-ACC-LEGIT-002", 1575.0)]):
    old = 4200.0 + j * 200.0
    pre(7 + j, cust, "SYN-ACC-LANDLORD-001", amt, "PAYMENT", minute=32 + j * 6,
        old_o=old, new_o=old - amt, old_d=88000.0, new_d=88000.0 + amt,
        channel="ach", device=f"SYN-DEV-LEGIT-{j + 7:03d}" if j < 2 else f"SYN-DEV-LEGIT-{j - 5:03d}",
        ip="10.20.1.7")
pre(11, "SYN-ACC-LEGIT-003", "SYN-ACC-LEGIT-004", 85.0, "TRANSFER", minute=61,
    old_o=3100.0, new_o=3015.0, old_d=2800.0, new_d=2885.0, channel="mobile",
    device="SYN-DEV-LEGIT-003", ip="10.20.1.3")
pre(12, "SYN-ACC-LEGIT-005", "SYN-ACC-LEGIT-006", 120.0, "TRANSFER", minute=67,
    old_o=3500.0, new_o=3380.0, old_d=3200.0, new_d=3320.0, channel="mobile",
    device="SYN-DEV-LEGIT-005", ip="10.20.1.5")

assert len(pre_records) == 12
(FIXTURES / "demo_prior_day_records.json").write_text(json.dumps(pre_records, indent=1), encoding="utf-8")

print(f"baseline rows={len(rows)} accounts={len(accounts)}")
print(f"prior-day stream rows={len(pre_records)}")
print(f"day-of stream rows={len(records)}")
print(f"wrote {FIXTURES / 'demo_fixture.csv'}")
print(f"wrote {FIXTURES / 'demo_prior_day_records.json'}")
print(f"wrote {FIXTURES / 'demo_stream_records.json'}")
