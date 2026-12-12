import pymupdf
import pytest

from app import create_app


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
