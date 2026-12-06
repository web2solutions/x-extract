"""One development-time run. The change set must stay inside the quoted spans."""

import json
from decimal import Decimal
from pathlib import Path

from x_extract.collector import PageRequest, PageResponse, PublicPageCollector
from x_extract.cycle import CycleRequest, estimate
from x_extract.evidence import Evidence, ProgramDay, ProgramDraft, ProgramExercise, Proposal
from x_extract.extractor import TrainableExtractor
from x_extract.holdout import HoldoutReport, ModelVersionGate
from x_extract.name_guard import NameGuard
from x_extract.pipeline import Pipeline
from x_extract.resolver import CycleJob, Incoming, Resolver

_ROOT = Path(__file__).resolve().parents[1]
_MAIN = "name Example Compound cid 12345 kind compound dose 500 mcg daily for 28 days"
_ALPHA = "name Alpha cid 111 kind compound"
_BETA = "name Beta cid 222 kind compound"
_STACK = "name Example Stack kind stack"
_FOOD = "protein 0 g"
_PUSH = "Push day Day 1 Bench 3 8-12"
_PULL = "Pull day Day 1 Row 3 8-12"
_HINGE = "Hinge day Day 1 Hinge 8-12"


class _Transport:
    def __init__(self, pages: dict[str, str]) -> None:
        self._pages = pages
        self.calls: list[str] = []

    def get(self, url: str, timeout_seconds: float) -> PageResponse:
        self.calls.append(url)
        if url not in self._pages:
            raise OSError("missing")
        return PageResponse(200, self._pages[url], url)


class _Clock:
    def now(self) -> float:
        return 0.0

    def sleep(self, seconds: float) -> None:
        return None


class _QuotePicker:
    def __init__(self, quotes: tuple[str, ...]) -> None:
        self._quotes = quotes

    def pick(self, body: str) -> str | None:
        for quote in self._quotes:
            if quote in body:
                return quote
        return None


def _holdout() -> HoldoutReport:
    return HoldoutReport(
        version="v1",
        passed=True,
        trained_compound_ids=frozenset({"trained"}),
        checked_compound_ids=frozenset({"fixture"}),
    )


def _page(quote: str) -> str:
    return f"UNRELATED PAGE {quote} footer"


def _collect(record_id: str, evidence_id: str, url: str, quote: str, field: str) -> Evidence:
    transport = _Transport(
        {
            "https://example.test/robots.txt": "User-agent: *\nAllow: /\n",
            url: _page(quote),
        }
    )
    collector = PublicPageCollector(
        transport,
        _Clock(),
        _QuotePicker((quote,)),
        timeout_seconds=1.0,
        min_interval_seconds=0.0,
    )
    found = collector.collect(
        PageRequest(evidence_id, record_id, "src-catalog", "catalog", url, field)
    )
    assert isinstance(found, Evidence)
    assert found.span == quote
    assert "UNRELATED PAGE" not in found.span
    assert "example.test" not in found.span
    return found


def _propose(
    extractor: TrainableExtractor,
    evidence: Evidence,
    value: str,
    field: str,
    span: str,
    suggested_identity: str | None = None,
) -> Proposal:
    result = extractor.propose(
        evidence,
        value,
        field,
        span,
        _holdout(),
        suggested_identity,
    )
    assert isinstance(result, Proposal)
    return result


