"""Tests for the JSON API under /api/v1."""

import pytest

from app import create_app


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
