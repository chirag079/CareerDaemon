# Phase 13 — Application status audit trail

CareerDaemon now records an append-only status timeline for each tracked application.

- Saving a job records its initial status.
- Each actual status change records previous status, new status, timestamp, actor label and optional note.
- Re-saving the same status does not create duplicate events.
- History is scoped to the owning candidate and application.
- Events cascade-delete with the application.

Endpoint:

`GET /api/v1/candidates/{candidate_id}/applications/{application_id}/history`

Apply migration `0006_application_status_history` with `alembic upgrade head`.

This is a local single-user audit trail, not an identity/authentication system. It does not prove who performed an action beyond the local candidate workspace.
