import io

import pytest

from app.services.pdf_parser import (
    MAX_BYTES,
    EncryptedPdfError,
    InvalidPdfError,
    NoTextError,
    PdfTooLargeError,
    TooManyPagesError,
    extract_text,
)
from app.services.similarity import text_similarity

# The synthetic CV in conftest.py mentions Python, Flask and SQL, but not Docker.
JOB = "We are hiring a Python developer with Flask, SQL and Docker experience."
NO_SKILLS_JOB = "We need a friendly gardener who enjoys roses, hedges and long walks outside."


def post(client, pdf_bytes, description=JOB, title=None):
    data = {
        "cv_file": (io.BytesIO(pdf_bytes), "cv.pdf"),
        "job_description": description,
    }
    if title is not None:
        data["job_title"] = title
    return client.post("/analyze", data=data, content_type="multipart/form-data")


def section(html, element_id):
    """Return the HTML of the table with this id, so a test can look inside it."""
    start = html.index(f'id="{element_id}"')
    return html[start : html.index("</table>", start)]


# --- Successful analysis --------------------------------------------------


def test_results_show_coverage_and_skills(client, cv_pdf):
    response = post(client, cv_pdf)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "75.0%" in html

    # Skill names are the row headers (<th>); excerpts in the other cells may
    # mention other skills, so look for the name cell itself.
    matched = section(html, "matched-skills")
    for name in ("Python", "Flask", "SQL"):
        assert f">{name}</th>" in matched
    assert ">Docker</th>" not in matched
    assert ">Docker</th>" in section(html, "not-evidenced-skills")


def test_results_show_text_similarity(client, cv_pdf):
    expected = text_similarity(extract_text(cv_pdf), JOB)
    html = post(client, cv_pdf).get_data(as_text=True)
    assert f"{expected}%" in html


def test_job_without_recognized_skills_shows_na(client, cv_pdf):
    html = post(client, cv_pdf, description=NO_SKILLS_JOB).get_data(as_text=True)
    assert "N/A" in html


def test_job_title_is_shown_escaped(client, cv_pdf):
    html = post(client, cv_pdf, title="<script>alert(1)</script>").get_data(as_text=True)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)" not in html


# --- PDF problems ---------------------------------------------------------


@pytest.mark.parametrize(
    "build, error_class",
    [
        (lambda make_pdf: b"just some text, not a PDF", InvalidPdfError),
        (lambda make_pdf: make_pdf(["Secret CV"], password="secret"), EncryptedPdfError),
        (lambda make_pdf: make_pdf([f"Page {n}" for n in range(11)]), TooManyPagesError),
        (lambda make_pdf: make_pdf([None]), NoTextError),
        # Over the 5 MiB PDF limit, but under Flask's 6 MiB request limit.
        (lambda make_pdf: b"%PDF-" + b"0" * MAX_BYTES, PdfTooLargeError),
    ],
)
def test_pdf_problem_shows_friendly_message(client, make_pdf, build, error_class):
    response = post(client, build(make_pdf))
    assert response.status_code == 422
    assert error_class.default_message in response.get_data(as_text=True)


def test_pdf_problem_keeps_the_job_description(client, make_pdf):
    response = post(client, make_pdf([None]))
    assert JOB in response.get_data(as_text=True)
