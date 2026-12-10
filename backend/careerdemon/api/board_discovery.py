"""Persisted evidence-backed ATS board discovery candidate workflow."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon.database.models import BoardDiscoveryCandidate, DiscoverySource
from careerdemon.database.session import get_db
from careerdemon.schemas.board_discovery import BoardCandidateRead, BoardDiscoveryRequest
from careerdemon.services.board_discovery import discover_board_references, verify_board_reference

router = APIRouter(prefix="/api/v1/board-discovery", tags=["ATS board discovery"])


def _read(candidate: BoardDiscoveryCandidate) -> BoardCandidateRead:
    return BoardCandidateRead(
        id=candidate.id,
        company_name=candidate.company_name,
        provider=candidate.provider,
        board_id=candidate.board_id,
        board_url=candidate.board_url,
        careers_url=candidate.careers_url,
        company_website_url=candidate.company_website_url,
        country=candidate.country,
        evidence_excerpt=candidate.evidence_excerpt,
        verified=candidate.verified,
        verification_http_status=candidate.verification_http_status,
        discovered_job_count=candidate.discovered_job_count,
        verification_note=candidate.verification_note,
        status=candidate.status,
        created_at=candidate.created_at,
        updated_at=candidate.updated_at,
    )


@router.post("", response_model=list[BoardCandidateRead], status_code=status.HTTP_200_OK)
def discover_boards(
    payload: BoardDiscoveryRequest,
    session: Annotated[Session, Depends(get_db)],
) -> list[BoardCandidateRead]:
    """Inspect one public company careers page and persist provider-verified board candidates."""
    try:
        references = discover_board_references(str(payload.careers_url))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail="Could not inspect the supplied public careers page."
        ) from exc

    results: list[BoardCandidateRead] = []
    for reference in references:
        try:
            verified = verify_board_reference(reference.provider, reference.board_id)
        except Exception:
            # Provider failures are isolated; a candidate is never trusted by default.
            from careerdemon.services.board_discovery import BoardVerification
            verified = BoardVerification(
                False, None, None, "Could not verify this board with its provider API."
            )
        existing = session.scalar(
            select(BoardDiscoveryCandidate).where(
                BoardDiscoveryCandidate.provider == reference.provider,
                BoardDiscoveryCandidate.board_id == reference.board_id,
            )
        )
        if existing is None:
            existing = BoardDiscoveryCandidate(
                company_name=payload.company_name.strip(),
                provider=reference.provider,
                board_id=reference.board_id,
                board_url=reference.board_url,
                careers_url=str(payload.careers_url),
                company_website_url=(
                    str(payload.company_website_url) if payload.company_website_url else None
                ),
                country=payload.country,
                evidence_excerpt=reference.evidence_excerpt,
                verified=verified.verified,
                verification_http_status=verified.http_status,
                discovered_job_count=verified.job_count,
                verification_note=verified.note,
                status="pending",
            )
            session.add(existing)
        elif existing.status == "pending":
            existing.company_name = payload.company_name.strip()
            existing.board_url = reference.board_url
            existing.careers_url = str(payload.careers_url)
            existing.company_website_url = (
                str(payload.company_website_url) if payload.company_website_url else None
            )
            existing.country = payload.country
            existing.evidence_excerpt = reference.evidence_excerpt
            existing.verified = verified.verified
            existing.verification_http_status = verified.http_status
            existing.discovered_job_count = verified.job_count
            existing.verification_note = verified.note
        results.append(existing)

    try:
        session.commit()
        for candidate in results:
            session.refresh(candidate)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="A discovered board was saved concurrently.") from exc
    return [_read(candidate) for candidate in results]


@router.get("", response_model=list[BoardCandidateRead])
def list_discovered_boards(
    session: Annotated[Session, Depends(get_db)],
) -> list[BoardCandidateRead]:
    rows = session.scalars(
        select(BoardDiscoveryCandidate).order_by(BoardDiscoveryCandidate.created_at.desc())
    ).all()
    return [_read(row) for row in rows]


@router.post("/{candidate_id}/add", response_model=BoardCandidateRead)
def add_discovered_board(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> BoardCandidateRead:
    """Promote a verified board candidate into the ordinary source registry."""
    candidate = session.get(BoardDiscoveryCandidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Discovered board candidate not found.")
    if candidate.status == "dismissed":
        raise HTTPException(status_code=409, detail="This board candidate was dismissed.")
    if not candidate.verified:
        raise HTTPException(status_code=409, detail="Only provider-verified boards can be added.")

    source = session.scalar(
        select(DiscoverySource).where(
            DiscoverySource.provider == candidate.provider,
            DiscoverySource.board_id == candidate.board_id,
        )
    )
    if source is None:
        source = DiscoverySource(
            provider=candidate.provider,
            company_name=candidate.company_name,
            board_id=candidate.board_id,
            country=candidate.country,
            company_website_url=candidate.company_website_url,
            careers_url=candidate.careers_url,
            enabled=True,
        )
        session.add(source)
    candidate.status = "added"
    try:
        session.commit()
        session.refresh(candidate)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="This board is already registered.") from exc
    return _read(candidate)


@router.post("/{candidate_id}/dismiss", response_model=BoardCandidateRead)
def dismiss_discovered_board(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> BoardCandidateRead:
    candidate = session.get(BoardDiscoveryCandidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Discovered board candidate not found.")
    if candidate.status == "added":
        raise HTTPException(status_code=409, detail="An added board cannot be dismissed here.")
    candidate.status = "dismissed"
    candidate.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(candidate)
    return _read(candidate)
