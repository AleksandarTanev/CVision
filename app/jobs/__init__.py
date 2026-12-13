from flask import Blueprint

# cli_group=None: the blueprint's commands are top-level, e.g. `flask fetch-jobs`.
bp = Blueprint("jobs", __name__, url_prefix="/jobs", cli_group=None)

from . import routes  # noqa: E402, F401  (import after bp exists, registers the routes)
