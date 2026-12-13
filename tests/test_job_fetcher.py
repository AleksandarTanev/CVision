"""Tests for the polite fetcher. No real network: every request goes to a MockTransport."""

import gzip

import httpx
import pytest

from app.services.job_sources.fetcher import (
    MAX_RESPONSE_BYTES,
    USER_AGENT,
    FetchError,
    FetchTimeoutError,
    HostNotAllowedError,
    NotHtmlError,
    PoliteFetcher,
    ResponseTooLargeError,
    RobotsDisallowedError,
    SourceBlockedError,
)

ROBOTS = "User-agent: *\nDisallow: /private/\n\nUser-agent: JoobleBot\nDisallow: /\n"
PAGE = "<html><body><h1>Jobs</h1></body></html>"


class FakeSite:
    """A tiny fake dev.bg: maps paths to responses and records every request."""

    def __init__(self, routes=None, robots=ROBOTS):
        self.routes = {"/robots.txt": httpx.Response(200, text=robots), **(routes or {})}
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        response = self.routes.get(request.url.path)
        if callable(response):
            return response(request)
        return response or httpx.Response(404, text="not found")

    @property
    def paths(self):
        return [request.url.path for request in self.requests]


def html(text=PAGE, status=200, **headers):
    return httpx.Response(status, text=text, headers={"Content-Type": "text/html; charset=UTF-8", **headers})


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def make_fetcher(site, clock=None):
    clock = clock or FakeClock()
    client = httpx.Client(transport=httpx.MockTransport(site))
    return PoliteFetcher(client=client, sleep=clock.sleep, clock=clock.monotonic)


def test_fetches_html_and_reads_robots_first():
    site = FakeSite({"/company/jobs/python/": html()})
    with make_fetcher(site) as fetcher:
        assert fetcher.get("https://dev.bg/company/jobs/python/") == PAGE
    assert site.paths == ["/robots.txt", "/company/jobs/python/"]


def test_robots_is_read_only_once():
    site = FakeSite({"/a/": html(), "/b/": html()})
    with make_fetcher(site) as fetcher:
        fetcher.get("https://dev.bg/a/")
        fetcher.get("https://dev.bg/b/")
    assert site.paths.count("/robots.txt") == 1


def test_sends_honest_user_agent():
    site = FakeSite({"/a/": html()})
    with make_fetcher(site) as fetcher:
        fetcher.get("https://dev.bg/a/")
    assert all(request.headers["User-Agent"] == USER_AGENT for request in site.requests)
    assert "@" not in USER_AGENT  # no email or other personal details


def test_waits_two_seconds_between_requests():
    clock = FakeClock()
    site = FakeSite({"/a/": html(), "/b/": html()})
    with make_fetcher(site, clock) as fetcher:
        fetcher.get("https://dev.bg/a/")
        fetcher.get("https://dev.bg/b/")
    # robots.txt -> /a/ -> /b/: no wait before the first request, 2 s before each other one.
    assert clock.sleeps == [2.0, 2.0]


def test_no_extra_wait_when_enough_time_has_passed():
    clock = FakeClock()
    site = FakeSite({"/a/": html(), "/b/": html()})
    with make_fetcher(site, clock) as fetcher:
        fetcher.get("https://dev.bg/a/")
        clock.now += 5
        fetcher.get("https://dev.bg/b/")
    assert clock.sleeps == [2.0]  # only between robots.txt and /a/


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/jobs/",
        "http://dev.bg/company/jobs/python/",  # plain http
        "https://dev.bg.evil.example/jobs/",
        "https://127.0.0.1/",
        "file:///etc/passwd",
    ],
)
def test_refuses_urls_outside_the_allowlist(url):
    site = FakeSite()
    with make_fetcher(site) as fetcher, pytest.raises(HostNotAllowedError):
        fetcher.get(url)
    assert site.requests == []


def test_obeys_robots_txt():
    site = FakeSite({"/private/page/": html()})
    with make_fetcher(site) as fetcher, pytest.raises(RobotsDisallowedError):
        fetcher.get("https://dev.bg/private/page/")
    assert "/private/page/" not in site.paths


def test_missing_robots_txt_allows_everything():
    site = FakeSite({"/a/": html()})
    site.routes["/robots.txt"] = httpx.Response(404)
    with make_fetcher(site) as fetcher:
        assert fetcher.get("https://dev.bg/a/") == PAGE


@pytest.mark.parametrize("status", [403, 429])
def test_blocked_responses_stop_the_run(status):
    site = FakeSite({"/a/": html(status=status)})
    with make_fetcher(site) as fetcher, pytest.raises(SourceBlockedError) as caught:
        fetcher.get("https://dev.bg/a/")
    assert caught.value.status == status
    assert str(status) in str(caught.value)
    assert site.paths.count("/a/") == 1  # no retry


def test_blocked_robots_txt_stops_the_run():
    site = FakeSite()
    site.routes["/robots.txt"] = httpx.Response(403)
    with make_fetcher(site) as fetcher, pytest.raises(SourceBlockedError):
        fetcher.get("https://dev.bg/a/")


def test_other_error_status_is_a_fetch_error():
    site = FakeSite()
    with make_fetcher(site) as fetcher, pytest.raises(FetchError, match="404"):
        fetcher.get("https://dev.bg/missing/")


def test_rejects_non_html():
    site = FakeSite({"/a/": httpx.Response(200, json={"jobs": []})})
    with make_fetcher(site) as fetcher, pytest.raises(NotHtmlError):
        fetcher.get("https://dev.bg/a/")


def test_rejects_oversized_response():
    site = FakeSite({"/a/": html("x" * (MAX_RESPONSE_BYTES + 1))})
    with make_fetcher(site) as fetcher, pytest.raises(ResponseTooLargeError):
        fetcher.get("https://dev.bg/a/")


def test_timeout_is_a_clear_error():
    def time_out(request):
        raise httpx.ReadTimeout("timed out", request=request)

    site = FakeSite({"/a/": time_out})
    with make_fetcher(site) as fetcher, pytest.raises(FetchTimeoutError):
        fetcher.get("https://dev.bg/a/")


def test_follows_redirects_within_dev_bg():
    site = FakeSite(
        {"/old/": httpx.Response(301, headers={"Location": "https://dev.bg/new/"}), "/new/": html()}
    )
    with make_fetcher(site) as fetcher:
        assert fetcher.get("https://dev.bg/old/") == PAGE
    assert site.paths == ["/robots.txt", "/old/", "/new/"]


def test_refuses_redirect_to_another_host():
    site = FakeSite({"/old/": httpx.Response(302, headers={"Location": "https://example.com/"})})
    with make_fetcher(site) as fetcher, pytest.raises(HostNotAllowedError):
        fetcher.get("https://dev.bg/old/")
    assert len(site.requests) == 2  # robots.txt and /old/, never example.com


def test_refuses_endless_redirects():
    site = FakeSite({"/loop/": httpx.Response(302, headers={"Location": "https://dev.bg/loop/"})})
    with make_fetcher(site) as fetcher, pytest.raises(FetchError, match="redirect"):
        fetcher.get("https://dev.bg/loop/")


def test_reads_gzip_compressed_pages():
    body = gzip.compress("<p>Работа: Python</p>".encode("utf-8"))
    response = httpx.Response(
        200,
        content=body,
        headers={"Content-Type": "text/html; charset=UTF-8", "Content-Encoding": "gzip"},
    )
    site = FakeSite({"/a/": response})
    with make_fetcher(site) as fetcher:
        assert fetcher.get("https://dev.bg/a/") == "<p>Работа: Python</p>"
