import os
import secrets
from pathlib import Path

from flask import Flask

from app.config import CONFIGS
from app.errors import register_error_handlers
from app.extensions import csrf, db, migrate


def create_app(config=None):
    app = Flask(__name__)

    app_env = os.environ.get("APP_ENV", "development")
    if app_env not in CONFIGS:
        raise ValueError(f"Unknown APP_ENV {app_env!r}; use one of {sorted(CONFIGS)}")
    app.config.from_object(CONFIGS[app_env])

    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        if app_env == "production":
            raise RuntimeError("SECRET_KEY must be set in production")
        # Development only: a random key works, but sessions reset on every restart.
        secret_key = secrets.token_hex(32)
    app.config["SECRET_KEY"] = secret_key

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        # Default: a SQLite file in the instance folder (ignored by git).
        os.makedirs(app.instance_path, exist_ok=True)
        database_url = "sqlite:///" + Path(app.instance_path, "cvision.db").as_posix()
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url

    # 0 (the default) keeps saved reports until the user deletes them.
    retention_days = int(os.environ.get("REPORT_RETENTION_DAYS") or 0)
    if retention_days < 0:
        raise ValueError("REPORT_RETENTION_DAYS must be 0 or more")
    app.config["REPORT_RETENTION_DAYS"] = retention_days

    # Overrides passed in by the caller (e.g. tests) win over everything above.
    if config:
        app.config.update(config)

    csrf.init_app(app)
    db.init_app(app)
    migrate.init_app(app, db)
    from app import models  # noqa: F401  (registers the models with SQLAlchemy and Alembic)

    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    from app.history import bp as history_bp
    app.register_blueprint(history_bp)

    from app.api import bp as api_bp
    app.register_blueprint(api_bp)

    from app.jobs import bp as jobs_bp
    app.register_blueprint(jobs_bp)

    register_error_handlers(app)

    return app
