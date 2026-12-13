from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import BooleanField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

TITLE_MAX = 120
DESCRIPTION_MIN = 50
DESCRIPTION_MAX = 20_000


def strip(value):
    """Remove surrounding whitespace, so "   " counts as empty."""
    return value.strip() if value else value


# The validators live here, outside the form, so the HTML form and the JSON
# API form (app/api/forms.py) share the same rules and messages.
# FileAllowed only checks the file name. The PDF parser checks the real
# content (signature, size, pages), because a name is easy to fake.
CV_VALIDATORS = [
    FileRequired("Please upload your CV as a PDF."),
    FileAllowed(["pdf"], "Only PDF files are accepted."),
]
TITLE_VALIDATORS = [
    Optional(),
    Length(max=TITLE_MAX, message=f"The job title must be at most {TITLE_MAX} characters."),
]
DESCRIPTION_VALIDATORS = [
    DataRequired("Please paste the job description."),
    Length(
        min=DESCRIPTION_MIN,
        max=DESCRIPTION_MAX,
        message=(
            f"The job description must be between {DESCRIPTION_MIN} "
            f"and {DESCRIPTION_MAX:,} characters."
        ),
    ),
]


class AnalyzeForm(FlaskForm):
    cv_file = FileField("Your CV (PDF)", validators=CV_VALIDATORS)
    job_title = StringField(
        "Job title (optional)", validators=TITLE_VALIDATORS, filters=[strip]
    )
    job_description = TextAreaField(
        "Job description", validators=DESCRIPTION_VALIDATORS, filters=[strip]
    )
    # Unticked by default: nothing is stored unless the user asks for it.
    save = BooleanField("Save this report to my history")
    submit = SubmitField("Analyze CV")
