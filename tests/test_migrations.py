from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect

from app.extensions import db

MIGRATIONS = str(Path(__file__).resolve().parents[1] / "migrations")


def table_names():
    return inspect(db.engine).get_table_names()


def test_upgrade_creates_and_downgrade_removes_the_tables(app):
    with app.app_context():
        upgrade(directory=MIGRATIONS)
        assert {"analyses", "job_postings"} <= set(table_names())

        downgrade(directory=MIGRATIONS, revision="base")
        assert not {"analyses", "job_postings"} & set(table_names())


def test_migrations_match_the_models(app):
    # If someone changes a model but forgets `flask db migrate`, this fails.
    with app.app_context():
        upgrade(directory=MIGRATIONS)
        with db.engine.connect() as connection:
            differences = compare_metadata(MigrationContext.configure(connection), db.metadata)
        assert differences == []
