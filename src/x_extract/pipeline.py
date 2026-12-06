"""Runs the pipeline. A missing secret stops the run before any output is written."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from x_extract.evidence import Evidence, Gap, Proposal
from x_extract.resolver import Incoming, Resolution, Resolver


@dataclass(frozen=True, slots=True)
class RunResult:
    resolution: Resolution | None
    refusal: str | None


class Pipeline:
    """Checks secrets, then asks the resolver for the only change set."""

    def __init__(
        self,
        resolver: Resolver,
        required_secrets: tuple[str, ...],
        environ: Mapping[str, str],
    ) -> None:
        self._resolver = resolver
        self._required = required_secrets
        self._environ = environ

    def run(self, incoming: Incoming, output: Path | None = None) -> RunResult:
        missing = tuple(name for name in self._required if not self._environ.get(name))
        if missing:
            return RunResult(None, "missing secret")
        leaked = _leaks(self._secret_values(), _blobs(incoming))
        if leaked:
            return RunResult(None, "a secret was copied into the evidence")
        resolution = self._resolver.resolve(incoming)
        if resolution.change_set is None or output is None:
            return RunResult(resolution, resolution.refusal)
        output.write_text(resolution.change_set.to_json(), encoding="utf-8")
        return RunResult(resolution, None)

    def _secret_values(self) -> tuple[str, ...]:
        values = [self._environ[name] for name in self._required if self._environ.get(name)]
        return tuple(values)


def _blobs(incoming: Incoming) -> tuple[str, ...]:
    texts: list[str] = []
    for evidence in incoming.evidence:
        texts.extend((evidence.span, evidence.source_key, evidence.locator, evidence.field))
    for proposal in incoming.proposals:
        texts.extend((proposal.value, proposal.span, proposal.field))
    for item in incoming.confirmed:
        texts.extend((item.value, item.span, item.field))
    for draft in incoming.programs:
        texts.append(draft.span)
        texts.append(draft.title)
    for job in incoming.cycles:
        request = job.request
        texts.extend(
            (
                request.level,
                request.dose_text,
                request.frequency,
                request.duration_text,
                request.compound_name,
                request.dose_origin,
            )
        )
    return tuple(texts)


def _leaks(secrets: tuple[str, ...], blobs: tuple[str, ...]) -> bool:
    for secret in secrets:
        for blob in blobs:
            if secret in blob:
                return True
    return False


def evidence_without_page(evidence: Evidence, page: str) -> bool:
    """A stored evidence record must not contain the raw page."""
    return page not in evidence.span and page not in evidence.locator


def proposal_or_gap(value: Proposal | Gap) -> bool:
    return isinstance(value, (Proposal, Gap))
