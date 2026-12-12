import io
import re

import pytest

from app import create_app

DESCRIPTION = "We are hiring a Python developer with Flask, SQL and Docker experience."


@pytest.fixture
def csrf_client(monkeypatch):
    """A test client with CSRF protection switched on, as in the real app."""
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": True})
    return app.test_client()


def post_form(client, cv_pdf, **overrides):
    """POST a valid form to /analyze. Override a field, or pass None to leave it out."""
    data = {
        "cv_file": (io.BytesIO(cv_pdf), "cv.pdf"),
        "job_title": "Python Developer",
        "job_description": DESCRIPTION,
    }
    data.update(overrides)
    data = {key: value for key, value in data.items() if value is not None}
    return client.post("/analyze", data=data, content_type="multipart/form-data")


# --- The form on the home page --------------------------------------------


def test_home_page_shows_the_form(client):
    html = client.get("/").get_data(as_text=True)
    assert 'enctype="multipart/form-data"' in html
    for name in ("cv_file", "job_title", "job_description"):
        assert f'name="{name}"' in html


def test_home_page_contains_a_csrf_token(csrf_client):
    html = csrf_client.get("/").get_data(as_text=True)
    assert 'name="csrf_token"' in html


def test_post_without_csrf_token_is_rejected(csrf_client, cv_pdf):
    assert post_form(csrf_client, cv_pdf).status_code == 400


def test_post_with_token_from_the_page_is_accepted(csrf_client, cv_pdf):
    # The real browser flow: load the form, then send its token back.
    html = csrf_client.get("/").get_data(as_text=True)
    token = re.search(r'name="csrf_token" type="hidden" value="([^"]+)"', html).group(1)
    response = post_form(csrf_client, cv_pdf, csrf_token=token)
    assert response.status_code == 200
    assert "Analysis results" in response.get_data(as_text=True)


# --- Submitting the form --------------------------------------------------


def test_valid_submission_is_accepted(client, cv_pdf):
    response = post_form(client, cv_pdf)
    assert response.status_code == 200
    assert "Analysis results" in response.get_data(as_text=True)


def test_job_title_is_optional(client, cv_pdf):
    assert post_form(client, cv_pdf, job_title=None).status_code == 200


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"cv_file": None}, "Please upload your CV as a PDF."),
        ({"cv_file": (io.BytesIO(b"hello"), "cv.txt")}, "Only PDF files are accepted."),
        ({"job_description": None}, "Please paste the job description."),
        ({"job_description": "   \n  "}, "Please paste the job description."),
        ({"job_description": "Too short."}, "between 50 and 20,000 characters"),
        ({"job_description": "x" * 20_001}, "between 50 and 20,000 characters"),
        ({"job_title": "x" * 121}, "at most 120 characters"),
    ],
)
def test_invalid_submission_shows_a_message(client, cv_pdf, overrides, message):
    response = post_form(client, cv_pdf, **overrides)
    assert response.status_code == 422
    assert message in response.get_data(as_text=True)


@pytest.mark.parametrize(
    "overrides",
    [
        {"job_description": "x" * 50},
        {"job_description": "x" * 20_000},
        {"job_title": "x" * 120},
    ],
    ids=["description-50", "description-20000", "title-120"],
)
def test_values_exactly_at_the_limits_are_accepted(client, cv_pdf, overrides):
    assert post_form(client, cv_pdf, **overrides).status_code == 200


def test_upper_case_pdf_extension_is_accepted(client, cv_pdf):
    response = post_form(client, cv_pdf, cv_file=(io.BytesIO(cv_pdf), "CV.PDF"))
    assert response.status_code == 200


def test_typed_text_is_escaped_when_the_form_is_shown_again(client, cv_pdf):
    attack = "</textarea><script>alert(1)</script> plus enough text to pass the length check"
    response = post_form(client, cv_pdf, cv_file=None, job_description=attack)
    html = response.get_data(as_text=True)
    assert response.status_code == 422
    assert "&lt;/textarea&gt;&lt;script&gt;" in html
    assert "<script>alert(1)" not in html


def test_invalid_submission_keeps_what_the_user_typed(client, cv_pdf):
    response = post_form(client, cv_pdf, cv_file=None)
    assert DESCRIPTION in response.get_data(as_text=True)


def test_analyze_does_not_accept_get(client):
    assert client.get("/analyze").status_code == 405
