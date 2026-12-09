"""Business logic for candidate profile and skill management."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from careerdemon.database.models import CandidateProfile, CandidateSkill, Skill
from careerdemon.schemas.candidates import CandidateSkillInput


def get_candidate_with_skills(session: Session, candidate_id) -> CandidateProfile | None:
    """Fetch a candidate and eagerly load the associated skill records."""
    statement = (
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills).selectinload(CandidateSkill.skill))
        .where(CandidateProfile.id == candidate_id)
    )
    return session.scalar(statement)


def replace_candidate_skills(
    session: Session,
    candidate: CandidateProfile,
    skills: list[CandidateSkillInput],
) -> CandidateProfile:
    """Replace a candidate's skill list, reusing normalized shared skill rows."""
    candidate.skills.clear()
    seen_names: set[str] = set()

    for item in skills:
        normalized_name = item.name.casefold()
        if normalized_name in seen_names:
            raise ValueError(f"Duplicate skill in request: {item.name}")
        seen_names.add(normalized_name)

        skill = session.scalar(
            select(Skill).where(Skill.normalized_name == normalized_name)
        )
        if skill is None:
            skill = Skill(name=item.name, normalized_name=normalized_name)
            session.add(skill)
            session.flush()

        candidate.skills.append(
            CandidateSkill(
                skill=skill,
                proficiency_level=item.proficiency_level,
                years_experience=item.years_experience,
            )
        )

    session.flush()
    return candidate
