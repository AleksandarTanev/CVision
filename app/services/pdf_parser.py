"""Extract text from an uploaded PDF, rejecting files we can't or shouldn't read.

This module knows nothing about Flask: it takes bytes and returns text, so the
web routes, the JSON API and the tests can all use it the same way.
"""

import pymupdf

MAX_BYTES = 5 * 1024 * 1024  # 5 MiB
MAX_PAGES = 10
MAX_TEXT_CHARS = 60_000
PDF_SIGNATURE = b"%PDF-"


class PdfError(Exception):
    """Base class for every reason a PDF is rejected.

    Callers can catch this one class to handle all PDF problems. Each subclass
    has a default message that is safe to show to the user, and a stable
    `code` that API clients can rely on.
    """

    code = "INVALID_PDF"
    default_message = "The PDF could not be read."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class PdfTooLargeError(PdfError):
    code = "PDF_TOO_LARGE"
    default_message = "The PDF is larger than 5 MiB."


class InvalidPdfError(PdfError):
    code = "INVALID_PDF"
    default_message = "The file is not a readable PDF."


class EncryptedPdfError(PdfError):
    code = "ENCRYPTED_PDF"
    default_message = "The PDF is password-protected. Upload an unprotected copy."


class TooManyPagesError(PdfError):
    code = "TOO_MANY_PAGES"
    default_message = f"The PDF has more than {MAX_PAGES} pages."


class TextTooLongError(PdfError):
    code = "TEXT_TOO_LONG"
    default_message = (
        f"The PDF contains more than {MAX_TEXT_CHARS:,} characters of text. "
        "Upload a shorter CV."
    )


class NoTextError(PdfError):
    code = "NO_TEXT"
    default_message = (
        "No text was found in the PDF. Scanned or image-only PDFs are not supported."
    )


def extract_text(data: bytes) -> str:
    """Return the text of a PDF given as bytes, or raise a PdfError subclass."""
    # Cheap checks first: they need no parsing of untrusted content.
    if len(data) > MAX_BYTES:
        raise PdfTooLargeError()
    if not data.startswith(PDF_SIGNATURE):
        raise InvalidPdfError()

    try:
        # The document is opened from memory and closed by the with block,
        # even when one of the checks below raises.
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise EncryptedPdfError()
            if doc.page_count == 0:
                raise InvalidPdfError()
            if doc.page_count > MAX_PAGES:
                raise TooManyPagesError()
            text = "\n".join(page.get_text() for page in doc)
    except RuntimeError as exc:
        # PyMuPDF signals broken files with RuntimeError subclasses
        # (e.g. FileDataError). Keep the original error as the cause.
        raise InvalidPdfError() from exc

    if not text.strip():
        raise NoTextError()
    # Reject rather than silently cut the text, so the analysis never runs on
    # part of a CV without the user knowing.
    if len(text) > MAX_TEXT_CHARS:
        raise TextTooLongError()
    return text
