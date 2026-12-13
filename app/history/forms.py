from flask_wtf import FlaskForm
from wtforms import BooleanField, SubmitField
from wtforms.validators import DataRequired


class DeleteAllForm(FlaskForm):
    # Deleting everything can't be undone, so the user must tick a box first.
    confirm = BooleanField(
        "I understand that this permanently deletes all my saved reports.",
        validators=[DataRequired("Tick the box to confirm.")],
    )
    submit = SubmitField("Delete all reports")
