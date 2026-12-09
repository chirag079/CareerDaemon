"""Response schemas for candidate-to-job matching."""

from pydantic import BaseModel, Field

from careerdemon.schemas.jobs import JobPostingRead


class JobMatchRead(BaseModel):
    """A ranked job and the evidence behind its score."""

    job: JobPostingRead
    match_score: int = Field(ge=0, le=100)
    matched_roles: list[str]
    matched_skills: list[str]
    reasons: list[str]


class JobMatchListRead(BaseModel):
    """Candidate matching response with scoring methodology."""

    candidate_id: str
    scoring_method: str
    matches: list[JobMatchRead]
