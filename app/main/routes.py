from flask import render_template

from app.main import bp
from app.main.forms import AnalyzeForm


@bp.route("/")
def index():
    return render_template("index.html", form=AnalyzeForm())


@bp.post("/analyze")
def analyze():
    form = AnalyzeForm()
    if form.validate_on_submit():
        # Placeholder until step 5c runs the analysis and shows the results page.
        return "Form is valid. The analysis is added in step 5c."
    # 422 Unprocessable Content: the request arrived fine, but the input is invalid.
    return render_template("index.html", form=form), 422
