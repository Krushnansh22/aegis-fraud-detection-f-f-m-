"""Build live mule/risk clusters from the tenant's persisted SQL graph."""
from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Account, Transaction


async def build_live_clusters(
    db: AsyncSession,
    *,
    org_id,
    flagged_transaction_ids: set[str] | None = None,
    max_clusters: int = 6,
    max_nodes: int = 25,
    max_edges: int = 40,
) -> list[dict[str, Any]]:
    """Return bounded clusters around high-risk accounts or flagged transactions.

    Edges are real tenant transactions; node risk comes from persisted account
    scores and flagged transaction membership. The graph is intentionally
    bounded so a large tenant cannot exhaust memory in a UI request.
    """
    accounts = (
        await db.execute(
            select(Account).where(
                Account.org_id == org_id,
                Account.risk_level.in_(["HIGH", "CRITICAL"]),
            ).limit(200)
        )
    ).scalars().all()
    risky_accounts = {a.account_id: a for a in accounts}

    txs = (
        await db.execute(
            select(Transaction).where(
                Transaction.org_id == org_id,
                Transaction.is_flagged.is_(True),
            ).order_by(Transaction.timestamp.desc()).limit(200)
        )
    ).scalars().all()
    flagged_txs = list(txs)
    if flagged_transaction_ids:
        extra = (
            await db.execute(
                select(Transaction).where(
                    Transaction.org_id == org_id,
                    Transaction.transaction_id.in_(list(flagged_transaction_ids)[:200]),
                )
            )
        ).scalars().all()
        seen_ids = {t.id for t in flagged_txs}
        flagged_txs.extend(t for t in extra if t.id not in seen_ids)
    if not flagged_txs and not risky_accounts:
        return []

    seeds: set[str] = set(risky_accounts.keys())
    for t in flagged_txs:
        seeds.add(t.sender_account_id)
        seeds.add(t.receiver_account_id)

    # Include one-hop neighbours of seeds to form connected components.
    neighbor_txs = (
        await db.execute(
            select(Transaction).where(
                Transaction.org_id == org_id,
            ).where(
                Transaction.sender_account_id.in_(list(seeds)[:200])
                | Transaction.receiver_account_id.in_(list(seeds)[:200])
            ).order_by(Transaction.timestamp.desc()).limit(500)
        )
    ).scalars().all()

    # Union-find connected components over seed-relevant transactions.
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for t in neighbor_txs:
        if t.sender_account_id in seeds or t.receiver_account_id in seeds:
            union(t.sender_account_id, t.receiver_account_id)

    components: dict[str, list[str]] = defaultdict(list)
    for node in list(parent.keys()):
        components[find(node)].append(node)

    clusters: list[dict[str, Any]] = []
    for root, members in components.items():
        if membership_only_noise(members, seeds):
            continue
        edge_rows = [
            t for t in neighbor_txs
            if t.sender_account_id in set(members) and t.receiver_account_id in set(members)
        ]
        if not edge_rows:
            continue
        node_ids = []
        seen_nodes: set[str] = set()
        for t in edge_rows:
            for nid in (t.sender_account_id, t.receiver_account_id):
                if nid not in seen_nodes and len(node_ids) < max_nodes:
                    seen_nodes.add(nid)
                    node_ids.append(nid)
        nodes: list[dict[str, Any]] = []
        for nid in node_ids:
            acct = risky_accounts.get(nid)
            risk_level = acct.risk_level if acct else ("HIGH" if nid in seeds else "MEDIUM")
            risk_score = float(acct.composite_risk_score) if acct else (0.75 if nid in seeds else 0.45)
            nodes.append(
                {
                    "id": nid,
                    "kind": "account",
                    "risk_band": risk_level if risk_level in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} else "HIGH",
                    "risk_score": round(risk_score, 3),
                }
            )
        edges = []
        for t in edge_rows[:max_edges]:
            edges.append(
                {
                    "source": t.sender_account_id,
                    "target": t.receiver_account_id,
                    "amount": round(float(t.amount), 2),
                    "relation": "TRANSFERRED_TO",
                    "timestamp": t.timestamp.isoformat() if t.timestamp else None,
                    "transaction_id": t.transaction_id,
                }
            )
        digest = hashlib.sha1(",".join(sorted(members)).encode("utf-8")).hexdigest()[:10]
        critical = any(n["risk_band"] == "CRITICAL" for n in nodes)
        clusters.append(
            {
                "cluster_id": f"live_{digest}",
                "dataset": "live",
                "pattern_type": "LIVE_RING",
                "risk_band": "CRITICAL" if critical else "HIGH",
                "total_laundering_tx": sum(1 for t in edge_rows if t.is_flagged),
                "nodes": nodes,
                "edges": edges,
            }
        )
        if len(clusters) >= max_clusters:
            break
    return clusters


def membership_only_noise(members: list[str], seeds: set[str]) -> bool:
    """Skip isolated two-node components with no risky account or flagged tx."""
    return len(members) < 2 or not any(m in seeds for m in members)
