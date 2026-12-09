"""Collectors write evidence. They do not choose a working value and they do not keep the page."""

import hashlib
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from x_extract.evidence import Evidence, Gap, SourceClass


@dataclass(frozen=True, slots=True)
class PageResponse:
    status: int
    body: str
    url: str


class Transport(Protocol):
    def get(self, url: str, timeout_seconds: float) -> PageResponse: ...


class Clock(Protocol):
    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...


class SpanPicker(Protocol):
    def pick(self, body: str) -> str | None: ...


@dataclass(frozen=True, slots=True)
class PageRequest:
    evidence_id: str
    record_id: str
    source_key: str
    source_class: SourceClass
    url: str
    field: str


class LiteralPicker:
    """Returns one quote when the page contains it. The page itself is not kept."""

    def __init__(self, quote: str) -> None:
        self._quote = quote

    def pick(self, body: str) -> str | None:
        if self._quote and self._quote in body:
            return self._quote
        return None


class PublicPageCollector:
    """Fetches a public page, keeps the span, and drops the body."""

    def __init__(
        self,
        transport: Transport,
        clock: Clock,
        picker: SpanPicker,
        timeout_seconds: float,
        min_interval_seconds: float,
    ) -> None:
        self._transport = transport
        self._clock = clock
        self._picker = picker
        self._timeout = timeout_seconds
        self._min_interval = min_interval_seconds
        self._cache: dict[str, Evidence] = {}
        self._bodies: dict[str, PageResponse] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last_fetch: dict[str, float] = {}

    def collect(self, request: PageRequest) -> Evidence | Gap:
        if not request.source_key or "://" in request.source_key:
            return Gap("locator", request.field, "the source key must stay opaque")
        parts = urlsplit(request.url)
        if parts.scheme not in {"https", "http"} or not parts.netloc:
            return Gap("locator", request.field, "the page address is not public")
        host = parts.netloc
        parser = self._robots_for(parts.scheme, host)
        if parser is None:
            return Gap("robots", request.field, "robots.txt could not be read")
        if not parser.can_fetch("*", request.url):
            return Gap("robots", request.field, "robots.txt disallows the page")
        locator = hashlib.sha256(request.url.encode()).hexdigest()[:16]
        cached = self._cache.get(locator)
        if cached is not None:
            return cached
        try:
            response = self._get(request.url, host)
        except TimeoutError:
            return Gap("timeout", request.field, "the request timed out")
        except OSError:
            return Gap("fetch", request.field, "the page could not be read")
        span = self._picker.pick(response.body)
        if span is None or span == "" or span not in response.body:
            return Gap("span", request.field, "the page did not yield a span")
        evidence = Evidence(
            evidence_id=request.evidence_id,
            record_id=request.record_id,
            source_key=request.source_key,
            source_class=request.source_class,
            locator=locator,
            span=span,
            field=request.field,
        )
        self._cache[locator] = evidence
        return evidence

    def collect_span(self, request: PageRequest, quote: str) -> Evidence | Gap:
        """Keep one quote from a page. A second quote does not fetch that page again."""
        locator = hashlib.sha256(request.url.encode()).hexdigest()[:16]
        previous_picker = self._picker
        previous_evidence = self._cache.get(locator)
        self._picker = LiteralPicker(quote)
        self._cache.pop(locator, None)
        try:
            return self.collect(request)
        finally:
            self._picker = previous_picker
            if previous_evidence is not None:
                self._cache[locator] = previous_evidence
            else:
                self._cache.pop(locator, None)

    def _robots_for(self, scheme: str, host: str) -> RobotFileParser | None:
        if host in self._robots:
            return self._robots[host]
        robots_url = f"{scheme}://{host}/robots.txt"
        try:
            response = self._get(robots_url, host)
        except (OSError, TimeoutError):
            self._robots[host] = None
            return None
        if response.status != 200:
            self._robots[host] = None
            return None
        parser = RobotFileParser()
        parser.parse(response.body.splitlines())
        self._robots[host] = parser
        return parser

    def _get(self, url: str, host: str) -> PageResponse:
        cached = self._bodies.get(url)
        if cached is not None:
            return cached
        self._throttle(host)
        response = self._transport.get(url, self._timeout)
        self._bodies[url] = response
        return response

    def _throttle(self, host: str) -> None:
        previous = self._last_fetch.get(host)
        now = self._clock.now()
        if previous is not None:
            wait = self._min_interval - (now - previous)
            if wait > 0:
                self._clock.sleep(wait)
                now = self._clock.now()
        self._last_fetch[host] = now
