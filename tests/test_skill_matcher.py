import pytest

from app.services.skill_matcher import (
    EXCERPT_CONTEXT,
    compare_skills,
    find_skills,
    load_taxonomy,
)

# --- Finding skills in one text -------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("PYTHON and flask", {"python", "flask"}),
        ("C++, C#, .NET and Node.js", {"cpp", "csharp", "dotnet", "nodejs"}),
        ("Built services in Golang", {"go"}),
        ("Deployed with Docker and k8s", {"docker", "kubernetes"}),
    ],
)
def test_finds_skills(text, expected):
    assert find_skills(text) == expected


@pytest.mark.parametrize(
    "text, expected, not_expected",
    [
        # Word boundaries: a skill must not match inside a longer word.
        ("JavaScript developer", "javascript", "java"),
        ("PostgreSQL database", "postgresql", "sql"),
        ("MySQL database", "mysql", "sql"),
        ("ASP.NET Core APIs", "aspnet", "dotnet"),
        # Longest alias first: the longer skill claims the text.
        ("Microsoft SQL Server", "mssql", "sql"),
        ("CI with GitHub Actions", "github_actions", "github"),
        ("Written in Visual Studio Code", "vscode", "visual_studio"),
    ],
)
def test_longer_skill_wins_over_shorter_one(text, expected, not_expected):
    found = find_skills(text)
    assert expected in found
    assert not_expected not in found


def test_skill_inside_ordinary_word_is_not_matched():
    assert find_skills("A pythonic, gitops-free approach") == set()


def test_sql_is_matched_when_written_explicitly():
    assert find_skills("SQL and PostgreSQL") == {"sql", "postgresql"}


def test_several_aliases_of_one_skill_count_once():
    assert find_skills("Postgres, PostgreSQL and postgres again") == {"postgresql"}


def test_text_is_normalized_before_matching():
    # Full-width letters (NFKC) and extra whitespace inside an alias.
    assert find_skills("Ｐｙｔｈｏｎ and Node   js") == {"python", "nodejs"}


def test_text_without_skills_finds_nothing():
    assert find_skills("We need a friendly and reliable person.") == set()


# --- Comparing a job with a CV --------------------------------------------

JOB = "We need Python, Flask, SQL and Docker experience."
CV = "Jane Example. Python developer using Flask and SQL."


def test_coverage_example_from_design_document():
    result = compare_skills(JOB, CV)
    assert result.coverage == 75.0
    assert result.not_evidenced == ["docker"]


def test_matched_and_not_evidenced_are_sorted_by_display_name():
    result = compare_skills(JOB, CV)
    # Display names: Flask, Python, SQL.
    assert result.matched == ["flask", "python", "sql"]


def test_extra_cv_skills_do_not_raise_coverage():
    cv_with_extras = CV + " Also React, Kubernetes and Terraform."
    assert compare_skills(JOB, cv_with_extras).coverage == 75.0


def test_coverage_is_rounded_to_one_decimal():
    result = compare_skills("Python, Flask and Docker", "Python only")
    assert result.coverage == 33.3


def test_full_and_zero_coverage():
    assert compare_skills("Python and SQL", "SQL, Python").coverage == 100.0
    assert compare_skills("Python and SQL", "Gardening").coverage == 0.0


def test_job_without_recognized_skills_has_no_coverage():
    result = compare_skills("We need a friendly person.", CV)
    assert result.coverage is None
    assert result.matched == []
    assert result.not_evidenced == []


# --- Evidence excerpts ----------------------------------------------------

FILLER = "alpha beta gamma delta " * 10


def test_excerpt_keeps_original_spelling():
    result = compare_skills("We use PostgreSQL daily.", "Postgres expert")
    assert result.job_evidence["postgresql"] == "We use PostgreSQL daily."
    assert result.cv_evidence["postgresql"] == "Postgres expert"


def test_short_text_is_returned_whole():
    excerpt = compare_skills("Docker is a must.", "").job_evidence["docker"]
    assert excerpt == "Docker is a must."
    assert "…" not in excerpt


def test_long_text_is_cut_around_the_skill():
    job = FILLER + "Docker " + FILLER
    excerpt = compare_skills(job, "").job_evidence["docker"]
    assert "Docker" in excerpt
    assert excerpt.startswith("…")
    assert excerpt.endswith("…")
    assert len(excerpt) <= len("Docker") + 2 * EXCERPT_CONTEXT + 2


def test_excerpt_is_cut_between_words():
    job = FILLER + "Docker " + FILLER
    excerpt = compare_skills(job, "").job_evidence["docker"]
    words = set(excerpt.strip("…").split())
    assert words <= {"alpha", "beta", "gamma", "delta", "Docker"}


def test_excerpt_comes_from_first_mention():
    job = "Python first. " + FILLER + "python second."
    excerpt = compare_skills(job, "").job_evidence["python"]
    assert "Python first" in excerpt
    assert "second" not in excerpt


def test_excerpt_collapses_whitespace():
    job = "Skills:\n\n  Python\n\tand SQL"
    assert compare_skills(job, "").job_evidence["python"] == "Skills: Python and SQL"


def test_evidence_covers_the_right_skills():
    cv_with_extras = CV + " Also React."
    result = compare_skills(JOB, cv_with_extras)
    # Every job skill has job evidence, matched or not.
    assert set(result.job_evidence) == {"python", "flask", "sql", "docker"}
    # Only matched skills have CV evidence: not Docker (missing), not React (not asked for).
    assert set(result.cv_evidence) == {"python", "flask", "sql"}


def test_no_evidence_when_job_has_no_skills():
    result = compare_skills("We need a friendly person.", CV)
    assert result.job_evidence == {}
    assert result.cv_evidence == {}


# --- The taxonomy file ----------------------------------------------------


def test_taxonomy_loads_with_enough_skills():
    taxonomy = load_taxonomy()
    assert taxonomy.version
    assert len(taxonomy.skills) >= 60
