import uuid

import click
from flask import abort, flash, redirect, render_template, request, url_for

from app.jobs import bp
from app.jobs.forms import DeleteAllJobsForm, FetchJobsForm, MatchCvForm
from app.services.job_sources.devbg import is_valid_category
from app.services.jobs import (
    LOCATION_LABELS,
    MATCH_LIMIT,
    WORK_MODES,
    count_jobs,
    delete_all_jobs,
    delete_job,
    fetch_jobs,
    job_locations,
    list_jobs,
    rank_jobs,
)
from app.services.pdf_parser import PdfError, extract_text

KEYWORDS_MAX = 100


def summary_message(summary) -> str:
    noun = "job" if summary.new == 1 else "jobs"
    return f"Found {summary.new} new {noun} ({summary.known} already known)."


def _jobs(count: int) -> str:
    return f"{count} job" if count == 1 else f"{count} jobs"


def current_filters() -> dict:
    """The filters from the query string. Unknown values are ignored, not errors."""
    locations = job_locations()
    location = request.args.get("location", "")
    work_mode = request.args.get("work_mode", "")
    return {
        "keywords": request.args.get("keywords", "").strip()[:KEYWORDS_MAX],
        "location": location if location in locations else "",
        "work_mode": work_mode if work_mode in WORK_MODES else "",
    }


def render_index(fetch_form=None, match_form=None, status=200):
    filters = current_filters()
    page = request.args.get("page", 1, type=int)
    return render_template(
        "jobs.html",
        pagination=list_jobs(page, **filters),
        filters=filters,
        # Only the filters that are set, so page links stay short.
        active_filters={name: value for name, value in filters.items() if value},
        locations=job_locations(),
        location_labels=LOCATION_LABELS,
        work_modes=WORK_MODES,
        total_jobs=count_jobs(),
        fetch_form=fetch_form or FetchJobsForm(),
        match_form=match_form or MatchCvForm(),
        match_limit=MATCH_LIMIT,
    ), status


@bp.get("")
def index():
    return render_index()


@bp.post("/fetch")
def fetch():
    form = FetchJobsForm()
    if not form.validate_on_submit():
        return render_index(fetch_form=form, status=422)
    summary = fetch_jobs(form.category.data)
    flash(summary_message(summary))
    if summary.stopped_reason:
        flash(summary.stopped_reason, "warning")
    return redirect(url_for("jobs.index"), code=303)


@bp.post("/match")
def match():
    form = MatchCvForm()
    if not form.validate_on_submit():
        return render_index(match_form=form, status=422)
    # The CV is read once, in memory: never written to disk, stored or logged.
    try:
        cv_text = extract_text(form.cv.data.read())
    except PdfError as exc:
        form.cv.errors.append(str(exc))
        return render_index(match_form=form, status=422)

    filters = current_filters()
    return render_template(
        "jobs_match.html",
        ranked=rank_jobs(cv_text, **filters),
        active_filters={name: value for name, value in filters.items() if value},
        match_limit=MATCH_LIMIT,
    )


@bp.post("/<uuid:job_id>/delete")
def delete(job_id: uuid.UUID):
    if not delete_job(job_id):
        abort(404)
    flash("Job deleted.")
    return redirect(url_for("jobs.index"), code=303)


@bp.route("/delete-all", methods=["GET", "POST"])
def delete_all():
    form = DeleteAllJobsForm()
    if form.validate_on_submit():
        flash(f"Deleted {_jobs(delete_all_jobs())}.")
        return redirect(url_for("jobs.index"), code=303)
    status = 422 if request.method == "POST" else 200
    return render_template("jobs_delete_all.html", form=form, count=count_jobs()), status


@bp.cli.command("fetch-jobs")
@click.option(
    "--category",
    default="python",
    show_default=True,
    help='A dev.bg job category, as in its URL, e.g. "python" or "java".',
)
def fetch_jobs_command(category):
    """Fetch new job ads from dev.bg (politely: robots.txt, 2 s between requests)."""
    if not is_valid_category(category):
        raise click.BadParameter("use lowercase letters, digits and hyphens", param_hint="--category")
    summary = fetch_jobs(category)
    click.echo(summary_message(summary))
    if summary.stopped_reason:
        click.echo(summary.stopped_reason)
