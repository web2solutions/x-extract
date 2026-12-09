"""The only writer of a change set. It does not invent a fact the evidence does not state."""

from dataclasses import dataclass

from x_extract.change_set import (
    Action,
    ChangeSet,
    Citation,
    CompoundChange,
    Conflict,
    GuideChange,
    ProgramChange,
    ProgramDayRow,
    ProgramExerciseRow,
    WorkingValue,
)
from x_extract.cycle import CycleOutcome, CycleRequest, estimate
from x_extract.evidence import (
    ConfirmedValue,
    Evidence,
    Gap,
    IdentityRecord,
    ProgramDraft,
    Proposal,
    RecordKind,
    food_number,
)
from x_extract.holdout import HoldoutReport, ModelVersionGate
from x_extract.identity import Cluster, cluster_records
from x_extract.name_guard import NameGuard

_IDENTITY_FIELDS = frozenset({"name", "cid", "cas", "inchikey", "kind"})
_TEXT_LIMIT = 120


@dataclass(frozen=True, slots=True)
class CycleJob:
    record_id: str
    request: CycleRequest


@dataclass(frozen=True, slots=True)
class Incoming:
    evidence: tuple[Evidence, ...] = ()
    proposals: tuple[Proposal, ...] = ()
    programs: tuple[ProgramDraft, ...] = ()
    cycles: tuple[CycleJob, ...] = ()
    confirmed: tuple[ConfirmedValue, ...] = ()
    existing_identities: frozenset[str] = frozenset()
    retire_identities: tuple[str, ...] = ()
    holdout: HoldoutReport | None = None


@dataclass(frozen=True, slots=True)
class Resolution:
    change_set: ChangeSet | None
    gaps: tuple[Gap, ...]
    refusal: str | None


class Resolver:
    """Resolves identity, keeps conflicts, computes the cycle estimate, and runs the name guard."""

    def __init__(self, guard: NameGuard, gate: ModelVersionGate) -> None:
        self._guard = guard
        self._gate = gate

    def resolve(self, incoming: Incoming) -> Resolution:
        if incoming.proposals and (
            not self._gate.allows(incoming.holdout)
            or incoming.holdout is None
            or any(item.model_version != incoming.holdout.version for item in incoming.proposals)
        ):
            return Resolution(
                None,
                (Gap("model", "model", "model version has not passed the holdout"),),
                "holdout",
            )
        gaps: list[Gap] = []
        accepted = _accepted(incoming, gaps)
        records = _records(accepted, gaps)
        grouped = cluster_records(records)
        blocked = _blocked(records, grouped.clusters, gaps)
        for record_id in grouped.non_compounds:
            gaps.append(
                Gap(
                    "identity",
                    record_id,
                    "a stack, blend, or comparison is not a compound",
                )
            )
        for left, right in grouped.collisions:
            gaps.append(
                Gap("identity", left, f"chemistry keys contradict a shared name with {right}")
            )
        by_record = {record.record_id: record for record in records}
        compounds: list[CompoundChange] = []
        for group in grouped.clusters:
            active = tuple(record_id for record_id in group.record_ids if record_id not in blocked)
            if not active or group.identity.startswith("name:"):
                if group.identity == "name:":
                    detail = "the record has no identity"
                else:
                    detail = "a missing chemistry key blocks the insert"
                gaps.append(Gap("identity", group.record_ids[0], detail))
                continue
            compounds.append(
                _compound(group, active, by_record, accepted, incoming, gaps)
            )
        compounds.extend(_retirements(incoming.retire_identities))
        programs: list[ProgramChange] = []
        for draft in incoming.programs:
            built = _program(draft)
            if isinstance(built, Gap):
                gaps.append(built)
            else:
                programs.append(built)
        change_set = ChangeSet(
            compounds=tuple(compounds),
            programs=tuple(programs),
            gaps=tuple(f"{gap.field}: {gap.detail}" for gap in gaps),
        )
        guarded = self._guard.matching_field(change_set.to_dict())
        if guarded is not None:
            return Resolution(
                None,
                (*gaps, Gap("name_guard", guarded, "a guarded name matched")),
                "name guard",
            )
        return Resolution(change_set, tuple(gaps), None)

    def write_guides(self, guides: tuple[GuideChange, ...]) -> Resolution:
        """The only writer of a peptide-guide change set. A guarded name writes nothing."""
        change_set = ChangeSet(
            compounds=(),
            programs=(),
            gaps=tuple(f"{item.slug}:{gap}" for item in guides for gap in item.gaps),
            guides=guides,
        )
        guarded = self._guard.matching_field(change_set.to_dict())
        if guarded is not None:
            return Resolution(
                None,
                (Gap("name_guard", guarded, "a guarded name matched"),),
                "name guard",
            )
        return Resolution(change_set, (), None)


