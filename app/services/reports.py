"""Saved reports: store, find and list them.

The HTML history pages use these functions now, and the JSON API (step 8) will
reuse them, so both always see the same data.
"""

import uuid

from flask_sqlalchemy.pagination import Pagination
from sqlalchemy import select

from app.extensions import db
from app.models import Analysis
from app.schemas import AnalysisResult

PAGE_SIZE = 20


def save_report(result: AnalysisResult) -> AnalysisResult:
    """Store a result and return it with its new id."""
    row = Analysis.from_result(result)
    db.session.add(row)
    db.session.commit()
    return row.to_result()


def get_report(report_id: uuid.UUID) -> Analysis | None:
    """Return the saved report row, or None if there is no such report."""
    return db.session.get(Analysis, report_id)


def list_reports(page: int) -> Pagination:
    """One page of saved reports, newest first.

    A page number below 1, or past the last page, aborts with 404
    (an empty history still has a valid page 1).
    """
    query = select(Analysis).order_by(Analysis.created_at.desc())
    return db.paginate(query, page=page, per_page=PAGE_SIZE, error_out=True)
