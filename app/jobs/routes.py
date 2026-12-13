import click

from app.jobs import bp
from app.services.job_sources.devbg import is_valid_category
from app.services.jobs import fetch_jobs


def summary_message(summary) -> str:
    noun = "job" if summary.new == 1 else "jobs"
    return f"Found {summary.new} new {noun} ({summary.known} already known)."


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
