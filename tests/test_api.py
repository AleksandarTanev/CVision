"""Tests for the JSON API under /api/v1."""

import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import create_app
from app.extensions import db
from app.models import Analysis
from app.services import pdf_parser
from app.services.pdf_parser import MAX_BYTES, MAX_PAGES


def make_app(monkeypatch, **config):
    monkeypatch.delenv("APP_ENV", raising=False)
    settings = {"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": False}
    settings.update(config)
    return create_app(settings)


def assert_json_error(response, status, code):
    assert response.status_code == status
    assert response.is_json
    body = response.get_json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    return body["error"]


# --- CSRF token -----------------------------------------------------------


def test_csrf_endpoint_returns_token_and_sets_session_cookie(client):
    response = client.get("/api/v1/csrf")
    assert response.status_code == 200
    token = response.get_json()["csrf_token"]
    assert isinstance(token, str) and token
    assert "session=" in response.headers.get("Set-Cookie", "")


def test_no_cross_origin_header(client):
    response = client.get("/api/v1/csrf", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in response.headers


# --- JSON errors ----------------------------------------------------------


def test_unknown_api_url_is_json_404(client):
    assert_json_error(client.get("/api/v1/nope"), 404, "NOT_FOUND")


def test_wrong_method_is_json_405(client):
    assert_json_error(client.post("/api/v1/csrf"), 405, "METHOD_NOT_ALLOWED")


def test_html_pages_still_get_html_errors(client):
    response = client.get("/nope")
    assert response.status_code == 404
    assert not response.is_json
    assert "Page not found" in response.get_data(as_text=True)


@pytest.fixture
def crashing_api_client(monkeypatch):
    app = make_app(monkeypatch, PROPAGATE_EXCEPTIONS=False)

    def crash():
        raise RuntimeError("secret internal detail")

    app.add_url_rule("/api/v1/crash", "api_crash", crash)
    return app.test_client()


def test_unexpected_api_error_is_generic_json_500(crashing_api_client):
    response = crashing_api_client.get("/api/v1/crash")
    assert_json_error(response, 500, "INTERNAL_ERROR")
    assert "secret internal detail" not in response.get_data(as_text=True)
    assert "Traceback" not in response.get_data(as_text=True)


# --- POST /api/v1/analyze -------------------------------------------------

JOB = "Our team needs Python, Flask, SQL and Docker experience for this role."


def analyze(client, pdf_bytes, description=JOB, filename="cv.pdf", headers=None, **fields):
    data = {"cv": (io.BytesIO(pdf_bytes), filename), "job_description": description}
    data.update(fields)
    return client.post(
        "/api/v1/analyze", data=data, content_type="multipart/form-data", headers=headers
    )


def report_count():
    return db.session.scalar(select(func.count()).select_from(Analysis))


def test_unsaved_analysis_returns_200_and_stores_nothing(client, database, cv_pdf):
    response = analyze(client, cv_pdf)
    assert response.status_code == 200
    body = response.get_json()
    assert body["id"] is None
    assert body["coverage"] == 75.0
    assert body["mode"] == "rules"
    assert {skill["id"] for skill in body["not_evidenced"]} == {"docker"}
    assert "Location" not in response.headers
    assert report_count() == 0


def test_saved_analysis_returns_201_with_location(client, database, cv_pdf):
    response = analyze(client, cv_pdf, save="true", job_title="Junior Python Developer")
    assert response.status_code == 201
    body = response.get_json()
    assert body["id"]
    assert body["job_title"] == "Junior Python Developer"
    assert response.headers["Location"].endswith(f"/api/v1/analyses/{body['id']}")
    assert report_count() == 1
    assert str(db.session.scalars(select(Analysis)).one().id) == body["id"]


def test_save_false_stores_nothing(client, database, cv_pdf):
    assert analyze(client, cv_pdf, save="false").status_code == 200
    assert report_count() == 0


@pytest.mark.parametrize("value", ["yes", "1", "True", "on", ""])
def test_save_must_be_true_or_false(client, database, cv_pdf, value):
    error = assert_json_error(analyze(client, cv_pdf, save=value), 400, "BAD_REQUEST")
    assert "save" in error["message"]
    assert report_count() == 0


def test_missing_cv_is_422_with_field_errors(client, database):
    response = client.post(
        "/api/v1/analyze", data={"job_description": JOB}, content_type="multipart/form-data"
    )
    error = assert_json_error(response, 422, "VALIDATION_ERROR")
    assert set(error["fields"]) == {"cv"}


def test_short_job_description_is_422(client, database, cv_pdf):
    error = assert_json_error(analyze(client, cv_pdf, description="Python"), 422, "VALIDATION_ERROR")
    assert set(error["fields"]) == {"job_description"}
    assert error["message"] in error["fields"]["job_description"]


def test_json_body_is_422(client, database):
    response = client.post("/api/v1/analyze", json={"job_description": JOB})
    error = assert_json_error(response, 422, "VALIDATION_ERROR")
    assert {"cv", "job_description"} <= set(error["fields"])


@pytest.mark.parametrize(
    "make_bytes, code",
    [
        (lambda make_pdf: b"not a pdf at all", "INVALID_PDF"),
        (lambda make_pdf: make_pdf(["Python"], password="secret"), "ENCRYPTED_PDF"),
        (lambda make_pdf: make_pdf(["Python"] * (MAX_PAGES + 1)), "TOO_MANY_PAGES"),
        (lambda make_pdf: make_pdf([None]), "NO_TEXT"),
    ],
)
def test_unreadable_pdf_is_422_with_its_code(client, database, make_pdf, make_bytes, code):
    response = analyze(client, make_bytes(make_pdf), save="true")
    assert_json_error(response, 422, code)
    assert report_count() == 0


def test_too_much_text_is_422(client, database, cv_pdf, monkeypatch):
    monkeypatch.setattr(pdf_parser, "MAX_TEXT_CHARS", 10)
    assert_json_error(analyze(client, cv_pdf), 422, "TEXT_TOO_LONG")


def test_pdf_over_5_mib_is_413(client, database):
    assert_json_error(analyze(client, b"%PDF-" + b"0" * MAX_BYTES), 413, "PDF_TOO_LARGE")


def test_request_over_upload_limit_is_413(app, client, database):
    too_big = b"0" * (app.config["MAX_CONTENT_LENGTH"] + 1)
    assert_json_error(analyze(client, too_big), 413, "PAYLOAD_TOO_LARGE")


def test_response_holds_no_contact_details_or_file_name(client, database, make_pdf):
    pdf = make_pdf(["Contact jane@example.com Python developer, Flask and SQL."])
    response = analyze(client, pdf, filename="Jane_Example_CV.pdf")
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "jane@example.com" not in text
    assert "Jane_Example_CV" not in text


def test_analyze_needs_csrf_header(database, cv_pdf, monkeypatch):
    client = make_app(monkeypatch, WTF_CSRF_ENABLED=True).test_client()
    assert_json_error(analyze(client, cv_pdf, save="true"), 400, "CSRF_FAILED")
    assert report_count() == 0


def test_analyze_works_with_csrf_token(database, cv_pdf, monkeypatch):
    client = make_app(monkeypatch, WTF_CSRF_ENABLED=True).test_client()
    token = client.get("/api/v1/csrf").get_json()["csrf_token"]
    response = analyze(client, cv_pdf, save="true", headers={"X-CSRFToken": token})
    assert response.status_code == 201


def test_unexpected_analyze_error_is_json_500(database, cv_pdf, monkeypatch):
    def crash(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("app.api.routes.run_analysis", crash)
    client = make_app(monkeypatch, PROPAGATE_EXCEPTIONS=False).test_client()
    response = analyze(client, cv_pdf)
    assert_json_error(response, 500, "INTERNAL_ERROR")
    assert "secret internal detail" not in response.get_data(as_text=True)


def test_api_and_html_give_identical_results(client, database, cv_pdf):
    html_response = client.post(
        "/analyze",
        data={"cv_file": (io.BytesIO(cv_pdf), "cv.pdf"), "job_description": JOB, "save": "y"},
        content_type="multipart/form-data",
    )
    assert html_response.status_code == 303
    api_body = analyze(client, cv_pdf, save="true").get_json()

    rows = db.session.scalars(select(Analysis)).all()
    assert len(rows) == 2
    # Tell the rows apart by id, not by time: both saves can share a timestamp.
    api_row = next(row for row in rows if str(row.id) == api_body["id"])
    html_row = next(row for row in rows if row is not api_row)
    html_result = {**html_row.result_json, "id": None}
    api_result = {**api_row.result_json, "id": None}
    assert html_result == api_result

    page = client.get(html_response.headers["Location"]).get_data(as_text=True)
    assert f"{api_body['coverage']}%" in page
    assert f"{api_body['similarity']}%" in page


# --- GET / DELETE /api/v1/analyses ----------------------------------------


def add_reports(make_result, count):
    """Store `count` reports, one minute apart; report 0 is the oldest."""
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for number in range(count):
        row = Analysis.from_result(make_result(job_title=f"Job {number}"))
        row.created_at = start + timedelta(minutes=number)
        db.session.add(row)
    db.session.commit()


def test_empty_list(client, database):
    response = client.get("/api/v1/analyses")
    assert response.status_code == 200
    assert response.get_json() == {
        "items": [],
        "pagination": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }


def test_list_items_are_newest_first_with_summary_fields(client, database, make_result):
    add_reports(make_result, 2)
    items = client.get("/api/v1/analyses").get_json()["items"]
    assert [item["job_title"] for item in items] == ["Job 1", "Job 0"]
    newest = items[0]
    assert set(newest) == {"id", "job_title", "coverage", "similarity", "mode", "created_at"}
    assert newest["coverage"] == 75.0
    assert newest["similarity"] == 42.1
    assert newest["mode"] == "rules"
    assert newest["created_at"] == "2026-01-01T00:01:00+00:00"


def test_list_is_paginated_by_20(client, database, make_result):
    add_reports(make_result, 25)
    first = client.get("/api/v1/analyses").get_json()
    second = client.get("/api/v1/analyses?page=2").get_json()
    assert len(first["items"]) == 20
    assert len(second["items"]) == 5
    assert second["pagination"] == {"page": 2, "per_page": 20, "total": 25, "pages": 2}
    assert second["items"][-1]["job_title"] == "Job 0"
    assert_json_error(client.get("/api/v1/analyses?page=3"), 404, "NOT_FOUND")


@pytest.mark.parametrize("page", ["abc", "0", "-1", "1.5", ""])
def test_bad_page_is_400(client, database, page):
    error = assert_json_error(client.get(f"/api/v1/analyses?page={page}"), 400, "BAD_REQUEST")
    assert "page" in error["message"]


def test_detail_returns_the_saved_result(client, database, cv_pdf):
    saved = analyze(client, cv_pdf, save="true").get_json()
    response = client.get(f"/api/v1/analyses/{saved['id']}")
    assert response.status_code == 200
    assert response.get_json() == saved


def test_location_header_points_to_the_detail(client, database, cv_pdf):
    response = analyze(client, cv_pdf, save="true")
    assert client.get(response.headers["Location"]).get_json() == response.get_json()


def test_unknown_detail_is_404(client, database):
    assert_json_error(client.get(f"/api/v1/analyses/{uuid.uuid4()}"), 404, "NOT_FOUND")


def test_malformed_id_is_json_404(client, database):
    assert_json_error(client.get("/api/v1/analyses/not-a-uuid"), 404, "NOT_FOUND")


def test_delete_removes_only_that_report(client, database, make_result):
    add_reports(make_result, 2)
    doomed, kept = (item["id"] for item in client.get("/api/v1/analyses").get_json()["items"])

    response = client.delete(f"/api/v1/analyses/{doomed}")
    assert response.status_code == 204
    assert response.get_data() == b""

    assert_json_error(client.get(f"/api/v1/analyses/{doomed}"), 404, "NOT_FOUND")
    assert client.get(f"/api/v1/analyses/{kept}").status_code == 200
    assert report_count() == 1


def test_delete_twice_is_404(client, database, make_result):
    add_reports(make_result, 1)
    report_id = client.get("/api/v1/analyses").get_json()["items"][0]["id"]
    assert client.delete(f"/api/v1/analyses/{report_id}").status_code == 204
    assert_json_error(client.delete(f"/api/v1/analyses/{report_id}"), 404, "NOT_FOUND")


def test_delete_needs_csrf_header(database, make_result, monkeypatch):
    add_reports(make_result, 1)
    client = make_app(monkeypatch, WTF_CSRF_ENABLED=True).test_client()
    report_id = client.get("/api/v1/analyses").get_json()["items"][0]["id"]
    assert_json_error(client.delete(f"/api/v1/analyses/{report_id}"), 400, "CSRF_FAILED")
    assert report_count() == 1


def test_delete_works_with_csrf_token(database, make_result, monkeypatch):
    add_reports(make_result, 1)
    client = make_app(monkeypatch, WTF_CSRF_ENABLED=True).test_client()
    report_id = client.get("/api/v1/analyses").get_json()["items"][0]["id"]
    token = client.get("/api/v1/csrf").get_json()["csrf_token"]
    response = client.delete(f"/api/v1/analyses/{report_id}", headers={"X-CSRFToken": token})
    assert response.status_code == 204
    assert report_count() == 0
