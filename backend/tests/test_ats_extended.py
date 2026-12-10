"""Contract tests for additional public ATS feed adapters."""
import httpx

from careerdemon.services.ats_extended import (
    fetch_breezy_jobs,
    fetch_personio_jobs,
    fetch_recruitee_jobs,
    fetch_smartrecruiters_jobs,
    fetch_teamtailor_jobs,
    fetch_workable_jobs,
)


def _client(payload, requests, content_type="application/json"):
    def handler(request):
        requests.append(request)
        if isinstance(payload, str):
            return httpx.Response(200, text=payload, headers={"content-type": content_type})
        return httpx.Response(200, json=payload)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_smartrecruiters_adapter_paginates_and_normalizes():
    requests = []
    client = _client({"content": [{"id": "sr-1", "name": "AI Engineer",
        "ref": "https://jobs.smartrecruiters.com/acme/123",
        "location": {"city": "Bengaluru", "country": "India"},
        "releasedDate": "2026-12-01T10:00:00Z"}], "totalFound": 1}, requests)
    try:
        jobs = fetch_smartrecruiters_jobs(company_name="Acme", board_id="acme", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "smartrecruiters"
    assert jobs[0].job.external_id == "sr-1"
    assert jobs[0].job.title == "AI Engineer"
    assert requests[0].url.host == "api.smartrecruiters.com"


def test_workable_adapter_normalizes_public_widget_payload():
    requests = []
    client = _client({"jobs": [{"shortcode": "w-1", "title": "Backend Engineer",
        "url": "https://apply.workable.com/acme/j/123", "description": "<p>Build APIs</p>",
        "location": {"location_str": "Remote"}, "workplace": "remote",
        "employment_type": "Full-time"}]}, requests)
    try:
        jobs = fetch_workable_jobs(company_name="Acme", board_id="acme", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "workable"
    assert jobs[0].job.description_text == "Build APIs"
    assert jobs[0].job.work_mode == "remote"
    assert jobs[0].job.country is None


def test_recruitee_adapter_normalizes_public_offers():
    requests = []
    client = _client({"offers": [{"id": 17, "title": "Applied AI Engineer",
        "careers_url": "https://acme.recruitee.com/o/ai", "description": "<p>Build agents</p>",
        "location": {"city": "Delhi"}}]}, requests)
    try:
        jobs = fetch_recruitee_jobs(company_name="Acme", board_id="acme", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "recruitee"
    assert jobs[0].job.location == "Delhi"


def test_personio_xml_feed_is_normalized():
    xml = """<workzag-jobs><position><id>p-1</id><name>Data Engineer</name>
    <jobUrl>https://acme.jobs.personio.com/job/1</jobUrl><office>Berlin</office>
    <jobDescriptions><jobDescription><value>Build pipelines</value></jobDescription>
    </jobDescriptions>
    </position></workzag-jobs>"""
    requests = []
    client = _client(xml, requests, "application/xml")
    try:
        jobs = fetch_personio_jobs(company_name="Acme", board_id="acme", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "personio"
    assert jobs[0].job.external_id == "p-1"
    assert jobs[0].job.title == "Data Engineer"


def test_teamtailor_rss_feed_is_normalized():
    xml = """<rss><channel><item><title>Forward Deployed Engineer</title>
    <link>https://acme.teamtailor.com/jobs/1</link><guid>tt-1</guid>
    <description>Work with customers</description></item></channel></rss>"""
    requests = []
    client = _client(xml, requests, "application/rss+xml")
    try:
        jobs = fetch_teamtailor_jobs(company_name="Acme", board_id="acme", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "teamtailor"
    assert jobs[0].job.external_id == "tt-1"


def test_breezy_public_json_feed_is_normalized():
    requests = []
    client = _client([{"_id": "b-1", "name": "Software Engineer",
        "url": "https://acme.breezy.hr/p/1", "description": "<p>Ship software</p>",
        "location": {"name": "Remote"}}], requests)
    try:
        jobs = fetch_breezy_jobs(company_name="Acme", board_id="acme", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "breezy"
    assert jobs[0].job.external_id == "b-1"


def test_extended_adapters_reject_invalid_board_ids():
    for fetcher in (fetch_smartrecruiters_jobs, fetch_workable_jobs, fetch_recruitee_jobs,
                    fetch_personio_jobs, fetch_teamtailor_jobs, fetch_breezy_jobs):
        try:
            fetcher(company_name="Acme", board_id="../private")
        except ValueError:
            continue
        raise AssertionError(f"{fetcher.__name__} accepted an invalid board id")


def test_remotive_remote_jobs_feed_uses_actual_employer():
    requests = []
    client = _client({"jobs": [{"id": 44, "title": "Python Engineer",
        "company_name": "Remote Acme", "url": "https://remotive.com/remote-jobs/44",
        "description": "<p>Build APIs</p>", "candidate_required_location": "Worldwide",
        "job_type": "full_time", "publication_date": "2026-12-01"}]}, requests)
    try:
        from careerdemon.services.ats_extended import fetch_remotive_jobs
        jobs = fetch_remotive_jobs(country="India", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].company.name == "Remote Acme"
    assert jobs[0].source.source_type == "remotive"
    assert jobs[0].job.work_mode == "remote"
    assert jobs[0].job.country is None


def test_arbeitnow_public_feed_uses_per_job_company_and_remote_flag():
    requests = []
    client = _client({"data": [{"slug": "remote-ai-1", "title": "AI Engineer",
        "company_name": "Arbeit Acme", "url": "https://arbeitnow.com/view/remote-ai-1",
        "description": "<p>Build models</p>", "location": "Worldwide",
        "remote": True, "created_at": "2026-12-02"}]}, requests)
    try:
        from careerdemon.services.ats_extended import fetch_arbeitnow_jobs
        jobs = fetch_arbeitnow_jobs(country="India", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].company.name == "Arbeit Acme"
    assert jobs[0].source.source_type == "arbeitnow"
    assert jobs[0].job.work_mode == "remote"
    assert jobs[0].job.country is None


def test_remoteok_public_feed_skips_metadata_row_and_normalizes_jobs():
    requests = []
    client = _client([{"legal": "metadata"}, {"id": 77, "slug": "remote-ai",
        "position": "Applied AI Engineer", "company": "Remote OK Acme",
        "url": "https://remoteok.com/remote-jobs/remote-ai",
        "description": "<p>Ship AI products</p>", "location": "Worldwide",
        "date": "2026-12-03"}], requests)
    try:
        from careerdemon.services.ats_extended import fetch_remoteok_jobs
        jobs = fetch_remoteok_jobs(country="India", client=client)
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].company.name == "Remote OK Acme"
    assert jobs[0].source.source_type == "remoteok"
    assert jobs[0].job.work_mode == "remote"
    assert jobs[0].job.country is None
