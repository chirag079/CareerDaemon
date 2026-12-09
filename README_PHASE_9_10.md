# Phase 9–10: Multi-source job discovery and verification

CareerDaemon now supports public ATS board discovery through Greenhouse, Lever and Ashby.

## Sync configured boards

Use the board identifier from the company's public ATS board URL (not the whole URL):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs/discover/sync \
  -H 'Content-Type: application/json' \
  -d '{
    "sources": [
      {"provider":"greenhouse","company_name":"Example Co","board_id":"exampleco","country":"India"},
      {"provider":"lever","company_name":"Another Co","board_id":"anotherco","country":"India"},
      {"provider":"ashby","company_name":"Third Co","board_id":"thirdco","country":"India"}
    ]
  }'
```

A failed source is reported independently; successful sources are still persisted. Re-running a sync refreshes matching records instead of duplicating them.

## Verify saved application links

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs/verify \
  -H 'Content-Type: application/json' \
  -d '{"job_ids":["<job-uuid>"]}'
```

Verification is deliberately conservative:
- Only HTTPS links on supported ATS hosts are fetched.
- Redirects are not followed.
- HTTP 2xx/3xx means verified; 404/410 means expired.
- Rate limits, access-denied responses, timeouts and unsupported domains remain unknown.
- An inconclusive check never marks a job expired.
- Expired jobs are excluded from active job listings; a later successful check can reactivate them.

## Current scope and limitations

This milestone is a reliable ATS connector foundation, not universal crawling. It does not scrape authenticated LinkedIn pages, LinkedIn posts, Naukri, Foundit or Workday. Those require separate permitted integrations and source-specific policies. It does not discover recruiter contacts. Do not treat a board sync as proof of job freshness until verification runs.
