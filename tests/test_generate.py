"""The generated change set keeps quoted facts and drops the page."""

import json
from pathlib import Path

from x_extract.generate import (
    CHEM_URL,
    CONCENTRATION,
    KIND_SPAN,
    PROTOCOL,
    PROTOCOL_ROBOTS,
    PROTOCOL_URL,
    ROBOTS_URL,
    build_change_set,
    identity_span,
)

_ROBOTS = "User-agent: *\nAllow: /\n"


def _pages() -> dict[str, str]:
    identity = 'RecordNumber": 439302, "RecordTitle": "Oxytocin"'
    chemistry = f"header {identity} section {KIND_SPAN} amount {CONCENTRATION} footer"
    return {
        ROBOTS_URL: _ROBOTS,
        CHEM_URL: chemistry,
        PROTOCOL_ROBOTS: _ROBOTS,
        PROTOCOL_URL: f"note {PROTOCOL} end",
    }


def test_identity_span_skips_an_address() -> None:
    body = (
        "https://pubchem.ncbi.nlm.nih.gov/compound/439302 "
        + ("x" * 200)
        + 'RecordNumber": 439302, "RecordTitle": "Oxytocin"'
    )
    assert identity_span(body) == '439302, "RecordTitle": "Oxytocin'


def test_change_set_quotes_the_name_the_dose_and_the_estimate(tmp_path: Path) -> None:
    guard = tmp_path / "guard"
    guard.write_text("forbidden-token\n", encoding="utf-8")
    output = tmp_path / "change-set.json"
    result = build_change_set(_pages(), guard, output)
    assert result.refusal is None
    payload = json.loads(output.read_text(encoding="utf-8"))
    text = output.read_text(encoding="utf-8")
    assert "example.test" not in text
    assert "http" not in text
    assert "note " not in text
    compounds = {item["name"]: item for item in payload["compounds"]}
    oxytocin = compounds["Oxytocin"]
    assert oxytocin["cid"] == "439302"
    amount = next(item for item in oxytocin["working"] if item["field"] == "concentration")
    assert amount["value"] == "10 IU per mL"
    assert amount["value"] in amount["spans"][0]
    assert amount["spans"] == ["10 IU per mL"]
    assert oxytocin["cycle"] == []
    protocol = compounds["Example Compound"]
    dose = next(item for item in protocol["working"] if item["field"] == "dose")
    assert dose["value"] == "500 mcg"
    assert dose["spans"] == ["500 mcg"]
    assert "500 mcg" in PROTOCOL
    cycle = protocol["cycle"][0]
    assert cycle["label"] == "estimate"
    assert "not an offer" in cycle["notice"]
    assert "not a member dose" in cycle["notice"]
    assert cycle["amount_low_mg"] == "14"
    assert cycle["vials_low"] == 2
    assert cycle["total_low_usd"] == "100"
