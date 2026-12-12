import pymupdf
import pytest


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
