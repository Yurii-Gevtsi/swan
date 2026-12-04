#!/usr/bin/env python3
"""Build the "attack totals" region layer from the published events.

For every Russian region the layer lists the days with recorded strikes and the records
on each day: the same records the map shows as markers. The layer is rebuilt on every
publish (finalize-data.ps1), so it always agrees with the markers, and the app scopes
both to the chosen period. A record counts when it is a strike (not a sanctions action,
fuel-shortage or information report) and its location lies in a Russian region of the
basemap (records at sea belong to no region).

The JSON shape is unchanged from the earlier Wikipedia-based layer, so released app
versions keep reading it.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, OrderedDict, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import map_groups as mg

REPO_ROOT = Path(__file__).resolve().parents[1]
NOT_STRIKES = {"map_marker_fuel_crisis.png", "map_marker_information.png", "map_marker_sanctions.png"}
# A generalized or scattered coastal location may fall just outside its region's outline.
NEAREST_REGION_KM = 30.0
MAX_OBJECTS = 8


def load_basemap(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8").removeprefix("var BASEMAP = ").rstrip(";\n"))
    regions = []
    for area in payload.get("admin1", []):
        iso = area.get("iso") or ""
        rings = [ring for polygon in area.get("polygons", []) for ring in polygon]
        points = [p for ring in rings for p in ring if isinstance(p, list) and len(p) >= 2]
        if not iso.startswith("RU-") or not points:
            continue
        regions.append({
            "iso": iso, "name": area.get("name") or iso, "polygons": area["polygons"],
            "bbox": (min(p[0] for p in points), min(p[1] for p in points),
                     max(p[0] for p in points), max(p[1] for p in points)),
            "center": (round(sum(p[1] for p in points) / len(points), 5),
                       round(sum(p[0] for p in points) / len(points), 5)),
        })
    return regions


def in_ring(lng: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_region(lng: float, lat: float, region: dict[str, Any]) -> bool:
    west, south, east, north = region["bbox"]
    if not (west <= lng <= east and south <= lat <= north):
        return False
    for polygon in region["polygons"]:
        if polygon and in_ring(lng, lat, polygon[0]) and not any(in_ring(lng, lat, hole) for hole in polygon[1:]):
            return True
    return False


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def region_of(lat: float, lng: float, regions: list[dict[str, Any]]) -> dict[str, Any] | None:
    for region in regions:
        if in_region(lng, lat, region):
            return region
    margin = NEAREST_REGION_KM / 111.0
    best, best_km = None, NEAREST_REGION_KM
    for region in regions:
        west, south, east, north = region["bbox"]
        if not (west - 2 * margin <= lng <= east + 2 * margin and south - margin <= lat <= north + margin):
            continue
        for polygon in region["polygons"]:
            for point in polygon[0] if polygon else ():
                km = distance_km(lat, lng, point[1], point[0])
                if km < best_km:
                    best, best_km = region, km
    return best


def is_strike(event: dict[str, Any]) -> bool:
    sanctions = mg.is_sanctions(event)
    return not sanctions and mg.classify_icon(event, sanctions=sanctions) not in NOT_STRIKES


def region_names(paths: list[Path]) -> dict[str, str]:
    """Ukrainian region names by ISO code from the bundled regional snapshots."""
    names: dict[str, str] = {}
    for path in paths:
        if path.is_file():
            for region in json.loads(path.read_text(encoding="utf-8-sig")).get("regions", []):
                if region.get("iso") and region.get("regionNameUk"):
                    names.setdefault(region["iso"], region["regionNameUk"])
    return names


def build(events: list[dict[str, Any]], regions: list[dict[str, Any]], names_uk: dict[str, str]) -> dict[str, Any]:
    by_region: dict[str, list[dict[str, Any]]] = defaultdict(list)
    strikes = [e for e in events if is_strike(e)]  # the app shows every record, whatever its review status
    located: list[tuple[dict[str, Any], str | None]] = []
    for event in strikes:
        try:
            region = region_of(float(event["lat"]), float(event["lng"]), regions)
        except (KeyError, TypeError, ValueError):
            region = None
        located.append((event, region["iso"] if region else None))
    # A record's regionId names its region; the outline most of that region's records fall in
    # gives its ISO code. This keeps scattered Krasnodar records out of the enclosed Adygea.
    votes: dict[str, Counter] = defaultdict(Counter)
    for event, iso in located:
        if event.get("regionId") and iso:
            votes[event["regionId"]][iso] += 1
    region_iso = {region_id: counts.most_common(1)[0][0] for region_id, counts in votes.items()}
    outside = 0
    for event, iso in located:
        iso = region_iso.get(event.get("regionId") or "", iso)
        if iso is None:
            outside += 1
            continue
        by_region[iso].append(event)

    by_iso = {region["iso"]: region for region in regions}
    layer = []
    for iso, records in by_region.items():
        region = by_iso[iso]
        days: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            days[str(record["date"])[:10]].append(record)
        dates = []
        for date in sorted(days):
            day = sorted(days[date], key=lambda e: e["id"])
            dates.append({
                "date": date,
                "targetCount": len(day),
                "objects": list(OrderedDict.fromkeys(e.get("titleUk") or e["id"] for e in day))[:MAX_OBJECTS],
                "objectsEn": list(OrderedDict.fromkeys(e.get("titleEn") or e["id"] for e in day))[:MAX_OBJECTS],
                "eventIds": [e["id"] for e in day],
                "citationNumbers": [],
                "sourceRows": [],
            })
        layer.append({
            "regionId": f"attack_total_{iso.lower().replace('-', '_')}",
            "regionNameUk": names_uk.get(iso, region["name"]),
            "regionNameEn": region["name"],
            "iso": iso,
            "lat": region["center"][0],
            "lng": region["center"][1],
            "attackCount": len(dates),
            "targetCount": len(records),
            "dates": dates,
        })
    layer.sort(key=lambda item: (-item["attackCount"], item["regionNameEn"]))
    return {
        "schemaVersion": 1,
        "datasetId": "region_attack_totals_from_events",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "sourceId": "source_black_swan_event_records",
        "sourceUrl": "https://gy-signal-studio.web.app/methodology.html",
        "metric": "strike_days_and_records_by_region_from_map_events",
        "metricDescriptionUk": "Дні з ударами та кількість записів про удари в регіоні — ті самі записи, що на мапі "
                               "маркерами, у межах вибраного періоду. Санкційні дії, паливні та інформаційні "
                               "повідомлення не враховуються; події в морі не належать жодному регіону.",
        "metricDescriptionEn": "Days with strikes and the number of strike records in the region: the same records "
                               "the map shows as markers, within the selected period. Sanctions actions, fuel and "
                               "information reports are not counted; events at sea belong to no region.",
        "regionCount": len(layer),
        "attackDayCount": sum(item["attackCount"] for item in layer),
        "targetRowCount": sum(item["targetCount"] for item in layer),
        "skippedRowsWithoutRussianRegion": outside,
        "regions": layer,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", default="data/final/osint_events.json")
    parser.add_argument("--output", default="data/final/region_attack_totals_2026.json")
    parser.add_argument("--asset-output", default="app/src/main/assets/region_attack_totals_2026.json")
    parser.add_argument("--basemap", default="app/src/main/assets/basemap.js")
    args = parser.parse_args()

    events_path = Path(args.events) if Path(args.events).is_absolute() else REPO_ROOT / args.events
    events = json.loads(events_path.read_text(encoding="utf-8-sig")).get("events", [])
    assets = REPO_ROOT / "app" / "src" / "main" / "assets"
    names = region_names([assets / "fuel_shortage_regions_2026.json", assets / "regional_budget_stress_2026.json"])
    payload = build(events, load_basemap(REPO_ROOT / args.basemap), names)
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    for target in (REPO_ROOT / args.output, REPO_ROOT / args.asset_output):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(encoded, encoding="utf-8")
    print(f"Region attack totals: {payload['regionCount']} regions, {payload['attackDayCount']} strike days, "
          f"{payload['targetRowCount']} records; {payload['skippedRowsWithoutRussianRegion']} records outside "
          f"any Russian region (at sea or without coordinates)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
