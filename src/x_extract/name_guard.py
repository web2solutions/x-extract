"""Refuse a payload that contains a guarded name. The match is not echoed."""

from pathlib import Path
from typing import cast


class NameGuard:
    """Loads patterns from a file outside the repository."""

    def __init__(self, patterns: tuple[str, ...]) -> None:
        self._patterns = tuple(pattern.casefold() for pattern in patterns if pattern.strip())

    @classmethod
    def from_file(cls, path: Path) -> "NameGuard":
        if not path.is_file():
            raise FileNotFoundError(path)
        patterns: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                patterns.append(stripped)
        return cls(tuple(patterns))

    def matching_field(self, payload: object) -> str | None:
        return self._walk(payload, "change_set")

    def _walk(self, value: object, path: str) -> str | None:
        if isinstance(value, str):
            folded = value.casefold()
            for pattern in self._patterns:
                if pattern in folded:
                    return path
            return None
        if isinstance(value, dict):
            mapping = cast(dict[object, object], value)
            for key, item in mapping.items():
                found = self._walk(item, f"{path}.{key}")
                if found is not None:
                    return found
            return None
        if isinstance(value, list):
            items = cast(list[object], value)
            for index, item in enumerate(items):
                found = self._walk(item, f"{path}[{index}]")
                if found is not None:
                    return found
            return None
        return None
