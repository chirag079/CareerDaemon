"""LangGraph workflow for preparing a matched job application packet."""

from functools import lru_cache
from typing import Any, Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from careerdemon.database.models import CandidateProfile, JobPosting
from careerdemon.models.service import ModelService
from careerdemon.schemas.applications import ApplicationPacketRead
from careerdemon.services.cover_letter import CoverLetterError, generate_cover_letter
from careerdemon.services.matching import get_candidate_job_matches
from careerdemon.services.resume_tailoring import ResumeTailoringError, tailor_resume


class PacketState(TypedDict, total=False):
    """Transient state passed between graph nodes; never persisted as a checkpoint."""

    session: Session
    candidate: CandidateProfile
    job: JobPosting
    model_service: ModelService
    match_score: int
    match_reasons: list[str]
    resume_draft: Any
    cover_letter_draft: Any
    errors: list[str]
    status: Literal["ready", "not_matched", "incomplete"]


def _match_job(state: PacketState) -> dict:
    matches = get_candidate_job_matches(
        state["session"], state["candidate"].id, limit=100
    )
    match = next(
        (item for item in matches or [] if item.job.id == state["job"].id),
        None,
    )
    if match is None:
        return {
            "status": "not_matched",
            "errors": ["This job did not meet the candidate's current fresher-fit threshold."],
        }
    return {"match_score": match.score, "match_reasons": match.reasons}


def _route_after_match(state: PacketState) -> str:
    return "stop" if state.get("status") == "not_matched" else "generate_resume"


async def _generate_resume(state: PacketState) -> dict:
    try:
        draft = await tailor_resume(
            state["model_service"], state["candidate"], state["job"]
        )
        return {"resume_draft": draft}
    except (ResumeTailoringError, Exception) as exc:
        return {"errors": [*state.get("errors", []), f"Resume: {exc}"]}


async def _generate_cover_letter(state: PacketState) -> dict:
    try:
        draft = await generate_cover_letter(
            state["model_service"], state["candidate"], state["job"]
        )
        return {"cover_letter_draft": draft}
    except (CoverLetterError, Exception) as exc:
        return {"errors": [*state.get("errors", []), f"Cover letter: {exc}"]}


def _finalize(state: PacketState) -> dict:
    ready = state.get("resume_draft") is not None and state.get("cover_letter_draft") is not None
    return {"status": "ready" if ready else "incomplete"}


@lru_cache(maxsize=1)
def _compiled_graph():
    graph = StateGraph(PacketState)
    graph.add_node("match_job", _match_job)
    graph.add_node("generate_resume", _generate_resume)
    graph.add_node("generate_cover_letter", _generate_cover_letter)
    graph.add_node("finalize", _finalize)
    graph.add_edge(START, "match_job")
    graph.add_conditional_edges(
        "match_job",
        _route_after_match,
        {"stop": END, "generate_resume": "generate_resume"},
    )
    graph.add_edge("generate_resume", "generate_cover_letter")
    graph.add_edge("generate_cover_letter", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


async def prepare_application_packet(
    session: Session,
    candidate: CandidateProfile,
    job: JobPosting,
    model_service: ModelService,
) -> ApplicationPacketRead:
    """Run deterministic fit assessment and generate reviewable application drafts."""
    if not candidate.target_roles:
        raise ValueError("Add at least one target role before preparing an application packet.")
    if not job.description_text:
        raise ValueError("This job has no description to prepare an application packet.")
    result = await _compiled_graph().ainvoke(
        {
            "session": session,
            "candidate": candidate,
            "job": job,
            "model_service": model_service,
            "errors": [],
        }
    )
    return ApplicationPacketRead(
        candidate_id=candidate.id,
        job_id=job.id,
        job_title=job.title,
        status=result.get("status", "incomplete"),
        match_score=result.get("match_score"),
        match_reasons=result.get("match_reasons", []),
        resume_draft=result.get("resume_draft"),
        cover_letter_draft=result.get("cover_letter_draft"),
        errors=result.get("errors", []),
        requires_human_approval=True,
    )
