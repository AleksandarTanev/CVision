from flask import Blueprint

# cli_group=None: the blueprint's commands are top-level, e.g. `flask purge-expired`.
bp = Blueprint("history", __name__, url_prefix="/history", cli_group=None)

from . import routes  # noqa: E402, F401  (import after bp exists, registers the routes)
