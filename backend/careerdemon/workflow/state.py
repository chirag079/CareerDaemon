"""Serializable state shared by the job-hunt graph nodes."""

from typing import Any, TypedDict


class JobHuntState(TypedDict, total=False):
    source_configs: list[dict[str, str]]
    profile: dict[str, Any]
    fx_to_inr: dict[str, float]
    raw_jobs: list[dict[str, Any]]
    jobs: list[dict[str, Any]]
    assessments: dict[str, dict[str, Any]]
    ranked_jobs: list[dict[str, Any]]
    errors: list[str]
