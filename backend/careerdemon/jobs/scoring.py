"""Deterministic compensation comparison and job ranking.

No salary is inferred here. Currency conversion must be supplied by a trusted FX source;
without a conversion rate, amounts in different currencies are not compared numerically.
"""

from __future__ import annotations

from dataclasses import dataclass

from careerdemon.jobs.schemas import JobPosting, SalaryPeriod


@dataclass(frozen=True)
class RankedJob:
    job: JobPosting
    annual_salary_inr: float | None
    salary_comparable: bool
    match_score: float | None = None


def annual_salary_inr(
    job: JobPosting,
    *,
    fx_to_inr: dict[str, float],
) -> float | None:
    salary = job.salary
    if salary.minimum is None and salary.maximum is None:
        return None
    if not salary.currency:
        return None

    if salary.minimum is not None and salary.maximum is not None:
        amount = (salary.minimum + salary.maximum) / 2
    else:
        amount = salary.minimum if salary.minimum is not None else salary.maximum
    if amount is None:
        return None

    if salary.period == SalaryPeriod.YEAR:
        annual_amount = amount
    elif salary.period == SalaryPeriod.MONTH:
        annual_amount = amount * 12
    else:
        # Hourly pay is not annualized without verified working-hours assumptions.
        return None

    conversion = fx_to_inr.get(salary.currency.upper())
    if conversion is None or conversion <= 0:
        return None
    return round(annual_amount * conversion, 2)


def rank_jobs_by_fresher_salary(
    jobs: list[JobPosting],
    *,
    fx_to_inr: dict[str, float] | None = None,
) -> list[RankedJob]:
    """Sort comparable disclosed annual compensation first; unknowns never get invented."""
    rates = {"INR": 1.0, **(fx_to_inr or {})}
    ranked = [
        RankedJob(
            job=job,
            annual_salary_inr=annual_salary_inr(job, fx_to_inr=rates),
            salary_comparable=annual_salary_inr(job, fx_to_inr=rates) is not None,
        )
        for job in jobs
    ]
    return sorted(
        ranked,
        key=lambda item: (
            item.salary_comparable,
            item.annual_salary_inr if item.annual_salary_inr is not None else -1,
            item.job.title.casefold(),
        ),
        reverse=True,
    )
