from x_extract.collector import LiteralPicker, PageRequest, PublicPageCollector


class FakeTransport:
    def __init__(self, responses: dict[str, object]) -> None:
        self._responses = responses
        self.calls: list[str] = []

    def get(self, url: str, timeout_seconds: float) -> object:
        self.calls.append(url)
        from x_extract.collector import PageResponse

        if url not in self._responses:
            raise OSError("missing")
        body = self._responses[url]
        if isinstance(body, PageResponse):
            return body
        return PageResponse(200, str(body), url)


class FakeClock:
    def __init__(self) -> None:
        self.now_value = 0.0
        self.slept = 0.0

    def now(self) -> float:
        return self.now_value

    def sleep(self, seconds: float) -> None:
        self.slept += seconds
        self.now_value += seconds


def test_robots_disallow_skips_page() -> None:
    transport = FakeTransport(
        {
            "https://example.test/robots.txt": "User-agent: *\nDisallow: /blocked\n",
            "https://example.test/blocked": "protein 10 g",
        }
    )
    clock = FakeClock()
    collector = PublicPageCollector(
        transport,
        clock,
        LiteralPicker("protein 10 g"),
        timeout_seconds=1.0,
        min_interval_seconds=0.0,
    )
    request = PageRequest(
        "e1",
        "food-1",
        "food-src",
        "catalog",
        "https://example.test/blocked",
        "nutrient.protein",
    )
    result = collector.collect(request)
    from x_extract.evidence import Gap

    assert isinstance(result, Gap)
    assert "disallows" in result.detail
    assert "https://example.test/blocked" not in transport.calls


def test_span_only_not_full_page() -> None:
    page = "prefix protein 10 g suffix"
    transport = FakeTransport(
        {
            "https://example.test/robots.txt": "User-agent: *\nAllow: /\n",
            "https://example.test/item": page,
        }
    )
    clock = FakeClock()
    collector = PublicPageCollector(
        transport,
        clock,
        LiteralPicker("protein 10 g"),
        timeout_seconds=1.0,
        min_interval_seconds=0.0,
    )
    request = PageRequest(
        "e1",
        "food-1",
        "food-src",
        "catalog",
        "https://example.test/item",
        "nutrient.protein",
    )
    result = collector.collect(request)
    from x_extract.evidence import Evidence

    assert isinstance(result, Evidence)
    assert result.span == "protein 10 g"
    assert page not in result.span
    second = collector.collect(request)
    assert second == result
    assert transport.calls.count("https://example.test/item") == 1


def test_robots_judged_per_url() -> None:
    transport = FakeTransport(
        {
            "https://example.test/robots.txt": "User-agent: *\nDisallow: /blocked\n",
            "https://example.test/blocked": "quoted span",
            "https://example.test/open": "quoted span",
        }
    )
    clock = FakeClock()
    collector = PublicPageCollector(
        transport,
        clock,
        LiteralPicker("quoted span"),
        timeout_seconds=1.0,
        min_interval_seconds=0.0,
    )
    blocked = collector.collect(
        PageRequest("e1", "r1", "src", "catalog", "https://example.test/blocked", "note")
    )
    opened = collector.collect(
        PageRequest("e2", "r1", "src", "catalog", "https://example.test/open", "note")
    )
    from x_extract.evidence import Evidence, Gap

    assert isinstance(blocked, Gap)
    assert "disallows" in blocked.detail
    assert isinstance(opened, Evidence)
    assert opened.span == "quoted span"
    assert transport.calls.count("https://example.test/robots.txt") == 1
    assert "https://example.test/blocked" not in transport.calls
    assert transport.calls.count("https://example.test/open") == 1


def test_collect_span_fetches_the_page_once() -> None:
    transport = FakeTransport(
        {
            "https://example.test/robots.txt": "User-agent: *\nAllow: /\n",
            "https://example.test/item": "alpha quote and beta quote",
        }
    )
    clock = FakeClock()
    collector = PublicPageCollector(
        transport,
        clock,
        LiteralPicker("unused"),
        timeout_seconds=1.0,
        min_interval_seconds=0.0,
    )
    first = collector.collect_span(
        PageRequest("e1", "r1", "src", "catalog", "https://example.test/item", "note"),
        "alpha quote",
    )
    second = collector.collect_span(
        PageRequest("e2", "r1", "src", "catalog", "https://example.test/item", "note"),
        "beta quote",
    )
    from x_extract.evidence import Evidence

    assert isinstance(first, Evidence)
    assert isinstance(second, Evidence)
    assert first.span == "alpha quote"
    assert second.span == "beta quote"
    assert transport.calls.count("https://example.test/item") == 1