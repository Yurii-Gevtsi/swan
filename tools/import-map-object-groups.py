#!/usr/bin/env python3
"""Import the curated map-object grouping workbook into a persistent data file.

The workbook ("Записи_та_джерела_згруповано") has a "Записи" sheet that lists
every library record (title, date, sources) and a "Групи" sheet whose rows
assign each record, by its "Записи" row number, to a named group with a level:
a specific object, an object type or a report topic.

Rows are resolved to event ids by title and date, not by position, so the
import fails loudly if the workbook was exported from a different snapshot.
English names already present in the output file are kept; ``--names-en``
adds or replaces them from a ``nameUk<TAB>nameEn`` file.

The output is the map group registry that assign-map-groups.py keeps extending. A
re-import replaces the workbook's groups, keeps each group's icon, and keeps groups the
pipeline created for records the workbook does not list.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import sys

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_groups as mg  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVENTS = REPO_ROOT / "data" / "final" / "osint_events.json"
# `.json.txt`: finalize-data.ps1 deletes stray *.json files under data/.
DEFAULT_OUTPUT = REPO_ROOT / "data" / "map_object_groups.json.txt"
DEFAULT_NAMES_EN = REPO_ROOT / "data" / "map_object_group_names_en.tsv"

LEVELS = {
    "Конкретний об’єкт": "object",
    "Тип об’єктів": "type",
    "Тема повідомлень": "topic",
}
GROUPS_SHEET = "Групи"
RECORDS_SHEET = "Записи"


def text(value) -> str:
    return "" if value is None else str(value).strip()


def day(value) -> str:
    return value.strftime("%Y-%m-%d") if hasattr(value, "strftime") else text(value)[:10]


def group_key(level: str, name_uk: str) -> str:
    return f"{level}_" + hashlib.sha256(f"{level}|{name_uk}".encode("utf-8")).hexdigest()[:12]


def read_records(sheet) -> dict[int, tuple[str, str]]:
    rows = sheet.iter_rows(values_only=True)
    header = [text(v) for v in next(rows)]
    if header[:2] != ["Назва", "Дата"]:
        raise ValueError(f"Unexpected '{RECORDS_SHEET}' header: {header}")
    return {index: (text(row[0]), day(row[1])) for index, row in enumerate(rows, start=2)}


def read_groups(sheet) -> list[dict]:
    groups, current, header_seen = [], None, False
    for row in sheet.iter_rows(values_only=True):
        cells = [text(v) for v in row[:6]] + [""] * (6 - len(row[:6]))
        if not header_seen:
            header_seen = cells[0].startswith("Група") and cells[4].startswith("Рядок")
            continue
        name, count, _date, _url, source_row, level = cells
        if not name and not source_row:
            continue
        if count and not source_row:
            if level not in LEVELS:
                raise ValueError(f"Unknown grouping level {level!r} for group {name!r}")
            current = {"nameUk": name, "level": LEVELS[level], "expected": int(float(count)), "rows": []}
            groups.append(current)
        elif source_row:
            if current is None:
                raise ValueError(f"Record row {source_row} precedes any group header")
            current["rows"].append(int(float(source_row)))
    if not header_seen:
        raise ValueError(f"Header row not found in '{GROUPS_SHEET}'")
    return groups


def read_names_en(path: Path | None) -> dict[str, str]:
    if not path or not path.exists():
        return {}
    names = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "\t" in line:
            uk, en = line.split("\t", 1)
            if uk.strip() and en.strip():
                names[uk.strip()] = en.strip()
    return names


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--xlsx", type=Path, required=True)
    parser.add_argument("--events", type=Path, default=DEFAULT_EVENTS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--names-en", type=Path, default=DEFAULT_NAMES_EN)
    args = parser.parse_args()

    workbook = openpyxl.load_workbook(args.xlsx, read_only=True, data_only=True)
    records = read_records(workbook[RECORDS_SHEET])
    groups = read_groups(workbook[GROUPS_SHEET])

    events = json.loads(args.events.read_text(encoding="utf-8-sig"))["events"]
    by_label = defaultdict(list)
    for event in events:
        by_label[(text(event.get("titleUk")), event["date"])].append(event)

    # Identical title+date pairs are resolved in snapshot order, matching the export order.
    taken: Counter = Counter()
    row_to_id = {}
    for row, label in sorted(records.items()):
        candidates = by_label.get(label, [])
        if taken[label] >= len(candidates):
            raise ValueError(f"'{RECORDS_SHEET}' row {row} {label} has no matching event")
        row_to_id[row] = candidates[taken[label]]["id"]
        taken[label] += 1

    problems = [f"{g['nameUk']}: expected {g['expected']}, listed {len(g['rows'])}"
                for g in groups if g["expected"] != len(g["rows"])]
    assigned = Counter(row for g in groups for row in g["rows"])
    problems += [f"row {row} assigned {n} times" for row, n in assigned.items() if n > 1]
    problems += [f"row {row} missing from '{RECORDS_SHEET}'" for row in assigned if row not in row_to_id]
    keys = Counter(group_key(g["level"], g["nameUk"]) for g in groups)
    problems += [f"duplicate group name {k}" for k, n in keys.items() if n > 1]
    if problems:
        raise ValueError("Workbook is inconsistent:\n  " + "\n  ".join(problems))

    previous_groups = mg.load_registry(args.output)["groups"]
    previous = {g["nameUk"]: g.get("nameEn") for g in previous_groups}
    previous_icons = {g["key"]: g["markerIcon"] for g in previous_groups if g.get("markerIcon")}
    names_en = {**{k: v for k, v in previous.items() if v}, **read_names_en(args.names_en)}

    events_by_id = {e["id"]: e for e in events}
    output_groups = []
    for g in groups:
        ids = [row_to_id[row] for row in g["rows"]]
        output_groups.append({
            "key": group_key(g["level"], g["nameUk"]),
            "level": g["level"],
            "nameUk": g["nameUk"],
            "nameEn": names_en.get(g["nameUk"]),
            "eventIds": ids,
        })
    missing_en = [g for g in output_groups if not g["nameEn"]]
    for g in missing_en:
        # Fall back to a member whose Ukrainian title is the group name, else the newest member.
        members = [events_by_id[i] for i in g["eventIds"]]
        exact = [e for e in members if text(e.get("titleUk")) == g["nameUk"]]
        g["nameEn"] = max(exact or members, key=lambda e: e["date"])["titleEn"]
    for g in output_groups:
        g["origin"] = "workbook"
        g["markerIcon"] = previous_icons.get(g["key"]) or mg.group_icon(
            g, [events_by_id[i] for i in g["eventIds"]])

    # Groups the pipeline added for records outside the workbook stay, minus those records.
    listed = set(row_to_id.values())
    kept = []
    for g in previous_groups:
        if g.get("origin") in {"auto", "agent"}:
            g["eventIds"] = [i for i in g["eventIds"] if i not in listed]
            if g["eventIds"]:
                kept.append(g)
    output_groups += kept

    payload = {
        "sourceWorkbook": args.xlsx.name,
        "importedAt": datetime.now(timezone.utc).isoformat(),
        "groups": output_groups,
    }
    mg.save_registry(payload, args.output)
    unassigned = len(events) - len(assigned)
    print(f"Groups: {len(output_groups)} ({dict(Counter(g['level'] for g in output_groups))}); "
          f"kept from the pipeline: {len(kept)}")
    print(f"Records assigned: {len(assigned)}; library events not in workbook: {unassigned}")
    print(f"English names from member titles: {len(missing_en)}")
    for g in missing_en:
        if not any(text(events_by_id[i].get("titleUk")) == g["nameUk"] for i in g["eventIds"]):
            print(f"  no curated English name: {g['nameUk']}")


if __name__ == "__main__":
    main()
