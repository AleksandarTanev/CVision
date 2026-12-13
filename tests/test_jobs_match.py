"""Tests for "Match my CV": rank stored jobs against an uploaded CV."""

import io

import pytest
from sqlalchemy import func, select

from app import create_app
from app.extensions import db
from app.models import Analysis
from app.services import jobs
from app.services.analysis import analyze, score_text
from app.services.pdf_parser import extract_text
from app.services.similarity import text_similarity
from app.services.skill_matcher import compare_skills
from tests.test_jobs import add_jobs, job_count

# The synthetic CV in conftest.py mentions Python, Flask and SQL.
JOBS = {
    "Full Stack": "We need Python, Flask, SQL and Docker for this full stack role.",  # 75%
    "Flask Dev": "We need Python and Flask for this small web service team.",  # 100%
    "JVM Dev": "We need Java and Kotlin for our payment backend platform.",  # 0%
    "Gardener": "We need a gardener for roses and hedges in the city park.",  # no skills
}


@pytest.fixture
def stored_jobs(database):
    for number, (title, description) in enumerate(JOBS.items()):
        add_jobs(1, title=title, description=description, url=f"https://dev.bg/company/jobads/{number}/")


def match(client, pdf_bytes, query="", filename="cv.pdf"):
    return client.post(
        f"/jobs/match{query}",
        data={"cv": (io.BytesIO(pdf_bytes), filename)},
        content_type="multipart/form-data",
    )


def order_in(html, titles):
    return sorted(titles, key=html.index)


# --- The scoring service --------------------------------------------------


def test_score_text_uses_the_same_scores_as_a_normal_analysis(cv_pdf):
    cv_text = extract_text(cv_pdf)
    job_text = JOBS["Full Stack"]
    score = score_text(cv_text, job_text)
    comparison = compare_skills(job_text, cv_text)
    assert score.coverage == comparison.coverage == 75.0
    assert score.similarity == text_similarity(cv_text, job_text)
    assert score.matched == comparison.matched
    assert score.missing == comparison.not_evidenced


def test_ranked_scores_equal_analyze_for_the_same_text(app, stored_jobs, cv_pdf):
    ranked = jobs.rank_jobs(extract_text(cv_pdf))
    for item in ranked:
        result = analyze(cv_pdf, item.job.description)
        assert (item.coverage, item.similarity) == (result.coverage, result.similarity)


def test_ranking_order(app, stored_jobs, cv_pdf):
    ranked = jobs.rank_jobs(extract_text(cv_pdf))
    # Highest coverage first; "no recognized skills" (None) last.
    assert [item.job.title for item in ranked] == ["Flask Dev", "Full Stack", "JVM Dev", "Gardener"]
    full_stack = ranked[1]
    assert full_stack.matched == ["Flask", "Python", "SQL"]
    assert full_stack.missing == ["Docker"]


def test_ranking_respects_the_limit(app, stored_jobs, cv_pdf, monkeypatch):
    monkeypatch.setattr(jobs, "MATCH_LIMIT", 2)
    assert len(jobs.rank_jobs(extract_text(cv_pdf))) == 2


# --- The page -------------------------------------------------------------


def test_match_page_ranks_jobs(client, stored_jobs, cv_pdf):
    response = match(client, cv_pdf)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert order_in(html, list(JOBS)) == ["Flask Dev", "Full Stack", "JVM Dev", "Gardener"]
    assert "100.0%" in html and "75.0%" in html
    assert "No recognized skills" in html
    assert "Docker" in html  # a missing skill is listed


def test_match_page_shows_the_same_numbers_as_analyze(client, stored_jobs, cv_pdf):
    result = analyze(cv_pdf, JOBS["Full Stack"])
    html = match(client, cv_pdf).get_data(as_text=True)
    assert f"{result.coverage}%" in html
    assert f"{result.similarity}%" in html


def test_filters_limit_the_jobs_scored(client, stored_jobs, cv_pdf):
    html = match(client, cv_pdf, query="?keywords=kotlin").get_data(as_text=True)
    assert "JVM Dev" in html
    assert "Flask Dev" not in html


def test_matching_stores_nothing(client, stored_jobs, cv_pdf):
    match(client, cv_pdf)
    assert db.session.scalar(select(func.count()).select_from(Analysis)) == 0
    assert job_count() == len(JOBS)


def test_cv_details_are_not_in_the_response(client, stored_jobs, make_pdf):
    pdf = make_pdf(["Contact jane@example.com Python developer, Flask and SQL."])
    html = match(client, pdf, filename="Jane_Example_CV.pdf").get_data(as_text=True)
    assert "jane@example.com" not in html
    assert "Jane_Example_CV" not in html


def test_unreadable_pdf_is_422(client, stored_jobs):
    response = match(client, b"not a pdf")
    assert response.status_code == 422
    assert "not a readable PDF" in response.get_data(as_text=True)


def test_missing_cv_is_422(client, stored_jobs):
    response = client.post("/jobs/match", data={}, content_type="multipart/form-data")
    assert response.status_code == 422
    assert "Please upload your CV" in response.get_data(as_text=True)


def test_no_jobs_to_score(client, database, cv_pdf):
    response = match(client, cv_pdf)
    assert response.status_code == 200
    assert "No stored jobs match" in response.get_data(as_text=True)


def test_match_needs_csrf_token(stored_jobs, cv_pdf, monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": True})
    assert match(app.test_client(), cv_pdf).status_code == 400


def test_jobs_page_offers_matching(client, stored_jobs):
    html = client.get("/jobs?keywords=python").get_data(as_text=True)
    assert 'action="/jobs/match?keywords=python"' in html
    assert 'enctype="multipart/form-data"' in html
