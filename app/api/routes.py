import uuid

from flask import jsonify, request, url_for
from flask_wtf.csrf import generate_csrf
from werkzeug.datastructures import CombinedMultiDict

from app.api import bp
from app.api.forms import ApiAnalyzeForm
from app.errors import json_error
from app.services.analysis import analyze as run_analysis
from app.services.pdf_parser import PdfError, PdfTooLargeError
from app.services.reports import delete_report, get_report, list_reports, save_report

BOOLEANS = {"true": True, "false": False}


@bp.get("/csrf")
def csrf_token():
    # The token is tied to the session cookie set in this response, so API
    # clients must keep that cookie (curl: a cookie jar) and send the token
    # back in the X-CSRFToken header on POST and DELETE requests.
    return jsonify(csrf_token=generate_csrf())


@bp.post("/analyze")
def analyze():
    # Strict on purpose: only "true" or "false". A typo like "ture" must not
    # quietly mean "don't save" (or, worse, "save").
    save_value = request.form.get("save", "false")
    if save_value not in BOOLEANS:
        return json_error(400, "BAD_REQUEST", 'The "save" field must be "true" or "false".')
    save = BOOLEANS[save_value]

    # Read multipart fields only. Without this, Flask-WTF would also accept a
    # JSON body, which can't carry the PDF file anyway.
    form = ApiAnalyzeForm(formdata=CombinedMultiDict([request.files, request.form]))
    if not form.validate():
        first_message = next(iter(form.errors.values()))[0]
        return json_error(422, "VALIDATION_ERROR", first_message, fields=form.errors)

    # The CV stays in memory: it is never written to disk, stored or logged.
    try:
        result = run_analysis(
            form.cv.data.read(), form.job_description.data, job_title=form.job_title.data
        )
    except PdfError as exc:
        status = 413 if isinstance(exc, PdfTooLargeError) else 422
        return json_error(status, exc.code, str(exc))

    if not save:
        return jsonify(result.model_dump(mode="json")), 200

    saved = save_report(result)
    # 201 Created, with the URL of the new report in the Location header.
    location = url_for("api.get_analysis", report_id=saved.id)
    return jsonify(saved.model_dump(mode="json")), 201, {"Location": location}


def _number(value):
    # Scores are stored as exact decimals; JSON has only floats.
    return None if value is None else float(value)


def _summary(report):
    """One history list item, built from the columns without parsing the JSON."""
    return {
        "id": str(report.id),
        "job_title": report.job_title,
        "coverage": _number(report.coverage),
        "similarity": _number(report.similarity),
        "mode": report.mode,
        "created_at": report.created_at.isoformat(),
    }


@bp.get("/analyses")
def list_analyses():
    # Strict: a positive whole number, or no page at all (= 1). The HTML page
    # is forgiving and falls back to 1; an API client should hear about typos.
    raw_page = request.args.get("page", "1")
    if not (raw_page.isascii() and raw_page.isdigit()) or int(raw_page) < 1:
        return json_error(400, "BAD_REQUEST", 'The "page" parameter must be a positive integer.')

    # A page past the last one aborts with 404, which becomes a JSON error.
    pagination = list_reports(int(raw_page))
    return jsonify(
        items=[_summary(report) for report in pagination.items],
        pagination={
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
            "pages": pagination.pages,
        },
    )


@bp.get("/analyses/<uuid:report_id>")
def get_analysis(report_id: uuid.UUID):
    report = get_report(report_id)
    if report is None:
        return json_error(404, "NOT_FOUND", "There is no saved report with this id.")
    return jsonify(report.to_result().model_dump(mode="json"))


@bp.delete("/analyses/<uuid:report_id>")
def delete_analysis(report_id: uuid.UUID):
    if not delete_report(report_id):
        return json_error(404, "NOT_FOUND", "There is no saved report with this id.")
    # 204 No Content: it worked, and there is nothing to send back.
    return "", 204
