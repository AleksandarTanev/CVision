import pytest

from app.services.pdf_parser import (
    MAX_BYTES,
    MAX_PAGES,
    EncryptedPdfError,
    InvalidPdfError,
    NoTextError,
    PdfError,
    PdfTooLargeError,
    TooManyPagesError,
    extract_text,
)


def test_valid_pdf_returns_text(cv_pdf):
    text = extract_text(cv_pdf)
    assert "Python developer" in text


def test_max_pages_is_allowed(make_pdf):
    data = make_pdf([f"Page {n}" for n in range(1, MAX_PAGES + 1)])
    text = extract_text(data)
    assert "Page 10" in text


def test_too_many_pages_is_rejected(make_pdf):
    data = make_pdf([f"Page {n}" for n in range(1, MAX_PAGES + 2)])
    with pytest.raises(TooManyPagesError):
        extract_text(data)


@pytest.mark.parametrize("data", [b"", b"hello", b"PK\x03\x04 zip file"])
def test_non_pdf_is_rejected(data):
    with pytest.raises(InvalidPdfError):
        extract_text(data)


def test_pdf_signature_with_garbage_is_rejected():
    with pytest.raises(InvalidPdfError):
        extract_text(b"%PDF-1.7 this is not really a PDF")


def test_oversized_file_is_rejected():
    # The size check runs before parsing, so the bytes don't need to be a real PDF.
    data = b"%PDF-" + b"0" * MAX_BYTES
    with pytest.raises(PdfTooLargeError):
        extract_text(data)


def test_encrypted_pdf_is_rejected(make_pdf):
    data = make_pdf(["Secret CV"], password="secret")
    with pytest.raises(EncryptedPdfError):
        extract_text(data)


def test_pdf_without_text_is_rejected(make_pdf):
    data = make_pdf([None])
    with pytest.raises(NoTextError):
        extract_text(data)


@pytest.mark.parametrize(
    "error_class",
    [PdfTooLargeError, InvalidPdfError, EncryptedPdfError, TooManyPagesError, NoTextError],
)
def test_all_errors_share_base_class_and_have_a_message(error_class):
    error = error_class()
    assert isinstance(error, PdfError)
    assert str(error)
