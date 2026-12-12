import pytest

from app import create_app
from app.services.pdf_parser import MAX_BYTES


def test_home_page_loads(client):
    assert client.get("/").status_code == 200


def test_upload_limit_leaves_room_for_the_pdf_limit(app):
    # A PDF just over 5 MiB should reach the parser and get its friendly message,
    # so Flask's own request limit must be a bit larger.
    assert app.config["MAX_CONTENT_LENGTH"] > MAX_BYTES


def test_csrf_protection_is_registered(app):
    assert "csrf" in app.extensions


def test_production_without_secret_key_refuses_to_start(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()


def test_production_uses_secret_key_from_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "a-long-production-secret")
    assert create_app().config["SECRET_KEY"] == "a-long-production-secret"


def test_development_without_secret_key_gets_a_random_one(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    first = create_app().config["SECRET_KEY"]
    second = create_app().config["SECRET_KEY"]
    assert first and second
    assert first != second


def test_unknown_app_env_is_rejected(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ValueError, match="APP_ENV"):
        create_app()
