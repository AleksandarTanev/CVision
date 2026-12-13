from flask import jsonify, request
from flask_wtf.csrf import generate_csrf
from werkzeug.datastructures import CombinedMultiDict

from app.api import bp
from app.api.forms import ApiAnalyzeForm
from app.errors import json_error
from app.services.analysis import analyze as run_analysis
from app.services.pdf_parser import PdfError, PdfTooLargeError
from app.services.reports import save_report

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
    location = f"{bp.url_prefix}/analyses/{saved.id}"
    return jsonify(saved.model_dump(mode="json")), 201, {"Location": location}
