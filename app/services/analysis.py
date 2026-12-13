"""The whole analysis pipeline in one place: PDF bytes and job text in, result out.

Routes (HTML now, the JSON API in step 8) only validate input and call
analyze(), so every caller gets exactly the same scores. Like the other
services, this module knows nothing about Flask.
"""

from dataclasses import dataclass

from app.schemas import AnalysisResult, MatchedSkill, NotEvidencedSkill
from app.services.feedback import FeedbackProvider, RuleBasedProvider
from app.services.pdf_parser import extract_text
from app.services.redaction import redact
from app.services.similarity import text_similarity
from app.services.skill_matcher import compare_skills, load_taxonomy


def analyze(
    pdf_bytes: bytes,
    job_text: str,
    job_title: str | None = None,
    provider: FeedbackProvider | None = None,
) -> AnalysisResult:
    """Analyze a CV against a job description.

    Raises a PdfError subclass if the PDF can't be used; the caller decides how
    to show it. `provider` lets tests (and step 9) supply other feedback.
    """
    cv_text = extract_text(pdf_bytes)
    comparison = compare_skills(job_text, cv_text)
    similarity = text_similarity(cv_text, job_text)

    # Excerpts are redacted only now, after matching, so contact details are
    # removed from everything we show, store or send, without affecting scores.
    taxonomy = load_taxonomy()
    names = {skill.id: skill.name for skill in taxonomy.skills}
    matched = [
        MatchedSkill(
            id=skill_id,
            name=names[skill_id],
            job_evidence=redact(comparison.job_evidence[skill_id]),
            cv_evidence=redact(comparison.cv_evidence[skill_id]),
        )
        for skill_id in comparison.matched
    ]
    not_evidenced = [
        NotEvidencedSkill(
            id=skill_id,
            name=names[skill_id],
            job_evidence=redact(comparison.job_evidence[skill_id]),
        )
        for skill_id in comparison.not_evidenced
    ]

    feedback = (provider or RuleBasedProvider()).generate(matched, not_evidenced, comparison.coverage)

    # Building the model also runs its checks: scores must agree with the lists.
    return AnalysisResult(
        taxonomy_version=taxonomy.version,
        job_title=job_title or None,
        coverage=comparison.coverage,
        similarity=similarity,
        matched=matched,
        not_evidenced=not_evidenced,
        feedback=feedback,
        mode="rules",
        warnings=[],
    )


@dataclass(frozen=True)
class TextScore:
    coverage: float | None
    similarity: float | None
    matched: list[str]  # skill ids
    missing: list[str]  # skill ids the job mentions and the CV doesn't


def score_text(cv_text: str, job_text: str) -> TextScore:
    """Just the scores, for ranking many jobs against one CV.

    Same calls as analyze() (compare_skills and text_similarity), so a job
    gets exactly the numbers a full analysis would give it.
    """
    comparison = compare_skills(job_text, cv_text)
    return TextScore(
        coverage=comparison.coverage,
        similarity=text_similarity(cv_text, job_text),
        matched=comparison.matched,
        missing=comparison.not_evidenced,
    )
