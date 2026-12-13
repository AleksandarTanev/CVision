from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import StringField

from app.main.forms import CV_VALIDATORS, DESCRIPTION_VALIDATORS, TITLE_VALIDATORS, strip


class ApiAnalyzeForm(FlaskForm):
    """The API's analyze input: same rules as the HTML form, API field names."""

    class Meta:
        # The form doesn't look for a token field: CSRFProtect already checked
        # the X-CSRFToken header before the view ran.
        csrf = False

    cv = FileField(validators=CV_VALIDATORS)
    job_title = StringField(validators=TITLE_VALIDATORS, filters=[strip])
    job_description = StringField(validators=DESCRIPTION_VALIDATORS, filters=[strip])
