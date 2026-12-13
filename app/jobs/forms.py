from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import BooleanField, StringField, SubmitField
from wtforms.validators import DataRequired, ValidationError

from app.main.forms import CV_VALIDATORS
from app.services.job_sources.devbg import is_valid_category


def valid_category(form, field):
    if not is_valid_category(field.data or ""):
        raise ValidationError(
            'Use the category as in the dev.bg address: lowercase letters, digits and hyphens, e.g. "python".'
        )


def strip(value):
    return value.strip() if value else value


class FetchJobsForm(FlaskForm):
    category = StringField(
        "dev.bg category",
        default="python",
        validators=[DataRequired("Enter a dev.bg category."), valid_category],
        filters=[strip],
    )
    submit = SubmitField("Search dev.bg")


class DeleteAllJobsForm(FlaskForm):
    confirm = BooleanField(
        "I understand that this deletes all stored jobs.",
        validators=[DataRequired("Tick the box to confirm.")],
    )
    submit = SubmitField("Delete all jobs")


class MatchCvForm(FlaskForm):
    # Same rules as the Analyze page. The CV is read in memory and never stored.
    cv = FileField("Your CV (PDF)", validators=CV_VALIDATORS)
    submit = SubmitField("Match my CV")
