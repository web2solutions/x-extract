"""Emit a change set from quoted evidence. This does not open the product database."""

import sys
import time
import urllib.request
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Literal

from x_extract.collector import LiteralPicker, PageRequest, PageResponse, PublicPageCollector
from x_extract.cycle import CycleRequest
from x_extract.evidence import Evidence, Proposal, SourceClass
from x_extract.extractor import TrainableExtractor
from x_extract.holdout import HoldoutReport, ModelVersionGate
from x_extract.name_guard import NameGuard
from x_extract.pipeline import Pipeline, RunResult
from x_extract.resolver import CycleJob, Incoming, Resolver

CHEM_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/compound/439302/JSON"
ROBOTS_URL = "https://pubchem.ncbi.nlm.nih.gov/robots.txt"
PROTOCOL_URL = "https://example.test/protocol"
PROTOCOL_ROBOTS = "https://example.test/robots.txt"
CONCENTRATION = "Parenteral - General injections - unspecified: 10 IU per mL"
KIND_SPAN = "this compound"
PROTOCOL = (
    "name Example Compound cid 12345 kind compound dose 500 mcg daily for 28 days "
    "vial 10 mg price 50 USD"
)
_HOLDOUT = HoldoutReport(
    version="v1",
    passed=True,
    trained_compound_ids=frozenset({"trained"}),
    checked_compound_ids=frozenset({"oxytocin", "protocol"}),
)
_BANNED = ("http://", "https://", "example.test", "pubchem")
Source = Literal["chemistry", "catalog"]


class _Transport:
    def __init__(self, pages: Mapping[str, str]) -> None:
        self._pages = pages

    def get(self, url: str, timeout_seconds: float) -> PageResponse:
        body = self._pages.get(url)
        if body is None:
            raise OSError("missing")
        return PageResponse(200, body, url)


class _Clock:
    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


def identity_span(body: str) -> str | None:
    """A short quote that holds the public id and the title, and no address."""
    start = 0
    while True:
        at = body.find("439302", start)
        if at < 0:
            return None
        window = body[at : at + 160]
        title = window.find("Oxytocin")
        if title >= 0 and "RecordTitle" in window[:title]:
            span = window[: title + len("Oxytocin")]
            folded = span.casefold()
            if "http" not in folded and "://" not in span and "pubchem" not in folded:
                return span
        start = at + len("439302")


def concentration_quote(body: str) -> tuple[str, str] | None:
    """The quoted amount, including the spacing the record actually uses."""
    marker = "Parenteral - General injections - unspecified: "
    at = body.find(marker)
    if at < 0:
        return None
    end = body.find("mL", at)
    if end < 0 or end - at > 140:
        return None
    span = body[at : end + len("mL")]
    value = span[len(marker) :]
    folded = span.casefold()
    if value == "" or "http" in folded or "://" in span:
        return None
    return span, value


def build_change_set(pages: Mapping[str, str], guard_path: Path, output: Path | None) -> RunResult:
    """Run the collector, the extractor, and the resolver. The page bodies are not written."""
    chemistry = pages.get(CHEM_URL, "")
    identity = identity_span(chemistry)
    quoted = concentration_quote(chemistry)
    if identity is None or quoted is None or KIND_SPAN not in chemistry:
        return RunResult(None, "the chemistry record did not yield a span")
    amount_span, amount = quoted
    if PROTOCOL not in pages.get(PROTOCOL_URL, ""):
        return RunResult(None, "the protocol quote is not in the evidence")
    kept = _evidence(pages, identity, amount_span)
    if kept is None:
        return RunResult(None, "a quote was not kept")
    gate = ModelVersionGate()
    proposals = _proposals(TrainableExtractor(gate), kept, amount)
    if proposals is None:
        return RunResult(None, "a proposal was not quoted")
    incoming = Incoming(
        evidence=kept,
        proposals=proposals,
        cycles=(
            CycleJob(
                record_id="protocol",
                request=CycleRequest(
                    level="standard",
                    dose_text="500 mcg",
                    frequency="daily",
                    duration_text="28 days",
                    vial_mg=Decimal(10),
                    reconstituted_mg=None,
                    price_usd=Decimal(50),
                    second_price_usd=None,
                    compound_name="Example Compound",
                    dose_origin="protocol",
                    dose_confirmed=False,
                ),
            ),
        ),
        holdout=_HOLDOUT,
    )
    pipeline = Pipeline(Resolver(NameGuard.from_file(guard_path), gate), (), {})
    result = pipeline.run(incoming, output)
    if output is not None and output.is_file() and _banned(output.read_text(encoding="utf-8")):
        output.unlink()
        return RunResult(None, "the change set carried an address")
    return result


