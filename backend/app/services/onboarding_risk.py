"""New-account fraud, KYC and scam-signal enrichment for account APIs.

Combines persisted account onboarding metadata with the point-in-time scam/KYC
signals from :mod:`ml.signals` so account lists, account detail and overview
aggregates expose a consistent set of risk drivers and scores.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import pandas as pd
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Account, Transaction
from ml.signals import NEW_ACCOUNT_DAYS, compute_scam_kyc_signals

KYC_REVIEW_STATES: tuple[str, ...] = (
    "pending",
    "not_started",
    "incomplete",
    "failed",
    "rejected",
    "review",
)

SCAM_SIGNAL_FIELDS: tuple[str, ...] = (
    "scam_new_account_flag",
    "scam_rapid_cashout_flag",
    "scam_dormant_burst_flag",
    "scam_lure_split_flag",
    "scam_suspicious_narration_flag",
    "scam_suspicious_channel_flag",
)


def is_kyc_review_status(value: Any) -> bool:
    return bool(value) and str(value).strip().lower() in set(KYC_REVIEW_STATES)


def new_account_condition():
    """SQL predicate matching persisted newly onboarded accounts."""
    return or_(
        Account.is_new_account.is_(True),
        Account.account_age_days <= NEW_ACCOUNT_DAYS,
    )


def onboarding_condition():
    """SQL predicate matching persisted new-account / KYC-review accounts."""
    return or_(
        new_account_condition(),
        Account.kyc_status.in_(list(KYC_REVIEW_STATES)),
    )


def _account_age_days(account: Account) -> float | None:
    if account.account_age_days is None:
        return None
    try:
        return float(account.account_age_days)
    except (TypeError, ValueError):
        return None


def enrich_account_risk(account: Account, signals: dict[str, Any]) -> dict[str, Any]:
    """Merge persisted onboarding metadata and transaction-derived scam signals."""
    age_days = _account_age_days(account)
    kyc_status = account.kyc_status
    new_from_metadata = bool(account.is_new_account) or (
        age_days is not None and age_days <= NEW_ACCOUNT_DAYS
    )
    signal_new = float(signals.get("scam_new_account_flag") or 0.0) >= 1.0
    is_new = bool(new_from_metadata or signal_new)
    kyc_review = is_kyc_review_status(kyc_status)

    reasons: list[str] = []
    for code in signals.get("scam_reason_codes") or []:
        if code and code not in reasons:
            reasons.append(str(code))
    if is_new and "NEW_ACCOUNT" not in reasons:
        reasons.append("NEW_ACCOUNT")
    if kyc_review and "KYC_REVIEW_PENDING" not in reasons:
        reasons.append("KYC_REVIEW_PENDING")

    scam_score = float(signals.get("scam_score") or 0.0)
    onboarding_bonus = (0.20 if is_new else 0.0) + (0.20 if kyc_review else 0.0)
    onboarding_risk_score = round(min(1.0, scam_score + onboarding_bonus), 4)

    payload: dict[str, Any] = {
        "account_age_days": age_days,
        "kyc_status": kyc_status,
        "is_new_account": is_new,
        "kyc_review_required": kyc_review,
        "scam_score": round(scam_score, 4),
        "onboarding_risk_score": onboarding_risk_score,
        "scam_reason_codes": reasons,
        "risk_drivers": reasons,
    }
    for field in SCAM_SIGNAL_FIELDS:
        payload[field] = float(signals.get(field) or 0.0)
    payload["scam_retention_ratio"] = float(signals.get("scam_retention_ratio") or 0.0)
    payload["scam_dormancy_days"] = float(signals.get("scam_dormancy_days") or 0.0)
    return payload


async def load_account_risk_map(
    db: AsyncSession,
    org_id: Any,
    accounts: Iterable[Account],
) -> dict[str, dict[str, Any]]:
    """Compute enriched onboarding/scam risk payloads for a bounded account set."""
    account_list = list(accounts)
    if not account_list:
        return {}
    ids = [a.account_id for a in account_list]

    rows = (
        await db.execute(
            select(
                Transaction.sender_account_id,
                Transaction.receiver_account_id,
                Transaction.amount,
                Transaction.timestamp,
                Transaction.metadata_json,
            ).where(
                Transaction.org_id == org_id,
                or_(
                    Transaction.sender_account_id.in_(ids),
                    Transaction.receiver_account_id.in_(ids),
                ),
            )
        )
    ).all()

    event_rows: list[dict[str, Any]] = []
    for sender, receiver, amount, timestamp, metadata in rows:
        meta = metadata if isinstance(metadata, dict) else {}
        event_rows.append(
            {
                "sender_account_id": sender,
                "receiver_account_id": receiver,
                "amount": float(amount or 0.0),
                "timestamp": timestamp,
                "narration": meta.get("narration"),
                "channel": meta.get("channel"),
            }
        )
    events_df = pd.DataFrame(
        event_rows,
        columns=[
            "sender_account_id",
            "receiver_account_id",
            "amount",
            "timestamp",
            "narration",
            "channel",
        ],
    )

    now = datetime.now(timezone.utc)
    result: dict[str, dict[str, Any]] = {}
    for account in account_list:
        opened_at = None
        age_days = _account_age_days(account)
        if age_days is not None:
            opened_at = now - timedelta(days=max(age_days, 0.0))
        signals = compute_scam_kyc_signals(
            events_df,
            account.account_id,
            account_opened_at=opened_at,
        )
        result[account.account_id] = enrich_account_risk(account, signals)
    return result


def summarize_onboarding_overview(
    accounts: Iterable[Account],
    risk_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate counts and reason frequencies for the analytics overview."""
    new_accounts = 0
    high_risk_new_accounts = 0
    kyc_pending_accounts = 0
    scam_signal_accounts = 0
    reason_counts: dict[str, int] = {}
    for account in accounts:
        risk = risk_map.get(account.account_id) or {}
        is_new = bool(risk.get("is_new_account"))
        kyc_review = bool(risk.get("kyc_review_required"))
        if is_new:
            new_accounts += 1
            if str(account.risk_level or "").upper() in {"HIGH", "CRITICAL"} or (
                float(account.composite_risk_score or 0.0) >= 50.0
            ):
                high_risk_new_accounts += 1
        if kyc_review:
            kyc_pending_accounts += 1
        if float(risk.get("scam_score") or 0.0) > 0.0:
            scam_signal_accounts += 1
        for reason in risk.get("risk_drivers") or []:
            reason_counts[str(reason)] = reason_counts.get(str(reason), 0) + 1
    return {
        "new_accounts": new_accounts,
        "high_risk_new_accounts": high_risk_new_accounts,
        "kyc_pending_accounts": kyc_pending_accounts,
        "scam_signal_accounts": scam_signal_accounts,
        "reason_counts": reason_counts,
        "onboarding_reason_counts": reason_counts,
    }
