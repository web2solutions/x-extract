from decimal import Decimal

from x_extract.cycle import CycleOutcome, CycleRequest, estimate


def test_fixture_ac_050_1() -> None:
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
            compound_name="example",
            dose_origin="common",
            dose_confirmed=True,
        )
    )
    assert outcome.row is not None
    assert outcome.row.amount_low_mg == "14"
    assert outcome.row.vials_low == 2
    assert outcome.row.total_low_usd == "100"
    assert outcome.row.label == "estimate"
    assert "not an offer" in outcome.row.notice
    assert outcome.row.label == "estimate"
    assert "not an offer" in outcome.row.notice


def test_ten_vial_second_price() -> None:
    outcome = estimate(
        CycleRequest(
            level="standard",
            dose_text="5000 mcg",
            frequency="daily",
            duration_text="28 days",
            vial_mg=Decimal(10),
            reconstituted_mg=None,
            price_usd=Decimal(50),
            second_price_usd=Decimal(40),
            compound_name="example",
            dose_origin="common",
            dose_confirmed=True,
        )
    )
    assert outcome.row is not None
    assert outcome.row.vials_low >= 10
    assert outcome.row.price_low_used == "second lower reference"
    assert outcome.row.unit_price_low_usd == "40"


def test_rejects_over_800_vials() -> None:
    outcome = estimate(
        CycleRequest(
            level="standard",
            dose_text="1000000 mcg",
            frequency="daily",
            duration_text="365 days",
            vial_mg=Decimal("0.1"),
            reconstituted_mg=None,
            price_usd=Decimal(1),
            second_price_usd=None,
            compound_name="example",
            dose_origin="common",
            dose_confirmed=True,
        )
    )
    assert outcome.row is None
    assert outcome.gap == "more than 800 vials"


def _one_day(name: str, dose_text: str) -> CycleOutcome:
    return estimate(
        CycleRequest(
            level="standard",
            dose_text=dose_text,
            frequency="daily",
            duration_text="1 day",
            vial_mg=Decimal(10),
            reconstituted_mg=None,
            price_usd=Decimal(1),
            second_price_usd=None,
            compound_name=name,
            dose_origin="common",
            dose_confirmed=True,
        )
    )


def test_iu_converts_only_for_three_compounds() -> None:
    for name, dose in (("somatropin", "3 IU"), ("HGH 191", "3 IU"), ("oxytocin", "600 IU")):
        outcome = _one_day(name, dose)
        assert isinstance(outcome, CycleOutcome)
        assert outcome.row is not None
        assert outcome.row.amount_low_mg == "1"
        assert outcome.row.label == "estimate"
    refused = _one_day("Example Compound", "3 IU")
    assert isinstance(refused, CycleOutcome)
    assert refused.row is None
    assert refused.gap == "IU converts only for somatropin, HGH 191, and oxytocin"


def test_unparsed_dose_omits_the_row() -> None:
    outcome = estimate(
        CycleRequest(
            level="standard",
            dose_text="about 500",
            frequency="daily",
            duration_text="28 days",
            vial_mg=Decimal(10),
            reconstituted_mg=None,
            price_usd=Decimal(50),
            second_price_usd=None,
            compound_name="Example Compound",
            dose_origin="common",
            dose_confirmed=True,
        )
    )
    assert outcome.row is None
    assert outcome.gap == "dose did not parse"