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
        def get(self, url, **kwargs):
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
        def get(self, url, **kwargs):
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
        def get(self, url, **kwargs):
            return httpx.Response(404, request=httpx.Request("GET", url))

    result = verify_board_reference("greenhouse", "missing", client=Client())
    assert result.verified is False
    assert result.http_status == 404


def test_careers_page_redirects_are_not_followed():
    class Client:
        def get(self, url, **kwargs):
            assert kwargs.get("follow_redirects") is False
            return httpx.Response(
                302,
                headers={"Location": "http://127.0.0.1/admin"},
                request=httpx.Request("GET", url),
            )

    with pytest.raises(httpx.HTTPStatusError):
        discover_board_references("https://acme.example/careers", client=Client())


def test_provider_api_redirect_is_not_treated_as_verification():
    class Client:
        def get(self, url, **kwargs):
            assert kwargs.get("follow_redirects") is False
            return httpx.Response(
                302,
                headers={"Location": "https://attacker.example/"},
                request=httpx.Request("GET", url),
            )

    result = verify_board_reference("greenhouse", "acme", client=Client())
    assert result.verified is False
    assert result.http_status == 302


def test_discovers_all_nine_supported_public_ats_providers():
    urls = [
        "https://boards.greenhouse.io/green",
        "https://jobs.lever.co/leverco",
        "https://jobs.ashbyhq.com/ashbyco",
        "https://jobs.smartrecruiters.com/smartco",
        "https://apply.workable.com/workco",
        "https://recruitco.recruitee.com",
        "https://personco.jobs.personio.de",
        "https://teamco.teamtailor.com",
        "https://breezyco.breezy.hr",
    ]
    html = "".join(f'<a href="{url}">Jobs</a>' for url in urls)
    response = httpx.Response(
        200, request=httpx.Request("GET", "https://company.example/careers"), text=html
    )

    class Client:
        def get(self, url, **kwargs):
            return response

    found = discover_board_references("https://company.example/careers", client=Client())
    assert {(item.provider, item.board_id) for item in found} == {
        ("greenhouse", "green"), ("lever", "leverco"), ("ashby", "ashbyco"),
        ("smartrecruiters", "smartco"), ("workable", "workco"),
        ("recruitee", "recruitco"), ("personio", "personco"),
        ("teamtailor", "teamco"), ("breezy", "breezyco"),
    }

@pytest.mark.parametrize("provider", [
    "greenhouse", "lever", "ashby", "smartrecruiters", "workable",
    "recruitee", "personio", "teamtailor", "breezy",
])
def test_verifies_all_supported_public_ats_provider_response_shapes(provider):
    class Client:
        def get(self, url, **kwargs):
            if provider == "lever" or provider == "breezy":
                return httpx.Response(200, request=httpx.Request("GET", url), json=[])
            if provider == "personio":
                return httpx.Response(200, request=httpx.Request("GET", url),
                    text="<workzag-jobs><position><id>1</id></position></workzag-jobs>")
            if provider == "teamtailor":
                return httpx.Response(200, request=httpx.Request("GET", url),
                    text="<rss><channel><item><title>Engineer</title></item></channel></rss>")
            key = {"smartrecruiters": "content", "recruitee": "offers"}.get(provider, "jobs")
            return httpx.Response(200, request=httpx.Request("GET", url), json={key: []})

    result = verify_board_reference(provider, "acme", client=Client())
    assert result.verified is True
    assert result.http_status == 200
