"""Tests for public ATS URL parsing and provider verification."""

import httpx
import pytest

from careerdemon.services.board_discovery import (
    discover_board_references,
    verify_board_reference,
)


def test_discovers_literal_provider_board_links_from_public_page():
    response = httpx.Response(
        200,
        request=httpx.Request("GET", "https://acme.example/careers"),
        text=(
            '<a href="https://boards.greenhouse.io/acme">Jobs</a>'
            '<a href="https://jobs.lever.co/acme-eu">Other jobs</a>'
            '<script>window.board="https://jobs.ashbyhq.com/acme"</script>'
        ),
    )

    class Client:
        def get(self, url):
            return response

    found = discover_board_references("https://acme.example/careers", client=Client())
    assert {(item.provider, item.board_id) for item in found} == {
        ("greenhouse", "acme"),
        ("lever", "acme-eu"),
        ("ashby", "acme"),
    }
    assert all(item.evidence_excerpt for item in found)


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "http://localhost/careers", "http://service.local/careers"],
)
def test_rejects_non_public_careers_urls(url):
    with pytest.raises(ValueError):
        discover_board_references(url)


@pytest.mark.parametrize("provider", ["greenhouse", "lever", "ashby"])
def test_provider_verification_requires_expected_public_api_shape(provider):
    class Client:
        def get(self, url):
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={"jobs": []} if provider != "lever" else [],
            )

    result = verify_board_reference(provider, "acme", client=Client())
    assert result.verified is True
    assert result.http_status == 200
    assert result.job_count == 0


def test_provider_non_200_is_not_verified():
    class Client:
        def get(self, url):
            return httpx.Response(404, request=httpx.Request("GET", url))

    result = verify_board_reference("greenhouse", "missing", client=Client())
    assert result.verified is False
    assert result.http_status == 404
