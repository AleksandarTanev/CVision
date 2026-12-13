"""Flask extensions, created here and attached to the app in create_app()."""

from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    # Give every constraint and index a predictable name. Alembic needs names
    # to change constraints later, especially on SQLite.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


# Checks a CSRF token on every POST, PUT, PATCH and DELETE request in the app.
csrf = CSRFProtect()

db = SQLAlchemy(model_class=Base)

# Batch mode lets Alembic change SQLite tables (SQLite can't ALTER most things).
migrate = Migrate(render_as_batch=True)
