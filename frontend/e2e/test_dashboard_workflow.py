"""Browser-level smoke test for the core local dashboard workflow."""

from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
BASE_URL = "http://127.0.0.1:5173"
CANDIDATE_ID = "8c9c0e34-9e2d-4e95-b0d5-48f4fca6f8b0"
JOB_ID = "7aeb5a92-2d31-48ac-a3d0-9a2c4c3b3a01"
APPLICATION_ID = "e93f2a0d-86f2-42e4-a50e-5a6c30b45ef0"


def test_discover_save_track_and_review_application_history() -> None:
    """Exercise the dashboard journey against a deterministic local API stub."""
    now = datetime.now(UTC).isoformat()
    job = {
        "id": JOB_ID,
        "title": "Applied AI Engineer",
        "company_name": "Example Labs",
        "canonical_url": "https://jobs.example.test/applied-ai",
        "location": "India",
        "country": "India",
        "work_mode": "remote",
        "employment_type": "full-time",
        "experience_min_years": 0,
        "experience_max_years": 2,
        "description_text": "Build applied AI products.",
        "source_name": "Example ATS",
    }
    candidate = {
        "id": CANDIDATE_ID,
        "full_name": "Test Candidate",
        "email": "candidate@example.test",
        "headline": "Applied AI Engineer",
        "profile_summary": "A test profile.",
        "target_roles": ["Applied AI Engineer"],
        "preferred_countries": ["India"],
        "preferred_work_modes": ["remote"],
        "skills": [],
    }
    application = {
        "id": APPLICATION_ID,
        "candidate_id": CANDIDATE_ID,
        "job": job,
        "status": "saved",
        "application_url": job["canonical_url"],
        "created_at": now,
        "updated_at": now,
    }
    state = {
        "applications": [],
        "history": [],
        "lock": Lock(),
        "write_requests": [],
    }

    def log(message: str) -> None:
        print(f"[dashboard-e2e] {message}", flush=True)

    def fulfill(route, payload, status: int = 200) -> None:
        route.fulfill(
            status=status,
            content_type="application/json",
            body=json.dumps(payload),
        )

    def api_stub(route) -> None:
        request = route.request
        path = request.url.split("?", maxsplit=1)[0]
        method = request.method

        if path.endswith("/health") and method == "GET":
            return fulfill(route, {"status": "ok"})
        if path.endswith(f"/candidates/{CANDIDATE_ID}") and method == "GET":
            return fulfill(route, candidate)
        if path.endswith("/jobs") and method == "GET":
            return fulfill(route, [job])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/matches") and method == "GET":
            return fulfill(route, {"matches": [], "excluded_jobs": [], "scoring_method": "test scoring"})
        if path.endswith(f"/candidates/{CANDIDATE_ID}/applications") and method == "GET":
            with state["lock"]:
                applications = list(state["applications"])
            return fulfill(route, applications)
        if path.endswith("/api/v1/system/providers") and method == "GET":
            return fulfill(route, {"default_provider": "ollama"})
        if path.endswith("/api/v1/discovery-sources") and method == "GET":
            return fulfill(route, [])
        if path.endswith("/api/v1/board-discovery") and method == "GET":
            return fulfill(route, [])
        if path.endswith("/api/v1/applications") and method == "POST":
            body = request.post_data_json
            assert body["candidate_id"] == CANDIDATE_ID
            assert body["job_id"] == JOB_ID
            with state["lock"]:
                if not state["applications"]:
                    state["applications"] = [application]
                    state["history"] = [
                        {
                            "id": str(uuid4()),
                            "from_status": None,
                            "to_status": "saved",
                            "changed_by": "candidate",
                            "note": "Application added to tracker.",
                            "changed_at": now,
                        }
                    ]
                state["write_requests"].append(("save", body))
            return fulfill(route, application, 201)
        if path.endswith(f"/applications/{APPLICATION_ID}") and method == "PATCH":
            body = request.post_data_json
            with state["lock"]:
                previous = state["applications"][0]["status"]
                updated = {**state["applications"][0], "status": body["status"]}
                state["applications"] = [updated]
                state["history"].append(
                    {
                        "id": str(uuid4()),
                        "from_status": previous,
                        "to_status": body["status"],
                        "changed_by": "candidate",
                        "note": None,
                        "changed_at": datetime.now(UTC).isoformat(),
                    }
                )
                state["write_requests"].append(("status", body))
            return fulfill(route, updated)
        if path.endswith(f"/applications/{APPLICATION_ID}/history") and method == "GET":
            with state["lock"]:
                history = list(state["history"])
            return fulfill(route, history)
        if path.endswith(f"/applications/{APPLICATION_ID}/materials") and method == "GET":
            return fulfill(route, [])
        return fulfill(route, {"detail": f"Unhandled test API request: {method} {path}"}, 404)

    server = subprocess.Popen(
        [
            "npm",
            "run",
            "dev",
            "--",
            "--host",
            "127.0.0.1",
            "--port",
            "5173",
            "--strictPort",
        ],
        cwd=FRONTEND,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        log("Waiting for Vite dev server.")
        for _ in range(30):
            try:
                urllib.request.urlopen(BASE_URL, timeout=1).close()
                break
            except (OSError, urllib.error.URLError):
                if server.poll() is not None:
                    raise AssertionError("Vite server exited before becoming ready.")
                time.sleep(1)
        else:
            raise AssertionError("Vite server did not become ready within 30 seconds.")

        with sync_playwright() as playwright:
            browser = None
            try:
                log("Launching Chromium.")
                browser = playwright.chromium.launch()
                page = browser.new_page()
                page.set_default_timeout(10_000)
                page.set_default_navigation_timeout(15_000)
                page.add_init_script(
                    f"localStorage.setItem('careerdemon.candidateId', '{CANDIDATE_ID}')"
                )
                page.route("**/health", api_stub)
                page.route("**/api/**", api_stub)

                log("Opening dashboard.")
                page.goto(BASE_URL, wait_until="domcontentloaded")
                expect(page.get_by_role("heading", name="Good to see you, Test")).to_be_visible()

                log("Opening job discovery.")
                page.get_by_role("button", name="Discover jobs").click()
                expect(page.get_by_role("heading", name="Find your next role.")).to_be_visible()
                expect(
                    page.locator(".job-card").get_by_role(
                        "heading", name="Applied AI Engineer"
                    )
                ).to_be_visible()

                log("Saving discovered job.")
                page.get_by_role("button", name="Track job").click()
                expect(page.get_by_text("Job added to your tracker")).to_be_visible()

                log("Opening application tracker and history.")
                page.get_by_role("button", name="Applications").click()
                card = page.locator(".application-card").filter(
                    has_text="Applied AI Engineer"
                )
                expect(card).to_be_visible()
                card.click()
                detail = page.locator(".detail-modal")
                expect(
                    detail.get_by_role("heading", name="Status history")
                ).to_be_visible()
                expect(detail.get_by_text("Added as saved")).to_be_visible()

                log("Changing application status to interview.")
                detail.locator(".detail-row select").select_option("interview")
                expect(page.get_by_text("Application status updated")).to_be_visible()
                expect(detail.get_by_text("saved → interview")).to_be_visible()

                assert [kind for kind, _ in state["write_requests"]] == ["save", "status"]
                log("Workflow passed; only explicit save and status writes were recorded.")
            finally:
                if browser is not None:
                    browser.close()
    finally:
        log("Stopping Vite dev server.")
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)



