"""What every job source provides. Fetching itself is the PoliteFetcher's job."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class JobListing:
    """One job ad as found on a listing page (the description comes later)."""

    source: str
    url: str
    title: str
    company: str | None
    location: str | None
    work_mode: str  # "onsite", "hybrid" or "remote"
    salary: str | None


class JobSource(Protocol):
    name: str

    def is_valid_category(self, category: str) -> bool: ...

    def listing_url(self, category: str, page: int) -> str: ...

    def parse_listing(self, html: str) -> tuple[list[JobListing], int]:
        """The listings on one page, and the total number of pages."""
        ...

    def parse_description(self, html: str) -> str: ...
