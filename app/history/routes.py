import uuid

from flask import abort, render_template, request

from app.history import bp
from app.services.reports import get_report, list_reports


@bp.get("")
def index():
    page = request.args.get("page", 1, type=int)
    return render_template("history.html", pagination=list_reports(page))


@bp.get("/<uuid:report_id>")
def detail(report_id: uuid.UUID):
    # The uuid: converter already answers 404 for ids that aren't UUIDs.
    report = get_report(report_id)
    if report is None:
        abort(404)
    return render_template("results.html", result=report.to_result(), saved_at=report.created_at)
