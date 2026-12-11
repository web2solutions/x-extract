"""Normalize SARMs, supplies, and stacks.

The page address stays outside this repository. Callers pass local files.
A dose written as a range stays a minimum and a maximum.
"""

from __future__ import annotations

import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from x_extract.name_guard import NameGuard

Row = dict[str, object]

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+(?:[.,]\d+)?)"
_DOSE = re.compile(
    rf"~?\s*(?P<low>{_NUM})\s*(?:[–—-]\s*(?P<high>{_NUM}))?\s*"
    rf"(?P<unit>%|[A-Za-zµμ]{{1,12}})(?P<rest>.*)$"
)
_SPAN = re.compile(r"(\d+)\s*[–—-]\s*(\d+)")
_KINDS = {"sarm": "SARM", "ancillary-pct": "supply"}
_CATEGORIES = {
    "SARM": ("sarms", "SARMs", "SARMs"),
    "supply": ("insumos", "Supplies", "Insumos"),
}
_GOAL_ORDER = (
    "cognitive",
    "recovery",
    "hormone",
    "aesthetics",
    "muscle-gain",
    "fat-loss",
)
_NOTICE = (
    "Not a prescription, not a dose offer, and not a substitute for professional care."
)
_EMPTY = "$undefined"


def catalog_records(page: str) -> list[Row]:
    """The compound array embedded in a saved index page, or nothing."""
    marker = 'compounds\\":'
    at = page.find(marker)
    if at < 0:
        return []
    raw = page[at + len(marker) :]
    raw = raw.replace("\\\\", "\u0000").replace('\\"', '"').replace("\u0000", "\\")
    try:
        decoded, _ = json.JSONDecoder(strict=False).raw_decode(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(decoded, list):
        return []
    items = cast(list[object], decoded)
    return [cast(Row, item) for item in items if isinstance(item, dict)]


def quote_catalog(records: list[Row], guard: NameGuard | None = None) -> list[Row]:
    """SARMs and supplies only. Every other class is left out."""
    quoted: list[Row] = []
    for record in records:
        row = _product(record)
        if row is None:
            continue
        if guard is not None and guard.matching_field(row) is not None:
            continue
        quoted.append(row)
    quoted.sort(key=lambda item: str(item["slug"]))
    return quoted


def quote_stack_page(
    page: str,
    slug: str,
    categories: list[str],
    known: set[str],
    guard: NameGuard | None = None,
) -> Row | None:
    """One stack page. The buy block is never read."""
    if not _SLUG.fullmatch(slug):
        return None
    name = _element_text(page, "h1")
    if name == "" or (guard is not None and guard.matching_field(name) is not None):
        return None
    summary = _summary(page, guard)
    members = _members(page, known, guard)
    phases = _phases(members)
    row: Row = {
        "slug": slug,
        "name": name[:160],
        "categories": [item for item in categories if _SLUG.fullmatch(item)],
        "risk": _risk(page),
        "summary": summary,
        "phases": phases,
        "members": members,
    }
    if guard is not None and guard.matching_field(row) is not None:
        return None
    return row


def write_seeds(
    index_html: Path,
    pages: Path,
    goals: Path,
    catalog_out: Path,
    stacks_out: Path,
    guard: NameGuard | None = None,
) -> tuple[int, int]:
    """Write the two seed files from local pages. Returns the two counts."""
    products = quote_catalog(catalog_records(index_html.read_text(encoding="utf-8")), guard)
    known = {str(row["slug"]) for row in products}
    known.update(_index_slugs(index_html.read_text(encoding="utf-8")))
    goal_of = _goals(goals)
    stacks: list[Row] = []
    for path in sorted(pages.glob("*.html")):
        slug = path.stem
        row = quote_stack_page(
            path.read_text(encoding="utf-8", errors="replace"),
            slug,
            goal_of.get(slug, []),
            known,
            guard,
        )
        if row is not None:
            stacks.append(row)
    stacks.sort(key=lambda item: str(item["slug"]))
    _dump(catalog_out, products, guard)
    _dump(stacks_out, stacks, guard)
    return len(products), len(stacks)


def main(argv: list[str]) -> int:
    if len(argv) != 6:
        print(
            "usage: stacks INDEX_HTML PAGES_DIR GOALS_DIR CATALOG_JSON STACKS_JSON",
            file=sys.stderr,
        )
        return 2
    guard_path = Path.home() / ".config" / "x-nurse" / "name-guard"
    guard = NameGuard.from_file(guard_path) if guard_path.is_file() else None
    products, stacks = write_seeds(
        Path(argv[1]), Path(argv[2]), Path(argv[3]), Path(argv[4]), Path(argv[5]), guard
    )
    print(f"products {products} stacks {stacks}")
    return 0


def _dump(path: Path, rows: list[Row], guard: NameGuard | None) -> None:
    compact = cast(list[Row], _compact(rows))
    if guard is not None and guard.matching_field(compact) is not None:
        raise RuntimeError(f"{path.name} matched a guarded name")
    path.write_text(json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _compact(value: object) -> object:
    """Leave out a key the page did not state. A stated zero stays."""
    if isinstance(value, list):
        items = cast(list[object], value)
        return [_compact(item) for item in items]
    if isinstance(value, dict):
        mapping = cast(dict[str, object], value)
        return {
            key: _compact(item)
            for key, item in mapping.items()
            if item is not None
        }
    return value


def _index_slugs(page: str) -> set[str]:
    slugs: set[str] = set()
    for row in catalog_records(page):
        slug = row.get("slug")
        if isinstance(slug, str):
            slugs.add(slug)
    return slugs


def _goals(directory: Path) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    if not directory.is_dir():
        return found
    for goal in _GOAL_ORDER:
        page = directory / f"{goal}.html"
        if not page.is_file():
            continue
        text = page.read_text(encoding="utf-8", errors="replace")
        for slug in set(re.findall(r"/stacks/([a-z0-9-]+)", text)):
            found.setdefault(slug, []).append(goal)
    return found


def _product(record: Row) -> Row | None:
    parsed = _mapping(record.get("parsedData"))
    kind = _KINDS.get(_text(parsed.get("compoundType")) or "")
    slug = _text(record.get("slug"))
    name = _text(parsed.get("name"))
    if kind is None or slug is None or name is None or not _SLUG.fullmatch(slug):
        return None
    category = _CATEGORIES[kind]
    return {
        "externalId": None,
        "slug": slug,
        "name": name[:160],
        "type": kind,
        "synonyms": _synonyms(parsed.get("aliases")),
        "productClass": _short(parsed.get("subtype"), 120),
        "categorySlug": category[0],
        "categoryNameEn": category[1],
        "categoryNamePt": category[2],
        "halfLife": _short(parsed.get("halfLifeDisplay"), 120),
        "primaryRoute": _short(parsed.get("preferredRoute"), 40),
        "doseFrequency": _frequency(parsed.get("doseFrequency")),
        "cycleMinWeeks": _whole(parsed.get("cycleMinWeeks")),
        "cycleMaxWeeks": _whole(parsed.get("cycleMaxWeeks")),
        "pctRequired": parsed.get("pctRequired") is True,
        "ancillaryRequired": parsed.get("ancillaryRequired") is True,
        "weeklyDecayFactor": _figure(parsed.get("weeklyDecayFactor")),
        "maxEfficacyWeeks": _whole(parsed.get("maxEfficacyWeeks")),
        "muscleGrowthScore": _score(parsed.get("muscleGrowthScore")),
        "fatLossScore": _score(parsed.get("fatLossScore")),
        "strengthScore": _score(parsed.get("strengthScore")),
        "enduranceScore": _score(parsed.get("enduranceScore")),
        "recoveryScore": _score(parsed.get("recoveryScore")),
        "cognitionScore": _score(parsed.get("cognitionScore")),
        "leanMassGainPerWeekMaleLb": _figure(parsed.get("leanMassGainPerWeekMaleLb")),
        "leanMassGainPerWeekFemaleLb": _figure(parsed.get("leanMassGainPerWeekFemaleLb")),
        "fatLossPerWeekMaleLb": _figure(parsed.get("fatLossPerWeekMaleLb")),
        "fatLossPerWeekFemaleLb": _figure(parsed.get("fatLossPerWeekFemaleLb")),
        "sourceNotes": None,
    }


def _members(page: str, known: set[str], guard: NameGuard | None) -> list[Row]:
    members: list[Row] = []
    for table in re.findall(r"<table[\s\S]*?</table>", page, flags=re.IGNORECASE):
        rows = [
            _cells(row)
            for row in re.findall(r"<tr[\s\S]*?</tr>", table, flags=re.IGNORECASE)
        ]
        if not rows:
            continue
        header = [cell.casefold() for cell in rows[0]]
        columns = _columns(header)
        if columns is None:
            continue
        for cells in rows[1:]:
            member = _member(cells, columns, known, guard)
            if member is not None:
                members.append(member)
    return members


@dataclass(frozen=True)
class _Columns:
    compound: int
    dose: int
    frequency: int
    notes: int
    method: int
    span: int
    span_kind: str


def _columns(header: list[str]) -> _Columns | None:
    index = {name: position for position, name in enumerate(header)}
    if "dose" not in index or "compound" not in index:
        return None
    if "week" in index:
        kind, span = "week", index["week"]
    elif "day" in index:
        kind, span = "day", index["day"]
    else:
        kind, span = "", -1
    return _Columns(
        compound=index["compound"],
        dose=index["dose"],
        frequency=index.get("frequency", -1),
        notes=index.get("notes", -1),
        method=index.get("method", -1),
        span=span,
        span_kind=kind,
    )


def _member(
    cells: list[str],
    columns: _Columns,
    known: set[str],
    guard: NameGuard | None,
) -> Row | None:
    name = _at(cells, columns.compound)
    parsed = _dose(_at(cells, columns.dose))
    if name == "" or parsed is None:
        return None
    slug = _choose_slug(name, known)
    if not _SLUG.fullmatch(slug):
        return None
    low, high, unit, rest = parsed
    week_from, week_to = _span_of(_at(cells, columns.span))
    kind = columns.span_kind if week_from is not None and columns.span_kind else "week"
    note = _note(
        rest,
        _at(cells, columns.notes),
        _at(cells, columns.method),
        guard=guard,
    )
    return {
        "slug": slug,
        "name": name[:160],
        "weekFrom": week_from,
        "weekTo": week_to,
        "span": kind,
        "doseMin": low,
        "doseMax": high,
        "unit": unit,
        "frequency": _short_text(_at(cells, columns.frequency), 120, guard),
        "note": note,
    }


def _phases(members: list[Row]) -> list[Row]:
    phases: list[Row] = []
    seen: set[tuple[object, object, object]] = set()
    for member in members:
        key = (member["span"], member["weekFrom"], member["weekTo"])
        if member["weekFrom"] is None or key in seen:
            continue
        seen.add(key)
        start = int(cast(int, member["weekFrom"]))
        end = int(cast(int, member["weekTo"]))
        kind = "Dias" if member["span"] == "day" else "Semanas"
        phases.append(
            {
                "label": f"{kind} {start}–{end}",
                "weekFrom": start,
                "weekTo": end,
                "span": member["span"],
            }
        )
    return phases


def _dose(cell: str) -> tuple[float, float, str, str] | None:
    match = _DOSE.match(cell.strip())
    if match is None:
        return None
    low = _numeric(match.group("low"))
    high = _numeric(match.group("high")) if match.group("high") else low
    if low is None or high is None or low > high or low < 0:
        return None
    unit = match.group("unit").replace("µ", "u").replace("μ", "u")
    return low, high, unit, match.group("rest").strip()


def _span_of(cell: str) -> tuple[int | None, int | None]:
    if cell == "":
        return None, None
    match = _SPAN.search(cell)
    if match is None:
        single = re.fullmatch(r"\d+", cell.strip())
        if single is None:
            return None, None
        number = int(single.group(0))
        return (number, number) if number >= 1 else (None, None)
    start, end = int(match.group(1)), int(match.group(2))
    if start < 1 or start > end:
        return None, None
    return start, end


def _choose_slug(name: str, known: set[str]) -> str:
    """Keep the whole name. A shorter known slug is not a substitute for a blend row."""
    slug = _slugify(name)
    if ("/" in name or "+" in name) and slug not in known:
        return slug
    return slug


def _slugify(name: str) -> str:
    lowered = name.casefold().replace("μ", "u").replace("µ", "u")
    return re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")[:120].strip("-")


def _summary(page: str, guard: NameGuard | None) -> str:
    match = re.search(r'name="description"\s+content="([^"]*)"', page, flags=re.IGNORECASE)
    text = html.unescape(match.group(1)) if match else ""
    text = " ".join(text.split())
    if text == "" or _blocked(text, guard) or len(text) > 400:
        return _NOTICE
    return text


def _risk(page: str) -> str | None:
    match = re.search(r"Risk:\s*(?:<!--\s*-->)?\s*([A-Za-z][A-Za-z ]{0,30})", page)
    if match is None:
        return None
    return " ".join(match.group(1).split())


def _element_text(page: str, tag: str) -> str:
    match = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", page, flags=re.IGNORECASE | re.DOTALL)
    if match is None:
        return ""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", match.group(1))).split())


def _cells(row: str) -> list[str]:
    found = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.IGNORECASE | re.DOTALL)
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split()) for cell in found]


