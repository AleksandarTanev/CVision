"""Friendly error pages.

Users never see exception details or stack traces. Unexpected errors are logged
with the request method and path only, never the CV or job text.
"""

from flask import current_app, render_template
from werkzeug.exceptions import HTTPException, InternalServerError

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


def _render_error(code, fallback_title):
    title, message = MESSAGES.get(code, (fallback_title, fallback_title + "."))
    return render_template("error.html", code=code, title=title, message=message), code


def handle_http_error(error):
    # Codes below 400 (e.g. redirects) are not errors: let Flask handle them.
    if error.code is None or error.code < 400:
        return error
    return _render_error(error.code, error.name)


def handle_unexpected_error(error):
    # Log the full traceback for us; show only a generic page to the user.
    current_app.logger.exception("Unhandled exception")
    return _render_error(500, InternalServerError.name)


def register_error_handlers(app):
    # HTTPException covers 400 (including Flask-WTF's CSRFError), 404, 405, 413
    # and any other HTTP error. Flask picks the most specific handler, so
    # Exception only catches errors that are not HTTP errors.
    app.register_error_handler(HTTPException, handle_http_error)
    app.register_error_handler(Exception, handle_unexpected_error)
