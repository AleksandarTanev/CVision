from flask import Blueprint

# The JSON API. Version 1 lives under /api/v1, so a future v2 can sit next to it.
bp = Blueprint("api", __name__, url_prefix="/api/v1")

from . import routes  # noqa: E402, F401  (import after bp exists, registers the routes)