def test_fixture_change_set_keeps_quotes_and_refuses_merges(tmp_path: Path) -> None:
    main = _collect("main", "e-main", "https://example.test/compound", _MAIN, "dose")
    alpha = _collect("alpha", "e-alpha", "https://example.test/alpha", _ALPHA, "name")
    beta = _collect("beta", "e-beta", "https://example.test/beta", _BETA, "name")
    stack = _collect("stack", "e-stack", "https://example.test/stack", _STACK, "kind")
    food = _collect("food", "e-food", "https://example.test/food", _FOOD, "nutrient.protein")
    extractor = TrainableExtractor(ModelVersionGate())
    proposals = (
        _propose(extractor, main, "Example Compound", "name", "name Example Compound"),
        _propose(extractor, main, "12345", "cid", "cid 12345"),
        _propose(extractor, main, "compound", "kind", "kind compound"),
        _propose(extractor, main, "500 mcg", "dose", "dose 500 mcg"),
        _propose(extractor, alpha, "Alpha", "name", "name Alpha"),
        _propose(extractor, alpha, "111", "cid", "cid 111"),
        _propose(extractor, alpha, "compound", "kind", "kind compound"),
        _propose(
            extractor,
            beta,
            "Beta",
            "name",
            "name Beta",
            suggested_identity="alpha",
        ),
        _propose(extractor, beta, "222", "cid", "cid 222"),
        _propose(extractor, beta, "compound", "kind", "kind compound"),
        _propose(extractor, stack, "Example Stack", "name", "name Example Stack"),
        _propose(extractor, stack, "stack", "kind", "kind stack"),
        Proposal("e-food", "nutrient.protein", "0", "protein 0 g", "v1"),
        Proposal("e-main", "dose", "999 mcg", "999 mcg", "v1"),
    )
    incoming = Incoming(
        evidence=(main, alpha, beta, stack, food),
        proposals=proposals,
        programs=(
            ProgramDraft(
                "prog-src",
                "push-1",
                "Push day",
                _PUSH,
                "template",
                (ProgramDay("Day 1", (ProgramExercise("Bench", 3, "8-12", None),)),),
            ),
            ProgramDraft(
                "prog-src",
                "pull-1",
                "Pull day",
                _PULL,
                "logged_session",
                (ProgramDay("Day 1", (ProgramExercise("Row", 3, "8-12", None),)),),
            ),
            ProgramDraft(
                "prog-src",
                "hinge-1",
                "Hinge day",
                _HINGE,
                "template",
                (ProgramDay("Day 1", (ProgramExercise("Hinge", 5, "8-12", None),)),),
            ),
        ),
        cycles=(
            CycleJob(
                "main",
                CycleRequest(
                    level="standard",
                    dose_text="500 mcg",
                    frequency="daily",
                    duration_text="28 days",
                    vial_mg=Decimal(10),
                    reconstituted_mg=None,
                    price_usd=Decimal(50),
                    second_price_usd=None,
                    compound_name="Example Compound",
                    dose_origin="common",
                    dose_confirmed=True,
                ),
            ),
            CycleJob(
                "main",
                CycleRequest(
                    level="invented",
                    dose_text="999 mcg",
                    frequency="daily",
                    duration_text="28 days",
                    vial_mg=Decimal(10),
                    reconstituted_mg=None,
                    price_usd=Decimal(50),
                    second_price_usd=None,
                    compound_name="Example Compound",
                    dose_origin="common",
                    dose_confirmed=True,
                ),
            ),
        ),
        holdout=_holdout(),
    )
    out = tmp_path / "change-set.json"
    pipeline = Pipeline(
        Resolver(NameGuard(()), ModelVersionGate()),
        ("SOURCE_TOKEN",),
        {"SOURCE_TOKEN": "token-not-in-fixture"},
    )
    result = pipeline.run(incoming, out)
    assert result.refusal is None
    assert out.is_file()
    text = out.read_text(encoding="utf-8")
    payload = json.loads(text)
    assert "example.test" not in text
    assert "https://" not in text
    assert "UNRELATED PAGE" not in text
    assert "member_dose" not in text
    assert "checkout" not in text
    assert "999 mcg" not in text
    assert "Hinge day" not in text
    assert "Pull day" not in text
    names = {item["name"] for item in payload["compounds"]}
    assert names == {"Example Compound", "Alpha", "Beta"}
    by_name = {item["name"]: item for item in payload["compounds"]}
    assert by_name["Alpha"]["identity"] != by_name["Beta"]["identity"]
    assert "Beta" not in by_name["Alpha"]["aliases"]
    assert "Alpha" not in by_name["Beta"]["aliases"]
    assert by_name["Alpha"]["cid"] == "111"
    assert by_name["Beta"]["cid"] == "222"
    main_row = by_name["Example Compound"]
    assert main_row["name"] in "".join(main_row["name_spans"])
    dose = next(item for item in main_row["working"] if item["field"] == "dose")
    assert dose["value"] == "500 mcg"
    assert dose["value"] in dose["spans"][0]
    assert len(main_row["cycle"]) == 1
    cycle = main_row["cycle"][0]
    assert cycle["amount_low_mg"] == "14"
    assert cycle["vials_low"] == 2
    assert cycle["total_low_usd"] == "100"
    assert cycle["dose_text"] == "500 mcg"
    assert cycle["label"] == "estimate"
    assert "not an offer" in cycle["notice"]
    assert "not a member dose" in cycle["notice"]
    assert len(payload["programs"]) == 1
    program = payload["programs"][0]
    assert program["title"] == "Push day"
    assert program["title"] in program["span"]
    assert "Bench" in program["span"]
    assert str(program["days"][0]["exercises"][0]["set_count"]) in program["span"]
    gaps = payload["gaps"]
    assert any(gap.startswith("beta:") and "not merged" in gap for gap in gaps)
    assert any("not a compound" in gap for gap in gaps)
    assert any("logged session" in gap for gap in gaps)
    assert any("set count" in gap for gap in gaps)
    assert any("dose is not in the evidence" in gap for gap in gaps)
    assert any(gap.startswith("nutrient.protein:") and "food number" in gap for gap in gaps)
    for item in payload["compounds"]:
        assert all(row["field"] != "nutrient.protein" for row in item["working"])


