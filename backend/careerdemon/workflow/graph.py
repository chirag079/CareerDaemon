"""LangGraph workflow for public job discovery, validation, matching, and ranking."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from careerdemon.jobs.schemas import JobPosting
from careerdemon.jobs.scoring import rank_jobs_by_fresher_salary
from careerdemon.matching.assessment import assess_job_fit
from careerdemon.profiles.schemas import CandidateProfile
from careerdemon.sources.base import JobSource
from careerdemon.sources.greenhouse import GreenhouseConnector
from careerdemon.sources.lever import LeverConnector
from careerdemon.workflow.state import JobHuntState

SourceFactory = Callable[[str], JobSource]


def default_source_factory(provider: str) -> JobSource:
    if provider == "greenhouse":
        return GreenhouseConnector()
    if provider == "lever":
        return LeverConnector()
    raise ValueError(f"Unsupported job source provider: {provider}")


def build_job_hunt_graph(
    *,
    source_factory: SourceFactory = default_source_factory,
):
    """Build a dependency-injected graph; no model calls are needed for deterministic steps."""

    async def discover(state: JobHuntState) -> dict[str, Any]:
        raw_jobs: list[dict[str, Any]] = []
        errors = list(state.get("errors", []))
        for source in state.get("source_configs", []):
            provider = source.get("provider", "")
            board_id = source.get("board_id", "")
            company_name = source.get("company_name", board_id)
            connector: JobSource | None = None
            try:
                connector = source_factory(provider)
                jobs = await connector.fetch_jobs(
                    board_id,
                    company_name=company_name,
                    limit=int(source.get("limit", "100")),
                )
                raw_jobs.extend(job.model_dump(mode="json") for job in jobs)
            except Exception as exc:
                errors.append(
                    f"{provider}/{board_id}: {type(exc).__name__}: {exc}"
                )
            finally:
                if connector is not None:
                    await connector.close()
        return {"raw_jobs": raw_jobs, "errors": errors}

    async def validate(state: JobHuntState) -> dict[str, Any]:
        valid_jobs: list[dict[str, Any]] = []
        errors = list(state.get("errors", []))
        for index, raw_job in enumerate(state.get("raw_jobs", [])):
            try:
                valid_jobs.append(JobPosting.model_validate(raw_job).model_dump(mode="json"))
            except Exception as exc:
                errors.append(f"job[{index}] validation failed: {type(exc).__name__}")
        return {"jobs": valid_jobs, "errors": errors}

    async def assess(state: JobHuntState) -> dict[str, Any]:
        profile = CandidateProfile.model_validate(state.get("profile", {}))
        assessments: dict[str, dict[str, Any]] = {}
        for raw_job in state.get("jobs", []):
            job = JobPosting.model_validate(raw_job)
            assessment = assess_job_fit(job, profile)
            assessments[str(job.source_url)] = assessment.model_dump(mode="json")
        return {"assessments": assessments}

    async def rank(state: JobHuntState) -> dict[str, Any]:
        jobs = [JobPosting.model_validate(item) for item in state.get("jobs", [])]
        fx_to_inr = state.get("fx_to_inr", {})
        ranked = rank_jobs_by_fresher_salary(jobs, fx_to_inr=fx_to_inr)
        assessments = state.get("assessments", {})
        results = []
        for item in ranked:
            results.append(
                {
                    "job": item.job.model_dump(mode="json"),
                    "annual_salary_inr": item.annual_salary_inr,
                    "salary_comparable": item.salary_comparable,
                    "fit_assessment": assessments.get(str(item.job.source_url)),
                }
            )
        return {"ranked_jobs": results}

    graph = StateGraph(JobHuntState)
    graph.add_node("discover", discover)
    graph.add_node("validate", validate)
    graph.add_node("assess", assess)
    graph.add_node("rank", rank)
    graph.add_edge(START, "discover")
    graph.add_edge("discover", "validate")
    graph.add_edge("validate", "assess")
    graph.add_edge("assess", "rank")
    graph.add_edge("rank", END)
    return graph.compile()
