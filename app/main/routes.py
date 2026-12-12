from flask import render_template

from app.main import bp
from app.main.forms import AnalyzeForm
from app.services.pdf_parser import PdfError, extract_text
from app.services.similarity import text_similarity
from app.services.skill_matcher import compare_skills, load_taxonomy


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
    pdf_bytes = form.cv_file.data.read()
    try:
        cv_text = extract_text(pdf_bytes)
    except PdfError as exc:
        # Every PdfError carries a message that is safe to show to the user.
        form.cv_file.errors.append(str(exc))
        return render_template("index.html", form=form), 422

    job_text = form.job_description.data
    comparison = compare_skills(job_text, cv_text)
    similarity = text_similarity(cv_text, job_text)

    taxonomy = load_taxonomy()
    return render_template(
        "results.html",
        job_title=form.job_title.data,
        comparison=comparison,
        similarity=similarity,
        skill_names={skill.id: skill.name for skill in taxonomy.skills},
        taxonomy_version=taxonomy.version,
    )
