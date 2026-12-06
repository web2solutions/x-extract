"""Evidence is a quote. It is not a page and it is not a working value."""

from dataclasses import dataclass
from typing import Literal

SourceClass = Literal["chemistry", "publication", "catalog", "community", "snapshot"]
RecordKind = Literal["compound", "stack", "blend", "comparison"]
ProgramKind = Literal["template", "logged_session", "social_post"]


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    record_id: str
    source_key: str
    source_class: SourceClass
    locator: str
    span: str
    field: str


@dataclass(frozen=True, slots=True)
class Gap:
    code: str
    field: str
    detail: str


@dataclass(frozen=True, slots=True)
class Proposal:
    evidence_id: str
    field: str
    value: str
    span: str
    model_version: str
    suggested_identity: str | None = None


@dataclass(frozen=True, slots=True)
class IdentityRecord:
    record_id: str
    name: str
    kind: RecordKind
    cid: str | None = None
    cas: str | None = None
    inchikey: str | None = None
    suggested_identity: str | None = None


@dataclass(frozen=True, slots=True)
class ProgramExercise:
    name: str
    set_count: int
    rep_range: str
    rest: str | None = None


@dataclass(frozen=True, slots=True)
class ProgramDay:
    label: str
    exercises: tuple[ProgramExercise, ...]


@dataclass(frozen=True, slots=True)
class ProgramDraft:
    source_key: str
    external_id: str
    title: str
    span: str
    kind: ProgramKind
    days: tuple[ProgramDay, ...]


@dataclass(frozen=True, slots=True)
class ConfirmedValue:
    record_id: str
    field: str
    value: str
    span: str


def food_number(field: str) -> bool:
    """A food or nutrient figure is not a training target."""
    return field.split(".", 1)[0] in {"food", "nutrient", "nutrients"}
