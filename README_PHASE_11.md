# Phase 11 — Source registry and recruiter intelligence

CareerDaemon can now save public ATS board configurations and sync every enabled board with one request.

## Register a board

```bash
curl -X POST http://127.0.0.1:8000/api/v1/discovery-sources \
  -H 'Content-Type: application/json' \
  -d '{"provider":"greenhouse","company_name":"Acme","board_id":"acme","country":"India"}'
```

Providers: `greenhouse`, `lever`, `ashby`.

- `GET /api/v1/discovery-sources` lists saved boards.
- `PATCH /api/v1/discovery-sources/{source_id}` with `{"enabled":false}` disables a board.
- `DELETE /api/v1/discovery-sources/{source_id}` removes its configuration, not ingested jobs.
- `POST /api/v1/discovery-sources/sync` syncs all enabled boards and isolates provider failures.

## Extract publicly stated recruiter contacts

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs/{job_id}/recruiter-contacts/extract
curl http://127.0.0.1:8000/api/v1/recruiter-contacts
```

The deterministic extractor only records email addresses explicitly present in stored public job descriptions. It stores the source job URL and a short evidence excerpt. It does not guess email patterns, invent names, crawl personal profiles, or send messages. Confidence is high only when recruiting/hiring/contact language appears near the email; otherwise it is medium.

## Boundaries

This is not LinkedIn/Naukri crawling, contact enrichment from private sources, CAPTCHA/login bypass, or automated outreach. Human review remains required before contacting anyone.
