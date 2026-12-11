import json

from x_extract.guide import (
    NUMBER_FIELDS,
    STRING_FIELDS,
    TEXT_FIELDS,
    keep_cycles,
    quote_guide,
    technical_figure,
)
from x_extract.holdout import ModelVersionGate
from x_extract.name_guard import NameGuard
from x_extract.resolver import Resolver


def _row() -> dict[str, object]:
    row: dict[str, object] = {
        "Slug": "dsip",
        "Name": "DSIP",
        "Published": True,
        "category": {
            "nameEn": "Delta sleep-inducing compound",
            "namePt": "Indutor do sono delta",
            "color": "#1E40AF",
        },
        "blendComponents": [],
        "hasImages": True,
        "hasMoleculeDescriptions": False,
        "Molar Mass": 848.8,
        "PubChem CID": 68816,
        "Vial Size": "5 mg",
        "Half Life": "15 minutes",
        "Reconst Shelf Life": "30 dias / 30 days",
        "Shelf Life": "24 months at -20°C",
        "Reconstitution Table": '[{"vial":"5 mg","ml":"2","concentration":"2.5 mg/mL"}]',
        "Syringe Example": {
            "vial": "5 mg",
            "ml": "2",
            "targetMcg": "100",
            "concentration": "2500 mcg/mL",
            "units": "4",
            "dosesPerVial": "50",
        },
        "Protocol Tiers": [
            {
                "name": "Common",
                "dose": "100 mcg",
                "frequency": "Daily",
                "duration": "28 days",
                "route": "Subcutaneous",
                "source": "https://blocked-name.example/page",
                "sourceType": "community",
            }
        ],
        "Evidence Note": "mentions blocked-name in the note",
    }
    return row


def test_quote_keeps_numbers_and_drops_a_guarded_field() -> None:
    guard = NameGuard(("blocked-name",))
    guide = quote_guide(_row(), guard)
    assert guide is not None
    assert guide.scalars["molarMass"] == 848.8
    assert guide.scalars["pubChemCid"] == 68816
    assert isinstance(guide.scalars["pubChemCid"], int)
    assert guide.scalars["vialSize"] == "5 mg"
    assert guide.scalars["halfLife"] == "15 minutes"
    assert guide.scalars["evidenceNote"] is None
    assert "scalars.evidenceNote" in guide.gaps
    assert "images" in guide.gaps
    assert guide.category_color == "#1e40af"
    assert guide.category_slug == "delta-sleep-inducing-compound"
    assert guide.reconstitution == [
        {"vial": "5 mg", "ml": "2", "concentration": "2.5 mg/mL"}
    ]
    assert guide.syringe is not None
    assert guide.protocol_tiers == [
        {
            "name": "Common",
            "dose": "100 mcg",
            "frequency": "Daily",
            "duration": "28 days",
            "route": "Subcutaneous",
            "sourceType": "community",
        }
    ]
    assert "protocolTiers.source" in guide.gaps
    payload = json.dumps(guide.scalars)
    assert "blocked-name" not in payload
    for key, _column in NUMBER_FIELDS:
        assert key in guide.scalars
    for key, _column in STRING_FIELDS:
        assert key in guide.scalars
    for key, _en, _pt in TEXT_FIELDS:
        assert key in guide.texts


def test_a_string_where_a_number_belongs_is_a_gap() -> None:
    row = _row()
    row["Molar Mass"] = "848.8"
    guide = quote_guide(row, NameGuard(("blocked-name",)))
    assert guide is not None
    assert guide.scalars["molarMass"] is None
    assert "scalars.molarMass" in guide.gaps


def test_a_missing_category_stays_a_gap() -> None:
    row = _row()
    row["category"] = None
    guide = quote_guide(row, NameGuard(("blocked-name",)))
    assert guide is not None
    assert guide.category_slug == ""
    assert "category" in guide.gaps


def test_insights_drop_empty_leaves_and_a_blocked_name_drops_the_block() -> None:
    row = _row()
    row["Insights"] = {
        "bestFor": ["Fat Loss"],
        "pk": {"halfLifeHours": 120, "ref": None},
        "taper": [],
    }
    guide = quote_guide(row, NameGuard(("blocked-name",)))
    assert guide is not None
    assert guide.insights == {"bestFor": ["Fat Loss"], "pk": {"halfLifeHours": 120}}
    assert "insights" not in guide.gaps
    body = Resolver(NameGuard(("blocked-name",)), ModelVersionGate()).write_guides((guide,))
    assert body.change_set is not None
    assert '"insights"' in body.change_set.to_json()
    plain = quote_guide(_row(), NameGuard(("blocked-name",)))
    assert plain is not None
    written = Resolver(NameGuard(("blocked-name",)), ModelVersionGate()).write_guides((plain,))
    assert written.change_set is not None
    assert '"insights"' not in written.change_set.to_json()
    blocked = _row()
    blocked["Insights"] = {"bestFor": ["blocked-name"]}
    dropped = quote_guide(blocked, NameGuard(("blocked-name",)))
    assert dropped is not None
    assert dropped.insights is None
    assert "insights" in dropped.gaps
    absent = quote_guide(_row(), NameGuard(("blocked-name",)))
    assert absent is not None
    assert absent.insights is None
    assert "insights" not in absent.gaps


def test_a_technical_disagreement_keeps_only_the_third_measurement() -> None:
    assert technical_figure(4813, 4813.5, 4813) == 4813
    assert technical_figure(120, 120, None) == 120
    assert technical_figure(5, None, None) == 5
    assert technical_figure(5, 10, None) is None


def test_usage_cycles_from_both_guides_stay() -> None:
    first = [{"label": "Uso contínuo"}]
    second = [{"label": "8 a 24 semanas"}, {"label": "Corte padrão"}]
    assert keep_cycles(first, second) == first + second


def test_resolver_writes_the_change_set_and_refuses_a_leaked_name() -> None:
    guard = NameGuard(("blocked-name",))
    guide = quote_guide(_row(), guard)
    assert guide is not None
    written = Resolver(guard, ModelVersionGate()).write_guides((guide,))
    assert written.refusal is None
    assert written.change_set is not None
    body = written.change_set.to_json()
    assert "blocked-name" not in body
    assert '"molarMass": 848.8' in body
    leaked = quote_guide(_row(), NameGuard(()))
    assert leaked is not None
    refused = Resolver(guard, ModelVersionGate()).write_guides((leaked,))
    assert refused.change_set is None
    assert refused.refusal == "name guard"
