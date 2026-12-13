"""Tests for the Jobs page (/jobs): list, filter, fetch from dev.bg and delete."""

import httpx
import pytest
from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models import JobPosting
from app.services.job_sources.fetcher import PoliteFetcher
from tests.test_jobs import AD_PATHS, FakeDevBg, add_jobs, job_count


@pytest.fixture
def site():
    return FakeDevBg()


@pytest.fixture
def page_app(app, site):
    app.config["JOB_FETCHER_FACTORY"] = lambda: PoliteFetcher(
        client=httpx.Client(transport=httpx.MockTransport(site)), sleep=lambda seconds: None
    )
    return app


@pytest.fixture
def client(page_app):
    return page_app.test_client()


@pytest.fixture
def jobs_db(page_app):
    with page_app.app_context():
        db.create_all()
        yield db
        db.session.remove()


def rows(html):
    return html.count('data-job-id="')


def csrf_client(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": True})
    return app.test_client()


# --- Listing and filtering ------------------------------------------------


def test_nav_links_to_jobs(client, jobs_db):
    assert 'href="/jobs"' in client.get("/").get_data(as_text=True)


def test_empty_state(client, jobs_db):
    response = client.get("/jobs")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "No jobs yet" in html
    assert rows(html) == 0


def test_lists_jobs_with_safe_external_links(client, jobs_db):
    add_jobs(1, title="Python Developer", company="Example Soft", salary="2 000 €")
    html = client.get("/jobs").get_data(as_text=True)
    assert rows(html) == 1
    assert "Python Developer" in html
    assert "Example Soft" in html
    assert "2 000 €" in html
    assert 'href="https://dev.bg/company/jobads/job-0/"' in html
    assert 'target="_blank"' in html
    assert 'rel="noopener noreferrer"' in html


def test_job_text_is_escaped(client, jobs_db):
    add_jobs(1, title="<script>alert(1)</script>")
    html = client.get("/jobs").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_keyword_filter(client, jobs_db):
    add_jobs(1, title="Python Developer", url="https://dev.bg/company/jobads/a/")
    add_jobs(1, title="Java Developer", description="Spring", url="https://dev.bg/company/jobads/b/")
    html = client.get("/jobs?keywords=java").get_data(as_text=True)
    assert rows(html) == 1
    assert "Java Developer" in html
    assert 'value="java"' in html  # the filter form keeps what was typed


def test_location_and_work_mode_filters(client, jobs_db):
    add_jobs(1, location="Варна", work_mode="onsite", url="https://dev.bg/company/jobads/a/")
    add_jobs(1, location="София", work_mode="remote", url="https://dev.bg/company/jobads/b/")
    assert rows(client.get("/jobs?location=Варна").get_data(as_text=True)) == 1
    assert rows(client.get("/jobs?work_mode=remote").get_data(as_text=True)) == 1


def test_unknown_filter_values_are_ignored(client, jobs_db):
    add_jobs(2)
    assert rows(client.get("/jobs?work_mode=moon&location=Atlantis").get_data(as_text=True)) == 2


def test_no_match_message(client, jobs_db):
    add_jobs(1)
    html = client.get("/jobs?keywords=cobol").get_data(as_text=True)
    assert rows(html) == 0
    assert "No jobs match these filters" in html


def test_pagination_keeps_filters(client, jobs_db):
    add_jobs(25)
    first = client.get("/jobs?keywords=flask").get_data(as_text=True)
    assert rows(first) == 20
    assert "page=2" in first and "keywords=flask" in first
    assert rows(client.get("/jobs?keywords=flask&page=2").get_data(as_text=True)) == 5
    assert client.get("/jobs?page=3").status_code == 404


# --- Fetching from dev.bg -------------------------------------------------


def test_fetch_stores_jobs_and_reports_counts(client, jobs_db):
    response = client.post("/jobs/fetch", data={"category": "python"})
    assert response.status_code == 303
    assert response.headers["Location"].endswith("/jobs")
    html = client.get("/jobs").get_data(as_text=True)
    assert "Found 4 new jobs (0 already known)." in html
    assert rows(html) == 4


def test_blocked_fetch_shows_the_reason(client, jobs_db, site):
    site.ad_status[AD_PATHS[0]] = 429
    client.post("/jobs/fetch", data={"category": "python"})
    html = client.get("/jobs").get_data(as_text=True)
    assert "Found 0 new jobs" in html
    assert "429" in html
    assert "alert-warning" in html


def test_invalid_category_is_422_without_requests(client, jobs_db, site):
    response = client.post("/jobs/fetch", data={"category": "../admin"})
    assert response.status_code == 422
    assert "lowercase letters" in response.get_data(as_text=True)
    assert site.requests == []


def test_fetch_needs_csrf_token(jobs_db, site, monkeypatch):
    response = csrf_client(monkeypatch).post("/jobs/fetch", data={"category": "python"})
    assert response.status_code == 400
    assert site.requests == []


# --- Deleting -------------------------------------------------------------


def test_delete_one(client, jobs_db):
    add_jobs(2)
    doomed = db.session.scalars(select(JobPosting)).first()
    response = client.post(f"/jobs/{doomed.id}/delete")
    assert response.status_code == 303
    assert "Job deleted." in client.get("/jobs").get_data(as_text=True)
    assert job_count() == 1
    assert client.post(f"/jobs/{doomed.id}/delete").status_code == 404


def test_delete_needs_csrf_token(jobs_db, monkeypatch):
    add_jobs(1)
    job_id = db.session.scalars(select(JobPosting)).one().id
    assert csrf_client(monkeypatch).post(f"/jobs/{job_id}/delete").status_code == 400
    assert job_count() == 1


def test_delete_all_needs_confirmation(client, jobs_db):
    add_jobs(3)
    assert "all 3 stored jobs" in client.get("/jobs/delete-all").get_data(as_text=True)
    assert client.post("/jobs/delete-all", data={}).status_code == 422
    assert job_count() == 3

    response = client.post("/jobs/delete-all", data={"confirm": "y"})
    assert response.status_code == 303
    assert "Deleted 3 jobs." in client.get("/jobs").get_data(as_text=True)
    assert job_count() == 0


def test_delete_all_needs_csrf_token(jobs_db, monkeypatch):
    add_jobs(2)
    assert csrf_client(monkeypatch).post("/jobs/delete-all", data={"confirm": "y"}).status_code == 400
    assert job_count() == 2


# --- Sofia in the location filter -----------------------------------------


def test_location_filter_always_offers_sofia(client, jobs_db):
    html = client.get("/jobs").get_data(as_text=True)
    assert '<option value="София" >Sofia</option>' in " ".join(html.split())


def test_sofia_filter_shows_only_sofia_jobs(client, jobs_db):
    add_jobs(1, title="Sofia Job", location="София", url="https://dev.bg/company/jobads/a/")
    add_jobs(1, title="Varna Job", location="Варна", url="https://dev.bg/company/jobads/b/")
    html = client.get("/jobs?location=София").get_data(as_text=True)
    assert rows(html) == 1
    assert "Sofia Job" in html
    assert '<option value="София" selected>Sofia</option>' in " ".join(html.split())
