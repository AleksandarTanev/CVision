import io
import json
import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import create_app
from app.extensions import db
from app.models import Analysis

JOB = "Our team needs Python, Flask, SQL and Docker experience for this role."
# A sentence far from any skill: it must never end up in a saved report.
PRIVATE_SENTENCE = "The office overlooks a quiet harbour town with an old lighthouse."
JOB_WITH_PRIVATE_SENTENCE = JOB + " " + PRIVATE_SENTENCE


def post(client, pdf_bytes, save=False, description=JOB, filename="cv.pdf", **extra):
    data = {"cv_file": (io.BytesIO(pdf_bytes), filename), "job_description": description, **extra}
    if save:
        data["save"] = "y"
    return client.post("/analyze", data=data, content_type="multipart/form-data")


def report_count():
    return db.session.scalar(select(func.count()).select_from(Analysis))


def only_report():
    return db.session.scalars(select(Analysis)).one()


def add_reports(make_result, count):
    """Add `count` reports titled "Job 00", "Job 01"..., each a minute newer than the last."""
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for number in range(count):
        row = Analysis.from_result(make_result(job_title=f"Job {number:02d}"))
        row.created_at = start + timedelta(minutes=number)
        db.session.add(row)
    db.session.commit()


def rows_on_page(html):
    return html.count('data-report-id="')


# --- Saving is opt-in -----------------------------------------------------


def test_home_page_has_an_unticked_save_checkbox(client):
    html = client.get("/").get_data(as_text=True)
    checkbox = re.search(r'<input[^>]*name="save"[^>]*>', html).group()
    assert 'type="checkbox"' in checkbox
    assert "checked" not in checkbox


def test_unticked_analysis_is_not_saved(client, database, cv_pdf):
    response = post(client, cv_pdf)
    assert response.status_code == 200
    assert report_count() == 0


def test_ticked_analysis_is_saved_and_redirects_to_it(client, database, cv_pdf):
    response = post(client, cv_pdf, save=True)
    assert response.status_code == 303
    report = only_report()
    assert response.headers["Location"].endswith(f"/history/{report.id}")

    detail = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "75.0%" in detail
    assert "Saved report" in detail


def test_pdf_error_saves_nothing(client, database, make_pdf):
    response = post(client, make_pdf([None]), save=True)
    assert response.status_code == 422
    assert report_count() == 0


def test_saving_works_with_csrf_on(database, cv_pdf, monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": True})
    client = app.test_client()
    html = client.get("/").get_data(as_text=True)
    token = re.search(r'name="csrf_token" type="hidden" value="([^"]+)"', html).group(1)
    response = post(client, cv_pdf, save=True, csrf_token=token)
    assert response.status_code == 303
    assert report_count() == 1


# --- What is stored -------------------------------------------------------


def test_saved_report_holds_no_raw_input(client, database, make_pdf):
    pdf = make_pdf(["Contact jane@example.com Python developer, Flask and SQL."])
    post(client, pdf, save=True, description=JOB_WITH_PRIVATE_SENTENCE, filename="Jane_Example_CV.pdf")
    stored = json.dumps(only_report().result_json)
    assert "harbour" not in stored  # full job description is not kept
    assert "Jane_Example_CV" not in stored  # nor the file name
    assert "jane@example.com" not in stored  # excerpts are redacted


# --- History list ---------------------------------------------------------


def test_empty_history_shows_empty_state(client, database):
    html = client.get("/history").get_data(as_text=True)
    assert "No saved reports yet" in html


def test_history_is_newest_first_and_paginated(client, database, make_result):
    add_reports(make_result, 25)

    first = client.get("/history").get_data(as_text=True)
    assert rows_on_page(first) == 20
    assert first.index("Job 24") < first.index("Job 23")
    assert "Job 04" not in first

    second = client.get("/history?page=2").get_data(as_text=True)
    assert rows_on_page(second) == 5
    assert "Job 04" in second and "Job 00" in second

    assert client.get("/history?page=3").status_code == 404


def test_history_rows_link_to_details(client, database, make_result):
    add_reports(make_result, 1)
    html = client.get("/history").get_data(as_text=True)
    assert f'href="/history/{only_report().id}"' in html


# --- Detail page ----------------------------------------------------------


def test_unknown_report_is_404(client, database):
    assert client.get(f"/history/{uuid.uuid4()}").status_code == 404


def test_malformed_report_id_is_404(client, database):
    assert client.get("/history/not-a-uuid").status_code == 404


# --- Navigation -----------------------------------------------------------


@pytest.mark.parametrize("path", ["/", "/history"])
def test_top_bar_links_to_history(client, database, path):
    assert 'href="/history"' in client.get(path).get_data(as_text=True)
