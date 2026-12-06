from pathlib import Path

from x_extract.evidence import Evidence, Gap, ProgramDay, ProgramDraft, ProgramExercise, Proposal
from x_extract.extractor import TrainableExtractor
from x_extract.holdout import HoldoutReport, ModelVersionGate
from x_extract.name_guard import NameGuard
from x_extract.pipeline import Pipeline
from x_extract.resolver import Incoming, Resolver


def _holdout() -> HoldoutReport:
    return HoldoutReport(
        version="v1",
        passed=True,
        trained_compound_ids=frozenset({"trained"}),
        checked_compound_ids=frozenset({"holdout"}),
    )


def test_extractor_rejects_food_field() -> None:
    evidence = Evidence("e1", "r1", "src-a", "catalog", "loc", "food protein 0 g", "food.protein")
    extractor = TrainableExtractor(ModelVersionGate())
    result = extractor.propose(evidence, "0", "food.protein", "protein 0 g", _holdout())
    assert isinstance(result, Gap)


def test_missing_chemistry_key_is_not_inserted() -> None:
    guard = NameGuard(())
    resolver = Resolver(guard, ModelVersionGate())
    evidence = Evidence(
        "e1",
        "r1",
        "src-a",
        "catalog",
        "loc",
        "name Alpha Compound kind compound",
        "name",
    )
    proposals = (
        Proposal("e1", "name", "Alpha Compound", "name Alpha Compound", "v1"),
        Proposal("e1", "kind", "compound", "kind compound", "v1"),
    )
    resolution = resolver.resolve(
        Incoming(evidence=(evidence,), proposals=proposals, holdout=_holdout())
    )
    assert resolution.change_set is not None
    assert resolution.change_set.compounds == ()
    assert any("missing chemistry key" in gap for gap in resolution.change_set.gaps)


def test_extractor_rejects_food_number() -> None:
    evidence = Evidence("e1", "r1", "src-a", "catalog", "loc", "protein 0 g", "nutrient.protein")
    extractor = TrainableExtractor(ModelVersionGate())
    result = extractor.propose(
        evidence, "1", "nutrient.protein", "protein 1 g", _holdout()
    )
    assert isinstance(result, Gap)


def test_extractor_rejects_span_not_in_evidence() -> None:
    evidence = Evidence("e1", "r1", "src-a", "catalog", "loc", "half-life 2 h", "half_life")
    extractor = TrainableExtractor(ModelVersionGate())
    result = extractor.propose(
        evidence, "3 h", "half_life", "not quoted", _holdout()
    )
    assert isinstance(result, Gap)


def test_resolver_refuses_holdout_failure() -> None:
    guard = NameGuard(())
    resolver = Resolver(guard, ModelVersionGate())
    evidence = Evidence("e1", "r1", "src-a", "catalog", "loc", "name peptide", "name")
    proposal = Proposal("e1", "name", "peptide", "name peptide", "v0")
    resolution = resolver.resolve(
        Incoming(
            evidence=(evidence,),
            proposals=(proposal,),
            holdout=HoldoutReport("v0", False, frozenset(), frozenset({"x"})),
        )
    )
    assert resolution.change_set is None
    assert resolution.refusal == "holdout"


def test_uncertain_identity_not_merged() -> None:
    guard = NameGuard(())
    resolver = Resolver(guard, ModelVersionGate())
    left = Evidence("e1", "left", "src-a", "catalog", "loc", "name alpha kind compound", "name")
    right = Evidence("e2", "right", "src-b", "catalog", "loc2", "name beta kind compound", "name")
    all_proposals = (
        Proposal("e1", "name", "alpha", "name alpha", "v1"),
        Proposal("e1", "kind", "compound", "kind compound", "v1"),
        Proposal("e2", "name", "beta", "name beta", "v1", suggested_identity="left"),
        Proposal("e2", "kind", "compound", "kind compound", "v1"),
    )
    resolution = resolver.resolve(
        Incoming(evidence=(left, right), proposals=all_proposals, holdout=_holdout())
    )
    assert resolution.change_set is not None
    assert resolution.change_set.compounds == ()


def test_logged_session_program_rejected() -> None:
    guard = NameGuard(())
    resolver = Resolver(guard, ModelVersionGate())
    draft = ProgramDraft(
        "prog-src",
        "ext-1",
        "Push day",
        "Push day 3 sets 8-12",
        "logged_session",
        (
            ProgramDay(
                "Day 1",
                (ProgramExercise("Bench", 3, "8-12", None),),
            ),
        ),
    )
    resolution = resolver.resolve(Incoming(programs=(draft,), holdout=_holdout()))
    assert resolution.change_set is not None
    assert resolution.change_set.programs == ()
    assert any("logged session" in gap for gap in resolution.change_set.gaps)


