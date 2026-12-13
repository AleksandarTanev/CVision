from app.schemas import AnalysisResult, Feedback, MatchedSkill, NotEvidencedSkill
from app.services.feedback import FeedbackProvider, RuleBasedProvider


def matched(*names):
    return [
        MatchedSkill(id=name.lower(), name=name, job_evidence=f"{name} wanted", cv_evidence=f"Used {name}")
        for name in names
    ]


def missing(*names):
    return [NotEvidencedSkill(id=name.lower(), name=name, job_evidence=f"{name} wanted") for name in names]


def coverage(m, n):
    return round(100 * len(m) / (len(m) + len(n)), 1) if (m or n) else None


def generate(m, n):
    return RuleBasedProvider().generate(m, n, coverage(m, n))


# --- Strengths and gaps ---------------------------------------------------


def test_strengths_and_gaps_come_from_the_skill_lists():
    feedback = generate(matched("Flask", "Python", "SQL"), missing("Docker"))
    assert [item.skill_id for item in feedback.strengths] == ["flask", "python", "sql"]
    assert [item.skill_id for item in feedback.gaps] == ["docker"]
    assert "Python" in feedback.strengths[1].text
    assert "Docker" in feedback.gaps[0].text


def test_strengths_and_gaps_are_capped():
    many_matched = matched(*[f"Skill{n}" for n in range(7)])
    many_missing = missing(*[f"Gap{n}" for n in range(10)])
    feedback = generate(many_matched, many_missing)
    assert len(feedback.strengths) == 5
    assert len(feedback.gaps) == 8
    # The first ones in the (name-sorted) lists are kept.
    assert feedback.strengths[0].skill_id == "skill0"
    assert feedback.gaps[0].skill_id == "gap0"


# --- Summary --------------------------------------------------------------


def test_summary_gives_the_counts():
    feedback = generate(matched("Flask", "Python", "SQL"), missing("Docker"))
    assert "3 of the 4 recognized skills" in feedback.summary
    assert "75.0%" in feedback.summary


def test_summary_uses_singular_for_one_skill():
    feedback = generate(matched("Python"), [])
    assert "1 recognized skill " in feedback.summary or "the 1 recognized skill" in feedback.summary
    assert "skills" not in feedback.summary.split("(")[0]


def test_summary_when_every_skill_is_matched():
    feedback = generate(matched("Python", "SQL"), [])
    assert "all 2 recognized skills" in feedback.summary
    assert feedback.gaps == []


def test_no_recognized_skills_suggests_a_better_description():
    feedback = generate([], [])
    assert feedback.strengths == [] and feedback.gaps == []
    assert "No recognized skills" in feedback.summary
    assert any("more detailed job description" in text for text in feedback.recommendations)


# --- Recommendations ------------------------------------------------------


def test_recommendations_depend_on_the_situation():
    with_gaps = generate(matched("Python"), missing("Docker"))
    assert any("truthful" in text for text in with_gaps.recommendations)

    no_gaps = generate(matched("Python"), [])
    assert not any("learning" in text for text in no_gaps.recommendations)


def test_feedback_never_claims_experience():
    # The rules only point at mentions; they must not say the person *is* skilled.
    feedback = generate(matched("Python"), missing("Docker"))
    texts = [feedback.summary, *feedback.recommendations]
    texts += [item.text for item in feedback.strengths + feedback.gaps]
    for text in texts:
        assert "you are an expert" not in text.lower()
        assert "proficient" not in text.lower()


# --- Contract -------------------------------------------------------------


def test_output_is_valid_feedback_and_deterministic():
    m, n = matched("Flask", "Python", "SQL"), missing("Docker", "AWS")
    first, second = generate(m, n), generate(m, n)
    assert isinstance(first, Feedback)
    assert first == second


def test_feedback_fits_inside_an_analysis_result():
    m, n = matched(*[f"Skill{n}" for n in range(7)]), missing(*[f"Gap{n}" for n in range(10)])
    AnalysisResult(
        taxonomy_version="1.1",
        coverage=coverage(m, n),
        similarity=10.0,
        matched=m,
        not_evidenced=n,
        feedback=generate(m, n),
        mode="rules",
    )


def test_rule_based_provider_matches_the_interface():
    provider: FeedbackProvider = RuleBasedProvider()
    assert callable(provider.generate)
