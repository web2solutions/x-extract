"""Fixtures the first run did not cover."""

import json
from pathlib import Path

from x_extract.evidence import (
    ConfirmedValue,
    Evidence,
    ProgramDay,
    ProgramDraft,
    ProgramExercise,
    Proposal,
)
from x_extract.holdout import HoldoutReport, ModelVersionGate
from x_extract.name_guard import NameGuard
from x_extract.pipeline import Pipeline
from x_extract.resolver import Incoming, Resolver


def _holdout() -> HoldoutReport:
    return HoldoutReport(
        version="v1",
        passed=True,
        trained_compound_ids=frozenset({"trained"}),
        checked_compound_ids=frozenset({"fixture"}),
    )


def _run(incoming: Incoming, path: Path) -> dict[str, object]:
    result = Pipeline(Resolver(NameGuard(()), ModelVersionGate()), (), {}).run(incoming, path)
    assert result.refusal is None
    return json.loads(path.read_text(encoding="utf-8"))


def test_program_title_outside_the_span_is_omitted(tmp_path: Path) -> None:
    span = "Day 1 Bench 3 8-12"
    draft = ProgramDraft(
        "prog-src",
        "ext-1",
        "Push day",
        span,
        "template",
        (ProgramDay("Day 1", (ProgramExercise("Bench", 3, "8-12", None),)),),
    )
    out = tmp_path / "change-set.json"
    payload = _run(Incoming(programs=(draft,), holdout=_holdout()), out)
    text = out.read_text(encoding="utf-8")
    assert payload["programs"] == []
    assert "Push day" not in text
    gaps = payload["gaps"]
    assert isinstance(gaps, list)
    assert any(str(gap).startswith("title:") for gap in gaps)


def test_confirmed_value_is_not_replaced(tmp_path: Path) -> None:
    quoted = "name Example Compound cid 77 kind compound dose 500 mcg"
    later = "dose 250 mcg"
    evidence = (
        Evidence("e1", "main", "src-a", "catalog", "loc-a", quoted, "dose"),
        Evidence("e2", "main", "src-b", "catalog", "loc-b", later, "dose"),
    )
    proposals = (
        Proposal("e1", "name", "Example Compound", "name Example Compound", "v1"),
        Proposal("e1", "cid", "77", "cid 77", "v1"),
        Proposal("e1", "kind", "compound", "kind compound", "v1"),
        Proposal("e1", "dose", "500 mcg", "dose 500 mcg", "v1"),
        Proposal("e2", "dose", "250 mcg", "dose 250 mcg", "v1"),
    )
    confirmed = (ConfirmedValue("main", "dose", "500 mcg", "dose 500 mcg"),)
    out = tmp_path / "change-set.json"
    payload = _run(
        Incoming(
            evidence=evidence,
            proposals=proposals,
            confirmed=confirmed,
            holdout=_holdout(),
        ),
        out,
    )
    compounds = payload["compounds"]
    assert isinstance(compounds, list)
    row = compounds[0]
    assert isinstance(row, dict)
    working = row["working"]
    assert isinstance(working, list)
    dose = next(item for item in working if isinstance(item, dict) and item["field"] == "dose")
    assert isinstance(dose, dict)
    assert dose["value"] == "500 mcg"
    assert dose["confirmed"] is True
    spans = dose["spans"]
    assert isinstance(spans, list)
    assert "500 mcg" in str(spans[0])
    assert dose["source_keys"] == ["src-a"]
    unapplied = row["unapplied"]
    assert isinstance(unapplied, list)
    assert any(
        isinstance(item, dict) and item["value"] == "250 mcg" and item["source_key"] == "src-b"
        for item in unapplied
    )
    assert "example.test" not in out.read_text(encoding="utf-8")


def test_blend_is_not_inserted_as_a_compound(tmp_path: Path) -> None:
    quoted = "name Blend One cid 5 kind blend"
    evidence = Evidence("e1", "blend", "src-a", "catalog", "loc", quoted, "kind")
    proposals = (
        Proposal("e1", "name", "Blend One", "name Blend One", "v1"),
        Proposal("e1", "cid", "5", "cid 5", "v1"),
        Proposal("e1", "kind", "blend", "kind blend", "v1"),
    )
    out = tmp_path / "change-set.json"
    payload = _run(Incoming(evidence=(evidence,), proposals=proposals, holdout=_holdout()), out)
    assert payload["compounds"] == []
    gaps = payload["gaps"]
    assert isinstance(gaps, list)
    assert any("not a compound" in str(gap) for gap in gaps)
