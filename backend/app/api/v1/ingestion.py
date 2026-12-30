"""AEGIS v3 Phase 8 - unified, tenant-bound event ingestion API.

Write endpoints require valid service-client credentials (headers) with the
``ingest:write`` scope and are rate limited per service client. User-authenticated
read endpoints expose tenant-scoped status and dead letters (never payloads).
"""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import CurrentAuth, WriteAuth, require_org
from app.core.service_dependencies import ServiceIngestAuth, enforce_service_rate_limit
from app.db.database import get_db
from app.models.event import EventDeadLetter
from app.services.graph_import import import_graph_bundle
from app.services.unified_ingestion import (
    UnifiedIngestionDisabled,
    ingest_records,
    ingestion_status,
    list_dead_letters,
)

router = APIRouter()


class TransactionStreamPayload(BaseModel):
    transactions: list[Any] = Field(min_length=1)
    source: str = Field(default="stream", min_length=1, max_length=64)
    producer: str | None = Field(default=None, max_length=64)


class IngestEventsPayload(BaseModel):
    events: list[Any] = Field(min_length=1)
    source: str = Field(default="events", min_length=1, max_length=64)
    producer: str | None = Field(default=None, max_length=64)


class GraphImportPayload(BaseModel):
    """Multi-entity labelled graph bundle."""

    accounts: list[dict[str, Any]] = Field(default_factory=list)
    devices: list[dict[str, Any]] = Field(default_factory=list)
    beneficiaries: list[dict[str, Any]] = Field(default_factory=list)
    transfers: list[dict[str, Any]] = Field(default_factory=list)
    transactions: list[dict[str, Any]] | None = None


def _classify_csv_name(filename: str) -> str | None:
    lower = (filename or "").lower()
    if "transfer" in lower or "transaction" in lower or "tx" in lower:
        return "transfers"
    if "beneficiar" in lower:
        return "beneficiaries"
    if "device" in lower:
        return "devices"
    if "account" in lower:
        return "accounts"
    return None


@router.post("/ingestion/graph-import")
async def import_graph_json(
    payload: GraphImportPayload,
    auth: WriteAuth,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Import a JSON bundle of accounts, devices, beneficiaries and transfers."""
    org_id = require_org(auth)
    bundle = payload.model_dump()
    if bundle.get("transactions") and not bundle.get("transfers"):
        bundle["transfers"] = bundle["transactions"]
    result = await import_graph_bundle(db, org_id=org_id, bundle=bundle, actor_id=str(auth.user.id))
    result["org_id"] = str(org_id)
    return result


@router.post("/ingestion/graph-import/csv")
async def import_graph_csv(
    auth: WriteAuth,
    db: Annotated[AsyncSession, Depends(get_db)],
    files: Annotated[list[UploadFile], File()],
) -> dict[str, Any]:
    """Import labelled graph entities from CSV tables (accounts/devices/beneficiaries/transfers)."""
    import io

    import pandas as pd

    org_id = require_org(auth)
    bundle: dict[str, list[dict[str, Any]]] = {
        "accounts": [],
        "devices": [],
        "beneficiaries": [],
        "transfers": [],
    }
    total_bytes = 0
    for upload in files:
        raw = await upload.read()
        total_bytes += len(raw)
        if total_bytes > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Graph import files exceed 20 MB.")
        kind = _classify_csv_name(upload.filename or "")
        if kind is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Cannot classify CSV '{upload.filename}'. Name files with accounts, devices, "
                    "beneficiaries or transfers."
                ),
            )
        try:
            df = pd.read_csv(io.BytesIO(raw))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=422, detail=f"Failed to parse {upload.filename}: {exc}") from exc
        bundle[kind].extend(df.where(pd.notna(df), None).to_dict(orient="records"))
    if not any(bundle.values()):
        raise HTTPException(status_code=422, detail="No graph tables supplied.")
    result = await import_graph_bundle(db, org_id=org_id, bundle=bundle, actor_id=str(auth.user.id))
    result["org_id"] = str(org_id)
    return result


def _require_enabled() -> None:
    if not settings.UNIFIED_INGESTION_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="Unified ingestion is disabled (UNIFIED_INGESTION_ENABLED=false).",
        )


async def _run_batch(
    db: AsyncSession,
    context,
    *,
    records: list[Any],
    source: str,
    producer: str | None,
    idempotency_key: str | None,
) -> dict[str, Any]:
    _require_enabled()
    enforce_service_rate_limit(context)
    try:
        result = await ingest_records(
            db,
            org_id=context.org_id,
            records=records,
            source=source,
            producer=producer or f"service:{context.name}",
            actor_id=f"service:{context.client_id}",
            correlation_id=idempotency_key,
            idempotency_key=idempotency_key,
        )
    except UnifiedIngestionDisabled as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await db.commit()
    return result


@router.post("/stream/transactions")
async def stream_transactions(
    payload: TransactionStreamPayload,
    context: ServiceIngestAuth,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", max_length=128
    ),
    db: AsyncSession = Depends(get_db),
):
    return await _run_batch(
        db,
        context,
        records=payload.transactions,
        source=payload.source,
        producer=payload.producer,
        idempotency_key=idempotency_key,
    )


@router.post("/ingest/events")
async def ingest_events(
    payload: IngestEventsPayload,
    context: ServiceIngestAuth,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", max_length=128
    ),
    db: AsyncSession = Depends(get_db),
):
    return await _run_batch(
        db,
        context,
        records=payload.events,
        source=payload.source,
        producer=payload.producer,
        idempotency_key=idempotency_key,
    )


@router.post("/ingest/batch")
async def ingest_batch(
    payload: IngestEventsPayload,
    context: ServiceIngestAuth,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", max_length=128
    ),
    db: AsyncSession = Depends(get_db),
):
    return await _run_batch(
        db,
        context,
        records=payload.events,
        source=payload.source,
        producer=payload.producer,
        idempotency_key=idempotency_key,
    )


@router.get("/ingest/status")
async def get_ingest_status(
    auth: CurrentAuth,
    db: AsyncSession = Depends(get_db),
):
    org_id = require_org(auth)
    return await ingestion_status(db, org_id)


@router.get("/ingest/dead-letters")
async def get_ingest_dead_letters(
    auth: CurrentAuth,
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    _require_enabled()
    org_id = require_org(auth)
    rows = await list_dead_letters(db, org_id, limit=limit)
    return {
        "org_id": str(org_id),
        "items": [_dead_letter_to_dict(row) for row in rows],
    }


def _dead_letter_to_dict(row: EventDeadLetter) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "event_id": str(row.event_id),
        "event_type": row.event_type,
        "event_version": int(row.event_version or 0),
        "error": row.error,
        "payload_sha256": row.payload_sha256,
        "received_at": row.received_at.isoformat() if row.received_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