def _accepted(
    incoming: Incoming, gaps: list[Gap]
) -> tuple[tuple[Proposal, Evidence], ...]:
    usable: dict[str, Evidence] = {}
    for evidence in incoming.evidence:
        if not evidence.source_key or "://" in evidence.source_key or "://" in evidence.locator:
            gaps.append(Gap("locator", evidence.field, "the source key must stay opaque"))
            continue
        usable[evidence.evidence_id] = evidence
    accepted: list[tuple[Proposal, Evidence]] = []
    for proposal in incoming.proposals:
        matched = usable.get(proposal.evidence_id)
        if (
            matched is None
            or proposal.span == ""
            or proposal.span not in matched.span
            or proposal.value == ""
            or proposal.value not in proposal.span
        ):
            gaps.append(Gap("span", proposal.field, "the span is not in the evidence"))
            continue
        if food_number(proposal.field):
            gaps.append(Gap("food", proposal.field, "a food number is not a training target"))
            continue
        accepted.append((proposal, matched))
    return tuple(accepted)


def _records(
    accepted: tuple[tuple[Proposal, Evidence], ...], gaps: list[Gap]
) -> tuple[IdentityRecord, ...]:
    grouped: dict[str, list[tuple[Proposal, Evidence]]] = {}
    for proposal, evidence in accepted:
        if proposal.field in _IDENTITY_FIELDS:
            grouped.setdefault(evidence.record_id, []).append((proposal, evidence))
    records: list[IdentityRecord] = []
    for record_id, pairs in grouped.items():
        suggestion = next(
            (proposal.suggested_identity for proposal, _ in pairs if proposal.suggested_identity),
            None,
        )
        kind_value = _unique(pairs, "kind")
        if kind_value not in {"compound", "stack", "blend", "comparison"}:
            gaps.append(Gap("identity", record_id, "kind is not in the evidence"))
            continue
        records.append(
            IdentityRecord(
                record_id=record_id,
                name=_unique(pairs, "name") or "",
                kind=_kind(kind_value),
                cid=_unique(pairs, "cid"),
                cas=_unique(pairs, "cas"),
                inchikey=_unique(pairs, "inchikey"),
                suggested_identity=suggestion,
            )
        )
        for field in ("name", "cid", "cas", "inchikey"):
            values = {proposal.value for proposal, _ in pairs if proposal.field == field}
            if len(values) > 1:
                gaps.append(Gap("identity", record_id, f"{field} values disagree"))
    return tuple(records)


def _unique(pairs: list[tuple[Proposal, Evidence]], field: str) -> str | None:
    values = {proposal.value for proposal, _ in pairs if proposal.field == field}
    if len(values) == 1:
        return next(iter(values))
    return None


def _kind(value: str | None) -> RecordKind:
    if value == "stack":
        return "stack"
    if value == "blend":
        return "blend"
    if value == "comparison":
        return "comparison"
    return "compound"


def _blocked(
    records: tuple[IdentityRecord, ...],
    clusters: tuple[Cluster, ...],
    gaps: list[Gap],
) -> set[str]:
    by_id = {record.record_id: record for record in records}
    owners = {record_id: group for group in clusters for record_id in group.record_ids}
    blocked: set[str] = set()
    for record in records:
        if record.kind != "compound" or record.suggested_identity is None:
            continue
        target = by_id.get(record.suggested_identity)
        own = owners.get(record.record_id)
        other = owners.get(record.suggested_identity) if target is not None else None
        agreed = (
            target is not None
            and own is not None
            and other is not None
            and own.identity == other.identity
        )
        if agreed:
            continue
        gaps.append(Gap("identity", record.record_id, "uncertain identity was not merged"))
        if not _has_key(record):
            blocked.add(record.record_id)
        if target is not None and not _has_key(target):
            blocked.add(target.record_id)
    return blocked


