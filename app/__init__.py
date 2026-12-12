import os
import secrets

from flask import Flask

from app.config import CONFIGS
from app.errors import register_error_handlers
from app.extensions import csrf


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

    # Overrides passed in by the caller (e.g. tests) win over everything above.
    if config:
        app.config.update(config)

    csrf.init_app(app)

    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    register_error_handlers(app)

    return app
