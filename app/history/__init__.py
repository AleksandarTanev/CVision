from flask import Blueprint

bp = Blueprint("history", __name__, url_prefix="/history")

from . import routes  # noqa: E402, F401  (import after bp exists, registers the routes)