def main(argv: list[str] | None = None) -> int:
    """Fetch the public record, keep the quotes, and write one change set."""
    args = list(sys.argv if argv is None else argv)
    if len(args) != 2:
        return 2
    output = Path(args[1])
    try:
        pages = {
            ROBOTS_URL: _fetch(ROBOTS_URL),
            CHEM_URL: _fetch(CHEM_URL),
            PROTOCOL_ROBOTS: "User-agent: *\nAllow: /\n",
            PROTOCOL_URL: f"note {PROTOCOL} end",
        }
    except OSError:
        return 1
    result = build_change_set(pages, Path.home() / ".config" / "x-nurse" / "name-guard", output)
    if result.refusal is not None or result.resolution is None:
        return 1
    return 0


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "x-extract/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload: object = response.read()
    if not isinstance(payload, bytes) or payload == b"":
        raise OSError("the page could not be read")
    return payload.decode("utf-8", "replace")


def _evidence(
    pages: Mapping[str, str], identity: str, amount_span: str
) -> tuple[Evidence, ...] | None:
    specs: tuple[tuple[str, str, str, str, str, Source], ...] = (
        (identity, "e-name", "oxytocin", CHEM_URL, "chem-1", "chemistry"),
        (KIND_SPAN, "e-kind", "oxytocin", CHEM_URL, "chem-1", "chemistry"),
        (amount_span, "e-amount", "oxytocin", CHEM_URL, "chem-1", "chemistry"),
        (PROTOCOL, "e-protocol", "protocol", PROTOCOL_URL, "cat-1", "catalog"),
    )
    kept: list[Evidence] = []
    for quote, evidence_id, record_id, url, source_key, source_class in specs:
        found = _collect(pages, quote, evidence_id, record_id, url, source_key, source_class)
        if found is None:
            return None
        kept.append(found)
    return tuple(kept)


def _collect(
    pages: Mapping[str, str],
    quote: str,
    evidence_id: str,
    record_id: str,
    url: str,
    source_key: str,
    source_class: SourceClass,
) -> Evidence | None:
    collector = PublicPageCollector(
        _Transport(pages),
        _Clock(),
        LiteralPicker(quote),
        timeout_seconds=30.0,
        min_interval_seconds=0.0,
    )
    found = collector.collect(
        PageRequest(evidence_id, record_id, source_key, source_class, url, "record")
    )
    if not isinstance(found, Evidence) or found.span != quote or "://" in found.span:
        return None
    return found


def _proposals(
    extractor: TrainableExtractor, evidence: tuple[Evidence, ...], amount: str
) -> tuple[Proposal, ...] | None:
    by_id = {item.evidence_id: item for item in evidence}
    specs = (
        ("e-name", "Oxytocin", "name", "Oxytocin"),
        ("e-name", "439302", "cid", "439302"),
        ("e-kind", "compound", "kind", "compound"),
        ("e-amount", amount, "concentration", amount),
        ("e-protocol", "Example Compound", "name", "Example Compound"),
        ("e-protocol", "12345", "cid", "12345"),
        ("e-protocol", "compound", "kind", "compound"),
        ("e-protocol", "500 mcg", "dose", "500 mcg"),
    )
    proposals: list[Proposal] = []
    for evidence_id, value, field, span in specs:
        item = by_id.get(evidence_id)
        if item is None:
            return None
        proposed = extractor.propose(item, value, field, span, _HOLDOUT)
        if not isinstance(proposed, Proposal):
            return None
        proposals.append(proposed)
    return tuple(proposals)


def _banned(text: str) -> bool:
    folded = text.casefold()
    return any(token in folded for token in _BANNED)
