"""Quote one peptide-guide row. This module does not write the change set."""

import json
import math
import re
import unicodedata
from typing import cast

from x_extract.change_set import GuideChange, Json
from x_extract.name_guard import NameGuard

NUMBER_FIELDS: tuple[tuple[str, str], ...] = (
    ("molarMass", "Molar Mass"),
    ("pubChemCid", "PubChem CID"),
    ("pubChemSid", "PubChem SID"),
    ("mixedShelfDaysMin", "Mixed Shelf Days Min"),
    ("mixedShelfDaysMax", "Mixed Shelf Days Max"),
)

STRING_FIELDS: tuple[tuple[str, str], ...] = (
    ("chemicalFormula", "Chemical Formula"),
    ("casNumber", "CAS Number"),
    ("aminoAcidSequence", "Amino Acid Sequence"),
    ("pdbId", "PDB ID"),
    ("synonyms", "Synonyms"),
    ("previousSlugs", "Previous Slugs"),
    ("guideCategory", "Guide Category"),
    ("guideSlug", "Guide Slug"),
    ("peptideClass", "Peptide Class"),
    ("difficulty", "Difficulty"),
    ("doseCeiling", "Dose Ceiling"),
    ("frequencyEn", "Frequency EN"),
    ("frequencyPt", "Frequency PT"),
    ("routeEn", "Route EN"),
    ("routePt", "Route PT"),
    ("routesEn", "Routes EN"),
    ("routesPt", "Routes PT"),
    ("concentration", "Concentration"),
    ("shelfLife", "Shelf Life"),
    ("reconstShelfLife", "Reconst Shelf Life"),
    ("mixedShelfBasis", "Mixed Shelf Basis"),
    ("mixedShelfWhyEn", "Mixed Shelf Why EN"),
    ("mixedShelfWhyPt", "Mixed Shelf Why PT"),
    ("scienceAlignment", "Science Alignment"),
    ("evidenceNote", "Evidence Note"),
    ("reviewedAt", "Reviewed At"),
    ("moleculeFormat", "Molecule Format"),
    ("moleculeSource", "Molecule Source"),
    ("moleculeStatus", "Molecule Status"),
    ("moleculeStructure", "Molecule Structure"),
    ("halfLife", "Half Life"),
    ("vialSize", "Vial Size"),
    ("commonDose", "Common Dose"),
    ("primaryRoute", "Primary Route"),
    ("storageTemperature", "Storage Temp"),
    ("regulatoryStatus", "Regulatory Status"),
    ("evidenceGrade", "Evidence Grade"),
    ("safetyGrade", "Safety Grade"),
    ("references", "References"),
)

