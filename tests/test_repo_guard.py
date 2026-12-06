from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD_FILE = Path.home() / ".config" / "x-nurse" / "name-guard"


def test_committed_files_avoid_guarded_names() -> None:
    if not GUARD_FILE.is_file():
        pytest.skip("name guard file is absent on this machine")
    patterns = [
        line.strip().casefold()
        for line in GUARD_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    offenders: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        skipped = {".venv", ".git", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__"}
        if skipped.intersection(path.parts) or path.suffix == ".pyc":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").casefold()
        for pattern in patterns:
            if pattern in text:
                offenders.append(str(path.relative_to(ROOT)))
                break
    assert offenders == []