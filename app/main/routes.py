from flask import render_template

from app.main import bp
from app.main.forms import AnalyzeForm
from app.services.analysis import analyze as run_analysis
from app.services.pdf_parser import PdfError


@bp.route("/")
def index():
    return render_template("index.html", form=AnalyzeForm())


@bp.post("/analyze")
def analyze():
    form = AnalyzeForm()
    if not form.validate_on_submit():
        # 422 Unprocessable Content: the request arrived fine, but the input is invalid.
        return render_template("index.html", form=form), 422

    # The CV stays in memory: it is never written to disk, stored or logged.
    try:
        result = run_analysis(
            form.cv_file.data.read(),
            form.job_description.data,
            job_title=form.job_title.data,
        )
    except PdfError as exc:
        # Every PdfError carries a message that is safe to show to the user.
        form.cv_file.errors.append(str(exc))
        return render_template("index.html", form=form), 422

    return render_template("results.html", result=result)