TEXT_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("description", "Description EN", "Description PT"),
    ("summary", "Summary En", "Summary Pt"),
    ("mechanism", "Mechanism EN", "Mechanism PT"),
    ("usageOverview", "Usage Overview En", "Usage Overview Pt"),
    ("usageProtocol", "Usage Protocol EN", "Usage Protocol PT"),
    ("dosingByObjective", "Dosing By Objective EN", "Dosing By Objective PT"),
    ("dosingProtocol", "Dosing Protocol En", "Dosing Protocol Pt"),
    ("titrationProtocol", "Titration Protocol EN", "Titration Protocol PT"),
    ("cycleInfo", "Cycle Info EN", "Cycle Info PT"),
    ("benefits", "Benefits EN", "Benefits PT"),
    ("risks", "Risks EN", "Risks PT"),
    ("contraindications", "Contraindications EN", "Contraindications PT"),
    ("timeline", "Timeline EN", "Timeline PT"),
    ("expectationTimeline", "Expectation Timeline EN", "Expectation Timeline PT"),
    ("applicationTechnique", "Application Technique EN", "Application Technique PT"),
    ("administrationSteps", "Administration Steps EN", "Administration Steps PT"),
    ("storageInstructions", "Storage Instructions EN", "Storage Instructions PT"),
    ("importantNotes", "Important Notes EN", "Important Notes PT"),
    ("combinations", "Combinations EN", "Combinations PT"),
    ("stacks", "Stacks EN", "Stacks PT"),
    ("faq", "FAQ EN", "FAQ PT"),
    ("reconstitutionSteps", "Reconstitution Steps EN", "Reconstitution Steps PT"),
    ("requiredMaterials", "Required Materials EN", "Required Materials PT"),
    ("drugInteractions", "Drug Interactions EN", "Drug Interactions PT"),
    ("foodTiming", "Food Timing EN", "Food Timing PT"),
    ("consensus", "Consensus EN", "Consensus PT"),
)

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def category_slug(name: str) -> str:
    """A URL slug from the category's English name. The name itself is not rewritten."""
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def quote_guide(row: dict[str, object], guard: NameGuard) -> GuideChange | None:
    """One quoted record. A missing fact is null plus a gap. Numbers are not parsed from text."""
    slug = _plain(row.get("Slug"))
    name = _plain(row.get("Name"))
    if slug is None or name is None or not _SLUG.match(slug):
        return None
    if _blocked(guard, slug) or _blocked(guard, name):
        return None
    gaps: list[str] = []
    scalars = _scalars(row, guard, gaps)
    texts = _texts(row, guard, gaps)
    reconstitution = _table(row.get("Reconstitution Table"), "reconstitution", gaps)
    syringe = _object(row.get("Syringe Example"), "syringe", gaps)
    protocol_tiers = _tiers(row.get("Protocol Tiers"), gaps)
    blend_components = _blends(row.get("blendComponents"), gaps)
    category = _category(row.get("category"), guard, gaps)
    if row.get("hasImages") is True:
        gaps.append("images")
    if row.get("hadProtocolSource") is True and "protocolTiers.source" not in gaps:
        gaps.append("protocolTiers.source")
    extra = row.get("extraGaps")
    if isinstance(extra, list):
        for item in extra:
            if isinstance(item, str) and item not in gaps:
                gaps.append(item)
    if row.get("hasMoleculeDescriptions") is True:
        gaps.append("moleculeDescriptions")
    published = row.get("Published") is True
    insights = quote_insights(row.get("Insights"), guard)
    if row.get("Insights") is not None and insights is None:
        gaps.append("insights")
    return GuideChange(
        slug=slug,
        name=name,
        published=published,
        category_slug=category[0],
        category_name_en=category[1],
        category_name_pt=category[2],
        category_color=category[3],
        scalars=scalars,
        texts=texts,
        reconstitution=reconstitution,
        syringe=syringe,
        protocol_tiers=protocol_tiers,
        blend_components=blend_components,
        gaps=tuple(dict.fromkeys(gaps)),
        insights=insights,
    )


def quote_insights(raw: object, guard: NameGuard) -> dict[str, Json] | None:
    """Structured guide insights.

    Empty and null leaves are omitted. A blocked name drops the block.
    """
    if not isinstance(raw, dict):
        return None
    if _blocked(guard, json.dumps(raw, default=str)):
        return None
    filled = _filled(raw)
    if not isinstance(filled, dict):
        return None
    return filled


def technical_figure(left: Json | None, right: Json | None, third: Json | None) -> Json | None:
    """A measured figure. Agreement stands. A disagreement keeps only the third measurement."""
    if left is None:
        return right
    if right is None or left == right:
        return left
    return third


def keep_cycles(*groups: list[dict[str, Json]]) -> list[dict[str, Json]]:
    """Every described cycle is kept. A second guide does not replace the first."""
    kept: list[dict[str, Json]] = []
    for group in groups:
        kept.extend(group)
    return kept


def _filled(value: object) -> Json | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return _number(value) if not isinstance(value, bool) else value
    if isinstance(value, list):
        items: list[Json] = [
            item for item in (_filled(entry) for entry in value) if item is not None
        ]
        return items or None
    if isinstance(value, dict):
        kept: dict[str, Json] = {}
        for key, item in value.items():
            if not isinstance(key, str) or key.strip() == "":
                continue
            filled = _filled(item)
            if filled is not None:
                kept[key] = filled
        return kept or None
    return None


def _scalars(row: dict[str, object], guard: NameGuard, gaps: list[str]) -> dict[str, Json]:
    scalars: dict[str, Json] = {}
    for key, column in NUMBER_FIELDS:
        number = _number(row.get(column))
        if number is None:
            gaps.append(f"scalars.{key}")
        scalars[key] = number
    for key, column in STRING_FIELDS:
        scalars[key] = _text_value(row.get(column), f"scalars.{key}", guard, gaps)
    return scalars


