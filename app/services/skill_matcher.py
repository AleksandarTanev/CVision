"""Find known skills in text and compare a job description with a CV.

Like the PDF parser, this module knows nothing about Flask: it takes strings and
returns plain Python objects.

A match only means the skill is *mentioned*. It says nothing about proficiency,
and a missing mention does not prove the person lacks the skill.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

TAXONOMY_PATH = Path(__file__).resolve().parent.parent / "data" / "skills.json"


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


def normalize(text: str) -> str:
    """Prepare text for matching: NFKC, casefold, collapse whitespace."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(text.split())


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
    pattern = re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)")
    return pattern, alias_to_id


def find_skills(text: str) -> set[str]:
    """Return the IDs of all known skills mentioned in the text."""
    pattern, alias_to_id = _matcher()
    return {alias_to_id[match.group()] for match in pattern.finditer(normalize(text))}


def _sorted_by_name(skill_ids: set[str]) -> list[str]:
    names = {skill.id: skill.name for skill in load_taxonomy().skills}
    return sorted(skill_ids, key=lambda skill_id: (names[skill_id].casefold(), skill_id))


def compare_skills(job_text: str, cv_text: str) -> SkillComparison:
    """Compare the skills a job mentions with the skills a CV mentions."""
    job_skills = find_skills(job_text)
    cv_skills = find_skills(cv_text)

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
    )
