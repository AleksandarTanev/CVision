"""The analysis result, as validated data (design sections 6 and 8).

These Pydantic models are the one shape a finished analysis takes. The HTML page,
the JSON API and saved reports all use them, so scores can never differ between
them. Unknown fields are rejected, and the result checks that its scores agree
with its skill lists.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

NonEmpty = Annotated[str, StringConstraints(min_length=1)]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=300)]
Score = Annotated[float, Field(ge=0, le=100)]


class Strict(BaseModel):
    """Base for all models: reject fields we don't know about."""

    model_config = ConfigDict(extra="forbid")


class MatchedSkill(Strict):
    id: NonEmpty
    name: NonEmpty
    job_evidence: str
    cv_evidence: str


class NotEvidencedSkill(Strict):
    id: NonEmpty
    name: NonEmpty
    job_evidence: str


class FeedbackItem(Strict):
    skill_id: NonEmpty
    text: ShortText


class Feedback(Strict):
    summary: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    strengths: list[FeedbackItem] = Field(default_factory=list, max_length=5)
    gaps: list[FeedbackItem] = Field(default_factory=list, max_length=8)
    recommendations: list[ShortText] = Field(default_factory=list, max_length=5)


class AnalysisResult(Strict):
    schema_version: Literal[1] = 1
    taxonomy_version: NonEmpty
    id: UUID | None = None  # set only for saved reports (step 7)
    job_title: str | None = None
    coverage: Score | None
    similarity: Score | None
    matched: list[MatchedSkill]
    not_evidenced: list[NotEvidencedSkill]
    feedback: Feedback
    mode: Literal["rules", "ai"]
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def scores_agree_with_skill_lists(self):
        matched_ids = [skill.id for skill in self.matched]
        missing_ids = [skill.id for skill in self.not_evidenced]

        both = set(matched_ids) & set(missing_ids)
        if both or len(set(matched_ids)) != len(matched_ids) or len(set(missing_ids)) != len(missing_ids):
            raise ValueError(f"Each skill may appear only once; repeated: {sorted(both)}")

        job_count = len(matched_ids) + len(missing_ids)
        expected = round(100 * len(matched_ids) / job_count, 1) if job_count else None
        if self.coverage != expected:
            raise ValueError(f"coverage {self.coverage} does not match the skill lists ({expected})")

        for item in self.feedback.strengths:
            if item.skill_id not in matched_ids:
                raise ValueError(f"Strength {item.skill_id!r} is not a matched skill")
        for item in self.feedback.gaps:
            if item.skill_id not in missing_ids:
                raise ValueError(f"Gap {item.skill_id!r} is not a not-evidenced skill")

        return self
