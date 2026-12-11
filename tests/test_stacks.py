import json

from x_extract.name_guard import NameGuard
from x_extract.stacks import quote_catalog, quote_stack_page

_PAGE = """
<html><head>
<meta name="description" content="Entry-level stack for recomp. Not a shop.">
</head><body>
<h1>First SARM Cycle (Recomp)</h1>
<span>Risk: <!-- -->Moderate</span>
<table>
<tr><th>Week</th><th>Compound</th><th>Dose</th><th>Frequency</th><th>Notes</th></tr>
<tr><td>1-8</td><td>Ostarine</td><td>20–25 mg</td><td>Once daily (AM)</td>
<td>Take with water</td></tr>
<tr><td>1-8</td><td>Cardarine</td><td>10–20 mg</td><td>Once daily (AM)</td>
<td>Divide if &gt;10 mg</td></tr>
<tr><td>1-8</td><td>Enclomiphene</td><td>12.5 mg</td><td>Once daily (AM)</td>
<td>Do not skip</td></tr>
</table>
<table>
<tr><th>Week</th><th>Compound</th><th>Dose</th><th>Frequency</th><th>Notes</th></tr>
<tr><td>9-12</td><td>Enclomiphene</td><td>12.5 mg</td><td>Once daily (AM)</td>
<td>Same time</td></tr>
</table>
<table>
<tr><th>Day</th><th>Compound</th><th>Dose</th><th>Frequency</th><th>Notes</th></tr>
<tr><td>1–3</td><td>Quercetin</td><td>1,000 mg</td><td>Once daily</td><td>With food</td></tr>
</table>
<table>
<tr><th>Compound</th><th>Dose</th><th>Frequency</th><th>Method</th></tr>
<tr><td>Retinol</td><td>0.25–1% cream</td><td>Nightly</td><td>Topical</td></tr>
<tr><td>GLOW (BPC-157 + TB-500)</td><td>per-component</td><td>Daily</td><td>SubQ</td></tr>
</table>
<p>Where to buy this stack with a coupon.</p>
</body></html>
"""


def test_a_dose_range_stays_a_range_and_a_single_dose_stays_single() -> None:
    quoted = quote_stack_page(_PAGE, "first-sarm-cycle-recomp", ["muscle-gain"], {"ostarine"})
    assert quoted is not None
    members = quoted["members"]
    assert isinstance(members, list)
    ostarine = members[0]
    assert isinstance(ostarine, dict)
    assert ostarine["doseMin"] == 20
    assert ostarine["doseMax"] == 25
    assert ostarine["unit"] == "mg"
    assert ostarine["weekFrom"] == 1
    assert ostarine["weekTo"] == 8
    assert ostarine["span"] == "week"
    enclomiphene = members[2]
    assert isinstance(enclomiphene, dict)
    assert enclomiphene["doseMin"] == 12.5
    assert enclomiphene["doseMax"] == 12.5
    cardarine = members[1]
    assert isinstance(cardarine, dict)
    assert cardarine["note"] == "Divide if >10 mg"
    quercetin = members[4]
    assert isinstance(quercetin, dict)
    assert quercetin["doseMin"] == 1000
    assert quercetin["span"] == "day"
    assert quercetin["weekFrom"] == 1
    retinol = members[5]
    assert isinstance(retinol, dict)
    assert retinol["doseMin"] == 0.25
    assert retinol["doseMax"] == 1
    assert retinol["unit"] == "%"
    assert retinol["weekFrom"] is None
    assert "cream" in str(retinol["note"])
    assert len(members) == 6
    phases = quoted["phases"]
    assert isinstance(phases, list)
    assert [phase["label"] for phase in phases if isinstance(phase, dict)] == [
        "Semanas 1–8",
        "Semanas 9–12",
        "Dias 1–3",
    ]
    assert "coupon" not in json.dumps(quoted).casefold()
    assert "://" not in json.dumps(quoted)


def test_catalog_keeps_sarms_and_supplies_and_drops_other_classes() -> None:
    payload = [
        {
            "slug": "ostarine",
            "parsedData": {
                "name": "Ostarine",
                "compoundType": "sarm",
                "halfLifeDisplay": "~24HR",
                "preferredRoute": "Oral",
                "subtype": "Selective Androgen Receptor Modulator",
                "doseFrequency": "once-daily",
                "aliases": "Enobosarm, MK-2866",
                "cycleMinWeeks": 8,
                "cycleMaxWeeks": 12,
                "pctRequired": True,
                "muscleGrowthScore": 6,
                "cycleNotes": "do not copy this prose",
                "weeklyDecayFactor": "$undefined",
            },
        },
        {
            "slug": "enclomiphene",
            "parsedData": {"name": "Enclomiphene", "compoundType": "ancillary-pct"},
        },
        {"slug": "bpc-157", "parsedData": {"name": "BPC-157", "compoundType": "healing-peptide"}},
    ]
    quoted = quote_catalog(payload)
    assert [row["slug"] for row in quoted] == ["enclomiphene", "ostarine"]
    ostarine = quoted[1]
    assert ostarine["type"] == "SARM"
    assert ostarine["synonyms"] == ["Enobosarm", "MK-2866"]
    assert ostarine["sourceNotes"] is None
    assert ostarine["weeklyDecayFactor"] is None
    assert "do not copy" not in json.dumps(quoted)
    assert quoted[0]["type"] == "supply"
    assert quoted[0]["categorySlug"] == "insumos"


def test_a_guarded_name_drops_the_stack() -> None:
    page = _PAGE.replace("First SARM Cycle (Recomp)", "Secret Brand Cycle")
    assert quote_stack_page(page, "secret", [], set(), NameGuard(("secret brand",))) is None
