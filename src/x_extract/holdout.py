"""A new model version emits nothing until compounds it was not trained on pass."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HoldoutReport:
    version: str
    passed: bool
    trained_compound_ids: frozenset[str]
    checked_compound_ids: frozenset[str]


class ModelVersionGate:
    """Allows one model version when its check set is disjoint from its training set."""

    def allows(self, report: HoldoutReport | None) -> bool:
        if report is None or report.version == "" or not report.passed:
            return False
        if not report.checked_compound_ids:
            return False
        return report.trained_compound_ids.isdisjoint(report.checked_compound_ids)
