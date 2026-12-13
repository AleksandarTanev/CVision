import uuid

import click
from flask import abort, current_app, flash, redirect, render_template, request, url_for

from app.history import bp
from app.history.forms import DeleteAllForm
from app.services.reports import (
    count_reports,
    delete_all,
    delete_report,
    get_report,
    list_reports,
    purge_expired,
)


def _reports(count: int) -> str:
    return f"{count} report" if count == 1 else f"{count} reports"


@bp.get("")
def index():
    page = request.args.get("page", 1, type=int)
    return render_template("history.html", pagination=list_reports(page))


@bp.get("/<uuid:report_id>")
def detail(report_id: uuid.UUID):
    # The uuid: converter already answers 404 for ids that aren't UUIDs.
    report = get_report(report_id)
    if report is None:
        abort(404)
    return render_template("results.html", result=report.to_result(), saved_at=report.created_at)


@bp.post("/<uuid:report_id>/delete")
def delete(report_id: uuid.UUID):
    if not delete_report(report_id):
        abort(404)
    flash("Report deleted.")
    # 303: the browser follows with a GET, so a refresh won't repeat the POST.
    return redirect(url_for("history.index"), code=303)


@bp.route("/delete-all", methods=["GET", "POST"])
def delete_all_reports():
    form = DeleteAllForm()
    if form.validate_on_submit():
        deleted = delete_all()
        flash(f"Deleted {_reports(deleted)}.")
        return redirect(url_for("history.index"), code=303)
    # GET shows the confirmation page; a POST without the tick box comes back with 422.
    status = 422 if request.method == "POST" else 200
    return render_template("delete_all.html", form=form, count=count_reports()), status


@bp.cli.command("purge-expired")
@click.option(
    "--days",
    type=click.IntRange(min=0),
    default=None,
    help="Delete reports older than this many days. Defaults to REPORT_RETENTION_DAYS.",
)
def purge_expired_command(days):
    """Delete saved reports older than the retention period."""
    if days is None:
        days = current_app.config["REPORT_RETENTION_DAYS"]
    if days == 0:
        click.echo("Retention is off; nothing deleted. Set REPORT_RETENTION_DAYS or pass --days.")
        return
    deleted = purge_expired(days)
    click.echo(f"Deleted {_reports(deleted)} older than {days} days.")
