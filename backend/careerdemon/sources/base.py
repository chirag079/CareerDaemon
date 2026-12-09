"""Common contracts and helpers for public job-board connectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from html.parser import HTMLParser
from typing import Any

import httpx

from careerdemon.jobs.schemas import JobPosting


class JobSourceError(RuntimeError):
    """Raised when a job source cannot be queried or returns invalid data."""


class TextExtractor(HTMLParser):
    """Small standard-library HTML-to-text converter for source descriptions."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if text:
            self.parts.append(text)


def html_to_text(value: str | None) -> str:
    if not value:
        return ""
    parser = TextExtractor()
    parser.feed(value)
    return " ".join(parser.parts)


class JobSource(ABC):
    """Base class for source connectors with bounded network timeouts."""

    source_name: str

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 20,
    ) -> None:
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            headers={"User-Agent": "CareerDaemon/0.1 (+local job discovery assistant)"},
            follow_redirects=False,
        )

    async def close(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    @abstractmethod
    async def fetch_jobs(\n        self, board_id: str, *, limit: int = 100, company_name: str | None = None\n    ) -> list[JobPosting]:
        """Fetch a bounded list of publicly available job postings."""

    @staticmethod
    def require_mapping(value: Any, *, context: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise JobSourceError(f"{context} response must be a JSON object")
        return value
