"""Job ads: fetch them from a source, store them, list, filter and delete them.

Like services/reports.py, this module is shared by the Jobs page and the
`flask fetch-jobs` command.
"""

import uuid
from dataclasses import dataclass

from flask import current_app
from flask_sqlalchemy.pagination import Pagination
from sqlalchemy import delete, func, or_, select

from app.extensions import db
from app.models import JobPosting
from app.services.analysis import score_text
from app.services.job_sources.base import JobSource
from app.services.job_sources.devbg import DevBgSource
from app.services.job_sources.fetcher import FetchError, PoliteFetcher
from app.services.skill_matcher import load_taxonomy

PAGE_SIZE = 20
# Per run. With 2 s between requests, a run takes at most about 45 seconds.
MAX_LISTING_PAGES = 2
MAX_NEW_ADS = 20
WORK_MODES = ("onsite", "hybrid", "remote")
# Locations offered in the filter even before any job there is stored.
# dev.bg writes cities in Bulgarian; LOCATION_LABELS gives the name shown.
ALWAYS_LISTED_LOCATIONS = ("София",)
LOCATION_LABELS = {"София": "Sofia"}
# "Match my CV" scores at most this many jobs (the newest that pass the filters).
MATCH_LIMIT = 100


@dataclass(frozen=True)
class FetchSummary:
    new: int
    known: int
    stopped_reason: str | None  # None when the run finished normally


class _LimitReached(Exception):
    pass


def _make_fetcher() -> PoliteFetcher:
    # Tests swap in a fetcher that talks to a fake site and never sleeps.
    factory = current_app.config.get("JOB_FETCHER_FACTORY", PoliteFetcher)
    return factory()


def fetch_jobs(category: str, source: JobSource | None = None) -> FetchSummary:
    """Fetch new job ads in `category` and store them.

    Ads already stored are not fetched again. Each new job is committed at
    once, so if the site stops us halfway, the jobs found so far are kept.
    Raises ValueError for an invalid category, before any request is made.
    """
    source = source or DevBgSource()
    if not source.is_valid_category(category):
        raise ValueError(f"Invalid category {category!r}")

    known_urls = set(db.session.scalars(select(JobPosting.url)))
    new = known = 0
    stopped_reason = None
    with _make_fetcher() as fetcher:
        try:
            page, total_pages = 1, 1
            while page <= min(total_pages, MAX_LISTING_PAGES):
                listings, total_pages = source.parse_listing(
                    fetcher.get(source.listing_url(category, page))
                )
                for listing in listings:
                    if listing.url in known_urls:
                        known += 1
                        continue
                    if new >= MAX_NEW_ADS:
                        raise _LimitReached
                    description = source.parse_description(fetcher.get(listing.url))
                    db.session.add(JobPosting.from_listing(listing, description))
                    db.session.commit()
                    known_urls.add(listing.url)
                    new += 1
                page += 1
        except _LimitReached:
            stopped_reason = f"Stopped at the limit of {MAX_NEW_ADS} new jobs per search. Search again for more."
        except FetchError as exc:
            stopped_reason = str(exc)
    return FetchSummary(new=new, known=known, stopped_reason=stopped_reason)


def _like(word: str) -> str:
    # Escape LIKE's wildcards, so "%" or "_" typed by the user match literally.
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def filtered_query(keywords: str = "", location: str = "", work_mode: str = ""):
    """Stored jobs matching every keyword (title, company or description), newest first.

    Note: SQLite compares case-insensitively only for ASCII letters, so
    Cyrillic keywords must match the case used in the ad.
    """
    query = select(JobPosting)
    for word in keywords.split():
        pattern = _like(word)
        query = query.where(
            or_(
                JobPosting.title.ilike(pattern, escape="\\"),
                JobPosting.company.ilike(pattern, escape="\\"),
                JobPosting.description.ilike(pattern, escape="\\"),
            )
        )
    if location:
        query = query.where(JobPosting.location == location)
    if work_mode:
        query = query.where(JobPosting.work_mode == work_mode)
    # Title as a tie-breaker keeps the order stable for jobs fetched together.
    return query.order_by(JobPosting.fetched_at.desc(), JobPosting.title)


def list_jobs(page: int, keywords: str = "", location: str = "", work_mode: str = "") -> Pagination:
    """One page of stored jobs. A page past the last one aborts with 404."""
    query = filtered_query(keywords, location, work_mode)
    return db.paginate(query, page=page, per_page=PAGE_SIZE, error_out=True)


def job_locations() -> list[str]:
    """The locations for the filter: every stored one, plus ALWAYS_LISTED_LOCATIONS."""
    query = select(JobPosting.location).where(JobPosting.location.is_not(None)).distinct()
    return sorted(set(db.session.scalars(query)) | set(ALWAYS_LISTED_LOCATIONS))


def count_jobs() -> int:
    return db.session.scalar(select(func.count()).select_from(JobPosting))


def delete_job(job_id: uuid.UUID) -> bool:
    job = db.session.get(JobPosting, job_id)
    if job is None:
        return False
    db.session.delete(job)
    db.session.commit()
    return True


def delete_all_jobs() -> int:
    deleted = db.session.execute(delete(JobPosting)).rowcount
    db.session.commit()
    return deleted


@dataclass(frozen=True)
class RankedJob:
    job: JobPosting
    coverage: float | None
    similarity: float | None
    matched: list[str]  # skill names
    missing: list[str]  # skill names


def rank_jobs(cv_text: str, keywords: str = "", location: str = "", work_mode: str = "") -> list[RankedJob]:
    """Score the filtered jobs against the CV text, best coverage first.

    Jobs with no recognized skills (coverage None) come last. Nothing is stored.
    """
    names = {skill.id: skill.name for skill in load_taxonomy().skills}
    candidates = db.session.scalars(filtered_query(keywords, location, work_mode).limit(MATCH_LIMIT))
    ranked = []
    for job in candidates:
        score = score_text(cv_text, job.description)
        ranked.append(
            RankedJob(
                job=job,
                coverage=score.coverage,
                similarity=score.similarity,
                matched=[names[skill_id] for skill_id in score.matched],
                missing=[names[skill_id] for skill_id in score.missing],
            )
        )
    ranked.sort(
        key=lambda item: (
            item.coverage is None,
            -(item.coverage or 0),
            -(item.similarity or 0),
            item.job.title,
        )
    )
    return ranked
