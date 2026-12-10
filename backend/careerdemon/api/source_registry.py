"""CRUD and batch sync endpoints for verified public ATS source registrations."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon.api.discovery import FETCHERS
from careerdemon.database.models import DiscoverySource
from careerdemon.database.session import get_db
from careerdemon.schemas.discovery import SourceSyncOutcome
from careerdemon.schemas.source_registry import (
    DiscoverySourceCreate,
    DiscoverySourceRead,
    DiscoverySourceUpdate,
)
from careerdemon.services.jobs import ingest_job

router = APIRouter(prefix="/api/v1/discovery-sources", tags=["ATS source registry"])


def _read(source: DiscoverySource) -> DiscoverySourceRead:
    return DiscoverySourceRead.model_validate(source, from_attributes=True)


@router.get("", response_model=list[DiscoverySourceRead])
def list_sources(session: Annotated[Session, Depends(get_db)]) -> list[DiscoverySourceRead]:
    rows = session.scalars(
        select(DiscoverySource).order_by(DiscoverySource.company_name, DiscoverySource.provider)
    ).all()
    return [_read(row) for row in rows]


@router.post("", response_model=DiscoverySourceRead, status_code=status.HTTP_201_CREATED)
def create_source(
    payload: DiscoverySourceCreate,
    session: Annotated[Session, Depends(get_db)],
) -> DiscoverySourceRead:
    source = DiscoverySource(
        provider=payload.provider,
        company_name=payload.company_name.strip(),
        board_id=payload.board_id.strip(),
        country=payload.country,
        company_website_url=str(payload.company_website_url) if payload.company_website_url else None,
        careers_url=str(payload.careers_url) if payload.careers_url else None,
        enabled=True,
    )
    session.add(source)
    try:
        session.commit()
        session.refresh(source)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="This provider board is already registered.") from exc
    return _read(source)


@router.patch("/{source_id}", response_model=DiscoverySourceRead)
def update_source(
    source_id: UUID,
    payload: DiscoverySourceUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> DiscoverySourceRead:
    source = session.get(DiscoverySource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Discovery source not found.")
    source.enabled = payload.enabled
    session.commit()
    session.refresh(source)
    return _read(source)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: UUID, session: Annotated[Session, Depends(get_db)]) -> None:
    source = session.get(DiscoverySource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Discovery source not found.")
    session.delete(source)
    session.commit()


@router.post("/sync")
def sync_enabled_sources(
    session: Annotated[Session, Depends(get_db)],
) -> dict:
    """Sync enabled boards independently; one provider failure does not stop others."""
    sources = session.scalars(
        select(DiscoverySource)
        .where(DiscoverySource.enabled.is_(True))
        .order_by(DiscoverySource.company_name)
    ).all()
    outcomes: list[SourceSyncOutcome] = []
    for source in sources:
        fetcher = FETCHERS.get(source.provider)
        if fetcher is None:
            outcome = SourceSyncOutcome(
                provider=source.provider,
                company_name=source.company_name,
                error="Provider is not currently supported.",
            )
            source.last_sync_error = "Unsupported provider"
            outcomes.append(outcome)
            continue
        try:
            identifier = (
                {"greenhouse": "board_token", "lever": "site"}.get(source.provider, "board_id")
            )
            jobs = fetcher(
                company_name=source.company_name,
                country=source.country,
                company_website_url=source.company_website_url,
                careers_url=source.careers_url,
                **{identifier: source.board_id},
            )
            created = updated = 0
            for job in jobs:
                _, is_new = ingest_job(session, job)
                created += int(is_new)
                updated += int(not is_new)
            source.last_synced_at = datetime.now(UTC)
            source.last_sync_error = None
            session.commit()
            outcomes.append(SourceSyncOutcome(
                provider=source.provider, company_name=source.company_name,
                fetched=len(jobs), created=created, updated=updated,
            ))
        except (httpx.HTTPError, ValueError, IntegrityError) as exc:
            session.rollback()
            # Re-fetch the registry row after rollback before recording the failure.
            failed_source = session.get(DiscoverySource, source.id)
            if failed_source is not None:
                failed_source.last_sync_error = type(exc).__name__
                session.commit()
            outcomes.append(SourceSyncOutcome(
                provider=source.provider, company_name=source.company_name,
                error=f"{type(exc).__name__}: source could not be synced.",
            ))
        except Exception:
            session.rollback()
            failed_source = session.get(DiscoverySource, source.id)
            if failed_source is not None:
                failed_source.last_sync_error = "Unexpected sync error"
                session.commit()
            outcomes.append(SourceSyncOutcome(
                provider=source.provider, company_name=source.company_name,
                error="Unexpected error: source could not be synced.",
            ))
    return {
        "sources": outcomes,
        "fetched": sum(item.fetched for item in outcomes),
        "created": sum(item.created for item in outcomes),
        "updated": sum(item.updated for item in outcomes),
        "failed_sources": sum(item.error is not None for item in outcomes),
    }
