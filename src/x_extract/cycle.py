"""Cycle estimate arithmetic. This is not a model, not a dose, and not an offer."""

import re
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

_VIAL_CAP = 800
_RECONSTITUTION_TOLERANCE = Decimal("0.08")
_MCG_PER_MG = Decimal(1000)
_IU_PER_MG = {
    "somatropin": Decimal(3),
    "hgh 191": Decimal(3),
    "oxytocin": Decimal(600),
}
_FREQUENCY = (
    ("twice weekly", Decimal(2) / Decimal(7)),
    ("three times daily", Decimal(3)),
    ("three times", Decimal(3)),
    ("twice daily", Decimal(2)),
    ("every other day", Decimal("0.5")),
    ("twice", Decimal(2)),
    ("daily", Decimal(1)),
    ("weekly", Decimal(1) / Decimal(7)),
)
_PER_WEEK = re.compile(r"^(\d+)(?: per week|x weekly)$")
_DOSE = re.compile(
    r"^(\d+(?:\.\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?))?\s*(mcg|mg|iu|%)$",
    re.IGNORECASE,
)
_DURATION = re.compile(
    r"^(\d+)(?:\s*-\s*(\d+))?\s+(day|week|month)s?$",
    re.IGNORECASE,
)
_WORKING_ORIGINS = frozenset({"protocol", "common", "publication", "stack"})


@dataclass(frozen=True, slots=True)
class CycleRequest:
    level: str
    dose_text: str
    frequency: str
    duration_text: str
    vial_mg: Decimal | None
    reconstituted_mg: Decimal | None
    price_usd: Decimal | None
    second_price_usd: Decimal | None
    compound_name: str
    dose_origin: str
    dose_confirmed: bool


@dataclass(frozen=True, slots=True)
class CycleRow:
    level: str
    amount_low_mg: str
    amount_high_mg: str
    vials_low: int
    vials_high: int
    unit_price_low_usd: str
    unit_price_high_usd: str
    price_low_used: str
    price_high_used: str
    total_low_usd: str
    total_high_usd: str
    dose_text: str
    frequency: str
    duration_text: str
    label: str = "estimate"
    notice: str = "estimate, not an offer and not a member dose"


@dataclass(frozen=True, slots=True)
class CycleOutcome:
    row: CycleRow | None
    gap: str | None


def estimate(request: CycleRequest) -> CycleOutcome:
    """Compute one level. A missing input omits the row and names the gap."""
    if request.dose_origin not in _WORKING_ORIGINS:
        return CycleOutcome(None, "dose origin is missing")
    if request.dose_origin in {"publication", "stack"} and not request.dose_confirmed:
        return CycleOutcome(None, "dose is not a confirmed working dose")
    parsed_dose = _dose_mcg(request.dose_text, request.compound_name)
    if isinstance(parsed_dose, str):
        return CycleOutcome(None, parsed_dose)
    times = _times_per_day(request.frequency)
    if times is None:
        return CycleOutcome(None, "frequency did not parse")
    span = _days(request.duration_text)
    if span is None:
        return CycleOutcome(None, "duration did not parse")
    content = _content_mg(request.vial_mg, request.reconstituted_mg)
    if isinstance(content, str):
        return CycleOutcome(None, content)
    if request.price_usd is None or request.price_usd <= 0:
        return CycleOutcome(None, "price is missing")
    low_days, high_days = span
    low_mcg, high_mcg = parsed_dose
    amount_low = (low_mcg * times * Decimal(low_days)) / _MCG_PER_MG
    amount_high = (high_mcg * times * Decimal(high_days)) / _MCG_PER_MG
    vials_low = _vials(amount_low, content)
    vials_high = _vials(amount_high, content)
    if vials_low > _VIAL_CAP or vials_high > _VIAL_CAP:
        return CycleOutcome(None, "more than 800 vials")
    price_low, label_low = _price(vials_low, request.price_usd, request.second_price_usd)
    price_high, label_high = _price(vials_high, request.price_usd, request.second_price_usd)
    return CycleOutcome(
        CycleRow(
            level=request.level,
            amount_low_mg=_plain(amount_low),
            amount_high_mg=_plain(amount_high),
            vials_low=vials_low,
            vials_high=vials_high,
            unit_price_low_usd=_plain(price_low),
            unit_price_high_usd=_plain(price_high),
            price_low_used=label_low,
            price_high_used=label_high,
            total_low_usd=_plain(price_low * Decimal(vials_low)),
            total_high_usd=_plain(price_high * Decimal(vials_high)),
            dose_text=request.dose_text,
            frequency=request.frequency,
            duration_text=request.duration_text,
        ),
        None,
    )


def _dose_mcg(text: str, compound_name: str) -> tuple[Decimal, Decimal] | str:
    match = _DOSE.fullmatch(text.strip())
    if match is None:
        return "dose did not parse"
    unit = match.group(3).casefold()
    if unit == "%":
        return "percent dose skipped"
    low = _to_mcg(Decimal(match.group(1)), unit, compound_name)
    if low is None:
        return "IU converts only for somatropin, HGH 191, and oxytocin"
    high_text = match.group(2)
    high = low if high_text is None else _to_mcg(Decimal(high_text), unit, compound_name)
    if high is None:
        return "IU converts only for somatropin, HGH 191, and oxytocin"
    if low < 0 or high < 0:
        return "dose did not parse"
    return low, high


def _to_mcg(amount: Decimal, unit: str, compound_name: str) -> Decimal | None:
    if unit == "mcg":
        return amount
    if unit == "mg":
        return amount * _MCG_PER_MG
    per_mg = _IU_PER_MG.get(_normalize(compound_name))
    if per_mg is None:
        return None
    return (amount / per_mg) * _MCG_PER_MG


def _times_per_day(text: str) -> Decimal | None:
    folded = _normalize(text)
    for name, value in _FREQUENCY:
        if folded == name:
            return value
    match = _PER_WEEK.fullmatch(folded)
    if match is None:
        return None
    count = Decimal(match.group(1))
    if count <= 0:
        return None
    return count / Decimal(7)


def _days(text: str) -> tuple[int, int] | None:
    match = _DURATION.fullmatch(text.strip())
    if match is None:
        return None
    factor = {"day": 1, "week": 7, "month": 30}[match.group(3).casefold()]
    low = int(match.group(1)) * factor
    high = int(match.group(2) or match.group(1)) * factor
    if low <= 0 or high < low:
        return None
    return low, high


def _content_mg(nominal: Decimal | None, reconstituted: Decimal | None) -> Decimal | str:
    if nominal is None or nominal <= 0:
        return "vial is missing"
    if reconstituted is None or reconstituted <= 0:
        return nominal
    drift = abs(reconstituted - nominal) / nominal
    if drift <= _RECONSTITUTION_TOLERANCE:
        return reconstituted
    return nominal


def _vials(amount_mg: Decimal, content_mg: Decimal) -> int:
    count = (amount_mg / content_mg).to_integral_value(rounding=ROUND_CEILING)
    return int(count)


def _price(vials: int, primary: Decimal, second: Decimal | None) -> tuple[Decimal, str]:
    if vials >= 10 and second is not None and Decimal(0) < second < primary:
        return second, "second lower reference"
    return primary, "reference"


def _plain(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _normalize(text: str) -> str:
    return " ".join(text.casefold().replace("-", " ").split())
