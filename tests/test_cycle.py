from decimal import Decimal

from x_extract.cycle import CycleRequest, estimate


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