def test_name_guard_blocks_output(tmp_path: Path) -> None:
    guard = NameGuard(("forbidden-token",))
    resolver = Resolver(guard, ModelVersionGate())
    quoted = "name forbidden-token cid 9 kind compound"
    evidence = Evidence("e1", "r1", "src-a", "catalog", "loc", quoted, "name")
    proposal = Proposal("e1", "name", "forbidden-token", "name forbidden-token", "v1")
    cid = Proposal("e1", "cid", "9", "cid 9", "v1")
    kind = Proposal("e1", "kind", "compound", "kind compound", "v1")
    resolution = resolver.resolve(
        Incoming(evidence=(evidence,), proposals=(proposal, cid, kind), holdout=_holdout())
    )
    assert resolution.change_set is None
    assert resolution.refusal == "name guard"
    reported = resolution.gaps[-1]
    assert reported.code == "name_guard"
    assert reported.field.startswith("change_set.")
    assert "forbidden-token" not in reported.field
    assert "forbidden-token" not in reported.detail
    out = tmp_path / "out.json"
    pipeline = Pipeline(resolver, (), {})
    result = pipeline.run(
        Incoming(evidence=(evidence,), proposals=(proposal, cid, kind), holdout=_holdout()),
        out,
    )
    assert result.refusal == "name guard"
    assert not out.exists()


def test_missing_secret_refuses_write(tmp_path: Path) -> None:
    guard = NameGuard(())
    resolver = Resolver(guard, ModelVersionGate())
    pipeline = Pipeline(resolver, ("API_KEY",), {})
    out = tmp_path / "out.json"
    result = pipeline.run(Incoming(), out)
    assert result.refusal == "missing secret"
    assert not out.exists()


def test_program_title_outside_span_is_rejected() -> None:
    resolver = Resolver(NameGuard(()), ModelVersionGate())
    draft = ProgramDraft(
        "prog-src",
        "ext-1",
        "Push day",
        "Day 1 Bench 3 8-12",
        "template",
        (ProgramDay("Day 1", (ProgramExercise("Bench", 3, "8-12", None),)),),
    )
    resolution = resolver.resolve(Incoming(programs=(draft,), holdout=_holdout()))
    assert resolution.change_set is not None
    assert resolution.change_set.programs == ()
    text = resolution.change_set.to_json()
    assert "Push day" not in text
    assert any(gap.startswith("title:") for gap in resolution.change_set.gaps)


def test_confirmed_value_is_not_replaced() -> None:
    from x_extract.evidence import ConfirmedValue

    resolver = Resolver(NameGuard(()), ModelVersionGate())
    quoted = "name Example Compound cid 77 kind compound dose 500 mcg"
    evidence = (
        Evidence("e1", "main", "src-a", "catalog", "loc-a", quoted, "dose"),
        Evidence("e2", "main", "src-b", "catalog", "loc-b", "dose 250 mcg", "dose"),
    )
    proposals = (
        Proposal("e1", "name", "Example Compound", "name Example Compound", "v1"),
        Proposal("e1", "cid", "77", "cid 77", "v1"),
        Proposal("e1", "kind", "compound", "kind compound", "v1"),
        Proposal("e2", "dose", "250 mcg", "dose 250 mcg", "v1"),
    )
    confirmed = (ConfirmedValue("main", "dose", "500 mcg", "dose 500 mcg"),)
    resolution = resolver.resolve(
        Incoming(
            evidence=evidence,
            proposals=proposals,
            confirmed=confirmed,
            holdout=_holdout(),
        )
    )
    assert resolution.change_set is not None
    compound = resolution.change_set.compounds[0]
    dose = next(item for item in compound.working if item.field == "dose")
    assert dose.value == "500 mcg"
    assert dose.confirmed is True
    assert "500 mcg" in dose.spans[0]
    assert "src-b" not in dose.source_keys
    unapplied = compound.unapplied
    assert any(value == "250 mcg" and key == "src-b" for _, value, key, _ in unapplied)


def test_collector_and_extractor_do_not_build_change_set() -> None:
    assert not hasattr(TrainableExtractor, "resolve")
    from x_extract.collector import PublicPageCollector

    assert not hasattr(PublicPageCollector, "to_dict")