import pytest

from app.schemas import AnalysisResult, Feedback
from app.services.analysis import analyze
from app.services.pdf_parser import PdfError, extract_text
from app.services.similarity import text_similarity
from app.services.skill_matcher import compare_skills

JOB = "Our team needs Python, Flask, SQL and Docker experience for this role."


def test_returns_a_validated_result(cv_pdf):
    result = analyze(cv_pdf, JOB, job_title="Junior Python Developer")
    assert isinstance(result, AnalysisResult)
    assert result.mode == "rules"
    assert result.job_title == "Junior Python Developer"
    assert [skill.id for skill in result.matched] == ["flask", "python", "sql"]
    assert [skill.id for skill in result.not_evidenced] == ["docker"]


def test_scores_are_identical_to_the_services(cv_pdf):
    # Design: the same input must give the same scores everywhere.
    cv_text = extract_text(cv_pdf)
    result = analyze(cv_pdf, JOB)
    assert result.coverage == compare_skills(JOB, cv_text).coverage
    assert result.similarity == text_similarity(cv_text, JOB)


def test_empty_job_title_becomes_none(cv_pdf):
    assert analyze(cv_pdf, JOB, job_title="").job_title is None


def test_excerpts_are_redacted(make_pdf):
    pdf = make_pdf(["Contact jane@example.com +359 88 123 4567 Python developer"])
    result = analyze(pdf, JOB)
    cv_evidence = result.matched[0].cv_evidence  # Python, the only matched skill
    assert "[email]" in cv_evidence
    assert "[phone]" in cv_evidence
    assert "jane@example.com" not in cv_evidence


def test_job_excerpts_are_redacted_too(cv_pdf):
    job = "Python, Flask and SQL. Questions to hr@example.com about this Docker role."
    result = analyze(cv_pdf, job)
    docker = result.not_evidenced[0]
    assert "[email]" in docker.job_evidence
    assert "hr@example.com" not in docker.job_evidence


def test_pdf_errors_are_passed_to_the_caller():
    with pytest.raises(PdfError):
        analyze(b"not a pdf", JOB)


def test_an_injected_provider_is_used(cv_pdf):
    class FakeProvider:
        def generate(self, matched, not_evidenced, coverage):
            return Feedback(summary="Fake summary")

    result = analyze(cv_pdf, JOB, provider=FakeProvider())
    assert result.feedback.summary == "Fake summary"
