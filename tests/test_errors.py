import io
import logging

import pytest

from app import create_app

JOB = "Our team needs Python, Flask, SQL and Docker experience for this role."


def assert_friendly_page(response, status, text):
    html = response.get_data(as_text=True)
    assert response.status_code == status
    assert text in html
    assert "navbar" in html  # the normal site layout, not Flask's plain page
    assert 'href="/"' in html  # a way back to the home page


def test_unknown_page_shows_404(client):
    assert_friendly_page(client.get("/no-such-page"), 404, "Page not found")


def test_wrong_method_shows_405(client):
    assert_friendly_page(client.get("/analyze"), 405, "cannot be opened that way")


def test_missing_csrf_token_shows_400(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": True})
    response = app.test_client().post("/analyze", data={"job_description": JOB})
    assert_friendly_page(response, 400, "Your session may have expired")


def test_oversized_upload_shows_413(app, client):
    too_big = b"0" * (app.config["MAX_CONTENT_LENGTH"] + 1)
    response = client.post(
        "/analyze",
        data={"cv_file": (io.BytesIO(too_big), "cv.pdf"), "job_description": JOB},
        content_type="multipart/form-data",
    )
    assert_friendly_page(response, 413, "up to 5 MiB")


@pytest.fixture
def crashing_client(monkeypatch):
    """A client for an app with an extra route that always crashes."""
    monkeypatch.delenv("APP_ENV", raising=False)
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "WTF_CSRF_ENABLED": False,
            "PROPAGATE_EXCEPTIONS": False,  # behave like production: show the 500 page
        }
    )

    def crash():
        raise RuntimeError("secret internal detail")

    app.add_url_rule("/crash", "crash", crash)
    return app.test_client()


def test_unexpected_error_shows_500_without_details(crashing_client):
    response = crashing_client.get("/crash")
    assert_friendly_page(response, 500, "Something went wrong on our side")
    assert "secret internal detail" not in response.get_data(as_text=True)


def test_unexpected_error_is_logged(crashing_client, caplog):
    with caplog.at_level(logging.ERROR):
        crashing_client.get("/crash")
    assert "secret internal detail" in caplog.text


def test_error_handler_itself_does_not_crash(crashing_client, caplog):
    with caplog.at_level(logging.ERROR):
        crashing_client.get("/crash")
    # Only the original error is logged, not a second one from inside the handler.
    assert "TypeError" not in caplog.text
