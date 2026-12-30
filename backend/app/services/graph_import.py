"""Multi-entity labelled graph import and live evaluation summary.

Accepts accounts, devices, beneficiaries and labelled transfers, normalises them
into canonical transactions, persists them for the caller's tenant, and returns
a live precision / recall / false-alert-rate report plus a flagged-vs-cleared
comparison for analyst review.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Account, Transaction
from app.services.ingestion import (
    clean_onboarding_value,
    persist_transactions,
    upsert_accounts,
)
from ml.signals import NEW_ACCOUNT_DAYS

TRUTHY_LABELS = {"1", "true", "yes", "mule", "fraud", "illicit", "suspicious", "launder"}
FALSY_LABELS = {"0", "false", "no", "legit", "legitimate", "licit", "clean", "normal"}


def _truthy(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return None
        return bool(int(value))
    text = str(value).strip().lower()
    if not text or text in {"nan", "none", "null", "unknown"}:
        return None
    if text in TRUTHY_LABELS:
        return True
    if text in FALSY_LABELS:
        return False
    return None


def _first(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    return None


def _normalise_entity_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value).strip()
    if not text:
        return []
    # Support comma / pipe separated account lists in flat CSV mappings.
    parts = [p.strip() for p in text.replace("|", ",").split(",")]
    return [p for p in parts if p]


def _normalise_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    accounts_in = bundle.get("accounts") or []
    devices_in = bundle.get("devices") or []
    beneficiaries_in = bundle.get("beneficiaries") or []
    transfers_in = bundle.get("transfers") or bundle.get("transactions") or []

    labels: dict[str, bool] = {}
    account_rows: list[dict[str, Any]] = []
    onboarding: dict[str, dict[str, Any]] = {}
    for raw in accounts_in:
        row = dict(raw)
        aid = _first(row, "account_id", "id", "account", "Account")
        if aid is None:
            continue
        aid = str(aid).strip()
        label = _truthy(_first(row, "is_mule", "label", "actual_label", "ground_truth", "fraud_label"))
        if label is not None:
            labels[aid] = label
        age_days = clean_onboarding_value("account_age_days", _first(row, "account_age_days", "age_days"))
        kyc_status = clean_onboarding_value("kyc_status", _first(row, "kyc_status", "kyc", "kyc_state"))
        is_new_account = clean_onboarding_value(
            "is_new_account", _first(row, "is_new_account", "new_account")
        )
        if is_new_account is None and age_days is not None:
            is_new_account = age_days <= NEW_ACCOUNT_DAYS
        profile: dict[str, Any] = {}
        if age_days is not None:
            profile["account_age_days"] = age_days
        if kyc_status is not None:
            profile["kyc_status"] = kyc_status
        if is_new_account is not None:
            profile["is_new_account"] = is_new_account
        if profile:
            onboarding[aid] = {**onboarding.get(aid, {}), **profile}
        account_rows.append(
            {
                "account_id": aid,
                "account_type": _first(row, "account_type", "type"),
                "account_opened_at": _first(row, "account_opened_at", "opened_at", "created_at"),
                "device_id": _first(row, "device_id", "device"),
                "beneficiary_id": _first(row, "beneficiary_id", "beneficiary"),
                "ip_address": _first(row, "ip_address", "ip"),
                **profile,
            }
        )

    device_map: dict[str, list[str]] = defaultdict(list)
    for raw in devices_in:
        row = dict(raw)
        device_id = _first(row, "device_id", "id", "device")
        if device_id is None:
            continue
        accounts = _normalise_entity_list(_first(row, "account_ids", "accounts", "account_id", "account"))
        for aid in accounts:
            device_map[aid].append(str(device_id).strip())

    beneficiary_map: dict[str, list[str]] = defaultdict(list)
    for raw in beneficiaries_in:
        row = dict(raw)
        ben_id = _first(row, "beneficiary_id", "id", "beneficiary")
        if ben_id is None:
            continue
        accounts = _normalise_entity_list(
            _first(row, "account_ids", "accounts", "account_id", "account", "sender_account_id")
        )
        for aid in accounts:
            beneficiary_map[aid].append(str(ben_id).strip())

    for row in account_rows:
        aid = row["account_id"]
        if row.get("device_id") and not device_map.get(aid):
            device_map[aid] = [str(row["device_id"])]
        if row.get("beneficiary_id") and not beneficiary_map.get(aid):
            beneficiary_map[aid] = [str(row["beneficiary_id"])]

    transfers: list[dict[str, Any]] = []
    for idx, raw in enumerate(transfers_in):
        row = dict(raw)
        sender = _first(row, "sender_account_id", "from_account", "nameOrig", "source", "sender")
        receiver = _first(row, "receiver_account_id", "to_account", "nameDest", "target", "receiver")
        if sender is None or receiver is None:
            continue
        sender, receiver = str(sender).strip(), str(receiver).strip()
        ts = _first(row, "timestamp", "occurred_at", "time", "date")
        tx_id = _first(row, "transaction_id", "id", "tx_id")
        if tx_id is None:
            raw_key = f"{sender}|{receiver}|{ts}|{row.get('amount')}|{idx}"
            tx_id = "GIMP_" + hashlib.sha1(raw_key.encode("utf-8")).hexdigest()[:16]
        label = _truthy(_first(row, "is_mule", "label", "actual_label", "ground_truth", "is_laundering"))
        if label is not None and sender not in labels:
            labels[sender] = label
        device = _first(row, "device_id", "device")
        if device is None and device_map.get(sender):
            device = device_map[sender][0]
        beneficiary = _first(row, "beneficiary_id", "beneficiary")
        if beneficiary is None and beneficiary_map.get(sender):
            beneficiary = beneficiary_map[sender][0]
        sender_profile = onboarding.get(sender, {})
        transfer_age = clean_onboarding_value(
            "account_age_days", _first(row, "account_age_days", "age_days")
        )
        transfer_kyc = clean_onboarding_value(
            "kyc_status", _first(row, "kyc_status", "kyc", "kyc_state")
        )
        transfer_new = clean_onboarding_value(
            "is_new_account", _first(row, "is_new_account", "new_account")
        )
        transfer_profile: dict[str, Any] = {}
        if transfer_age is not None:
            transfer_profile["account_age_days"] = transfer_age
        if transfer_kyc is not None:
            transfer_profile["kyc_status"] = transfer_kyc
        if transfer_new is not None:
            transfer_profile["is_new_account"] = transfer_new
        elif transfer_age is not None and "is_new_account" not in sender_profile:
            transfer_profile["is_new_account"] = transfer_age <= NEW_ACCOUNT_DAYS
        if transfer_profile:
            onboarding[sender] = {**onboarding.get(sender, {}), **transfer_profile}
        transfers.append(
            {
                "transaction_id": str(tx_id),
                "sender_account_id": sender,
                "receiver_account_id": receiver,
                "amount": float(row.get("amount", row.get("Amount", 0.0)) or 0.0),
                "currency": str(_first(row, "currency") or "INR"),
                "timestamp": ts,
                "transaction_type": str(_first(row, "transaction_type", "type") or "TRANSFER"),
                "device_id": str(device) if device is not None else None,
                "beneficiary_id": str(beneficiary) if beneficiary is not None else None,
                "ip_address": _first(row, "ip_address", "ip"),
                "narration": _first(row, "narration", "description", "memo"),
                "channel": _first(row, "channel"),
                "account_age_days": transfer_age if transfer_age is not None else sender_profile.get("account_age_days"),
                "kyc_status": transfer_kyc if transfer_kyc is not None else sender_profile.get("kyc_status"),
                "is_new_account": transfer_new if transfer_new is not None else sender_profile.get("is_new_account"),
            }
        )

    return {
        "accounts": account_rows,
        "labels": labels,
        "device_map": device_map,
        "beneficiary_map": beneficiary_map,
        "transfers": transfers,
        "onboarding": onboarding,
    }


def _account_stats(bundle: dict[str, Any]) -> dict[str, dict[str, Any]]:
    labels = bundle["labels"]
    device_map = bundle["device_map"]
    beneficiary_map = bundle["beneficiary_map"]
    transfers = bundle["transfers"]
    onboarding = bundle.get("onboarding") or {}

    all_accounts: set[str] = {a["account_id"] for a in bundle["accounts"]}
    for t in transfers:
        all_accounts.add(t["sender_account_id"])
        all_accounts.add(t["receiver_account_id"])
    for aid in device_map:
        all_accounts.add(aid)
    for aid in beneficiary_map:
        all_accounts.add(aid)

    stats: dict[str, dict[str, Any]] = {
        aid: {
            "account_id": aid,
            "incoming_count": 0,
            "outgoing_count": 0,
            "incoming_sum": 0.0,
            "outgoing_sum": 0.0,
            "distinct_senders": set(),
            "distinct_receivers": set(),
            "first_in_ts": None,
            "first_out_ts": None,
            "devices": set(device_map.get(aid, [])),
            "beneficiaries": set(beneficiary_map.get(aid, [])),
        }
        for aid in all_accounts
    }
    for t in transfers:
        sender = stats[t["sender_account_id"]]
        receiver = stats[t["receiver_account_id"]]
        sender["outgoing_count"] += 1
        sender["outgoing_sum"] += t["amount"]
        sender["distinct_receivers"].add(t["receiver_account_id"])
        receiver["incoming_count"] += 1
        receiver["incoming_sum"] += t["amount"]
        receiver["distinct_senders"].add(t["sender_account_id"])
        if t.get("device_id"):
            sender["devices"].add(t["device_id"])
            receiver["devices"].add(t["device_id"])
        if t.get("beneficiary_id"):
            sender["beneficiaries"].add(t["beneficiary_id"])
        ts = t.get("timestamp")
        parsed = pd.to_datetime(ts, errors="coerce", utc=True) if ts else pd.NaT
        if pd.notna(parsed):
            if sender["first_out_ts"] is None or parsed < sender["first_out_ts"]:
                sender["first_out_ts"] = parsed
            if receiver["first_in_ts"] is None or parsed < receiver["first_in_ts"]:
                receiver["first_in_ts"] = parsed

    device_usage: dict[str, set[str]] = defaultdict(set)
    beneficiary_usage: dict[str, set[str]] = defaultdict(set)
    for aid, s in stats.items():
        for dev in s["devices"]:
            device_usage[dev].add(aid)
        for ben in s["beneficiaries"]:
            beneficiary_usage[ben].add(aid)

    kyc_review_states = {"pending", "not_started", "incomplete", "failed", "rejected", "review"}

    for aid, s in stats.items():
        reasons: list[str] = []
        profile = onboarding.get(aid) or {}
        age_days = profile.get("account_age_days")
        kyc_status = profile.get("kyc_status")
        is_new_account = profile.get("is_new_account")
        if is_new_account is None and age_days is not None:
            is_new_account = float(age_days) <= NEW_ACCOUNT_DAYS
        new_account_flag = bool(is_new_account) or (
            age_days is not None and float(age_days) <= NEW_ACCOUNT_DAYS
        )
        kyc_review_flag = bool(kyc_status) and str(kyc_status).strip().lower() in kyc_review_states
        if new_account_flag:
            reasons.append("NEW_ACCOUNT")
        if kyc_review_flag:
            reasons.append("KYC_REVIEW_PENDING")
        rapid_passthrough = (
            s["incoming_sum"] > 0
            and s["outgoing_sum"] >= 0.8 * s["incoming_sum"]
            and s["outgoing_sum"] <= 1.2 * s["incoming_sum"]
            and s["incoming_count"] >= 1
            and s["outgoing_count"] >= 1
        )
        if rapid_passthrough:
            reasons.append("RAPID_PASSTHROUGH")
        fan_out = s["outgoing_count"] >= 3 and len(s["distinct_receivers"]) >= 3
        if fan_out:
            reasons.append("FAN_OUT")
        fan_in = s["incoming_count"] >= 3 and len(s["distinct_senders"]) >= 3
        if fan_in:
            reasons.append("FAN_IN")
        shared_device = any(len(device_usage[d]) >= 3 for d in s["devices"])
        if shared_device:
            reasons.append("SHARED_DEVICE")
        shared_beneficiary = any(len(beneficiary_usage[b]) >= 2 for b in s["beneficiaries"])
        if shared_beneficiary:
            reasons.append("SHARED_BENEFICIARY")
        score = min(
            1.0,
            0.35 * float(rapid_passthrough)
            + 0.25 * float(fan_out)
            + 0.15 * float(fan_in)
            + 0.15 * float(shared_device)
            + 0.10 * float(shared_beneficiary)
            + 0.10 * float(new_account_flag)
            + 0.10 * float(kyc_review_flag),
        )
        s["account_age_days"] = age_days
        s["kyc_status"] = kyc_status
        s["is_new_account"] = bool(new_account_flag)
        s["reasons"] = reasons
        s["heuristic_score"] = round(score, 4)
        s["flagged"] = bool(reasons)
        s["has_label"] = aid in labels
        s["label"] = labels.get(aid)
        s["retention_ratio"] = (
            round((s["incoming_sum"] - s["outgoing_sum"]) / s["incoming_sum"], 4)
            if s["incoming_sum"] > 0
            else None
        )
    return stats


def _public_account_view(stat: dict[str, Any]) -> dict[str, Any]:
    return {
        "account_id": stat["account_id"],
        "incoming_count": stat["incoming_count"],
        "outgoing_count": stat["outgoing_count"],
        "incoming_sum": round(stat["incoming_sum"], 2),
        "outgoing_sum": round(stat["outgoing_sum"], 2),
        "distinct_senders": len(stat["distinct_senders"]),
        "distinct_receivers": len(stat["distinct_receivers"]),
        "devices": sorted(stat["devices"]),
        "beneficiaries": sorted(stat["beneficiaries"]),
        "heuristic_score": stat["heuristic_score"],
        "flagged": stat["flagged"],
        "reasons": stat["reasons"],
        "label": stat["label"],
        "retention_ratio": stat["retention_ratio"],
        "account_age_days": stat.get("account_age_days"),
        "kyc_status": stat.get("kyc_status"),
        "is_new_account": bool(stat.get("is_new_account", False)),
    }


def evaluate_graph_predictions(stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
    labelled = [s for s in stats.values() if s["has_label"]]
    if not labelled:
        return {
            "evaluated": False,
            "reason": "no_ground_truth_labels",
            "precision": None,
            "recall": None,
            "false_alert_rate": None,
            "threshold_calibrated": False,
            "confusion": {"tp": 0, "fp": 0, "tn": 0, "fn": 0},
        }
    tp = fp = tn = fn = 0
    for s in labelled:
        if s["flagged"] and s["label"]:
            tp += 1
        elif s["flagged"] and not s["label"]:
            fp += 1
        elif not s["flagged"] and s["label"]:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "evaluated": True,
        "labelled_accounts": len(labelled),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_alert_rate": round(fpr, 4),
        "threshold_calibrated": False,
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "method": "graph_heuristic",
    }


def _build_comparison(stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
    flagged = [s for s in stats.values() if s["flagged"]]
    cleared_labelled = [
        s for s in stats.values() if s["has_label"] and s["label"] is False and not s["flagged"]
    ]
    cleared = cleared_labelled or [
        s for s in stats.values() if not s["flagged"] and s["incoming_count"] + s["outgoing_count"] > 0
    ]
    cleared_sorted = sorted(
        cleared, key=lambda s: s["incoming_count"] + s["outgoing_count"], reverse=True
    )
    flagged_sorted = sorted(
        flagged, key=lambda s: (bool(s["label"]), s["heuristic_score"]), reverse=True
    )
    return {
        "flagged_example": _public_account_view(flagged_sorted[0]) if flagged_sorted else None,
        "cleared_legitimate_example": _public_account_view(cleared_sorted[0])
        if cleared_sorted
        else None,
    }


async def import_graph_bundle(
    db: AsyncSession,
    *,
    org_id,
    bundle: dict[str, Any],
    actor_id: str | None = None,
) -> dict[str, Any]:
    """Normalise, persist and evaluate a multi-entity graph bundle."""
    normalised = _normalise_bundle(bundle)
    stats = _account_stats(normalised)
    transfers = normalised["transfers"]
    accounts = normalised["accounts"]

    persist_frame = pd.DataFrame(transfers)
    inserted = 0
    skipped = 0
    if not persist_frame.empty:
        now = datetime.now(UTC).isoformat()
        persist_frame["timestamp"] = persist_frame["timestamp"].fillna(now)
        persist_frame["timestamp"] = persist_frame["timestamp"].astype(str).replace({"None": now, "nan": now})
        persist_frame["currency"] = persist_frame["currency"].fillna("INR")
        persist_frame["transaction_type"] = persist_frame["transaction_type"].fillna("TRANSFER")
        # Carry account-level first-seen device/beneficiary mapping onto transfers
        # for rows that did not specify them directly.
        persist_frame["device_id"] = persist_frame["device_id"].fillna(
            persist_frame["sender_account_id"].map(
                {a["account_id"]: (normalised["device_map"].get(a["account_id"]) or [None])[0] for a in accounts}
            )
        )
        persist_frame["beneficiary_id"] = persist_frame["beneficiary_id"].fillna(
            persist_frame["sender_account_id"].map(
                {
                    a["account_id"]: (normalised["beneficiary_map"].get(a["account_id"]) or [None])[0]
                    for a in accounts
                }
            )
        )
        meta = await persist_transactions(db, org_id, persist_frame, batch_size=1000)
        inserted = int(meta.get("inserted", 0))
        skipped = int(meta.get("skipped_existing", 0)) + int(meta.get("skipped_duplicate_in_file", 0))
        activity = meta.get("activity") or {}
        # Include account-only nodes so they are visible in tenant listings.
        for acct in accounts:
            activity.setdefault(
                acct["account_id"],
                {
                    "total_sent": 0,
                    "total_received": 0,
                    "total_transactions": 0,
                    "first_seen": None,
                    "last_seen": None,
                },
            )
        if activity:
            onboarding = {**normalised.get("onboarding", {}), **(meta.get("onboarding") or {})}
            await upsert_accounts(
                db, org_id, activity, batch_size=1000, onboarding=onboarding
            )
    elif accounts:
        from decimal import Decimal

        activity = {}
        for acct in accounts:
            activity[acct["account_id"]] = {
                "total_sent": Decimal(0),
                "total_received": Decimal(0),
                "total_transactions": 0,
                "first_seen": None,
                "last_seen": None,
            }
        await upsert_accounts(
            db,
            org_id,
            activity,
            batch_size=1000,
            onboarding=normalised.get("onboarding", {}),
        )

    # Reflect the heuristic outcome in persisted account risk and flag the
    # outgoing transfers of flagged senders so live clusters and alerts can pick
    # the imported graph up immediately.
    flagged_ids = [aid for aid, s in stats.items() if s["flagged"]]
    if flagged_ids:
        for aid in flagged_ids:
            score = float(stats[aid]["heuristic_score"])
            level = "CRITICAL" if score >= 0.8 else "HIGH" if score >= 0.5 else "MEDIUM"
            await db.execute(
                update(Account)
                .where(Account.org_id == org_id, Account.account_id == aid)
                .values(
                    risk_level=level,
                    composite_risk_score=max(50.0, round(score * 100.0, 2)),
                )
            )
            await db.execute(
                update(Transaction)
                .where(
                    Transaction.org_id == org_id,
                    Transaction.sender_account_id == aid,
                )
                .values(
                    is_flagged=True,
                    risk_score=round(score, 4),
                    risk_level=level,
                )
            )

    await db.commit()

    evaluation = evaluate_graph_predictions(stats)
    comparison = _build_comparison(stats)
    sample_accounts = [
        _public_account_view(s)
        for s in sorted(
            stats.values(),
            key=lambda s: (s["flagged"], bool(s["label"]), s["heuristic_score"]),
            reverse=True,
        )[:20]
    ]
    return {
        "counts": {
            "accounts": len(stats),
            "devices": sum(len(v) for v in normalised["device_map"].values()),
            "beneficiaries": sum(len(v) for v in normalised["beneficiary_map"].values()),
            "transfers": len(transfers),
            "transactions_inserted": inserted,
            "transactions_skipped": skipped,
            "labelled_accounts": len(normalised["labels"]),
        },
        "evaluation": evaluation,
        "comparison": comparison,
        "accounts": sample_accounts,
    }
