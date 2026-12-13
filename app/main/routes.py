from flask import redirect, render_template, url_for

from app.main import bp
from app.main.forms import AnalyzeForm
from app.services.analysis import analyze as run_analysis
from app.services.pdf_parser import PdfError
from app.services.reports import save_report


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

    if form.save.data:
        saved = save_report(result)
        # 303 See Other: the browser follows with a GET, so a refresh on the
        # report page won't submit the form (and save) a second time.
        return redirect(url_for("history.detail", report_id=saved.id), code=303)

    return render_template("results.html", result=result)
