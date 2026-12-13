"""A polite HTTP fetcher for job sites.

The rules (design §12) are enforced here, in one place, so no source can skip them:
- only https on one allowed host: no user-supplied URL is ever fetched;
- robots.txt is read first and obeyed;
- an honest User-Agent without personal details;
- at least DELAY_SECONDS between requests;
- a timeout, a size cap and HTML only;
- 403 or 429 stops the run at once, without retrying.
"""

import time
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx

USER_AGENT = "CVision/0.1 (personal job-search tool)"
ALLOWED_HOST = "dev.bg"
DELAY_SECONDS = 2.0
TIMEOUT_SECONDS = 10.0
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3


class FetchError(Exception):
    """Base class for every fetch problem. The message is safe to show to the user."""


class HostNotAllowedError(FetchError):
    pass


class RobotsDisallowedError(FetchError):
    pass


class SourceBlockedError(FetchError):
    def __init__(self, status: int):
        self.status = status
        reason = "is rate-limiting us" if status == 429 else "refused access"
        super().__init__(f"The job site {reason} (HTTP {status}). Stopped; try again later.")


class NotHtmlError(FetchError):
    pass


class ResponseTooLargeError(FetchError):
    pass


class FetchTimeoutError(FetchError):
    pass


@dataclass(frozen=True)
class Page:
    """What a request returned: status, content type and the decoded text."""

    status: int
    content_type: str
    location: str | None
    text: str


class PoliteFetcher:
    def __init__(
        self,
        client: httpx.Client | None = None,
        sleep=time.sleep,
        clock=time.monotonic,
        host: str = ALLOWED_HOST,
        delay: float = DELAY_SECONDS,
    ):
        # Tests pass a client with a MockTransport; real runs build their own.
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._sleep = sleep
        self._clock = clock
        self._host = host
        self._delay = delay
        self._last_request = None
        self._robots = None

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    def close(self):
        self._client.close()

    def get(self, url: str) -> str:
        """Return the HTML of `url`, or raise a FetchError subclass."""
        for _ in range(MAX_REDIRECTS + 1):
            self._check_allowed(url)
            page = self._request(url)
            if 300 <= page.status < 400 and page.location:
                # Follow by hand, so every hop is checked against the rules again.
                url = urljoin(url, page.location)
                continue
            return self._html(page)
        raise FetchError("The job site sent too many redirects.")

    def _check_allowed(self, url: str):
        parsed = httpx.URL(url)
        if parsed.scheme != "https" or parsed.host != self._host:
            raise HostNotAllowedError(f"Only https://{self._host} may be fetched.")
        if not self._robots_parser().can_fetch(USER_AGENT, url):
            raise RobotsDisallowedError("The site's robots.txt does not allow this page.")

    def _robots_parser(self):
        if self._robots is None:
            parser = urllib.robotparser.RobotFileParser()
            page = self._request(f"https://{self._host}/robots.txt")
            if page.status == 200:
                parser.parse(page.text.splitlines())
            else:
                # The robots.txt standard: no file means everything is allowed.
                parser.parse([])
            self._robots = parser
        return self._robots

    def _request(self, url: str) -> Page:
        self._wait_turn()
        try:
            with self._client.stream(
                "GET", url, headers={"User-Agent": USER_AGENT}, follow_redirects=False
            ) as response:
                self._last_request = self._clock()
                if response.status_code in (403, 429):
                    raise SourceBlockedError(response.status_code)
                # iter_bytes() decompresses gzip; the cap applies to the real size.
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise ResponseTooLargeError("The page is too large.")
                return Page(
                    status=response.status_code,
                    content_type=response.headers.get("Content-Type", ""),
                    location=response.headers.get("Location"),
                    text=bytes(body).decode(response.encoding or "utf-8", errors="replace"),
                )
        except httpx.TimeoutException as exc:
            self._last_request = self._clock()
            raise FetchTimeoutError("The job site did not answer in time.") from exc
        except httpx.TransportError as exc:
            self._last_request = self._clock()
            raise FetchError("The job site could not be reached.") from exc

    def _wait_turn(self):
        if self._last_request is not None:
            remaining = self._delay - (self._clock() - self._last_request)
            if remaining > 0:
                self._sleep(remaining)

    @staticmethod
    def _html(page: Page) -> str:
        if page.status != 200:
            raise FetchError(f"The job site answered HTTP {page.status}.")
        if not page.content_type.startswith("text/html"):
            raise NotHtmlError("The job site did not return an HTML page.")
        return page.text
