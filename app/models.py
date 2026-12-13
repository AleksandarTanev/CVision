"""Database models. CVision stores one thing: saved analysis reports.

Only the validated, redacted AnalysisResult is stored, never the PDF, the full
CV text, the full job description or the uploaded file name.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, DateTime, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.extensions import db
from app.schemas import AnalysisResult


class UTCDateTime(TypeDecorator):
    """A datetime column that always holds UTC.

    SQLite can't store a time zone, so values are converted to UTC and stored
    without one, then marked as UTC again when read back.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Store timezone-aware datetimes only")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)


def _decimal(score: float | None) -> Decimal | None:
    # str() first, so 75.0 becomes Decimal("75.0") and not a long binary fraction.
    return None if score is None else Decimal(str(score))


class Analysis(db.Model):
    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint("coverage IS NULL OR (coverage >= 0 AND coverage <= 100)", name="coverage_range"),
        CheckConstraint("similarity IS NULL OR (similarity >= 0 AND similarity <= 100)", name="similarity_range"),
        CheckConstraint("mode IN ('rules', 'ai')", name="mode_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_title: Mapped[str | None] = mapped_column(String(120))
    result_json: Mapped[dict] = mapped_column(JSON)
    # The scores are copied out of result_json into columns, so the history
    # list can show and sort them without loading every report.
    coverage: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    similarity: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    mode: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, index=True)

    @classmethod
    def from_result(cls, result: AnalysisResult) -> "Analysis":
        """Build a new row from a result. The row's id is also written into the result."""
        report_id = uuid.uuid4()
        stored = result.model_copy(update={"id": report_id})
        return cls(
            id=report_id,
            job_title=result.job_title,
            result_json=stored.model_dump(mode="json"),
            coverage=_decimal(result.coverage),
            similarity=_decimal(result.similarity),
            mode=result.mode,
        )

    def to_result(self) -> AnalysisResult:
        """Read the stored result back, checking it again on the way out."""
        return AnalysisResult.model_validate(self.result_json)