def _has_key(record: IdentityRecord) -> bool:
    return any(
        value is not None and value.strip() != ""
        for value in (record.cid, record.cas, record.inchikey)
    )


def _compound(
    group: Cluster,
    active: tuple[str, ...],
    by_record: dict[str, IdentityRecord],
    accepted: tuple[tuple[Proposal, Evidence], ...],
    incoming: Incoming,
    gaps: list[Gap],
) -> CompoundChange:
    members = [by_record[record_id] for record_id in active]
    names = [record.name for record in members if record.name]
    name = names[0] if names else group.identity
    aliases = tuple(dict.fromkeys(item for item in names[1:] if item != name))
    cid = next((record.cid for record in members if record.cid), None)
    cas = next((record.cas for record in members if record.cas), None)
    inchikey = next((record.inchikey for record in members if record.inchikey), None)
    owned = [pair for pair in accepted if pair[1].record_id in active]
    related = [pair for pair in owned if pair[0].field not in _IDENTITY_FIELDS]
    citations = _citations(owned, cid)
    record_spans = _record_spans(accepted, active)
    confirmed = _confirmed_map(active, incoming.confirmed, record_spans, gaps)
    working, conflicts, unapplied = _values(related, confirmed)
    cycle_rows = []
    compound_gaps: list[str] = []
    for job in incoming.cycles:
        if job.record_id not in active:
            continue
        missing = _unquoted_cycle(job.request, record_spans)
        if missing is not None:
            compound_gaps.append(missing)
            gaps.append(Gap("cycle", job.record_id, missing))
            continue
        outcome: CycleOutcome = estimate(job.request)
        if outcome.row is None:
            detail = outcome.gap or "cycle estimate omitted"
            compound_gaps.append(detail)
            gaps.append(Gap("cycle", job.record_id, detail))
        else:
            cycle_rows.append(outcome.row)
    if group.identity in incoming.existing_identities:
        action: Action = "update"
    else:
        action = "insert"
    return CompoundChange(
        action=action,
        identity=group.identity,
        name=name,
        aliases=aliases,
        cid=cid,
        cas=cas,
        inchikey=inchikey,
        name_spans=_name_spans(accepted, active, name),
        working=working,
        citations=citations,
        conflicts=conflicts,
        unapplied=unapplied,
        gaps=tuple(compound_gaps),
        cycle=tuple(cycle_rows),
    )


def _citations(
    owned: list[tuple[Proposal, Evidence]], cid: str | None
) -> tuple[Citation, ...]:
    spans_by_source: dict[tuple[str, str], list[str]] = {}
    for _, evidence in owned:
        key = (evidence.source_key, evidence.source_class)
        bucket = spans_by_source.setdefault(key, [])
        if evidence.span not in bucket:
            bucket.append(evidence.span)
    citations: list[Citation] = []
    for (source_key, source_class), spans in spans_by_source.items():
        citations.append(
            Citation(
                source_key=source_key,
                source_class=source_class,
                public_id=cid if source_class == "chemistry" else None,
                spans=tuple(spans),
            )
        )
    return tuple(citations)


def _name_spans(
    accepted: tuple[tuple[Proposal, Evidence], ...],
    active: tuple[str, ...],
    name: str,
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            proposal.span
            for proposal, evidence in accepted
            if evidence.record_id in active
            and proposal.field == "name"
            and proposal.value == name
        )
    )


def _record_spans(
    accepted: tuple[tuple[Proposal, Evidence], ...],
    active: tuple[str, ...],
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            evidence.span for _, evidence in accepted if evidence.record_id in active
        )
    )


def _unquoted_cycle(request: CycleRequest, spans: tuple[str, ...]) -> str | None:
    required = (
        ("dose", request.dose_text),
        ("frequency", request.frequency),
        ("duration", request.duration_text),
    )
    for label, text in required:
        if text == "" or not any(text in span for span in spans):
            return f"{label} is not in the evidence"
    return None


def _confirmed_map(
    active: tuple[str, ...],
    confirmed: tuple[ConfirmedValue, ...],
    evidence_spans: tuple[str, ...],
    gaps: list[Gap],
) -> dict[str, ConfirmedValue]:
    chosen: dict[str, ConfirmedValue] = {}
    for item in confirmed:
        if item.record_id not in active:
            continue
        quoted = (
            item.value != ""
            and item.span != ""
            and item.value in item.span
            and any(item.span in span for span in evidence_spans)
        )
        if not quoted:
            gaps.append(Gap("confirmed", item.field, "the confirmed value is not in the evidence"))
            continue
        chosen[item.field] = item
    return chosen


