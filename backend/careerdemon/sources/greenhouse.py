"""Connector for Greenhouse's public Job Board API."""

from __future__ import annotations

import re
from typing import Any

import httpx

from careerdemon.jobs.schemas import JobPosting
from careerdemon.sources.base import JobSource, JobSourceError, html_to_text


class GreenhouseConnector(JobSource):
    source_name = "greenhouse"
    API_ROOT = "https://boards-api.greenhouse.io/v1/boards"

    async def fetch_jobs(\n        self, board_id: str, *, limit: int = 100, company_name: str | None = None\n    ) -> list[JobPosting]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", board_id):
            raise ValueError("Greenhouse board token contains unsupported characters")
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")

        url = f"{self.API_ROOT}/{board_id}/jobs"
        try:
            response = await self.client.get(url, params={"content": "true"})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise JobSourceError(f"Greenhouse request failed for board {board_id}") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise JobSourceError("Greenhouse returned an unexpected response shape")

        jobs: list[JobPosting] = []
        for item in payload["jobs"][:limit]:
            if not isinstance(item, dict):
                continue
            normalized = self._normalize_job(item, board_id, company_name)
            if normalized is not None:
                jobs.append(normalized)
        return jobs

    def _normalize_job(\n        self, item: dict[str, Any], board_id: str, company_name: str | None\n    ) -> JobPosting | None:
        absolute_url = item.get("absolute_url")
        title = item.get("title")
        if not isinstance(absolute_url, str) or not absolute_url.startswith("https://"):
            return None
        if not isinstance(title, str) or not title.strip():
            return None

        location = item.get("location")
        location_name = location.get("name") if isinstance(location, dict) else None
        content = html_to_text(item.get("content") if isinstance(item.get("content"), str) else "")
        external_id = item.get("id")
        return JobPosting(
            external_id=str(external_id) if external_id is not None else None,
            title=title.strip(),
            company=company_name or board_id,
            description=content,
            source_name=self.source_name,
            source_url=absolute_url,
            application_url=absolute_url,
            location=location_name if isinstance(location_name, str) else None,
            evidence_urls=[absolute_url],
        )