def _at(cells: list[str], index: int) -> str:
    if index < 0 or index >= len(cells):
        return ""
    return cells[index]


def _note(*parts: str, guard: NameGuard | None) -> str | None:
    bits = [" ".join(part.split()) for part in parts if part.strip()]
    text = " ".join(bits).strip(" ;")
    if text == "" or _blocked(text, guard):
        return None
    return text[:240]


def _short_text(value: str, limit: int, guard: NameGuard | None) -> str | None:
    text = " ".join(value.split())
    if text == "" or _blocked(text, guard):
        return None
    return text[:limit]


def _blocked(value: str, guard: NameGuard | None) -> bool:
    folded = value.casefold()
    if "://" in folded or "www." in folded:
        return True
    return guard is not None and guard.matching_field(value) is not None


def _mapping(value: object) -> Row:
    if isinstance(value, dict):
        return cast(Row, value)
    return {}


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if cleaned == "" or cleaned == _EMPTY:
        return None
    return cleaned


def _short(value: object, limit: int) -> str | None:
    text = _text(value)
    return None if text is None else text[:limit]


def _frequency(value: object) -> str | None:
    text = _text(value)
    if text is None or not re.fullmatch(r"[a-z0-9-]{1,40}", text):
        return None
    return text


def _synonyms(value: object) -> list[str]:
    parts: list[object] = []
    if isinstance(value, str):
        parts.extend(value.split(","))
    elif isinstance(value, list):
        parts.extend(cast(list[object], value))
    else:
        return []
    synonyms: list[str] = []
    for part in parts:
        text = _text(part)
        if text is None or _blocked(text, None) or len(text) > 80:
            continue
        synonyms.append(text)
    return synonyms[:12]


def _whole(value: object) -> int | None:
    number = _figure(value)
    if number is None or number < 0 or not number.is_integer():
        return None
    return int(number)


def _score(value: object) -> int | None:
    number = _whole(value)
    if number is None or number > 10:
        return None
    return number


def _figure(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = _text(value)
    if text is None:
        return None
    try:
        return _numeric(text)
    except ValueError:
        return None


def _numeric(text: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
        return float(text.replace(",", ""))
    return float(text.replace(",", "."))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