def test_source_registry_dashboard_register_toggle_sync_and_delete() -> None:
    """Exercise source registry controls through the real dashboard and mocked API."""
    candidate = {
        "id": CANDIDATE_ID,
        "full_name": "Test Candidate",
        "email": "candidate@example.test",
        "headline": "Applied AI Engineer",
        "profile_summary": "A test profile.",
        "target_roles": ["Applied AI Engineer"],
        "preferred_countries": ["India"],
        "preferred_work_modes": ["remote"],
        "skills": [],
    }
    sources: list[dict] = []
    calls: list[str] = []
    source_id = "f6b2f97b-41fa-49e8-8e23-fd8b529c7521"

    def fulfill(route, payload, status: int = 200) -> None:
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    def stub(route) -> None:
        request = route.request
        path = request.url.split("?", maxsplit=1)[0]
        method = request.method
        if path.endswith("/health") and method == "GET":
            return fulfill(route, {"status": "ok"})
        if path.endswith(f"/candidates/{CANDIDATE_ID}") and method == "GET":
            return fulfill(route, candidate)
        if path.endswith("/jobs") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/applications") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/matches") and method == "GET":
            return fulfill(route, {"matches": [], "excluded_jobs": [], "scoring_method": "Test scoring"})
        if path.endswith("/api/v1/system/providers") and method == "GET":
            return fulfill(route, {"default_provider": "ollama"})
        if path.endswith("/api/v1/discovery-sources") and method == "GET":
            return fulfill(route, sources)
        if path.endswith("/api/v1/discovery-sources") and method == "POST":
            body = request.post_data_json
            source = {
                "id": source_id, **body, "enabled": True,
                "last_synced_at": None, "last_sync_error": None,
                "created_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat(),
            }
            sources.append(source)
            calls.append(method)
            return fulfill(route, source, 201)
        if path.endswith(f"/api/v1/discovery-sources/{source_id}") and method == "PATCH":
            sources[0]["enabled"] = request.post_data_json["enabled"]
            calls.append(method)
            return fulfill(route, sources[0])
        if path.endswith(f"/api/v1/discovery-sources/{source_id}") and method == "DELETE":
            sources.clear()
            calls.append(method)
            route.fulfill(status=204, body="")
            return
        if path.endswith("/api/v1/discovery-sources/sync") and method == "POST":
            calls.append(method)
            return fulfill(route, {
                "sources": [{
                    "provider": "greenhouse", "company_name": "Example Labs",
                    "fetched": 2, "created": 2, "updated": 0, "error": None
                }],
                "fetched": 2, "created": 2, "updated": 0, "failed_sources": 0
            })
        return fulfill(route, {"detail": f"Unhandled request: {method} {path}"}, 404)

    server = subprocess.Popen(
        ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
        cwd=FRONTEND, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(BASE_URL, timeout=1).close()
                break
            except (OSError, urllib.error.URLError):
                if server.poll() is not None:
                    raise AssertionError("Vite server exited before becoming ready.")
                time.sleep(1)
        else:
            raise AssertionError("Vite server did not become ready within 30 seconds.")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(10_000)
                page.set_default_navigation_timeout(15_000)
                page.add_init_script(
                    f"localStorage.setItem('careerdemon.candidateId', '{CANDIDATE_ID}')"
                )
                page.route("**/health", stub)
                page.route("**/api/**", stub)
                page.goto(BASE_URL, wait_until="domcontentloaded")
                expect(page.get_by_role("heading", name="Good to see you, Test")).to_be_visible()

                page.get_by_role("button", name="Source registry").click()
                expect(page.get_by_role("heading", name="Source registry.")).to_be_visible()
                def field(label: str):
                    return page.locator(".source-form .field").filter(has_text=label)

                field("ATS PROVIDER").locator("select").select_option("greenhouse")
                field("COMPANY NAME").locator("input").fill("Example Labs")
                field("BOARD ID / SLUG").locator("input").fill("examplelabs")
                page.get_by_role("button", name="Register source").click()
                expect(page.get_by_text("Example Labs", exact=True)).to_be_visible()
                expect(page.get_by_text("greenhouse · examplelabs · India")).to_be_visible()

                page.get_by_role("button", name="Disable", exact=True).click()
                expect(page.get_by_text("Disabled", exact=True)).to_be_visible()
                page.get_by_role("button", name="Enable", exact=True).click()
                expect(page.get_by_text("Enabled", exact=True)).to_be_visible()

                page.get_by_role("button", name="Sync enabled sources").click()
                expect(page.get_by_role("heading", name="Latest sync report")).to_be_visible()
                expect(page.get_by_text("2 fetched · 2 created · 0 updated · 0 failed")).to_be_visible()

                page.on("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Remove source").click()
                expect(page.get_by_text("No boards registered. Add a Greenhouse, Lever or Ashby source to begin.")).to_be_visible()
                assert calls == ["POST", "PATCH", "PATCH", "POST", "DELETE"]
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def test_board_discovery_workspace_verifies_and_promotes_with_explicit_action():
    """Verify the new discovery workspace and keep promotion behind a click."""
    candidate = {
        "id": CANDIDATE_ID, "full_name": "Test Candidate", "email": "candidate@example.test",
        "headline": "Applied AI Engineer", "profile_summary": "Test profile",
        "target_roles": ["Applied AI Engineer"], "preferred_countries": ["India"],
        "preferred_work_modes": ["remote"], "skills": [],
    }
    discovered = []
    registered = []
    candidate_id = "80d28e33-0fa2-4a8b-a4e6-53bb33230f3b"

    def fulfill(route, payload, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    def stub(route):
        req = route.request
        path = req.url.split("?", maxsplit=1)[0]
        method = req.method
        if path.endswith("/health") and method == "GET":
            return fulfill(route, {"status": "ok"})
        if path.endswith(f"/candidates/{CANDIDATE_ID}") and method == "GET":
            return fulfill(route, candidate)
        if path.endswith("/jobs") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/applications") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/matches") and method == "GET":
            return fulfill(route, {"matches": [], "excluded_jobs": [], "scoring_method": "Test scoring"})
        if path.endswith("/api/v1/system/providers") and method == "GET":
            return fulfill(route, {"default_provider": "ollama"})
        if path.endswith("/api/v1/discovery-sources") and method == "GET":
            return fulfill(route, registered)
        if path.endswith("/api/v1/board-discovery") and method == "GET":
            return fulfill(route, discovered)
        if path.endswith("/api/v1/board-discovery") and method == "POST":
            body = req.post_data_json
            item = {
                "id": candidate_id, "company_name": body["company_name"],
                "provider": "greenhouse", "board_id": "acme",
                "board_url": "https://boards.greenhouse.io/acme",
                "careers_url": body["careers_url"], "company_website_url": body.get("company_website_url"),
                "country": body["country"], "evidence_excerpt": "boards.greenhouse.io/acme",
                "verified": True, "verification_http_status": 200, "discovered_job_count": 5,
                "verification_note": "Public provider API confirmed the board.",
                "status": "pending", "created_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat(),
            }
            discovered.append(item)
            return fulfill(route, [item])
        if path.endswith(f"/api/v1/board-discovery/{candidate_id}/add") and method == "POST":
            discovered[0]["status"] = "added"
            registered.append({
                "id": str(uuid4()), "provider": "greenhouse", "company_name": "Acme",
                "board_id": "acme", "country": "India", "company_website_url": None,
                "careers_url": "https://acme.example/careers", "enabled": True,
                "last_synced_at": None, "last_sync_error": None,
                "created_at": datetime.now(UTC).isoformat(), "updated_at": datetime.now(UTC).isoformat(),
            })
            return fulfill(route, discovered[0])
        return fulfill(route, {"detail": f"Unhandled request: {method} {path}"}, 404)

    server = subprocess.Popen(
        ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
        cwd=FRONTEND, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(BASE_URL, timeout=1).close()
                break
            except (OSError, urllib.error.URLError):
                if server.poll() is not None:
                    raise AssertionError("Vite server exited before becoming ready.")
                time.sleep(1)
        else:
            raise AssertionError("Vite server did not become ready within 30 seconds.")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(10_000)
                page.set_default_navigation_timeout(15_000)
                page.add_init_script(
                    f"localStorage.setItem('careerdemon.candidateId', '{CANDIDATE_ID}')"
                )
                page.route("**/health", stub)
                page.route("**/api/**", stub)
                page.goto(BASE_URL, wait_until="domcontentloaded")
                expect(page.get_by_role("heading", name="Good to see you, Test")).to_be_visible()

                page.get_by_role("button", name="Find company boards").click()
                expect(page.get_by_role("heading", name="Find company boards.")).to_be_visible()
                def field(label: str):
                    return page.locator("form .field").filter(has_text=label)

                field("COMPANY NAME").locator("input").fill("Acme")
                field("PUBLIC CAREERS PAGE URL").locator("input").fill(
                    "https://acme.example/careers"
                )
                page.get_by_role("button", name="Inspect and verify boards").click()
                expect(page.get_by_text("Public provider API confirmed the board.")).to_be_visible()
                expect(page.get_by_text("Provider verified")).to_be_visible()
                assert not registered

                page.get_by_role("button", name="Add to registry").click()
                expect(page.get_by_text("Verified board added to your source registry.")).to_be_visible()
                assert registered and registered[0]["board_id"] == "acme"
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def test_discover_explains_match_and_separates_fresher_exclusions():
    """Verify recommended, manual-review and excluded states in the Discover UI."""
    candidate = {
        "id": CANDIDATE_ID, "full_name": "Test Candidate", "email": "candidate@example.test",
        "headline": "Applied AI Engineer", "profile_summary": "A test profile.",
        "target_roles": ["Applied AI Engineer"], "preferred_countries": ["India"],
        "preferred_work_modes": ["remote"], "skills": [],
    }
    matched_job = {
        "id": JOB_ID, "title": "Applied AI Engineer", "company_name": "Match Labs",
        "canonical_url": "https://match.example/jobs/1", "country": "India",
        "location": "India", "work_mode": "remote", "employment_type": "full-time",
        "experience_min_years": 0, "experience_max_years": 3,
        "description_text": "Requirements: Python and FastAPI.",
        "source_name": "Test ATS", "status": "active",
        "application_url": "https://boards.greenhouse.io/match-labs/jobs/1/apply",
        "application_provider": "greenhouse",
        "application_destination_type": "recognized_ats",
    }
    excluded_id = "36e72cb4-4c17-4a20-a4b0-2a4d78b0f6cb"
    excluded_job = {
        "id": excluded_id, "title": "Senior Applied AI Engineer",
        "company_name": "Senior Labs", "canonical_url": "https://senior.example/jobs/1",
        "country": "India", "location": "India", "work_mode": "remote",
        "employment_type": "full-time", "experience_min_years": 5,
        "experience_max_years": 7, "description_text": "Requirements: Python.",
        "source_name": "Test ATS", "status": "active",
    }
    review_id = "6151a0f8-8d0e-40c2-91bc-cad095d97e72"
    review_job = {
        "id": review_id, "title": "Python Backend Developer", "company_name": "Review Labs",
        "canonical_url": "https://review.example/jobs/1", "country": "India",
        "location": "India", "work_mode": "remote", "employment_type": "full-time",
        "experience_min_years": 0, "experience_max_years": 2,
        "description_text": "Requirements: Python.", "source_name": "Test ATS",
        "status": "active",
    }
    jobs = [matched_job, excluded_job, review_job]
    applications_created = []
    match_report = {
        "candidate_id": CANDIDATE_ID,
        "scoring_method": "Role 40%, skills 40%, location 20%; minimum experience above 2 years excluded.",
        "matches": [{
            "job": matched_job, "match_score": 90,
            "matched_roles": ["Applied AI Engineer"], "matched_skills": ["Python", "FastAPI"],
            "reasons": ["Experience: 0–3 years listed", "Matching skills: Python, FastAPI",
                        "Country matches preference: India", "Work mode matches preference: remote"],
            "match_explanation": "90/100: entry-level range and profile evidence match",
        }],
        "excluded_jobs": [{
            "job_id": excluded_id, "company_name": "Senior Labs",
            "title": excluded_job["title"], "canonical_url": excluded_job["canonical_url"],
            "exclusion_reasons": ["Title indicates a senior or leadership role",
                                  "Minimum experience exceeds 2 years (5–7 years listed)"],
        }],
    }

    def fulfill(route, payload, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    def stub(route):
        req = route.request
        path = req.url.split("?", maxsplit=1)[0]
        method = req.method
        if path.endswith("/health") and method == "GET":
            return fulfill(route, {"status": "ok"})
        if path.endswith(f"/candidates/{CANDIDATE_ID}") and method == "GET":
            return fulfill(route, candidate)
        if path.endswith("/jobs") and method == "GET":
            return fulfill(route, jobs)
        if path.endswith(f"/candidates/{CANDIDATE_ID}/applications") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/matches") and method == "GET":
            return fulfill(route, match_report)
        if path.endswith("/api/v1/applications") and method == "POST":
            applications_created.append(req.post_data_json)
            return fulfill(route, {
                "id": "app-1",
                "application_url": req.post_data_json.get("application_url"),
            })
        if path.endswith("/api/v1/system/providers") and method == "GET":
            return fulfill(route, {"default_provider": "ollama"})
        if path.endswith("/api/v1/discovery-sources") and method == "GET":
            return fulfill(route, [])
        if path.endswith("/api/v1/board-discovery") and method == "GET":
            return fulfill(route, [])
        return fulfill(route, {"detail": f"Unhandled request: {method} {path}"}, 404)

    server = subprocess.Popen(
        ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
        cwd=FRONTEND, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(BASE_URL, timeout=1).close()
                break
            except (OSError, urllib.error.URLError):
                if server.poll() is not None:
                    raise AssertionError("Vite server exited before becoming ready.")
                time.sleep(1)
        else:
            raise AssertionError("Vite server did not become ready within 30 seconds.")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(10_000)
                page.set_default_navigation_timeout(15_000)
                page.add_init_script(
                    f"localStorage.setItem('careerdemon.candidateId', '{CANDIDATE_ID}')"
                )
                page.route("**/health", stub)
                page.route("**/api/**", stub)
                page.goto(BASE_URL, wait_until="domcontentloaded")
                expect(page.get_by_role("heading", name="Good to see you, Test")).to_be_visible()
                page.get_by_role("button", name="Discover jobs").click()

                expect(page.get_by_text("90% fit")).to_be_visible()
                expect(page.get_by_text("0–3 years listed")).to_be_visible()
                page.get_by_role("button", name="Recommended").click()
                expect(page.get_by_role("heading", name="Applied AI Engineer")).to_be_visible()
                expect(page.get_by_role("link", name="External Apply")).to_have_attribute(
                    "href", "https://boards.greenhouse.io/match-labs/jobs/1/apply"
                )
                page.get_by_role("button", name="Track job").click()
                expect(page.get_by_text("Job added to your tracker")).to_be_visible()
                assert applications_created[0]["application_url"] == matched_job["application_url"]

                page.get_by_role("button", name="Excluded").click()
                expect(page.get_by_text("Minimum experience exceeds 2 years", exact=False)).to_be_visible()
                expect(page.get_by_text("Senior Applied AI Engineer")).to_be_visible()

                page.get_by_role("button", name="Manual review").click()
                expect(page.get_by_text("Python Backend Developer")).to_be_visible()
                expect(page.get_by_text("This is not an eligibility rejection.", exact=False)).to_be_visible()
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def test_linkedin_jobs_posts_and_manual_portal_capture():
    """LinkedIn discovery stays link-based and imports only user-entered public details."""
    candidate = {
        "id": CANDIDATE_ID, "full_name": "Test Candidate", "email": "candidate@example.test",
        "headline": "Applied AI Engineer", "profile_summary": "A test profile.",
        "target_roles": ["Applied AI Engineer", "Forward Deployed Engineer"],
        "preferred_countries": ["India"], "preferred_work_modes": ["remote"], "skills": [],
    }
    captured = []

    def fulfill(route, payload, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    def stub(route):
        req = route.request
        path = req.url.split("?", maxsplit=1)[0]
        method = req.method
        if path.endswith("/health") and method == "GET":
            return fulfill(route, {"status": "ok"})
        if path.endswith(f"/candidates/{CANDIDATE_ID}") and method == "GET":
            return fulfill(route, candidate)
        if path.endswith("/jobs") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/applications") and method == "GET":
            return fulfill(route, [])
        if path.endswith(f"/candidates/{CANDIDATE_ID}/matches") and method == "GET":
            return fulfill(route, {"matches": [], "excluded_jobs": [], "scoring_method": "Test scoring"})
        if path.endswith("/api/v1/system/providers") and method == "GET":
            return fulfill(route, {"default_provider": "ollama"})
        if path.endswith("/api/v1/discovery-sources") and method == "GET":
            return fulfill(route, [])
        if path.endswith("/api/v1/board-discovery") and method == "GET":
            return fulfill(route, [])
        if path.endswith("/api/v1/jobs/ingest") and method == "POST":
            captured.append(req.post_data_json)
            return fulfill(route, {"created": True, "job": {"id": JOB_ID}})
        return fulfill(route, {"detail": f"Unhandled request: {method} {path}"}, 404)

    server = subprocess.Popen(
        ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
        cwd=FRONTEND, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(BASE_URL, timeout=1).close()
                break
            except (OSError, urllib.error.URLError):
                if server.poll() is not None:
                    raise AssertionError("Vite server exited before becoming ready.")
                time.sleep(1)
        else:
            raise AssertionError("Vite server did not become ready within 30 seconds.")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(10_000)
                page.set_default_navigation_timeout(15_000)
                page.add_init_script(
                    f"localStorage.setItem('careerdemon.candidateId', '{CANDIDATE_ID}')"
                )
                page.route("**/health", stub)
                page.route("**/api/**", stub)
                page.goto(BASE_URL, wait_until="domcontentloaded")
                expect(page.get_by_role("heading", name="Good to see you, Test")).to_be_visible()
                page.get_by_role("button", name="LinkedIn & portals").click()

                jobs_link = page.get_by_role("link", name="Search LinkedIn Jobs")
                posts_link = page.get_by_role("link", name="Search LinkedIn Posts")
                expect(jobs_link).to_be_visible()
                expect(posts_link).to_be_visible()
                assert "linkedin.com/jobs/search/" in jobs_link.get_attribute("href")
                assert "f_AL" not in jobs_link.get_attribute("href")
                assert "linkedin.com/search/results/content/" in posts_link.get_attribute("href")
                expect(page.get_by_text("Prioritize external Apply listings.", exact=False)).to_be_visible()
                expect(page.locator(".portal-link-grid a")).to_have_count(10)

                page.get_by_placeholder("Company name").fill("Example Labs")
                page.get_by_placeholder("Applied AI Engineer", exact=True).fill("Applied AI Engineer")
                page.get_by_placeholder("https://www.linkedin.com/jobs/view/...").fill(
                    "https://www.linkedin.com/jobs/view/123456"
                )
                page.get_by_placeholder("https://careers.example.com/jobs/123/apply").fill(
                    "https://careers.example.com/jobs/123/apply"
                )
                page.get_by_role("button", name="Import into CareerDaemon").click()
                expect(page.get_by_text("Public job or hiring post added", exact=False)).to_be_visible()
                assert len(captured) == 1
                assert captured[0]["source"]["source_type"] == "manual"
                assert captured[0]["job"]["canonical_url"] == "https://www.linkedin.com/jobs/view/123456"
                assert captured[0]["job"]["application_url"] == "https://careers.example.com/jobs/123/apply"
                assert captured[0]["job"]["raw_payload"]["captured_manually"] is True
                assert captured[0]["job"]["raw_payload"]["original_posting_url"] == "https://www.linkedin.com/jobs/view/123456"
                assert captured[0]["job"]["raw_payload"]["external_application_url"] == "https://careers.example.com/jobs/123/apply"
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
