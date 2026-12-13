import copy

import pymupdf
import pytest

from app import create_app
from app.schemas import AnalysisResult


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    """Point every test at its own SQLite file, never the real instance/cvision.db."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")


@pytest.fixture
def app(monkeypatch):
    """A Flask app for tests. CSRF is off here; tests that check CSRF turn it on."""
    # Don't let APP_ENV or SECRET_KEY from the developer's shell change the tests.
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    return create_app(
        {"TESTING": True, "SECRET_KEY": "test-secret", "WTF_CSRF_ENABLED": False}
    )


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def database(app):
    """Create the tables and run the test inside an app context. Yields `db`."""
    from app.extensions import db

    with app.app_context():
        db.create_all()
        yield db
        db.session.remove()


# A valid result: Python, Flask and SQL matched, Docker not evidenced.
RESULT_DATA = {
    "taxonomy_version": "1.1",
    "job_title": "Junior Python Developer",
    "coverage": 75.0,
    "similarity": 42.1,
    "matched": [
        {"id": "flask", "name": "Flask", "job_evidence": "Flask APIs", "cv_evidence": "Built Flask apps"},
        {"id": "python", "name": "Python", "job_evidence": "Python required", "cv_evidence": "Python scripts"},
        {"id": "sql", "name": "SQL", "job_evidence": "SQL reports", "cv_evidence": "Wrote SQL"},
    ],
    "not_evidenced": [{"id": "docker", "name": "Docker", "job_evidence": "Docker experience"}],
    "feedback": {
        "summary": "Your CV mentions 3 of the 4 recognized skills.",
        "strengths": [{"skill_id": "python", "text": "Your CV mentions Python."}],
        "gaps": [{"skill_id": "docker", "text": "The job mentions Docker."}],
        "recommendations": ["Add truthful evidence for skills you have."],
    },
    "mode": "rules",
}


@pytest.fixture
def make_result():
    """Return a function that builds a valid AnalysisResult; pass fields to change."""

    def _make_result(**changes):
        data = copy.deepcopy(RESULT_DATA)
        data.update(changes)
        return AnalysisResult.model_validate(data)

    return _make_result


@pytest.fixture
def make_pdf():
    """Return a function that builds PDF bytes in memory.

    Each item in `pages` becomes one page: a string is written onto it,
    None leaves it blank. Pass `password` to encrypt the PDF.
    """

    def _make_pdf(pages, password=None):
        with pymupdf.open() as doc:
            for text in pages:
                page = doc.new_page()
                if text is not None:
                    page.insert_text((72, 72), text)
            if password is None:
                return doc.tobytes()
            return doc.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw=password,
                owner_pw=password,
            )

    return _make_pdf


@pytest.fixture
def cv_pdf(make_pdf):
    """A one-page synthetic CV. The person is invented."""
    return make_pdf(["Jane Example - Python developer. Skills: Python, Flask, SQL."])
