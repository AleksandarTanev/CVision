"""Feedback on a CV: strengths, gaps, recommendations and a summary.

FeedbackProvider is the interface. RuleBasedProvider is the deterministic
implementation that always works without any external service; step 9 adds an
optional AI provider behind the same interface.

The rules only describe what the texts *mention*. They never invent experience
and never change the scores or skill lists.
"""

from collections.abc import Sequence
from typing import Protocol

from app.schemas import Feedback, FeedbackItem, MatchedSkill, NotEvidencedSkill

MAX_STRENGTHS = 5
MAX_GAPS = 8


class FeedbackProvider(Protocol):
    def generate(
        self,
        matched: Sequence[MatchedSkill],
        not_evidenced: Sequence[NotEvidencedSkill],
        coverage: float | None,
    ) -> Feedback: ...


def _skills(count: int) -> str:
    return "skill" if count == 1 else "skills"


class RuleBasedProvider:
    def generate(
        self,
        matched: Sequence[MatchedSkill],
        not_evidenced: Sequence[NotEvidencedSkill],
        coverage: float | None,
    ) -> Feedback:
        return Feedback(
            summary=self._summary(len(matched), len(not_evidenced), coverage),
            strengths=[
                FeedbackItem(skill_id=skill.id, text=f"Your CV mentions {skill.name}, which the job asks for.")
                for skill in matched[:MAX_STRENGTHS]
            ],
            gaps=[
                FeedbackItem(
                    skill_id=skill.id,
                    text=(
                        f"The job mentions {skill.name}, but your CV does not. "
                        "If you have this skill, add a concrete example."
                    ),
                )
                for skill in not_evidenced[:MAX_GAPS]
            ],
            recommendations=self._recommendations(bool(matched), bool(not_evidenced)),
        )

    @staticmethod
    def _summary(matched_count: int, missing_count: int, coverage: float | None) -> str:
        job_count = matched_count + missing_count
        if job_count == 0:
            return (
                "No recognized skills were found in the job description, "
                "so skill coverage could not be calculated."
            )
        if missing_count == 0:
            which = "the 1 recognized skill" if job_count == 1 else f"all {job_count} recognized skills"
            return f"Your CV mentions {which} in this job description ({coverage}% coverage)."
        verb = "is" if missing_count == 1 else "are"
        return (
            f"Your CV mentions {matched_count} of the {job_count} recognized {_skills(job_count)} "
            f"in this job description ({coverage}% coverage). "
            f"{missing_count} {_skills(missing_count)} {verb} not evidenced."
        )

    @staticmethod
    def _recommendations(has_matched: bool, has_missing: bool) -> list[str]:
        recommendations = []
        if has_missing:
            recommendations.append(
                "If you have any of the not-evidenced skills, add truthful evidence: "
                "a project, task or result where you used them."
            )
            recommendations.append(
                "For skills you don't have yet, consider learning them through a small project "
                "or course, or mention related experience honestly."
            )
        if has_matched:
            recommendations.append(
                "For the skills your CV already mentions, show how you used them: "
                "the project, your role and the result."
            )
        if not has_matched and not has_missing:
            recommendations.append(
                "Paste a more detailed job description that lists the tools and "
                "technologies the role needs."
            )
        recommendations.append(
            "Use the job description's own wording for skills you really have, "
            "so readers can find them quickly."
        )
        return recommendations
