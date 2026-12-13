"""Error responses: friendly pages for the site, JSON for the API.

Users never see exception details or stack traces. Unexpected errors are logged
with the request method and path only, never the CV or job text.
"""

from flask import current_app, jsonify, render_template, request
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

MESSAGES = {
    400: (
        "Bad request",
        "The form could not be submitted. Your session may have expired. "
        "Reload the page and try again.",
    ),
    404: ("Page not found", "The page you are looking for does not exist."),
    405: ("Method not allowed", "This page cannot be opened that way."),
    413: ("Upload too large", "The upload is too large. Upload a PDF of up to 5 MiB."),
    500: ("Something went wrong", "Something went wrong on our side. Please try again."),
}

# Machine-readable codes for API errors. Clients branch on these, not on messages.
API_CODES = {
    400: "BAD_REQUEST",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    413: "PAYLOAD_TOO_LARGE",
    500: "INTERNAL_ERROR",
}

API_MESSAGES = {
    400: "The request is malformed.",
    404: "The resource does not exist.",
    405: "This method is not allowed for this URL.",
    413: "The upload is too large. Upload a PDF of up to 5 MiB.",
    500: "Something went wrong on our side. Please try again.",
}


def json_error(status, code, message, fields=None):
    """An API error response: {"error": {"code": ..., "message": ...}}.

    `fields` (optional) maps form field names to their error messages.
    """
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    return jsonify(error=error), status


def _is_api_request():
    # Checked on the path, not request.blueprint: for unknown URLs (404) and
    # wrong methods (405) routing fails before any blueprint is chosen.
    return request.path.startswith("/api/")


def _render_error(code, fallback_title):
    title, message = MESSAGES.get(code, (fallback_title, f"{fallback_title}."))
    return render_template("error.html", code=code, title=title, message=message), code


def handle_http_error(error):
    # Codes below 400 (e.g. redirects) are not errors: let Flask handle them.
    if error.code is None or error.code < 400:
        return error
    if _is_api_request():
        if isinstance(error, CSRFError):
            return json_error(
                400,
                "CSRF_FAILED",
                "The CSRF token is missing or invalid. Get one from GET /api/v1/csrf "
                "and send it in the X-CSRFToken header.",
            )
        code = API_CODES.get(error.code, error.name.upper().replace(" ", "_"))
        return json_error(error.code, code, API_MESSAGES.get(error.code, f"{error.name}."))
    return _render_error(error.code, error.name)


def handle_unexpected_error(error):
    # Log the full traceback for us; show only a generic message to the user.
    current_app.logger.exception("Unhandled exception")
    if _is_api_request():
        return json_error(500, API_CODES[500], API_MESSAGES[500])
    return _render_error(500, "Internal Server Error")


def register_error_handlers(app):
    # HTTPException covers 400 (including Flask-WTF's CSRFError), 404, 405, 413
    # and any other HTTP error. Flask picks the most specific handler, so
    # Exception only catches errors that are not HTTP errors.
    app.register_error_handler(HTTPException, handle_http_error)
    app.register_error_handler(Exception, handle_unexpected_error)
