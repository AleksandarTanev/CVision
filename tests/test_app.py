from pathlib import Path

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


def test_database_url_comes_from_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///somewhere/else.db")
    assert create_app().config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///somewhere/else.db"


def test_default_database_is_sqlite_in_instance_folder(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app()
    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    assert uri.startswith("sqlite:///")
    assert uri.endswith("cvision.db")
    assert Path(app.instance_path).as_posix() in uri


def test_retention_is_off_by_default(monkeypatch):
    monkeypatch.delenv("REPORT_RETENTION_DAYS", raising=False)
    assert create_app().config["REPORT_RETENTION_DAYS"] == 0


def test_retention_days_come_from_environment(monkeypatch):
    monkeypatch.setenv("REPORT_RETENTION_DAYS", "90")
    assert create_app().config["REPORT_RETENTION_DAYS"] == 90


def test_unknown_app_env_is_rejected(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ValueError, match="APP_ENV"):
        create_app()
