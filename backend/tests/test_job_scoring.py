from careerdemon.jobs.schemas import JobPosting, SalaryInfo, SalaryPeriod, SalarySource
from careerdemon.jobs.scoring import annual_salary_inr, rank_jobs_by_fresher_salary


def make_job(title: str, minimum: float | None, maximum: float | None) -> JobPosting:
    return JobPosting(
        title=title,
        company="Example Co",
        source_name="test",
        source_url="https://example.com/jobs/1",
        salary=SalaryInfo(
            minimum=minimum,
            maximum=maximum,
            currency="INR" if minimum is not None or maximum is not None else None,
            period=(
                SalaryPeriod.YEAR
                if minimum is not None or maximum is not None
                else SalaryPeriod.UNKNOWN
            ),
            source=SalarySource.EMPLOYER_POSTED,
            confidence=1 if minimum is not None or maximum is not None else 0,
        ),
    )


def test_salary_midpoint_is_annualized_in_inr():
    job = make_job("AI Engineer", 10, 20)
    assert annual_salary_inr(job, fx_to_inr={"INR": 1}) == 15


def test_monthly_salary_is_annualized():
    job = JobPosting(
        title="Backend Engineer",
        company="Example Co",
        source_name="test",
        source_url="https://example.com/jobs/2",
        salary=SalaryInfo(
            minimum=100000,
            maximum=100000,
            currency="INR",
            period=SalaryPeriod.MONTH,
            source=SalarySource.EMPLOYER_POSTED,
        ),
    )
    assert annual_salary_inr(job, fx_to_inr={"INR": 1}) == 1_200_000


def test_unknown_salary_is_not_fabricated_and_ranks_after_known():
    known = make_job("Known salary", 12, 18)
    unknown = make_job("Unknown salary", None, None)
    ranked = rank_jobs_by_fresher_salary([unknown, known])
    assert ranked[0].job.title == "Known salary"
    assert ranked[1].annual_salary_inr is None
