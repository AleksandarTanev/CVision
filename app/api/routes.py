from flask import jsonify
from flask_wtf.csrf import generate_csrf

from app.api import bp


@bp.get("/csrf")
def csrf_token():
    # The token is tied to the session cookie set in this response, so API
    # clients must keep that cookie (curl: a cookie jar) and send the token
    # back in the X-CSRFToken header on POST and DELETE requests.
    return jsonify(csrf_token=generate_csrf())
