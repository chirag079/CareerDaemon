"""Connector for Lever's public postings API."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import httpx

from careerdemon.jobs.schemas import JobPosting, SalaryInfo, SalaryPeriod, SalarySource
from careerdemon.sources.base import JobSource, JobSourceError, html_to_text


class LeverConnector(JobSource):
    source_name = "lever"
    API_ROOT = "https://api.lever.co/v0/postings"

    async def fetch_jobs(\n        self, board_id: str, *, limit: int = 100, company_name: str | None = None\n    ) -> list[JobPosting]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", board_id):
            raise ValueError("Lever site identifier contains unsupported characters")
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")

        url = f"{self.API_ROOT}/{board_id}"
        try:
            response = await self.client.get(url, params={"mode": "json"})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise JobSourceError(f"Lever request failed for site {board_id}") from exc

        if not isinstance(payload, list):
            raise JobSourceError("Lever returned an unexpected response shape")

        jobs: list[JobPosting] = []
        for item in payload[:limit]:
            if not isinstance(item, dict):
                continue
            normalized = self._normalize_job(item, board_id, company_name)
            if normalized is not None:
                jobs.append(normalized)
        return jobs

    def _normalize_job(\n        self, item: dict[str, Any], board_id: str, company_name: str | None\n    ) -> JobPosting | None:
        hosted_url = item.get("hostedUrl")
        title = item.get("text")
        if not isinstance(hosted_url, str) or not hosted_url.startswith("https://"):
            return None
        if not isinstance(title, str) or not title.strip():
            return None

        categories = item.get("categories")
        categories = categories if isinstance(categories, dict) else {}
        location = categories.get("location")
        commitment = categories.get("commitment")
        description = item.get("descriptionPlain")
        if not isinstance(description, str):
            description = html_to_text(
                item.get("description") if isinstance(item.get("description"), str) else ""
            )

        apply_url = item.get("applyUrl")
        if not isinstance(apply_url, str) or not apply_url.startswith("https://"):
            apply_url = hosted_url

        created_at = item.get("createdAt")
        posted_at = None
        if isinstance(created_at, (int, float)) and created_at > 0:
            posted_at = datetime.fromtimestamp(created_at / 1000, tz=UTC)

        return JobPosting(
            external_id=str(item.get("id")) if item.get("id") is not None else None,
            title=title.strip(),
            company=company_name or board_id,
            description=description,
            source_name=self.source_name,
            source_url=hosted_url,
            application_url=apply_url,
            location=location if isinstance(location, str) else None,
            employment_type=commitment if isinstance(commitment, str) else None,
            salary=self._normalize_salary(item.get("salaryRange")),
            posted_at=posted_at,
            evidence_urls=[hosted_url],
        )

    @staticmethod
    def _normalize_salary(value: Any) -> SalaryInfo:
        if not isinstance(value, dict):
            return SalaryInfo()
        minimum = value.get("min")
        maximum = value.get("max")
        currency = value.get("currency")
        interval = str(value.get("interval") or "").lower()
        period = {
            "year": SalaryPeriod.YEAR,
            "annual": SalaryPeriod.YEAR,
            "month": SalaryPeriod.MONTH,
            "hour": SalaryPeriod.HOUR,
        }.get(interval, SalaryPeriod.UNKNOWN)
        if not isinstance(currency, str) or period == SalaryPeriod.UNKNOWN:
            return SalaryInfo()
        try:
            min_value = float(minimum) if minimum is not None else None
            max_value = float(maximum) if maximum is not None else None
            return SalaryInfo(
                minimum=min_value,
                maximum=max_value,
                currency=currency.upper(),
                period=period,
                source=SalarySource.EMPLOYER_POSTED,
                confidence=1.0,
            )
        except (TypeError, ValueError):
            return SalaryInfo()
