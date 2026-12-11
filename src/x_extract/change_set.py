"""The change set is the only artifact the product import applies."""

import json
from dataclasses import dataclass
from typing import Literal

from x_extract.cycle import CycleRow

Action = Literal["insert", "update", "retire"]
Json = None | str | int | float | bool | list["Json"] | dict[str, "Json"]


@dataclass(frozen=True, slots=True)
class Citation:
    source_key: str
    source_class: str
    public_id: str | None = None
    title: str | None = None
    journal: str | None = None
    year: str | None = None
    spans: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkingValue:
    field: str
    value: str
    source_keys: tuple[str, ...]
    spans: tuple[str, ...]
    confirmed: bool = False


@dataclass(frozen=True, slots=True)
class Conflict:
    field: str
    values: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True, slots=True)
class ProgramExerciseRow:
    name: str
    set_count: int
    rep_range: str
    rest: str | None


@dataclass(frozen=True, slots=True)
class ProgramDayRow:
    label: str
    exercises: tuple[ProgramExerciseRow, ...]


@dataclass(frozen=True, slots=True)
class CompoundChange:
    action: Action
    identity: str
    name: str
    aliases: tuple[str, ...]
    cid: str | None
    cas: str | None
    inchikey: str | None
    name_spans: tuple[str, ...]
    working: tuple[WorkingValue, ...]
    citations: tuple[Citation, ...]
    conflicts: tuple[Conflict, ...]
    unapplied: tuple[tuple[str, str, str, str], ...]
    gaps: tuple[str, ...]
    cycle: tuple[CycleRow, ...]


@dataclass(frozen=True, slots=True)
class ProgramChange:
    action: Action
    source_key: str
    external_id: str
    title: str
    span: str
    days: tuple[ProgramDayRow, ...]


@dataclass(frozen=True, slots=True)
class GuideChange:
    """One quoted peptide-guide record. Numbers stay numbers. A missing fact is null."""

    slug: str
    name: str
    published: bool
    category_slug: str
    category_name_en: str
    category_name_pt: str
    category_color: str | None
    scalars: dict[str, Json]
    texts: dict[str, Json]
    reconstitution: Json
    syringe: Json
    protocol_tiers: Json
    blend_components: Json
    gaps: tuple[str, ...]
    insights: dict[str, Json] | None = None


@dataclass(frozen=True, slots=True)
class ChangeSet:
    compounds: tuple[CompoundChange, ...]
    programs: tuple[ProgramChange, ...]
    gaps: tuple[str, ...]
    guides: tuple[GuideChange, ...] = ()

    def to_dict(self) -> dict[str, Json]:
        return {
            "compounds": [_compound(item) for item in self.compounds],
            "programs": [_program(item) for item in self.programs],
            "gaps": list(self.gaps),
            "guides": [_guide(item) for item in self.guides],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"


def _compound(item: CompoundChange) -> dict[str, Json]:
    return {
        "action": item.action,
        "identity": item.identity,
        "name": item.name,
        "name_spans": list(item.name_spans),
        "aliases": list(item.aliases),
        "cid": item.cid,
        "cas": item.cas,
        "inchikey": item.inchikey,
        "working": [
            {
                "field": value.field,
                "value": value.value,
                "source_keys": list(value.source_keys),
                "spans": list(value.spans),
                "confirmed": value.confirmed,
            }
            for value in item.working
        ],
        "citations": [
            {
                "source_key": citation.source_key,
                "source_class": citation.source_class,
                "public_id": citation.public_id,
                "title": citation.title,
                "journal": citation.journal,
                "year": citation.year,
                "spans": list(citation.spans),
            }
            for citation in item.citations
        ],
        "conflicts": [
            {
                "field": conflict.field,
                "values": [
                    {"source_key": source_key, "value": value, "span": span}
                    for source_key, value, span in conflict.values
                ],
            }
            for conflict in item.conflicts
        ],
        "unapplied": [
            {"field": field, "value": value, "source_key": source_key, "span": span}
            for field, value, source_key, span in item.unapplied
        ],
        "gaps": list(item.gaps),
        "cycle": [_cycle(row) for row in item.cycle],
    }


def _cycle(row: CycleRow) -> dict[str, Json]:
    return {
        "level": row.level,
        "amount_low_mg": row.amount_low_mg,
        "amount_high_mg": row.amount_high_mg,
        "vials_low": row.vials_low,
        "vials_high": row.vials_high,
        "unit_price_low_usd": row.unit_price_low_usd,
        "unit_price_high_usd": row.unit_price_high_usd,
        "price_low_used": row.price_low_used,
        "price_high_used": row.price_high_used,
        "total_low_usd": row.total_low_usd,
        "total_high_usd": row.total_high_usd,
        "dose_text": row.dose_text,
        "frequency": row.frequency,
        "duration_text": row.duration_text,
        "label": row.label,
        "notice": row.notice,
    }


def _guide(item: GuideChange) -> dict[str, Json]:
    body: dict[str, Json] = {
        "slug": item.slug,
        "name": item.name,
        "published": item.published,
        "category": {
            "slug": item.category_slug,
            "nameEn": item.category_name_en,
            "namePt": item.category_name_pt,
            "color": item.category_color,
        },
        "scalars": item.scalars,
        "texts": item.texts,
        "reconstitution": item.reconstitution,
        "syringe": item.syringe,
        "protocolTiers": item.protocol_tiers,
        "blendComponents": item.blend_components,
        "gaps": list(item.gaps),
    }
    if item.insights is not None:
        body["insights"] = item.insights
    return body


def _program(item: ProgramChange) -> dict[str, Json]:
    return {
        "action": item.action,
        "source_key": item.source_key,
        "external_id": item.external_id,
        "title": item.title,
        "span": item.span,
        "days": [
            {
                "label": day.label,
                "exercises": [
                    {
                        "name": exercise.name,
                        "set_count": exercise.set_count,
                        "rep_range": exercise.rep_range,
                        "rest": exercise.rest,
                    }
                    for exercise in day.exercises
                ],
            }
            for day in item.days
        ],
    }