def test_secret_in_evidence_is_not_written(tmp_path: Path) -> None:
    evidence = Evidence("e1", "r1", "src-a", "catalog", "loc", "token-secret dose 1 mg", "dose")
    proposal = Proposal("e1", "dose", "1 mg", "dose 1 mg", "v1")
    out = tmp_path / "change-set.json"
    result = Pipeline(
        Resolver(NameGuard(()), ModelVersionGate()),
        ("SOURCE_TOKEN",),
        {"SOURCE_TOKEN": "token-secret"},
    ).run(
        Incoming(evidence=(evidence,), proposals=(proposal,), holdout=_holdout()),
        out,
    )
    assert result.refusal == "a secret was copied into the evidence"
    assert not out.exists()


def test_secret_in_cycle_text_is_not_written(tmp_path: Path) -> None:
    evidence = Evidence(
        "e1",
        "r1",
        "src-a",
        "catalog",
        "loc",
        "name Alpha cid 1 kind compound",
        "name",
    )
    proposals = (
        Proposal("e1", "name", "Alpha", "name Alpha", "v1"),
        Proposal("e1", "cid", "1", "cid 1", "v1"),
        Proposal("e1", "kind", "compound", "kind compound", "v1"),
    )
    out = tmp_path / "change-set.json"
    result = Pipeline(
        Resolver(NameGuard(()), ModelVersionGate()),
        ("SOURCE_TOKEN",),
        {"SOURCE_TOKEN": "token-secret"},
    ).run(
        Incoming(
            evidence=(evidence,),
            proposals=proposals,
            cycles=(
                CycleJob(
                    "r1",
                    CycleRequest(
                        level="standard",
                        dose_text="token-secret",
                        frequency="daily",
                        duration_text="28 days",
                        vial_mg=Decimal(10),
                        reconstituted_mg=None,
                        price_usd=Decimal(50),
                        second_price_usd=None,
                        compound_name="Alpha",
                        dose_origin="common",
                        dose_confirmed=True,
                    ),
                ),
            ),
            holdout=_holdout(),
        ),
        out,
    )
    assert result.refusal == "a secret was copied into the evidence"
    assert not out.exists()


def test_collector_module_does_not_build_change_set() -> None:
    source = (_ROOT / "src" / "x_extract" / "collector.py").read_text(encoding="utf-8")
    assert "ChangeSet" not in source
    assert "to_json" not in source


def test_cycle_math_does_not_use_float() -> None:
    source = (_ROOT / "src" / "x_extract" / "cycle.py").read_text(encoding="utf-8")
    assert "float(" not in source


def test_missing_price_is_not_invented() -> None:
    outcome = estimate(
        CycleRequest(
            level="standard",
            dose_text="500 mcg",
            frequency="daily",
            duration_text="28 days",
            vial_mg=Decimal(10),
            reconstituted_mg=None,
            price_usd=None,
            second_price_usd=None,
            compound_name="Example Compound",
            dose_origin="common",
            dose_confirmed=True,
        )
    )
    assert outcome.row is None
    assert outcome.gap == "price is missing"


def test_unconfirmed_publication_dose_is_not_a_cycle() -> None:
    outcome = estimate(
        CycleRequest(
            level="standard",
            dose_text="500 mcg",
            frequency="daily",
            duration_text="28 days",
            vial_mg=Decimal(10),
            reconstituted_mg=None,
            price_usd=Decimal(50),
            second_price_usd=None,
            compound_name="Example Compound",
            dose_origin="publication",
            dose_confirmed=False,
        )
    )
    assert outcome.row is None
    assert outcome.gap == "dose is not a confirmed working dose"
