"""Tests for the dev.bg source, job storage and the fetch-jobs command.

All pages come from tests/fixtures/devbg (synthetic HTML); no real network.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.main.forms import DESCRIPTION_MAX
from app.models import JobPosting
from app.services import jobs
from app.services.job_sources.devbg import DevBgSource, is_valid_category
from app.services.job_sources.fetcher import PoliteFetcher

FIXTURES = Path(__file__).parent / "fixtures" / "devbg"
AD_PATHS = [
    "/company/jobads/example-soft-python-developer/",
    "/company/jobads/sample-labs-backend-engineer/",
    "/company/jobads/demo-systems-data-engineer/",
    "/company/jobads/invented-co-junior-python/",
]


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def html(text, status=200):
    return httpx.Response(status, text=text, headers={"Content-Type": "text/html; charset=UTF-8"})


class FakeDevBg:
    """dev.bg as the fixtures describe it; records the paths and pages requested."""

    def __init__(self):
        self.listing = {1: fixture("listing_page1.html"), 2: fixture("listing_page2.html")}
        self.ad_status = {}  # path -> status, to make one ad fail
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/\n")
        if path == "/company/jobs/python/":
            page = int(request.url.params.get("_paged", "1"))
            return html(self.listing[page]) if page in self.listing else httpx.Response(404)
        if path in AD_PATHS:
            status = self.ad_status.get(path, 200)
            return html(fixture("ad.html"), status) if status == 200 else httpx.Response(status)
        return httpx.Response(404)

    def count(self, path):
        return sum(request.url.path == path for request in self.requests)

    @property
    def listing_pages_requested(self):
        return [
            int(request.url.params.get("_paged", "1"))
            for request in self.requests
            if request.url.path == "/company/jobs/python/"
        ]


@pytest.fixture
def site():
    return FakeDevBg()


@pytest.fixture
def jobs_app(app, site):
    """The app, with every fetcher talking to the fake dev.bg and never sleeping."""
    app.config["JOB_FETCHER_FACTORY"] = lambda: PoliteFetcher(
        client=httpx.Client(transport=httpx.MockTransport(site)), sleep=lambda seconds: None
    )
    return app


@pytest.fixture
def jobs_db(jobs_app):
    with jobs_app.app_context():
        db.create_all()
        yield db
        db.session.remove()


def job_count():
    return db.session.scalar(select(func.count()).select_from(JobPosting))


def add_jobs(count, **changes):
    """Store `count` jobs, a minute apart; job 0 is the oldest."""
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for number in range(count):
        values = {
            "source": "devbg",
            "url": f"https://dev.bg/company/jobads/job-{number}/",
            "title": f"Job {number:02d}",
            "company": "Example Soft",
            "location": "София",
            "work_mode": "onsite",
            "description": "Python and Flask.",
            "fetched_at": start + timedelta(minutes=number),
        }
        values.update(changes)
        db.session.add(JobPosting(**values))
    db.session.commit()


# --- Parsing dev.bg pages -------------------------------------------------


def test_parses_listing_items():
    listings, total_pages = DevBgSource().parse_listing(fixture("listing_page1.html"))
    assert total_pages == 2
    assert [listing.title for listing in listings] == ["Python Developer", "Backend Engineer", "Data Engineer"]

    first = listings[0]
    assert first.source == "devbg"
    assert first.url == "https://dev.bg/company/jobads/example-soft-python-developer/"
    assert first.company == "Example Soft"
    assert first.location == "София"
    assert first.work_mode == "onsite"
    assert first.salary == "2 250 - 3 150 €"


def test_reads_work_mode_and_location():
    listings, _ = DevBgSource().parse_listing(fixture("listing_page1.html"))
    remote, hybrid = listings[1], listings[2]
    assert (remote.work_mode, remote.location, remote.salary) == ("remote", None, None)
    # The hybrid badge also holds "Hybrid" and a tooltip; only the city is the location.
    assert (hybrid.work_mode, hybrid.location) == ("hybrid", "Пловдив")


def test_ignores_links_that_are_not_dev_bg_ads():
    listings, _ = DevBgSource().parse_listing(fixture("listing_page1.html"))
    assert all(listing.url.startswith("https://dev.bg/company/jobads/") for listing in listings)
    assert "Ignored Job" not in [listing.title for listing in listings]


def test_missing_pager_means_one_page():
    _, total_pages = DevBgSource().parse_listing("<html><body></body></html>")
    assert total_pages == 1


def test_parses_ad_description_as_plain_text():
    text = DevBgSource().parse_description(fixture("ad.html"))
    assert "We are a small invented team" in text
    assert "Python and Flask" in text
    assert "Docker" in text
    assert "<" not in text  # no markup
    assert "Съобщи проблем" not in text  # page furniture outside the description
    assert "Other Job" not in text


def test_long_description_is_cut():
    page = f'<div class="job_description"><p>{"python " * DESCRIPTION_MAX}</p></div>'
    assert len(DevBgSource().parse_description(page)) == DESCRIPTION_MAX


def test_listing_url():
    source = DevBgSource()
    assert source.listing_url("python", 1) == "https://dev.bg/company/jobs/python/"
    assert source.listing_url("python", 2) == "https://dev.bg/company/jobs/python/?_paged=2"


@pytest.mark.parametrize("category", ["python", "back-end-development", "c-sharp", "net2"])
def test_valid_categories(category):
    assert is_valid_category(category)


@pytest.mark.parametrize("category", ["", "Python", "py thon", "../admin", "a/b", "x" * 51, "-python"])
def test_invalid_categories(category):
    assert not is_valid_category(category)


# --- Fetching and storing -------------------------------------------------


def test_fetch_stores_new_jobs_with_descriptions(jobs_db, site):
    summary = jobs.fetch_jobs("python")
    assert summary == jobs.FetchSummary(new=4, known=0, stopped_reason=None)
    assert job_count() == 4

    stored = db.session.scalars(select(JobPosting).where(JobPosting.title == "Python Developer")).one()
    assert stored.company == "Example Soft"
    assert stored.salary == "2 250 - 3 150 €"
    assert "Python and Flask" in stored.description
    assert stored.fetched_at.tzinfo is not None


def test_known_ads_are_not_fetched_again(jobs_db, site):
    jobs.fetch_jobs("python")
    site.requests.clear()

    summary = jobs.fetch_jobs("python")
    assert summary == jobs.FetchSummary(new=0, known=4, stopped_reason=None)
    assert all(site.count(path) == 0 for path in AD_PATHS)
    assert job_count() == 4


def test_listing_pages_are_limited(jobs_db, site, monkeypatch):
    site.listing[1] = site.listing[1].replace('"total_pages":2', '"total_pages":9')
    monkeypatch.setattr(jobs, "MAX_LISTING_PAGES", 1)
    jobs.fetch_jobs("python")
    assert site.listing_pages_requested == [1]
    assert job_count() == 3


def test_new_ads_are_limited(jobs_db, site, monkeypatch):
    monkeypatch.setattr(jobs, "MAX_NEW_ADS", 2)
    summary = jobs.fetch_jobs("python")
    assert summary.new == 2
    assert "limit" in summary.stopped_reason
    assert job_count() == 2


def test_blocked_midway_keeps_earlier_jobs(jobs_db, site):
    site.ad_status[AD_PATHS[1]] = 429
    summary = jobs.fetch_jobs("python")
    assert summary.new == 1
    assert "429" in summary.stopped_reason
    assert job_count() == 1
    assert site.count(AD_PATHS[2]) == 0  # stopped: nothing after the 429


def test_unknown_category_reports_the_problem(jobs_db, site):
    summary = jobs.fetch_jobs("cobol-on-mars")
    assert summary.new == 0
    assert "404" in summary.stopped_reason


def test_invalid_category_is_refused_before_any_request(jobs_db, site):
    with pytest.raises(ValueError):
        jobs.fetch_jobs("../admin")
    assert site.requests == []


# --- Listing, filtering and deleting stored jobs --------------------------


def test_list_is_newest_first_and_paginated(jobs_db):
    add_jobs(25)
    first = jobs.list_jobs(page=1)
    second = jobs.list_jobs(page=2)
    assert first.items[0].title == "Job 24"
    assert len(first.items) == 20
    assert [job.title for job in second.items][-1] == "Job 00"


def test_page_past_the_end_is_404(jobs_db):
    from werkzeug.exceptions import NotFound

    add_jobs(3)
    with pytest.raises(NotFound):
        jobs.list_jobs(page=2)


def test_keywords_must_all_match(jobs_db):
    add_jobs(1, title="Python Developer", description="Flask and SQL", url="https://dev.bg/a/")
    add_jobs(1, title="Java Developer", description="Spring and SQL", url="https://dev.bg/b/")
    assert [job.title for job in jobs.list_jobs(1, keywords="sql").items] == ["Java Developer", "Python Developer"]
    assert [job.title for job in jobs.list_jobs(1, keywords="python flask").items] == ["Python Developer"]
    assert jobs.list_jobs(1, keywords="python spring").items == []


def test_location_and_work_mode_filters(jobs_db):
    add_jobs(1, location="София", work_mode="hybrid", url="https://dev.bg/a/")
    add_jobs(1, location="Варна", work_mode="onsite", url="https://dev.bg/b/")
    add_jobs(1, location=None, work_mode="remote", url="https://dev.bg/c/")
    assert [job.location for job in jobs.list_jobs(1, location="Варна").items] == ["Варна"]
    assert [job.work_mode for job in jobs.list_jobs(1, work_mode="remote").items] == ["remote"]
    assert jobs.job_locations() == ["Варна", "София"]


def test_delete_one_and_all(jobs_db):
    add_jobs(3)
    doomed = db.session.scalars(select(JobPosting)).first()
    assert jobs.delete_job(doomed.id) is True
    assert jobs.delete_job(doomed.id) is False
    assert jobs.count_jobs() == 2
    assert jobs.delete_all_jobs() == 2
    assert jobs.count_jobs() == 0


# --- Model constraints ----------------------------------------------------


def test_url_is_unique(jobs_db):
    add_jobs(1)
    with pytest.raises(IntegrityError):
        add_jobs(1)


def test_work_mode_is_checked(jobs_db):
    with pytest.raises(IntegrityError):
        add_jobs(1, work_mode="moon")


# --- The fetch-jobs command -----------------------------------------------


def test_cli_prints_the_summary(jobs_app, jobs_db):
    result = jobs_app.test_cli_runner().invoke(args=["fetch-jobs", "--category", "python"])
    assert result.exit_code == 0
    assert "Found 4 new jobs (0 already known)." in result.output


def test_cli_reports_why_it_stopped(jobs_app, jobs_db, site):
    site.ad_status[AD_PATHS[0]] = 403
    result = jobs_app.test_cli_runner().invoke(args=["fetch-jobs", "--category", "python"])
    assert result.exit_code == 0
    assert "Found 0 new jobs" in result.output
    assert "403" in result.output


def test_cli_rejects_invalid_category(jobs_app, jobs_db, site):
    result = jobs_app.test_cli_runner().invoke(args=["fetch-jobs", "--category", "../admin"])
    assert result.exit_code != 0
    assert site.requests == []


def test_sofia_is_always_a_location(jobs_db):
    assert jobs.job_locations() == ["София"]
    add_jobs(1, location="Варна")
    assert jobs.job_locations() == ["Варна", "София"]
