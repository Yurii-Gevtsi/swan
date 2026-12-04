#!/usr/bin/env python3
"""Build stable map-object groups and an audit report from app-ready events."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_groups as mg  # noqa: E402
from map_groups import APP_ASSETS, area_names, map_area, normalize_title  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "data" / "final" / "osint_events.json"
DEFAULT_OUTPUT = REPO_ROOT / "data" / "final" / "map_event_groups.json"
DEFAULT_APP_OUTPUT = REPO_ROOT / "app" / "src" / "main" / "assets" / "map_event_groups.json"
DEFAULT_REPORT = REPO_ROOT / "data" / "final" / "map_event_groups_report.txt"

GENERIC_TOKENS = {
    "аеродром", "airport", "airfield", "база", "base", "військовий", "военный",
    "газовий", "газовый", "завод", "factory", "plant", "комплекс", "нафтобаза",
    "нефтебаза", "нафтопереробний", "нефтеперерабатывающий", "нпз", "об'єкт",
    "объект", "object", "підприємство", "предприятие", "промисловий", "industrial",
    "склад", "warehouse", "термінал", "терминал", "terminal", "центр", "center",
    "без", "назви", "нафтовидобувна", "платформа", "каспійське", "море", "родов",
    "родовище", "р-ще", "імені", "ім",
}

SANCTIONS_CATEGORIES = {
    "SANCTIONS_IMPACT", "SHADOW_FLEET_SANCTIONS", "VESSEL_SEIZURE_OR_DETENTION",
    "VESSEL_DEREGISTRATION", "VESSEL_INSPECTION", "VESSEL_FINE",
}

UNNAMED_SHADOW_FLEET_CLUSTERS = {
    "azov_sea_general": {
        "lat": 45.75,
        "lng": 36.90,
    },
    "black_sea_general": {
        "lat": 43.50,
        "lng": 34.00,
    },
}


DEFAULT_CURATED = mg.REGISTRY_PATH

PRECISION_RANK = {"CITY_OR_REGION_ANCHOR": 3, "MARITIME_REGIONAL": 2, "REGION_LEVEL": 1}


def load_curated(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("groups", [])


def curated_representative(members: list[dict], group: dict) -> dict:
    """The record that places and styles the marker: a precise, on-topic, recent one."""
    category_votes = Counter(e["category"] for e in members)
    name = group["nameUk"]
    return max(members, key=lambda e: (
        not str(e.get("eventScope") or "").startswith("SANCTIONS") and "SANCTION" not in e["category"],
        bool(e.get("regionId") or e.get("maritimeAreaId")),
        PRECISION_RANK.get(e.get("precision"), 0),
        category_votes[e["category"]],
        str(e.get("titleUk") or "").strip() == name,
        e["date"], title_score(e),
    ))


def tokens(value: str) -> set[str]:
    return {token for token in normalize_title(value).split() if len(token) >= 2}


def distinctive(title_tokens: set[str]) -> set[str]:
    return {token for token in title_tokens if token not in GENERIC_TOKENS and len(token) >= 3}


def location_key(event: dict[str, Any]) -> str:
    return f"{float(event['lat']):.3f}|{float(event['lng']):.3f}"


def is_shadow_fleet(event: dict[str, Any]) -> bool:
    return (
        event.get("category") == "SHADOW_FLEET_DISRUPTION"
        or "SBS_SHADOW_FLEET_OPERATION" in str(event.get("impactTags") or "")
    )


def is_unnamed_shadow_fleet(event: dict[str, Any]) -> bool:
    if not is_shadow_fleet(event):
        return False
    title = normalize_title(f"{event.get('titleUk') or ''} {event.get('titleEn') or ''}")
    en = normalize_title(event.get("titleEn") or "")
    kinds = {"tanker", "tug", "ship", "vessel", "carrier", "ferry", "watercraft", "танкер", "буксир", "судно", "пором", "суховантаж"}
    return bool(tokens(title) & kinds) and (
        any(marker in title for marker in ("без назви", "unnamed", "untitled", "no name"))
        or en in {"gas tanker", "oil tanker", "tanker", "dry cargo ship", "tug", "ferry"}
    )


def named_shadow_fleet_identity(event: dict[str, Any]) -> str | None:
    if not is_shadow_fleet(event) or is_unnamed_shadow_fleet(event):
        return None
    title = str(event.get("titleUk") or event.get("titleEn") or "")
    quoted = re.search(r"[«\"]([^»\"]+)[»\"]", title)
    if not quoted:
        return None
    prefix = normalize_title(title[:quoted.start()]).split()
    kinds = {"танкер": "tanker", "tanker": "tanker", "буксир": "tug", "tug": "tug",
             "суховантаж": "cargo", "пором": "ferry", "ferry": "ferry", "судно": "vessel", "ship": "vessel"}
    kind = kinds.get(prefix[-1]) if prefix else None
    name = normalize_title(quoted.group(1))
    return f"{kind}|{name}" if kind and name else None


def title_score(event: dict[str, Any]) -> tuple[int, int, int, str]:
    title = str(event.get("titleUk") or event.get("titleEn") or "")
    title_tokens = tokens(title)
    source_count = len({item.strip() for item in str(event.get("sources") or "").split(",") if item.strip()})
    return (len(distinctive(title_tokens)), len(normalize_title(title)), source_count, str(event.get("id") or ""))


AREA_CODES = {"azov_sea_general": "azov", "black_sea_general": "black"}
AREA_LABELS = {"black": ("Чорне море", "Black Sea"), "azov": ("Азовське море", "Sea of Azov"),
               "both": ("Азовське й Чорне моря", "Azov and Black seas")}


def build_groups(events: list[dict], reports: dict, curated: list[dict] | None = None) -> list[dict]:
    daily = {(row["date"], row["area"]): row for row in reports["dailyReports"]}
    if len(daily) != len(reports["dailyReports"]):
        raise ValueError("Duplicate vessel report for the same day and area")
    summaries = {row["summary"]: row for row in daily.values() if row.get("summary")}
    periods = {eid: row for row in reports["periodReports"] for eid in [row["summary"], *row["derivedRows"]]}
    curated_by_key = {g["key"]: g for g in curated or []}
    membership = {}
    for group in curated or []:
        for event_id in group["eventIds"]:
            if membership.setdefault(event_id, group) is not group:
                raise ValueError(f"Event {event_id} is listed in two curated groups")
    groups = defaultdict(list)
    for event in events:
        day = event["date"]
        area = AREA_CODES.get(event.get("maritimeAreaId"))
        summary = summaries.get(event["id"])
        asset = (event.get("assetId") or "").strip()
        title = normalize_title(event.get("titleUk") or event.get("titleEn") or "")
        if event["id"] in periods:
            key = ("period", periods[event["id"]]["summary"])
        elif (group := membership.get(event["id"])) and group["level"] != "object":
            key = ("curated", group["key"], map_area(event))
        elif group:
            key = ("curated", group["key"])
        elif event.get("eventScope") == "SANCTIONS_ENFORCEMENT" or event["category"] in SANCTIONS_CATEGORIES:
            key = ("record", event["id"])
        elif asset:
            key = ("asset", asset)
        elif summary:
            if summary["date"] != day:
                raise ValueError(f"Source report date disagrees with the event: {event['id']}")
            key = ("daily", day, summary["area"])
        elif area and is_unnamed_shadow_fleet(event) and event.get("datePrecision") == "DAY":
            scope = "both" if (day, "both") in daily and (day, area) not in daily else area
            key = ("daily", day, scope)
        elif event.get("maritimeAreaId") and (name := named_shadow_fleet_identity(event)):
            key = ("vessel", event["maritimeAreaId"], name)
        elif distinctive(tokens(title)) and not is_unnamed_shadow_fleet(event):
            key = ("label", event.get("regionId") or event.get("maritimeAreaId") or "",
                   event["category"], location_key(event), title)
        else:
            key = ("record", event["id"])
        groups[key].append(event)

    result = []
    for key, members in groups.items():
        by_date = defaultdict(list)
        for event in members:
            by_date[event["date"]].append(event)
        occurrences = [max(by_date[day], key=title_score) for day in sorted(by_date, reverse=True)]
        representative = max(members, key=title_score)
        extra = {}
        basis = key[0]
        if key[0] == "daily":
            _, day, scope = key
            fact = daily.get((day, scope))
            if fact:
                representative = next((e for e in members if e["id"] == fact.get("summary")), representative)
                extra.update(reportedVesselCount=fact["count"], reportSourceUrl=reports["sources"][fact["source"]])
                if fact.get("noteUk"):
                    extra.update(reportNoteUk=fact["noteUk"], reportNoteEn=fact["noteEn"])
            anchor = UNNAMED_SHADOW_FLEET_CLUSTERS["azov_sea_general" if scope == "azov" else "black_sea_general"]
            uk, en = AREA_LABELS[scope]
            extra.update(aggregationType="VESSEL_DAY", lat=anchor["lat"], lng=anchor["lng"],
                         titleUk=f"Судна тіньового флоту · {day} · {uk}", titleEn=f"Shadow fleet vessels · {day} · {en}")
        elif key[0] == "curated":
            group = curated_by_key[key[1]]
            representative = curated_representative(members, group)
            if group["level"] == "object":
                title_uk, title_en = group["nameUk"], group["nameEn"]
            else:
                area_uk, area_en = area_names(key[2])
                title_uk, title_en = f"{group['nameUk']} · {area_uk}", f"{group['nameEn']} · {area_en}"
                # Different objects of one type: every record is its own occurrence.
                occurrences = sorted(members, key=lambda e: (e["date"], title_score(e)), reverse=True)
            icon = group.get("markerIcon") or mg.group_icon(group, members)
            if not (APP_ASSETS / icon).is_file():
                raise FileNotFoundError(f"Marker icon for {group['nameUk']!r} is missing: {icon}")
            extra.update(titleUk=title_uk, titleEn=title_en, curatedGroupKey=group["key"], markerIcon=icon)
            basis = "curated_" + group["level"]
        elif key[0] == "period":
            fact = periods[key[1]]
            representative = next((e for e in members if e["id"] == fact["summary"]), representative)
            extra.update(aggregationType="PERIOD_REPORT", reportSourceUrl=reports["sources"][fact["source"]],
                         periodStart=fact["start"], periodEnd=fact["end"])
        identity = json.dumps(key, ensure_ascii=False, separators=(",", ":"))
        result.append({
            "id": "map_group_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20],
            "representativeEventId": representative["id"], "eventIds": sorted(e["id"] for e in members),
            "occurrenceEventIds": [e["id"] for e in occurrences], "hitCount": len(occurrences),
            "aliasDuplicateCount": 0 if key[0] in {"period", "daily"} else len(members) - len(occurrences),
            "groupingBasis": basis,
            "lat": representative["lat"], "lng": representative["lng"],
            "titleUk": representative.get("titleUk") or representative["titleEn"],
            "titleEn": representative.get("titleEn") or representative["titleUk"],
            "aggregationType": None, **extra,
        })
    return sorted(result, key=lambda g: (-g["hitCount"], g["titleUk"], g["id"]))


def write_report(path: Path, events: list[dict], groups: list[dict]) -> None:
    raw = {e["id"]: e for e in events}
    covered = Counter(eid for g in groups for eid in g["eventIds"])
    if covered != Counter(e["id"] for e in events) or len(raw) != len(events):
        raise ValueError("Every source row must belong to exactly one group")
    categories = Counter(e["category"] for e in events)
    keyed = Counter(e["category"] for e in events if e.get("assetId"))
    daily = sorted((g for g in groups if g["aggregationType"] == "VESSEL_DAY"), key=lambda g: g["titleUk"])
    periods = [g for g in groups if g["aggregationType"] == "PERIOD_REPORT"]
    ordinary = [g for g in groups if not g["aggregationType"]]
    repeated_labels = defaultdict(set)
    for g in ordinary:
        for eid in g["eventIds"]:
            e = raw[eid]
            if not e.get("assetId") and e.get("regionId"):
                title = normalize_title(e.get("titleUk") or e.get("titleEn") or "")
                if title:
                    repeated_labels[e["category"], e["regionId"], title].add(g["id"])
    catalog_path = DEFAULT_INPUT.with_name("wikipedia_citation_sources.json")
    catalog = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
    known_sources = {row["sourceId"] for row in catalog["sources"] if row.get("sourceUrl")}
    model_path = REPO_ROOT / "app/src/main/java/com/gysignalstudio/blackswan/data/model/Models.kt"
    for block in model_path.read_text(encoding="utf-8").split("SourceEntity(")[1:]:
        block = block.partition("\n        )")[0]
        match = re.search(r'sourceId = "(source_[^"]+)"', block)
        if match and re.search(r'sourceUrl = "https?://', block):
            known_sources.add(match.group(1))
    source_sets = [{v.strip() for v in e.get("sources", "").split(",") if v.strip()} for e in events]
    uncovered_sources = set().union(*source_sets) - known_sources
    lines = ["Аудит маркерів", f"Записів у бібліотеці — {len(events)}", f"Маркерів — {len(groups)-len(periods)}",
             f"Добових морських маркерів — {len(daily)}. Вихідних рядків у них — {sum(len(g['eventIds']) for g in daily)}",
             f"Підсумків за період у бібліотеці — {len(periods)}", f"Записів зі сталим assetId — {sum(keyed.values())}",
             f"Окремих assetId — {len({e['assetId'] for e in events if e.get('assetId')})}",
             f"Звичайних маркерів із кількома датами — {sum(g['hitCount'] > 1 for g in ordinary)}",
             f"Повторених точних назв без assetId в одному регіоні з кількома маркерами — {sum(len(ids)>1 for ids in repeated_labels.values())}",
             f"Записів без жодного посилання з каталогів застосунку — {sum(not (ids & known_sources) for ids in source_sets)}",
             f"Ідентифікаторів джерел без URL у каталогах — {len(uncovered_sources)}",
             "", "Категорія | Усі записи | Зі сталим assetId | Без assetId"]
    lines += [f"{k} | {n} | {keyed[k]} | {n-keyed[k]}" for k, n in sorted(categories.items())]
    unresolved = Counter(k[0] for k, ids in repeated_labels.items() if len(ids) > 1)
    lines += ["", "Повторені назви з кількома маркерами за категоріями"]
    lines += [f"{k} | {n}" for k, n in sorted(unresolved.items())]
    basis = Counter(g["groupingBasis"] for g in ordinary if len(g["eventIds"]) > 1)
    lines += ["", "Звичайні групи з кількома записами за підставою зіставлення",
              f"Сталий ідентифікатор — {basis['asset']}", f"Назва, тип судна та акваторія — {basis['vessel']}",
              f"Однакові нормалізована назва, категорія й точка відображення — {basis['label']}",
              f"Перевірене групування: конкретний об’єкт — {basis['curated_object']}",
              f"Перевірене групування: тип об’єктів у регіоні — {basis['curated_type']}",
              f"Перевірене групування: тема повідомлень у регіоні — {basis['curated_topic']}"]
    curated_markers = [g for g in ordinary if g.get("curatedGroupKey")]
    general = [g for g in curated_markers if g.get("markerIcon") == mg.GENERAL_ICON]
    lines += ["", f"Маркерів із перевіреного групування — {len(curated_markers)}",
              f"Записів у них — {sum(len(g['eventIds']) for g in curated_markers)}",
              f"Записів поза перевіреним групуванням — {sum(len(g['eventIds']) for g in groups if not g.get('curatedGroupKey'))}",
              f"Маркерів із загальною іконкою (об’єкт не підпадає під жоден тип іконки) — {len(general)}"]
    lines += ["", "Ідентифікатори джерел, для яких бракує URL", *sorted(uncovered_sources)]
    lines += ["", "Добові зведення | Рядків | Усі судна за добовим зведенням | Джерело"]
    for g in daily:
        lines.append(f"{g['titleUk']} | {len(g['eventIds'])} | {g.get('reportedVesselCount') or 'невідомо'} | {g.get('reportSourceUrl', 'див. вихідні записи')}")
        if g.get("reportNoteUk"):
            lines.append(g["reportNoteUk"])
    lines += ["", "Підсумки за період | Вихідних рядків | Джерело"]
    lines += [f"{g['periodStart']} — {g['periodEnd']} | {len(g['eventIds'])} | {g['reportSourceUrl']}" for g in periods]
    lines += ["", "Кожен вихідний ID входить рівно в одну групу. Перелік ID збережено у map_event_groups.json.",
              "Лічильник звичайного маркера показує кількість різних дат у бібліотеці; для груп за типом чи темою — кількість записів.",
              "Добові числа охоплюють усі судна у зведенні й можуть включати іменовані судна з окремими записами.",
              "Для підприємств виконано локальну перевірку. Незалежна пооб’єктна ідентифікація не проводилася."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--app-output", type=Path, default=DEFAULT_APP_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--curated", type=Path, default=DEFAULT_CURATED)
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8-sig"))
    events = list(payload.get("events") or [])
    reports = json.loads((REPO_ROOT / "data/map_vessel_reports.json.txt").read_text(encoding="utf-8"))
    curated = load_curated(args.curated)
    groups = build_groups(events, reports, curated)
    output = {
        "schemaVersion": 2,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "eventCount": len(events),
        "groupCount": len(groups),
        "groups": groups,
    }
    serialized = json.dumps(output, ensure_ascii=False, indent=2) + "\n"
    write_report(args.report, events, groups)
    for output_path in (args.output, args.app_output):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(serialized, encoding="utf-8")
    print(f"Input events: {len(events)}")
    print(f"Map object groups: {len(groups)}")
    print(f"Curated groups in use: {len({g['curatedGroupKey'] for g in groups if g.get('curatedGroupKey')})} of {len(curated)}")
    print(f"Events outside curated groups: {sum(len(g['eventIds']) for g in groups if not g.get('curatedGroupKey'))}")
    print(f"Markers with multiple recorded dates: {sum(group['hitCount'] > 1 for group in groups)}")
    print(f"Same-day alias duplicates: {sum(group['aliasDuplicateCount'] for group in groups)}")
    print(f"Markers with the general icon: {sum(g.get('markerIcon') == mg.GENERAL_ICON for g in groups)}"
          f" of {sum(1 for g in groups if g.get('markerIcon'))} with a stored icon")


if __name__ == "__main__":
    main()
