import copy

import pytest
from pydantic import ValidationError

from app.schemas import AnalysisResult, Feedback

VALID = {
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


def build(**changes):
    """Return a copy of VALID with some top-level fields changed, as a model."""
    data = copy.deepcopy(VALID)
    data.update(changes)
    return AnalysisResult.model_validate(data)


def feedback(**changes):
    data = copy.deepcopy(VALID["feedback"])
    data.update(changes)
    return Feedback.model_validate(data)


# --- A valid result -------------------------------------------------------


def test_valid_result_builds_with_defaults():
    result = build()
    assert result.schema_version == 1
    assert result.id is None
    assert result.warnings == []


def test_json_shape_matches_the_design():
    data = build().model_dump(mode="json")
    assert set(data) == {
        "schema_version", "taxonomy_version", "id", "job_title", "coverage", "similarity",
        "matched", "not_evidenced", "feedback", "mode", "warnings",
    }
    assert set(data["matched"][0]) == {"id", "name", "job_evidence", "cv_evidence"}
    assert set(data["not_evidenced"][0]) == {"id", "name", "job_evidence"}
    assert set(data["feedback"]) == {"summary", "strengths", "gaps", "recommendations"}


def test_unknown_field_is_rejected():
    with pytest.raises(ValidationError):
        build(overall_score=82)


def test_bad_mode_is_rejected():
    with pytest.raises(ValidationError):
        build(mode="magic")


@pytest.mark.parametrize("field", ["coverage", "similarity"])
def test_scores_must_be_between_0_and_100(field):
    with pytest.raises(ValidationError):
        build(**{field: 100.1})


# --- Scores must agree with the skill lists -------------------------------


def test_coverage_that_disagrees_with_counts_is_rejected():
    with pytest.raises(ValidationError, match="coverage"):
        build(coverage=80.0)


def test_no_skills_means_no_coverage():
    empty_feedback = {**VALID["feedback"], "strengths": [], "gaps": []}
    result = build(coverage=None, matched=[], not_evidenced=[], feedback=empty_feedback)
    assert result.coverage is None

    with pytest.raises(ValidationError, match="coverage"):
        build(coverage=0.0, matched=[], not_evidenced=[], feedback=empty_feedback)


def test_skill_in_both_lists_is_rejected():
    duplicate = {"id": "python", "name": "Python", "job_evidence": "Python"}
    with pytest.raises(ValidationError, match="python"):
        build(not_evidenced=VALID["not_evidenced"] + [duplicate], coverage=60.0)


def test_strength_must_be_a_matched_skill():
    bad = {**VALID["feedback"], "strengths": [{"skill_id": "docker", "text": "Docker!"}]}
    with pytest.raises(ValidationError, match="docker"):
        build(feedback=bad)


def test_gap_must_be_a_not_evidenced_skill():
    bad = {**VALID["feedback"], "gaps": [{"skill_id": "python", "text": "Python?"}]}
    with pytest.raises(ValidationError, match="python"):
        build(feedback=bad)


# --- Feedback size limits (design section 6) ------------------------------

ITEM = {"skill_id": "python", "text": "Text."}


@pytest.mark.parametrize(
    "changes",
    [
        {"summary": "x" * 601},
        {"summary": ""},
        {"strengths": [ITEM] * 6},
        {"gaps": [ITEM] * 9},
        {"recommendations": ["Do this."] * 6},
        {"recommendations": ["x" * 301]},
        {"strengths": [{"skill_id": "python", "text": "x" * 301}]},
    ],
    ids=[
        "summary-601", "summary-empty", "strengths-6", "gaps-9",
        "recommendations-6", "recommendation-301", "item-text-301",
    ],
)
def test_feedback_limits_are_enforced(changes):
    with pytest.raises(ValidationError):
        feedback(**changes)


def test_feedback_at_the_limits_is_accepted():
    feedback(
        summary="x" * 600,
        strengths=[ITEM] * 5,
        gaps=[ITEM] * 8,
        recommendations=["x" * 300] * 5,
    )
