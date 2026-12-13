"""dev.bg: category listing pages and job ads.

The markup was checked on 2026-12-13 (design §12). If dev.bg changes it, the
parser finds fewer jobs or none, but never crashes; the fixtures in
tests/fixtures/devbg document what it expects.
"""

import re

from bs4 import BeautifulSoup

from app.main.forms import DESCRIPTION_MAX
from app.services.job_sources.base import JobListing

BASE_URL = "https://dev.bg"
AD_PREFIX = f"{BASE_URL}/company/jobads/"
# A category is a slug like "python" or "back-end-development".
CATEGORY_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CATEGORY_MAX = 50
# The pager is drawn by JavaScript, but its numbers are in the page's JSON.
TOTAL_PAGES_PATTERN = re.compile(r'"total_pages"\s*:\s*(\d+)')


def is_valid_category(category: str) -> bool:
    return len(category) <= CATEGORY_MAX and CATEGORY_PATTERN.fullmatch(category) is not None


def _own_text(element) -> str:
    """The element's own text, without its children's (icons, tooltips, suffixes)."""
    return " ".join(" ".join(element.find_all(string=True, recursive=False)).split())


def _text(element, limit: int) -> str | None:
    if element is None:
        return None
    text = " ".join(element.get_text(" ").split())
    return text[:limit] or None


class DevBgSource:
    name = "devbg"

    def is_valid_category(self, category: str) -> bool:
        return is_valid_category(category)

    def listing_url(self, category: str, page: int) -> str:
        url = f"{BASE_URL}/company/jobs/{category}/"
        return url if page == 1 else f"{url}?_paged={page}"

    def parse_listing(self, html: str) -> tuple[list[JobListing], int]:
        soup = BeautifulSoup(html, "html.parser")
        listings = [listing for item in soup.select(".job-list-item") if (listing := self._listing(item))]
        match = TOTAL_PAGES_PATTERN.search(html)
        return listings, int(match.group(1)) if match else 1

    def _listing(self, item) -> JobListing | None:
        link = item.select_one("a.overlay-link[href]")
        title = _text(item.select_one(".job-title"), 200)
        # Only real dev.bg ads; any other link is ignored, never followed.
        if link is None or title is None or not link["href"].startswith(AD_PREFIX):
            return None

        badges = item.select(".tags-wrap .badge")
        classes = [set(badge.get("class", [])) for badge in badges]
        if any("remote" in names for names in classes):
            work_mode = "remote"
        elif any("hybrid" in names for names in classes):
            work_mode = "hybrid"
        else:
            work_mode = "onsite"
        location = next(
            (_own_text(badge) for badge, names in zip(badges, classes) if not names & {"remote", "blue"}),
            None,
        )
        salary = next((_own_text(badge) for badge, names in zip(badges, classes) if "blue" in names), None)

        return JobListing(
            source=self.name,
            url=link["href"][:500],
            title=title,
            company=_text(item.select_one(".company-name"), 200),
            location=(location or None) and location[:200],
            work_mode=work_mode,
            salary=(salary or None) and salary[:100],
        )

    def parse_description(self, html: str) -> str:
        description = BeautifulSoup(html, "html.parser").select_one(".job_description")
        if description is None:
            return ""
        return description.get_text("\n", strip=True)[:DESCRIPTION_MAX]
