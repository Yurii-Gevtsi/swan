#!/usr/bin/env python3
"""File every new library record into the map group registry.

Run by finalize-data.ps1 before build-map-event-groups.py. A record that belongs to an
existing object, type or topic joins that group and appears in its marker's details; any
other record starts a new object group, i.e. a new marker. New groups get their icon once:
the icon type their object fits, or the general marker.

Records already in the registry are never moved. Weekly records the agent tied to a group
by name (`mapGroupUk` in the weekly input) arrive through `--hints`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_groups as mg  # noqa: E402


DEFAULT_EVENTS = mg.REPO_ROOT / "data" / "final" / "osint_events.json"
DEFAULT_REPORTS = mg.REPO_ROOT / "data" / "map_vessel_reports.json.txt"
DEFAULT_HINTS = mg.REPO_ROOT / "data" / "map_group_hints.json.txt"
DEFAULT_LOG = mg.REPO_ROOT / "data" / "final" / "map_group_assignments.txt"


def period_report_ids(path: Path) -> set[str]:
    """Rows of period summaries stay library-only and are not filed as markers."""
    if not path.exists():
        return set()
    reports = json.loads(path.read_text(encoding="utf-8"))
    return {eid for row in reports.get("periodReports", []) for eid in [row["summary"], *row["derivedRows"]]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=DEFAULT_EVENTS)
    parser.add_argument("--registry", type=Path, default=mg.REGISTRY_PATH)
    parser.add_argument("--reports", type=Path, default=DEFAULT_REPORTS)
    parser.add_argument("--hints", type=Path, default=DEFAULT_HINTS)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    events = json.loads(args.events.read_text(encoding="utf-8-sig"))["events"]
    registry = mg.load_registry(args.registry)
    by_id = {e["id"]: e for e in events}
    hints = json.loads(args.hints.read_text(encoding="utf-8")) if args.hints.exists() else {}

    missing_icons = 0
    for group in registry["groups"]:
        if not group.get("markerIcon"):
            group["markerIcon"] = mg.group_icon(group, [by_id[i] for i in group["eventIds"] if i in by_id])
            missing_icons += 1

    results = mg.assign_events(registry, events, period_report_ids(args.reports), hints)
    joined = [r for r in results if not r[3]]
    created = [r for r in results if r[3]]
    lines = [f"Нових записів у бібліотеці: {len(results)}",
             f"Додано до наявних груп (без нового маркера): {len(joined)}",
             f"Створено нових груп (новий маркер): {len(created)}", ""]
    for event, group, reason, is_new in results:
        verb = "НОВА ГРУПА" if is_new else "до групи"
        lines.append(f"{event['date']} | {event.get('titleUk')} -> {verb} «{group['nameUk']}» "
                     f"[{reason}; іконка {group.get('markerIcon')}]")
    stale = sum(1 for g in registry["groups"] for i in g["eventIds"] if i not in by_id)
    lines += ["", f"Посилань реєстру на записи, яких немає в бібліотеці: {stale}"]

    print("\n".join(lines[:3]))
    print(f"Icons assigned to existing groups without one: {missing_icons}")
    if args.dry_run:
        print("\n".join(lines[4:]))
        print("Dry run: registry not written.")
        return 0
    mg.save_registry(registry, args.registry)
    if hints:
        used = {e["id"] for e, *_ in results} | {i for g in registry["groups"] for i in g["eventIds"]}
        remaining = {k: v for k, v in hints.items() if k not in used}
        args.hints.write_text(json.dumps(remaining, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.log.parent.mkdir(parents=True, exist_ok=True)
    args.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Groups in registry: {len(registry['groups'])} "
          f"({dict(Counter(g.get('origin', 'workbook') for g in registry['groups']))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
