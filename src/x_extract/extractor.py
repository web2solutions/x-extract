"""Propose a fact only when the evidence quotes it."""

from x_extract.evidence import Evidence, Gap, Proposal, food_number
from x_extract.holdout import HoldoutReport, ModelVersionGate


class TrainableExtractor:
    """A proposal without a span in the evidence is rejected. Food numbers are never filled."""

    def __init__(self, gate: ModelVersionGate) -> None:
        self._gate = gate

    def propose(
        self,
        evidence: Evidence,
        value: str,
        field: str,
        span: str,
        report: HoldoutReport | None,
        suggested_identity: str | None = None,
    ) -> Proposal | Gap:
        if not self._gate.allows(report) or report is None:
            return Gap("model", field, "model version has not passed the holdout")
        if food_number(field):
            return Gap("food", field, "a food number is not a training target")
        if span == "" or span not in evidence.span or value == "" or value not in span:
            return Gap("span", field, "the span is not in the evidence")
        return Proposal(
            evidence_id=evidence.evidence_id,
            field=field,
            value=value,
            span=span,
            model_version=report.version,
            suggested_identity=suggested_identity,
        )