def _texts(row: dict[str, object], guard: NameGuard, gaps: list[str]) -> dict[str, Json]:
    texts: dict[str, Json] = {}
    for key, en_column, pt_column in TEXT_FIELDS:
        en = _text_value(row.get(en_column), f"texts.{key}.en", guard, gaps)
        pt = _text_value(row.get(pt_column), f"texts.{key}.pt", guard, gaps)
        texts[key] = {"en": en, "pt": pt}
    return texts


def _text_value(value: object, path: str, guard: NameGuard, gaps: list[str]) -> str | None:
    text = _plain(value)
    if text is None:
        gaps.append(path)
        return None
    if _blocked(guard, text):
        gaps.append(path)
        return None
    return text


def _category(
    value: object, guard: NameGuard, gaps: list[str]
) -> tuple[str, str, str, str | None]:
    if not isinstance(value, dict):
        gaps.append("category")
        return "", "", "", None
    record = cast(dict[str, object], value)
    name_en = _plain(record.get("nameEn"))
    name_pt = _plain(record.get("namePt"))
    if (
        name_en is None
        or name_pt is None
        or _blocked(guard, name_en)
        or _blocked(guard, name_pt)
    ):
        gaps.append("category")
        return "", "", "", None
    slug = category_slug(name_en)
    if not _SLUG.match(slug):
        gaps.append("category")
        return "", "", "", None
    color = _plain(record.get("color"))
    if color is None:
        return slug, name_en, name_pt, None
    if _HEX.match(color) is None or _blocked(guard, color):
        gaps.append("category.color")
        return slug, name_en, name_pt, None
    return slug, name_en, name_pt, color.lower()


def _table(value: object, path: str, gaps: list[str]) -> Json:
    parsed = _parse(value)
    if not isinstance(parsed, list) or len(parsed) == 0:
        gaps.append(path)
        return None
    rows: list[Json] = []
    for item in parsed:
        if not isinstance(item, dict):
            gaps.append(path)
            return None
        rows.append(_scalars_of(cast(dict[str, object], item)))
    return rows


def _object(value: object, path: str, gaps: list[str]) -> Json:
    parsed = _parse(value)
    if not isinstance(parsed, dict) or len(parsed) == 0:
        gaps.append(path)
        return None
    return _scalars_of(cast(dict[str, object], parsed))


def _tiers(value: object, gaps: list[str]) -> Json:
    parsed = _parse(value)
    if not isinstance(parsed, list) or len(parsed) == 0:
        gaps.append("protocolTiers")
        return None
    tiers: list[Json] = []
    dropped_source = False
    for item in parsed:
        if not isinstance(item, dict):
            gaps.append("protocolTiers")
            return None
        record = dict(cast(dict[str, object], item))
        source = record.pop("source", None)
        if _plain(source) is not None:
            dropped_source = True
        tiers.append(_scalars_of(record))
    if dropped_source:
        gaps.append("protocolTiers.source")
    return tiers


def _blends(value: object, gaps: list[str]) -> Json:
    if value is None:
        gaps.append("blendComponents")
        return None
    if not isinstance(value, list):
        gaps.append("blendComponents")
        return None
    components: list[Json] = []
    for item in value:
        if not isinstance(item, dict):
            gaps.append("blendComponents")
            return None
        record = cast(dict[str, object], item)
        slug = _plain(record.get("slug"))
        name = _plain(record.get("name"))
        if slug is None or name is None:
            gaps.append("blendComponents")
            return None
        components.append({"slug": slug, "name": name})
    return components


def _scalars_of(record: dict[str, object]) -> dict[str, Json]:
    kept: dict[str, Json] = {}
    for key, item in record.items():
        if isinstance(item, str):
            kept[str(key)] = item
        elif isinstance(item, bool):
            continue
        elif isinstance(item, (int, float)) and (
            not isinstance(item, float) or math.isfinite(item)
        ):
            number = _number(item)
            if number is not None:
                kept[str(key)] = number
    return kept


def _parse(value: object) -> object | None:
    if isinstance(value, str):
        if value.strip() == "":
            return None
        try:
            return cast(object, json.loads(value))
        except json.JSONDecodeError:
            return None
    return value


def _number(value: object) -> Json | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if value.is_integer():
            return int(value)
    return value


def _plain(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if stripped == "":
        return None
    return stripped


def _blocked(guard: NameGuard, text: str) -> bool:
    return guard.matching_field(text) is not None
