"""Flask extensions, created here and attached to the app in create_app()."""

from flask_wtf.csrf import CSRFProtect

# Checks a CSRF token on every POST, PUT, PATCH and DELETE request in the app.
csrf = CSRFProtect()
