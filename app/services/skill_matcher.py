"""Find known skills in text and compare a job description with a CV.

Like the PDF parser, this module knows nothing about Flask: it takes strings and
returns plain Python objects.

A match only means the skill is *mentioned*. It says nothing about proficiency,
and a missing mention does not prove the person lacks the skill.

Evidence excerpts are copied from the input text, so they may contain personal
data (names, emails, phone numbers). Redaction is added in step 6.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

TAXONOMY_PATH = Path(__file__).resolve().parent.parent / "data" / "skills.json"

# How many characters of text to show on each side of a skill mention.
EXCERPT_CONTEXT = 40


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    aliases: tuple[str, ...]
    category: str


@dataclass(frozen=True)
class Taxonomy:
    version: str
    skills: tuple[Skill, ...]


@dataclass(frozen=True)
class SkillComparison:
    matched: list[str]  # skill IDs in both texts, sorted by display name
    not_evidenced: list[str]  # skill IDs in the job but not the CV, same order
    coverage: float | None  # 0-100, one decimal; None if the job has no known skills
    job_evidence: dict[str, str]  # skill ID -> excerpt, for every job skill
    cv_evidence: dict[str, str]  # skill ID -> excerpt, for matched skills only


def _display_text(text: str) -> str:
    """NFKC and collapsed whitespace, but with the original upper/lower case kept."""
    text = unicodedata.normalize("NFKC", text)
    return " ".join(text.split())


def normalize(text: str) -> str:
    """Prepare text for comparing: NFKC, collapse whitespace, casefold."""
    return _display_text(text).casefold()


@lru_cache(maxsize=1)
def load_taxonomy() -> Taxonomy:
    """Read skills.json once and check it for mistakes."""
    data = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))

    skills = []
    seen_ids = set()
    seen_aliases = {}
    for entry in data["skills"]:
        skill_id = entry["id"]
        if skill_id in seen_ids:
            raise ValueError(f"Duplicate skill id in taxonomy: {skill_id}")
        seen_ids.add(skill_id)

        aliases = tuple(normalize(alias) for alias in entry["aliases"])
        if not aliases or "" in aliases:
            raise ValueError(f"Skill {skill_id} needs at least one non-empty alias")
        for alias in aliases:
            if alias in seen_aliases:
                raise ValueError(
                    f"Alias {alias!r} is used by both {seen_aliases[alias]} and {skill_id}"
                )
            seen_aliases[alias] = skill_id

        skills.append(Skill(skill_id, entry["name"], aliases, entry["category"]))

    return Taxonomy(version=data["taxonomy_version"], skills=tuple(skills))


@lru_cache(maxsize=1)
def _matcher() -> tuple[re.Pattern, dict[str, str]]:
    """Build one regex that matches any alias, plus a map from alias to skill ID."""
    alias_to_id = {
        alias: skill.id for skill in load_taxonomy().skills for alias in skill.aliases
    }
    # Longest alias first: the regex tries alternatives in order, so
    # "sql server" gets the chance to match before "sql" does.
    ordered = sorted(alias_to_id, key=lambda alias: (-len(alias), alias))
    alternatives = "|".join(re.escape(alias) for alias in ordered)
    # \b fails next to "+", "#" and ".", so use lookarounds instead:
    # no letter, digit or underscore directly before or after the alias.
    # IGNORECASE lets us search the display text, so match positions point
    # into text we can show to the user with its original case.
    pattern = re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.IGNORECASE)
    return pattern, alias_to_id


def _first_matches(display: str) -> dict[str, re.Match]:
    """Map each skill ID found in the display text to its first mention."""
    pattern, alias_to_id = _matcher()
    first = {}
    for match in pattern.finditer(display):
        skill_id = alias_to_id[match.group().casefold()]
        first.setdefault(skill_id, match)
    return first


def _excerpt(display: str, match: re.Match) -> str:
    """Return the mention with up to EXCERPT_CONTEXT characters on each side.

    Cuts are moved to the nearest space so no word is split, and "…" marks
    where text was left out.
    """
    start, end = match.span()
    left = max(0, start - EXCERPT_CONTEXT)
    right = min(len(display), end + EXCERPT_CONTEXT)

    prefix = suffix = ""
    if left > 0:
        prefix = "…"
        if display[left - 1] != " ":  # the cut is inside a word: skip to its end
            space = display.find(" ", left, start)
            if space != -1:
                left = space + 1
    if right < len(display):
        suffix = "…"
        if display[right] != " ":  # the cut is inside a word: go back to its start
            space = display.rfind(" ", end, right)
            if space != -1:
                right = space

    return prefix + display[left:right].strip() + suffix


def _evidence(display: str, matches: dict[str, re.Match], skill_ids: set[str]) -> dict[str, str]:
    return {skill_id: _excerpt(display, matches[skill_id]) for skill_id in skill_ids}


def find_skills(text: str) -> set[str]:
    """Return the IDs of all known skills mentioned in the text."""
    return set(_first_matches(_display_text(text)))


def _sorted_by_name(skill_ids: set[str]) -> list[str]:
    names = {skill.id: skill.name for skill in load_taxonomy().skills}
    return sorted(skill_ids, key=lambda skill_id: (names[skill_id].casefold(), skill_id))


def compare_skills(job_text: str, cv_text: str) -> SkillComparison:
    """Compare the skills a job mentions with the skills a CV mentions."""
    job_display = _display_text(job_text)
    cv_display = _display_text(cv_text)
    job_matches = _first_matches(job_display)
    cv_matches = _first_matches(cv_display)

    job_skills = set(job_matches)
    cv_skills = set(cv_matches)

    matched = job_skills & cv_skills
    not_evidenced = job_skills - cv_skills

    if job_skills:
        coverage = round(100 * len(matched) / len(job_skills), 1)
    else:
        coverage = None

    return SkillComparison(
        matched=_sorted_by_name(matched),
        not_evidenced=_sorted_by_name(not_evidenced),
        coverage=coverage,
        job_evidence=_evidence(job_display, job_matches, job_skills),
        cv_evidence=_evidence(cv_display, cv_matches, matched),
    )