def _values(
    related: list[tuple[Proposal, Evidence]],
    confirmed: dict[str, ConfirmedValue],
) -> tuple[
    tuple[WorkingValue, ...], tuple[Conflict, ...], tuple[tuple[str, str, str, str], ...]
]:
    by_field: dict[str, list[tuple[str, str, str]]] = {}
    for proposal, evidence in related:
        by_field.setdefault(proposal.field, []).append(
            (evidence.source_key, proposal.value, proposal.span)
        )
    working: list[WorkingValue] = []
    conflicts: list[Conflict] = []
    unapplied: list[tuple[str, str, str, str]] = []
    for field, pairs in by_field.items():
        if field in confirmed:
            item = confirmed[field]
            spans = tuple(
                dict.fromkeys(
                    (item.span, *(span for _, value, span in pairs if value == item.value))
                )
            )
            keys = tuple(
                dict.fromkeys(source_key for source_key, value, _ in pairs if value == item.value)
            )
            working.append(WorkingValue(field, item.value, keys, spans, True))
            unapplied.extend(
                (field, value, source_key, span)
                for source_key, value, span in pairs
                if value != item.value
            )
            continue
        distinct = {value for _, value, _ in pairs}
        keys = tuple(dict.fromkeys(source_key for source_key, _, _ in pairs))
        if len(distinct) == 1:
            spans = tuple(dict.fromkeys(span for _, _, span in pairs))
            working.append(WorkingValue(field, next(iter(distinct)), keys, spans))
        else:
            conflicts.append(Conflict(field, tuple(pairs)))
    covered = set(by_field)
    for field, item in confirmed.items():
        if field in covered:
            continue
        working.append(WorkingValue(field, item.value, (), (item.span,), True))
    return tuple(working), tuple(conflicts), tuple(unapplied)


def _retirements(identities: tuple[str, ...]) -> tuple[CompoundChange, ...]:
    return tuple(
        CompoundChange(
            action="retire",
            identity=identity,
            name="",
            aliases=(),
            cid=None,
            cas=None,
            inchikey=None,
            name_spans=(),
            working=(),
            citations=(),
            conflicts=(),
            unapplied=(),
            gaps=(),
            cycle=(),
        )
        for identity in identities
    )


def _program(draft: ProgramDraft) -> ProgramChange | Gap:
    if draft.kind != "template":
        return Gap("program", draft.external_id, "a logged session or social post is rejected")
    if not draft.source_key or "://" in draft.source_key or not draft.external_id:
        return Gap("program", draft.external_id, "the source key must stay opaque")
    if not _quoted(draft.title, draft.span):
        return Gap("program", "title", "the program title is rejected")
    if not draft.days:
        return Gap("program", draft.external_id, "the program has no days")
    days: list[ProgramDayRow] = []
    for day in draft.days:
        if not _quoted(day.label, draft.span):
            return Gap("program", "day", "a program day label is rejected")
        exercises: list[ProgramExerciseRow] = []
        for exercise in day.exercises:
            if exercise.set_count < 1 or not _quoted(exercise.name, draft.span):
                return Gap("program", "exercise", "a program exercise is rejected")
            if str(exercise.set_count) not in draft.span:
                return Gap("program", "sets", "a program set count is rejected")
            if not exercise.rep_range or exercise.rep_range not in draft.span:
                return Gap("program", "reps", "a program rep range is rejected")
            if exercise.rest is not None and exercise.rest not in draft.span:
                return Gap("program", "rest", "a program rest value is rejected")
            exercises.append(
                ProgramExerciseRow(
                    name=exercise.name,
                    set_count=exercise.set_count,
                    rep_range=exercise.rep_range,
                    rest=exercise.rest,
                )
            )
        days.append(ProgramDayRow(day.label, tuple(exercises)))
    return ProgramChange(
        action="insert",
        source_key=draft.source_key,
        external_id=draft.external_id,
        title=draft.title,
        span=draft.span,
        days=tuple(days),
    )


def _quoted(text: str, span: str) -> bool:
    return text != "" and len(text) <= _TEXT_LIMIT and text in span
