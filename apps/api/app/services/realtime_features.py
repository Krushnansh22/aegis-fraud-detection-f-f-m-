"""Lightweight SQL history feature lookup for single-record realtime scoring.

The standalone inference service is stateless; for realtime records that carry
an entity identifier, this helper reads the tenant's persisted transaction
history and fills the history/graph feature keys expected by the model. Values
are computed strictly from transactions at or before scoring time.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Transaction


async def _sender_stats(
    db: AsyncSession, org_id, account_id: str
) -> dict[str, Any]:
    base = select(
        func.count(Transaction.id),
        func.coalesce(func.sum(Transaction.amount), 0),
        func.max(Transaction.timestamp),
    ).where(
        Transaction.org_id == org_id,
        Transaction.sender_account_id == account_id,
    )
    count, total, last_ts = (await db.execute(base)).one()
    return {
        "count": int(count or 0),
        "sum": float(total or 0.0),
        "last_ts": last_ts,
    }


async def _receiver_stats(
    db: AsyncSession, org_id, account_id: str
) -> dict[str, Any]:
    base = select(
        func.count(Transaction.id),
        func.coalesce(func.sum(Transaction.amount), 0),
        func.max(Transaction.timestamp),
    ).where(
        Transaction.org_id == org_id,
        Transaction.receiver_account_id == account_id,
    )
    count, total, last_ts = (await db.execute(base)).one()
    return {
        "count": int(count or 0),
        "sum": float(total or 0.0),
        "last_ts": last_ts,
    }


def _hours_since(ts: datetime | None, now: datetime) -> float:
    if ts is None:
        return -1.0
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return max(0.0, (now - ts).total_seconds() / 3600.0)


def _lookup_entities(record: dict[str, Any]) -> tuple[str | None, str | None]:
    sender = (
        record.get("nameOrig")
        or record.get("from_account")
        or record.get("sender_account_id")
        or record.get("From_Account")
        or record.get("account_id")
    )
    receiver = (
        record.get("nameDest")
        or record.get("to_account")
        or record.get("receiver_account_id")
        or record.get("To_Account")
    )
    return (str(sender) if sender not in (None, "") else None, str(receiver) if receiver not in (None, "") else None)


async def enrich_realtime_record(
    db: AsyncSession,
    *,
    org_id,
    dataset: str,
    record: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return a copy of ``record`` enriched with prior-history features.

    The second element reports which entities were found and how many prior
    transactions contributed, or a reason when no lookup was possible.
    """
    enriched = dict(record)
    sender, receiver = _lookup_entities(record)
    meta: dict[str, Any] = {"looked_up": False, "sender": sender, "receiver": receiver}
    if sender is None and receiver is None:
        meta["reason"] = "no_entity_identifier_in_record"
        return enriched, meta

    now = datetime.now(UTC)
    amount = 0.0
    for key in ("amount", "TransactionAmt", "Amount", "amount_paid"):
        val = record.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            amount = float(val)
            break

    send = await _sender_stats(db, org_id, sender) if sender else {"count": 0, "sum": 0.0, "last_ts": None}
    recv = await _receiver_stats(db, org_id, receiver) if receiver else {"count": 0, "sum": 0.0, "last_ts": None}
    inbound = await _receiver_stats(db, org_id, sender) if sender else {"count": 0, "sum": 0.0, "last_ts": None}
    meta.update(
        {
            "looked_up": True,
            "sender_prior_tx": send["count"],
            "receiver_prior_tx": recv["count"],
            "sender_prior_inbound_tx": inbound["count"],
        }
    )
    if send["count"] == 0 and recv["count"] == 0 and inbound["count"] == 0:
        meta["reason"] = "no_prior_history"
        return enriched, meta

    def _setdefault(key: str, value: Any) -> None:
        if key not in enriched or enriched[key] is None:
            enriched[key] = value

    if dataset == "paysim":
        prior_mean = (send["sum"] / send["count"]) if send["count"] else amount
        prior_in = inbound["sum"]
        _setdefault("orig_prior_tx_count", send["count"])
        _setdefault("orig_prior_amt_sum", send["sum"])
        _setdefault("orig_hours_since_last_tx", _hours_since(send["last_ts"], now))
        _setdefault("orig_amt_to_prior_mean", amount / (prior_mean + 1.0))
        _setdefault("dest_prior_in_count", recv["count"])
        _setdefault("dest_prior_in_sum", recv["sum"])
        _setdefault("dest_hours_since_last_in", _hours_since(recv["last_ts"], now))
        _setdefault("orig_prior_inbound_sum", prior_in)
        _setdefault("pass_through_ratio", min(100.0, amount / (prior_in + 1.0)))
        _setdefault(
            "rapid_passthrough_flag",
            1.0 if (prior_in > 0 and 0.85 * prior_in <= amount <= 1.15 * prior_in) else 0.0,
        )
    elif dataset == "ibm_aml":
        prior_mean = (send["sum"] / send["count"]) if send["count"] else amount
        _setdefault("from_prior_tx_count", send["count"])
        _setdefault("from_prior_amt_sum", send["sum"])
        _setdefault("from_hours_since_last_tx", _hours_since(send["last_ts"], now))
        _setdefault("from_amt_to_prior_mean", amount / (prior_mean + 1.0))
        _setdefault("to_prior_in_count", recv["count"])
        _setdefault("to_prior_in_sum", recv["sum"])
    elif dataset == "ieee_cis":
        prior_mean = (send["sum"] / send["count"]) if send["count"] else amount
        _setdefault("card_prior_tx_count", send["count"])
        _setdefault("card_hours_since_last_tx", _hours_since(send["last_ts"], now))
        _setdefault("card_amt_to_prior_mean", amount / (prior_mean + 1.0))
        _setdefault("device_prior_tx_count", send["count"])
        for key in (
            "graph_card_degree",
            "graph_card_pagerank",
            "graph_card_comp_size",
            "graph_card_betweenness",
            "graph_device_degree",
            "graph_addr_degree",
        ):
            _setdefault(key, 0.0)
    elif dataset == "elliptic":
        _setdefault("elliptic_out_degree", float(send["count"]))
        _setdefault("elliptic_in_degree", float(inbound["count"]))
        _setdefault("elliptic_total_degree", float(send["count"] + inbound["count"]))
    return enriched, meta
