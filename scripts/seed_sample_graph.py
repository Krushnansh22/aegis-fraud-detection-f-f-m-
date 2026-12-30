"""Seed a deterministic multi-entity fraud graph through the live API.

The script authenticates with an existing ADMIN/ANALYST account and posts one
bundle to ``POST /api/v1/ingestion/graph-import``. The bundle contains cleared
legitimate accounts, injected mule rings, and newly onboarded risky accounts
with onboarding/KYC metadata and shared devices or beneficiaries.

Example:
    set AEGIS_PASSWORD=your-password
    python scripts/seed_sample_graph.py --api-url http://127.0.0.1:8000 --email admin@aegis.local
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def build_bundle(base_time: datetime | None = None) -> dict[str, Any]:
    """Build a deterministic bundle of accounts, devices, beneficiaries and transfers."""
    now = (base_time or datetime.now(timezone.utc)).replace(microsecond=0)
    anchor = now - timedelta(days=2)

    accounts: list[dict[str, Any]] = []
    devices: list[dict[str, Any]] = []
    beneficiaries: list[dict[str, Any]] = []
    transfers: list[dict[str, Any]] = []

    def add_transfer(
        tx_id: str,
        sender: str,
        receiver: str,
        amount: float,
        timestamp: datetime,
        *,
        device_id: str | None = None,
        beneficiary_id: str | None = None,
        narration: str | None = None,
        channel: str | None = None,
        ip_address: str | None = None,
    ) -> None:
        transfers.append(
            {
                "transaction_id": tx_id,
                "sender_account_id": sender,
                "receiver_account_id": receiver,
                "amount": amount,
                "currency": "INR",
                "timestamp": _iso(timestamp),
                "transaction_type": "TRANSFER",
                "device_id": device_id,
                "beneficiary_id": beneficiary_id,
                "ip_address": ip_address,
                "narration": narration,
                "channel": channel,
            }
        )

    # 1. Cleared legitimate accounts with long tenure and verified KYC.
    legit_ids = [f"ACC_CLEAR_{i:03d}" for i in range(1, 7)]
    for idx, account_id in enumerate(legit_ids, start=1):
        device_id = f"DEV_CLEAR_{idx:03d}"
        beneficiary_id = f"BEN_CLEAR_{idx:03d}"
        ip_address = f"198.51.100.{10 + idx}"
        accounts.append(
            {
                "account_id": account_id,
                "account_type": "SAVINGS",
                "is_mule": False,
                "account_age_days": 365 + idx * 45,
                "is_new_account": False,
                "kyc_status": "VERIFIED",
                "device_id": device_id,
                "beneficiary_id": beneficiary_id,
                "ip_address": ip_address,
            }
        )
        devices.append({"device_id": device_id, "account_ids": [account_id]})
        beneficiaries.append({"beneficiary_id": beneficiary_id, "account_ids": [account_id]})
    for idx in range(len(legit_ids) - 1):
        add_transfer(
            f"TX_SEED_CLEAR_{idx + 1:03d}",
            legit_ids[idx],
            legit_ids[idx + 1],
            25000.0 + idx * 1500.0,
            anchor - timedelta(days=30 - idx),
            device_id=f"DEV_CLEAR_{idx + 1:03d}",
            beneficiary_id=f"BEN_CLEAR_{idx + 1:03d}",
            narration="monthly rent payment",
            channel="NETBANKING",
            ip_address=f"198.51.100.{11 + idx}",
        )

    # 2. Injected mule ring with shared device, shared beneficiary and rapid layering.
    mule_ids = [f"ACC_MULE_{i:03d}" for i in range(1, 5)]
    victim_ids = [f"ACC_VICTIM_{i:03d}" for i in range(1, 5)]
    mule_device = "DEV_MULE_01"
    mule_beneficiary = "BEN_MULE_01"
    mule_ip = "203.0.113.21"
    for idx, account_id in enumerate(mule_ids, start=1):
        accounts.append(
            {
                "account_id": account_id,
                "account_type": "CURRENT",
                "is_mule": True,
                "account_age_days": 120 + idx * 30,
                "is_new_account": False,
                "kyc_status": "VERIFIED",
                "device_id": mule_device,
                "beneficiary_id": mule_beneficiary,
                "ip_address": mule_ip,
            }
        )
    for idx, victim_id in enumerate(victim_ids, start=1):
        accounts.append(
            {
                "account_id": victim_id,
                "account_type": "SAVINGS",
                "account_age_days": 810 + idx * 10,
                "is_new_account": False,
                "kyc_status": "VERIFIED",
                "device_id": f"DEV_VICTIM_{idx:03d}",
                "beneficiary_id": f"BEN_VICTIM_{idx:03d}",
                "ip_address": f"198.51.100.{60 + idx}",
            }
        )
    devices.append({"device_id": mule_device, "account_ids": mule_ids})
    beneficiaries.append({"beneficiary_id": mule_beneficiary, "account_ids": mule_ids})
    for idx, victim_id in enumerate(victim_ids, start=1):
        add_transfer(
            f"TX_SEED_MULE_IN_{idx:03d}",
            victim_id,
            mule_ids[0],
            48000.0 + idx * 350.0,
            anchor + timedelta(hours=9, minutes=idx * 5),
            device_id=f"DEV_VICTIM_{idx:03d}",
            beneficiary_id=f"BEN_VICTIM_{idx:03d}",
            narration="invoice settlement",
            channel="NETBANKING",
            ip_address=f"198.51.100.{60 + idx}",
        )
    for idx, receiver in enumerate(mule_ids[1:], start=1):
        add_transfer(
            f"TX_SEED_MULE_RING_{idx:03d}",
            mule_ids[0],
            receiver,
            47000.0 + idx * 400.0,
            anchor + timedelta(hours=10, minutes=idx * 5),
            device_id=mule_device,
            beneficiary_id=mule_beneficiary,
            narration="vendor payout",
            channel="MOBILE_BANKING",
            ip_address=mule_ip,
        )
    for idx, sender in enumerate(mule_ids[1:], start=1):
        add_transfer(
            f"TX_SEED_MULE_OUT_{idx:03d}",
            sender,
            f"ACC_EXTERNAL_{idx:03d}",
            46500.0 + idx * 350.0,
            anchor + timedelta(hours=11, minutes=idx * 5),
            device_id=mule_device,
            beneficiary_id=mule_beneficiary,
            narration="cash withdrawal",
            channel="MOBILE_BANKING",
            ip_address=mule_ip,
        )

    # 3. Newly onboarded risky accounts with KYC review states and scam lures.
    new_ids = [f"ACC_NEW_{i:03d}" for i in range(1, 5)]
    new_ages = [2.0, 5.0, 9.0, 14.0]
    new_kyc = ["PENDING", "INCOMPLETE", "REVIEW", "VERIFIED"]
    onboard_device = "DEV_ONBOARD_01"
    onboard_beneficiary = "BEN_ONBOARD_01"
    onboard_ip = "203.0.113.77"
    for idx, account_id in enumerate(new_ids, start=1):
        accounts.append(
            {
                "account_id": account_id,
                "account_type": "SAVINGS",
                "is_mule": True,
                "account_age_days": new_ages[idx - 1],
                "is_new_account": True,
                "kyc_status": new_kyc[idx - 1],
                "device_id": onboard_device,
                "beneficiary_id": onboard_beneficiary,
                "ip_address": onboard_ip,
            }
        )
    devices.append({"device_id": onboard_device, "account_ids": new_ids})
    beneficiaries.append({"beneficiary_id": onboard_beneficiary, "account_ids": new_ids})
    for idx, account_id in enumerate(new_ids, start=1):
        base = anchor + timedelta(hours=12, minutes=idx * 10)
        add_transfer(
            f"TX_SEED_NEW_IN_A_{idx:03d}",
            f"ACC_VICTIM_FUND_{idx:03d}",
            account_id,
            45000.0,
            base,
            device_id=f"DEV_FUND_{idx:03d}",
            beneficiary_id=f"BEN_FUND_{idx:03d}",
            narration="salary credit",
            channel="NEFT",
            ip_address=f"198.51.100.{90 + idx}",
        )
        add_transfer(
            f"TX_SEED_NEW_IN_B_{idx:03d}",
            f"ACC_VICTIM_FUND_{idx:03d}",
            account_id,
            8000.0,
            base + timedelta(minutes=12),
            device_id=f"DEV_FUND_{idx:03d}",
            beneficiary_id=f"BEN_FUND_{idx:03d}",
            narration="joining bonus",
            channel="NEFT",
            ip_address=f"198.51.100.{90 + idx}",
        )
        add_transfer(
            f"TX_SEED_NEW_OUT_A_{idx:03d}",
            account_id,
            f"ACC_EXTERNAL_NEW_{idx:03d}",
            42000.0,
            base + timedelta(hours=1),
            device_id=onboard_device,
            beneficiary_id=onboard_beneficiary,
            narration="training fee",
            channel="telegram",
            ip_address=onboard_ip,
        )
        add_transfer(
            f"TX_SEED_NEW_OUT_B_{idx:03d}",
            account_id,
            f"ACC_EXTERNAL_NEW_B_{idx:03d}",
            9500.0,
            base + timedelta(hours=1, minutes=20),
            device_id=onboard_device,
            beneficiary_id=onboard_beneficiary,
            narration="registration fee",
            channel="whatsapp",
            ip_address=onboard_ip,
        )

    # Funding and external recipients are graph nodes without ground-truth labels.
    for idx in range(1, 5):
        accounts.extend(
            [
                {
                    "account_id": f"ACC_VICTIM_FUND_{idx:03d}",
                    "account_type": "SAVINGS",
                    "account_age_days": 700 + idx * 15,
                    "is_new_account": False,
                    "kyc_status": "VERIFIED",
                    "device_id": f"DEV_FUND_{idx:03d}",
                    "beneficiary_id": f"BEN_FUND_{idx:03d}",
                    "ip_address": f"198.51.100.{90 + idx}",
                },
                {
                    "account_id": f"ACC_EXTERNAL_{idx:03d}",
                    "account_type": "CURRENT",
                    "account_age_days": 500 + idx * 15,
                    "is_new_account": False,
                    "kyc_status": "VERIFIED",
                    "device_id": f"DEV_EXTERNAL_{idx:03d}",
                    "beneficiary_id": f"BEN_EXTERNAL_{idx:03d}",
                    "ip_address": f"203.0.113.{110 + idx}",
                },
                {
                    "account_id": f"ACC_EXTERNAL_NEW_{idx:03d}",
                    "account_type": "CURRENT",
                    "account_age_days": 420 + idx * 15,
                    "is_new_account": False,
                    "kyc_status": "VERIFIED",
                    "device_id": f"DEV_EXTERNAL_NEW_{idx:03d}",
                    "beneficiary_id": f"BEN_EXTERNAL_NEW_{idx:03d}",
                    "ip_address": f"203.0.113.{120 + idx}",
                },
                {
                    "account_id": f"ACC_EXTERNAL_NEW_B_{idx:03d}",
                    "account_type": "CURRENT",
                    "account_age_days": 400 + idx * 15,
                    "is_new_account": False,
                    "kyc_status": "VERIFIED",
                    "device_id": f"DEV_EXTERNAL_NEW_B_{idx:03d}",
                    "beneficiary_id": f"BEN_EXTERNAL_NEW_B_{idx:03d}",
                    "ip_address": f"203.0.113.{130 + idx}",
                },
            ]
        )

    return {
        "accounts": accounts,
        "devices": devices,
        "beneficiaries": beneficiaries,
        "transfers": transfers,
    }


async def seed_graph(
    *,
    api_url: str,
    email: str,
    password: str,
    timeout: float = 60.0,
) -> dict[str, Any]:
    base_url = api_url.rstrip("/")
    bundle = build_bundle()
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout) as client:
        login = await client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        login.raise_for_status()
        token = login.json().get("access_token")
        if not token:
            raise RuntimeError("Login succeeded but no access_token was returned.")
        response = await client.post(
            "/api/v1/ingestion/graph-import",
            headers={"Authorization": f"Bearer {token}"},
            json=bundle,
        )
        response.raise_for_status()
        return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed a deterministic sample fraud graph.")
    parser.add_argument("--api-url", default=os.environ.get("AEGIS_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--email", default=os.environ.get("AEGIS_EMAIL", "admin@aegis.local"))
    parser.add_argument(
        "--password",
        default=os.environ.get("AEGIS_PASSWORD") or os.environ.get("AEGIS_NEW_USER_PASSWORD"),
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--print-bundle", action="store_true", help="Print the bundle JSON and exit.")
    args = parser.parse_args()

    if args.print_bundle:
        print(json.dumps(build_bundle(), indent=2))
        return 0

    password = args.password
    if not password:
        password = getpass.getpass("Password: ")
    if not password:
        raise SystemExit("A password is required (set AEGIS_PASSWORD or pass --password).")

    result = asyncio.run(
        seed_graph(
            api_url=args.api_url,
            email=args.email,
            password=password,
            timeout=args.timeout,
        )
    )
    counts = result.get("counts") or {}
    evaluation = result.get("evaluation") or {}
    print(
        "Seeded graph: "
        f"{counts.get('accounts', 0)} accounts, "
        f"{counts.get('devices', 0)} device links, "
        f"{counts.get('beneficiaries', 0)} beneficiary links, "
        f"{counts.get('transfers', 0)} transfers "
        f"({counts.get('transactions_inserted', 0)} inserted, "
        f"{counts.get('transactions_skipped', 0)} skipped)."
    )
    if evaluation.get("evaluated"):
        print(
            "Live graph evaluation: "
            f"precision={evaluation.get('precision')} recall={evaluation.get('recall')} "
            f"false_alert_rate={evaluation.get('false_alert_rate')} "
            f"confusion={evaluation.get('confusion')}"
        )
    comparison = result.get("comparison") or {}
    flagged = comparison.get("flagged_example")
    cleared = comparison.get("cleared_legitimate_example")
    if flagged:
        print(f"Flagged example: {flagged.get('account_id')} ({', '.join(flagged.get('reasons') or [])})")
    if cleared:
        print(f"Cleared legitimate example: {cleared.get('account_id')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
