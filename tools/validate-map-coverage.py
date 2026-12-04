#!/usr/bin/env python3
"""Validate that every event can be represented on the map.

The app renders grouped markers from map_event_groups.json and then falls back
to a single marker for any event not consumed by a group. This validator keeps
both layers honest: group definitions must reference real events, coordinate
events must be included in the generated group snapshot, and the simulated UI
must still expose every event after grouping.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


NAVAL_FLEET_CATEGORIES = {
    "MARITIME_ASSET_DISRUPTION",
    "NAVAL_VESSEL_DAMAGE",
    "NAVAL_VESSEL_LOSS",
}


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ValueError(f"{path}: file is missing")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON - {exc}") from exc


def has_coordinates(event: dict[str, Any]) -> bool:
    return isinstance(event.get("lat"), (int, float)) and isinstance(event.get("lng"), (int, float))


def ids_from_group(group: dict[str, Any]) -> set[str]:
    ids = set(group.get("eventIds") or [])
    ids.update(group.get("occurrenceEventIds") or [])
    representative_id = group.get("representativeEventId")
    if representative_id:
        ids.add(representative_id)
    return ids


def simulate_visible_ids(event_ids: set[str], groups: list[dict[str, Any]]) -> set[str]:
    consumed = {eid for g in groups for eid in g["eventIds"] if eid in event_ids}
    markers = {eid for g in groups if g.get("aggregationType") != "PERIOD_REPORT"
               for eid in g["eventIds"] if eid in event_ids}
    return markers | (event_ids - consumed)


def validate_pair(events_path: Path, groups_path: Path) -> list[str]:
    errors: list[str] = []
    events_snapshot = load_json(events_path)
    groups_snapshot = load_json(groups_path)
    events = events_snapshot.get("events")
    groups = groups_snapshot.get("groups")

    if not isinstance(events, list):
        return [f"{events_path}: 'events' must be a list"]
    if not isinstance(groups, list):
        return [f"{groups_path}: 'groups' must be a list"]

    event_ids_in_order = [event.get("id") for event in events]
    duplicate_ids = [event_id for event_id, count in Counter(event_ids_in_order).items() if event_id and count > 1]
    if duplicate_ids:
        errors.append(f"{events_path}: duplicate event ids: {', '.join(sorted(duplicate_ids)[:12])}")

    event_by_id = {event.get("id"): event for event in events if event.get("id")}
    event_ids = set(event_by_id)
    coordinate_ids = {event_id for event_id, event in event_by_id.items() if has_coordinates(event)}
    missing_coordinates = sorted(event_ids - coordinate_ids)
    if missing_coordinates:
        errors.append(
            f"{events_path}: {len(missing_coordinates)} events have no numeric coordinates; "
            f"first ids: {', '.join(missing_coordinates[:12])}"
        )

    grouped_ids: set[str] = set()
    for group in groups:
        grouped_ids.update(ids_from_group(group))

    membership = Counter(eid for g in groups for eid in g["eventIds"])
    if set(membership) != event_ids or any(n != 1 for n in membership.values()):
        errors.append(f"{groups_path}: every original event must belong to exactly one group")
    if len({g["id"] for g in groups}) != len(groups):
        errors.append(f"{groups_path}: duplicate marker IDs")
    asset_owners = {}
    library_only = set()
    for g in groups:
        members = g["eventIds"]
        occurrences = g["occurrenceEventIds"]
        if not members or g["representativeEventId"] not in members or not set(occurrences) <= set(members):
            errors.append(f"{groups_path}: invalid group membership in {g['id']}")
            continue
        if groups_snapshot.get("schemaVersion", 1) < 2 or not set(members) <= event_ids:
            continue
        kind = g.get("aggregationType")
        days = {event_by_id[eid]["date"] for eid in members}
        occurrence_days = [event_by_id[eid]["date"] for eid in occurrences]
        basis = g.get("groupingBasis")
        if basis in {"curated_type", "curated_topic"}:
            # Different objects of one type or topic: every record is an occurrence.
            if sorted(occurrences) != sorted(members) or g["hitCount"] != len(members):
                errors.append(f"{groups_path}: record count disagrees with source rows in {g['id']}")
        elif len(occurrence_days) != len(days) or set(occurrence_days) != days or g["hitCount"] != len(days):
            errors.append(f"{groups_path}: date count disagrees with source rows in {g['id']}")
        if kind == "PERIOD_REPORT":
            library_only.update(members)
            if not g.get("periodStart") or not g.get("periodEnd") or g["periodStart"] > g["periodEnd"]:
                errors.append(f"{groups_path}: invalid period in {g['id']}")
        elif kind == "VESSEL_DAY":
            count = g.get("reportedVesselCount")
            if len(days) != 1 or (count is not None and
                    (type(count) is not int or count < 1 or not (g.get("reportSourceUrl") or "").startswith("https://"))):
                errors.append(f"{groups_path}: invalid daily vessel report in {g['id']}")
        ids = {event_by_id[eid]["assetId"] for eid in members if event_by_id[eid].get("assetId")}
        # Curated groups may hold several assetIds: aliases of one object, or objects of one type.
        # An asset must still never be split across markers.
        many_allowed = str(basis or "").startswith("curated_")
        if (len(ids) > 1 and not many_allowed) or any(asset_owners.setdefault(asset, g["id"]) != g["id"] for asset in ids):
            errors.append(f"{groups_path}: conflicting asset identity in {g['id']}")
    stale_refs = sorted(grouped_ids - event_ids)
    if stale_refs:
        errors.append(
            f"{groups_path}: {len(stale_refs)} group references point to missing events; "
            f"first ids: {', '.join(stale_refs[:12])}"
        )

    missing_from_groups = sorted(coordinate_ids - grouped_ids)
    if missing_from_groups:
        errors.append(
            f"{groups_path}: {len(missing_from_groups)} coordinate events are absent from group definitions; "
            f"first ids: {', '.join(missing_from_groups[:12])}"
        )

    visible_all = simulate_visible_ids(event_ids, groups)
    missing_from_ui = sorted((event_ids - library_only) - visible_all)
    if missing_from_ui:
        errors.append(
            f"{events_path}: {len(missing_from_ui)} events are not visible in all-map simulation; "
            f"first ids: {', '.join(missing_from_ui[:12])}"
        )

    for category in sorted({event.get("category") for event in events if event.get("category")}):
        filtered_ids = {event["id"] for event in events if event.get("category") == category}
        missing_filtered = sorted((filtered_ids - library_only) - simulate_visible_ids(filtered_ids, groups))
        if missing_filtered:
            errors.append(
                f"{events_path}: category {category} hides {len(missing_filtered)} events; "
                f"first ids: {', '.join(missing_filtered[:12])}"
            )

    naval_ids = {event["id"] for event in events if event.get("category") in NAVAL_FLEET_CATEGORIES}
    missing_naval = sorted((naval_ids - library_only) - simulate_visible_ids(naval_ids, groups))
    if missing_naval:
        errors.append(
            f"{events_path}: naval fleet aggregate filter hides {len(missing_naval)} events; "
            f"first ids: {', '.join(missing_naval[:12])}"
        )

    if groups_snapshot.get("eventCount") != len(events):
        errors.append(
            f"{groups_path}: eventCount={groups_snapshot.get('eventCount')} but {events_path} has {len(events)} events"
        )
    if groups_snapshot.get("groupCount") != len(groups):
        errors.append(f"{groups_path}: groupCount={groups_snapshot.get('groupCount')} but groups={len(groups)}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate map marker coverage for final and bundled event data.")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    pairs = [
        (repo_root / "data/final/osint_events.json", repo_root / "data/final/map_event_groups.json"),
        (repo_root / "app/src/main/assets/osint_events.json", repo_root / "app/src/main/assets/map_event_groups.json"),
    ]

    errors: list[str] = []
    for events_path, groups_path in pairs:
        try:
            pair_errors = validate_pair(events_path, groups_path)
        except ValueError as exc:
            pair_errors = [str(exc)]
        errors.extend(pair_errors)

    if errors:
        print("Map coverage validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("Map coverage OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
