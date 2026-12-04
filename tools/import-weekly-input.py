#!/usr/bin/env python3
"""Import a weekly raw-strike input file into the app data pipeline.

Reads a simple weekly input JSON (see data/weekly/AGENT_INSTRUCTIONS.md for the
schema), converts each entry into a full Room EventEntity record, registers new
sources, and upserts everything into:

  data/final/osint_events_manual_additions.json   (events; picked up by finalize-data.ps1)
  data/final/wikipedia_citation_sources.json      (sources)
  app/src/main/assets/wikipedia_citation_sources.json

Entries that duplicate an already known event are skipped and reported with the id
of the record they repeat: the same date and Ukrainian title, or a near-duplicate
(see `is_fuzzy_duplicate`: the same day's record of the same object in other words,
or a record of the same object that cites the same source, wherever it is placed). An entry whose text was broken by an encoding error (mojibake,
or letters lost as "???") is an error: nothing of it is imported. An entry's optional `mapGroupUk` (and `mapGroupEn`) ties it to a
map marker group by name; it is kept in data/map_group_hints.json.txt for
assign-map-groups.py. The report shows, for every new record, whether it joins an
existing marker or starts a new one. Run finalize-data.ps1 afterwards (publish-weekly.ps1 does
both).
"""

import argparse
import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

import copy

import category_taxonomy as tax
import map_groups as mg
from text_integrity import find_damage

REPO_ROOT = Path(__file__).resolve().parent.parent
MANUAL_ADDITIONS = REPO_ROOT / "data" / "final" / "osint_events_manual_additions.json"
FINAL_EVENTS = REPO_ROOT / "data" / "final" / "osint_events.json"
FINAL_SOURCES = REPO_ROOT / "data" / "final" / "wikipedia_citation_sources.json"
ASSET_SOURCES = REPO_ROOT / "app" / "src" / "main" / "assets" / "wikipedia_citation_sources.json"
MAP_GROUP_HINTS = REPO_ROOT / "data" / "map_group_hints.json.txt"

CATEGORIES = {
    "INFRASTRUCTURE_DISRUPTION", "FUEL_SUPPLY_DISRUPTION", "REGIONAL_FISCAL_STRESS",
    "LOGISTICS_PRESSURE", "INDUSTRIAL_DISRUPTION", "PUBLIC_CASUALTY_DOCUMENTATION",
    "SANCTIONS_IMPACT", "OFFICIAL_STATEMENT", "ECONOMIC_INDICATOR_UPDATE",
    "MARITIME_ASSET_DISRUPTION", "MILITARY_ASSET_DISRUPTION", "NAVAL_VESSEL_DAMAGE",
    "NAVAL_VESSEL_LOSS", "SHADOW_FLEET_DISRUPTION", "SHADOW_FLEET_SANCTIONS",
    "VESSEL_SEIZURE_OR_DETENTION", "VESSEL_DEREGISTRATION", "PORT_LOGISTICS_DISRUPTION",
    "ENERGY_EXPORT_DISRUPTION", "CORRECTION", "RETRACTION",
}

# Convenience aliases so hand-written weekly rows can use plain Ukrainian words.
CATEGORY_ALIASES = {
    "флот": "SHADOW_FLEET_DISRUPTION",
    "тіньовий флот": "SHADOW_FLEET_DISRUPTION",
    "танкер": "SHADOW_FLEET_DISRUPTION",
    "вмф": "NAVAL_VESSEL_DAMAGE",
    "корабель": "NAVAL_VESSEL_DAMAGE",
    "паливо": "FUEL_SUPPLY_DISRUPTION",
    "нпз": "INFRASTRUCTURE_DISRUPTION",
    "інфраструктура": "INFRASTRUCTURE_DISRUPTION",
    "завод": "INDUSTRIAL_DISRUPTION",
    "промисловість": "INDUSTRIAL_DISRUPTION",
    "санкції": "SANCTIONS_IMPACT",
    "порт": "PORT_LOGISTICS_DISRUPTION",
    "енергоекспорт": "ENERGY_EXPORT_DISRUPTION",
    "логістика": "LOGISTICS_PRESSURE",
    "військовий об'єкт": "MILITARY_ASSET_DISRUPTION",
    "аеродром": "MILITARY_ASSET_DISRUPTION",
    "бюджет": "REGIONAL_FISCAL_STRESS",
}

# (eventScope, theater, precision) defaults per category; theater/precision are
# only used when the entry does not provide its own values.
CATEGORY_DEFAULTS = {
    "INFRASTRUCTURE_DISRUPTION": ("TERRITORIAL_RUSSIA", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "FUEL_SUPPLY_DISRUPTION": ("REGIONAL_INDICATOR", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "REGIONAL_FISCAL_STRESS": ("REGIONAL_INDICATOR", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "LOGISTICS_PRESSURE": ("LOGISTICS_ROUTE", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "INDUSTRIAL_DISRUPTION": ("TERRITORIAL_RUSSIA", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "PUBLIC_CASUALTY_DOCUMENTATION": ("TERRITORIAL_RUSSIA", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "SANCTIONS_IMPACT": ("SANCTIONS_ENFORCEMENT", "SANCTIONS_JURISDICTION", "SANCTIONS_JURISDICTION"),
    "OFFICIAL_STATEMENT": ("ECONOMIC_INDICATOR", "UNKNOWN_OR_GENERAL", "REGION_LEVEL"),
    "ECONOMIC_INDICATOR_UPDATE": ("ECONOMIC_INDICATOR", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "MARITIME_ASSET_DISRUPTION": ("MARITIME", "BLACK_SEA", "MARITIME_REGIONAL"),
    "MILITARY_ASSET_DISRUPTION": ("MILITARY_ASSET", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "NAVAL_VESSEL_DAMAGE": ("MILITARY_ASSET", "BLACK_SEA", "MARITIME_REGIONAL"),
    "NAVAL_VESSEL_LOSS": ("MILITARY_ASSET", "BLACK_SEA", "MARITIME_REGIONAL"),
    "SHADOW_FLEET_DISRUPTION": ("MARITIME", "BLACK_SEA", "MARITIME_REGIONAL"),
    "SHADOW_FLEET_SANCTIONS": ("SANCTIONS_ENFORCEMENT", "GLOBAL_SHIPPING", "GLOBAL_SHIPPING_GENERAL"),
    "VESSEL_SEIZURE_OR_DETENTION": ("SANCTIONS_ENFORCEMENT", "EUROPEAN_WATERS", "MARITIME_REGIONAL"),
    "VESSEL_INSPECTION": ("SANCTIONS_ENFORCEMENT", "EUROPEAN_WATERS", "MARITIME_REGIONAL"),
    "VESSEL_FINE": ("SANCTIONS_ENFORCEMENT", "EUROPEAN_WATERS", "MARITIME_REGIONAL"),
    "VESSEL_DEREGISTRATION": ("SANCTIONS_ENFORCEMENT", "GLOBAL_SHIPPING", "GLOBAL_SHIPPING_GENERAL"),
    "PORT_LOGISTICS_DISRUPTION": ("PORT_INFRASTRUCTURE", "BLACK_SEA", "MARITIME_REGIONAL"),
    "ENERGY_EXPORT_DISRUPTION": ("ENERGY_EXPORT", "RUSSIA_INTERNAL", "REGION_LEVEL"),
    "CORRECTION": ("ECONOMIC_INDICATOR", "UNKNOWN_OR_GENERAL", "REGION_LEVEL"),
    "RETRACTION": ("ECONOMIC_INDICATOR", "UNKNOWN_OR_GENERAL", "REGION_LEVEL"),
}

SEVERITIES = {"LOW", "MEDIUM", "HIGH", "SYSTEMIC", "UNKNOWN"}
VERIFICATION_STATUSES = {
    "OFFICIAL_CONFIRMED", "INSTITUTIONAL_CONFIRMED", "MULTI_SOURCE_CONFIRMED",
    "OFFICIAL_STATEMENT_ONLY", "MEDIA_REPORTED_WITH_OFFICIAL_REFERENCE",
    "ECONOMIC_DATA_CONFIRMED", "UPDATED", "CORRECTED", "RETRACTED",
}

TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "ie",
    "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l",
    "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ь": "",
    "ю": "iu", "я": "ia", "ё": "e", "ъ": "", "ы": "y", "э": "e",
}


def slugify(text, max_len=40):
    text = text.lower()
    text = "".join(TRANSLIT.get(ch, ch) for ch in text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text[:max_len].rstrip("_") or "event"


def load_json(path):
    with open(path, encoding="utf-8-sig") as handle:
        return json.load(handle)


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def normalize_category(raw):
    if not raw:
        return None
    value = str(raw).strip()
    if value.upper() in CATEGORIES:
        return value.upper()
    return CATEGORY_ALIASES.get(value.lower())


def dedupe_key(date, title_uk):
    return f"{date}||{(title_uk or '').strip().lower()}"


# Secondary dedup: catches the same event phrased differently across an
# overlapping collection ("НПЗ у Рязані" vs "Рязанський НПЗ"). Two records are
# candidates when they share a day and a canonical category, sit within FUZZY_KM
# of each other, and share a distinctive title word — proximity alone is not
# enough because different objects share an oblast-centre coordinate. A shared
# word proves one object only when it names the object: the name of the place
# (any word of either location label) is shared by every object there.
FUZZY_KM = 25.0
PLACE_PREFIX = 5  # letters that identify a place word whatever its case ending ("Стерлітамаку")
_GENERIC_TOKENS = {
    "нпз", "завод", "база", "нафтобаза", "станція", "склад", "термінал", "об", "єкт",
    "обєкт", "судно", "танкер", "міст", "море", "моря", "область", "обл", "край",
    "район", "без", "назви", "рф", "росії", "россии", "унаслідок", "внаслідок",
    "логістичний", "логістичного", "логістичному", "комплекс", "комплексу",
    "виробничий", "виробничого", "виробничо",
    "the", "and", "near", "oblast", "region", "plant", "depot", "station", "ship",
    "vessel", "tanker", "refinery", "bridge", "unnamed", "russian", "russia",
    "logistics", "logistical", "complex", "production", "facility", "warehouse",
}


def title_tokens(*values):
    text = " ".join(v or "" for v in values).lower()
    text = re.sub(r"[^0-9a-zа-яіїєґё'\s-]+", " ", text)
    return {
        tok for tok in re.split(r"[\s'-]+", text)
        if len(tok) >= 4 and tok not in _GENERIC_TOKENS
    }


def haversine_km(lat1, lng1, lat2, lng2):
    import math
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def place_prefixes(*labels):
    """Word prefixes of the places a location label names ("Стерлітамак, Башкортостан")."""
    return {tok[:PLACE_PREFIX] for tok in title_tokens(*labels)}


def object_words(tokens, places):
    """Title words that are not the name of a place."""
    return {tok for tok in tokens if tok[:PLACE_PREFIX] not in places}


def source_key(url):
    """A source URL as a comparable key: no scheme, "www.", fragment or trailing slash."""
    key = str(url or "").strip().lower().split("#", 1)[0]
    key = re.sub(r"^https?://", "", key)
    key = re.sub(r"^www\.", "", key)
    return key.rstrip("/")


def dedup_record(event, hint=None, sources=()):
    """What the fuzzy duplicate check compares; None for a record without coordinates or words.

    `sources` are the URLs the record cites.
    """
    try:
        lat, lng = float(event["lat"]), float(event["lng"])
    except (KeyError, TypeError, ValueError):
        return None
    tokens = title_tokens(event.get("titleUk"), event.get("titleEn"))
    if not tokens:
        return None
    return {
        "id": event.get("id"), "date": str(event.get("date")), "lat": lat, "lng": lng,
        "tokens": tokens,
        "places": place_prefixes(event.get("approximateLocationLabelUk"),
                                 event.get("approximateLocationLabelEn")),
        "category": tax.canonical_category(event.get("category"), event=event),
        "sources": {key for key in map(source_key, sources) if key},
        "event": event, "hint": hint,
    }


def is_fuzzy_duplicate(record, index_by_date, same_object=None):
    """The id of the known record of the same day that `record` repeats, or None.

    The category guard stops a refinery and a substation in the same city from being
    merged. `same_object(record, known)` settles the one case the titles cannot: both
    name their object, in different words, in the same place.

    Where a record is placed says little when it is generalized to its region's centre,
    so a report collected twice can land far from its first copy. A record that cites a
    source of a known record and that the map registry files under the same object
    repeats it wherever it sits. One article often covers several objects, so a shared
    source alone is no duplicate.
    """
    for known in index_by_date.get(record["date"], ()):
        if known["category"] != record["category"]:
            continue
        if (same_object is not None and record["sources"] & known["sources"]
                and same_object(record, known)):
            return known["id"]
        shared = record["tokens"] & known["tokens"]
        if not shared or haversine_km(record["lat"], record["lng"], known["lat"], known["lng"]) > FUZZY_KM:
            continue
        places = record["places"] | known["places"]
        ours, theirs = object_words(record["tokens"], places), object_words(known["tokens"], places)
        # A shared object word, or a record that names nothing but its place ("НПЗ у Рязані").
        if object_words(shared, places) or not ours or not theirs:
            return known["id"]
        # СНХЗ and «Авангард» in Стерлітамак are two plants. Other words for the same plant
        # are one object only when the map registry files both records under it.
        if same_object is not None and same_object(record, known):
            return known["id"]
    return None


class RegistryIdentity:
    """Whether the map registry files two records under one object marker.

    A record goes where assign-map-groups.py would file it: its own group, the group
    its `mapGroupUk` names, or the group the matcher finds. Type and topic groups hold
    many objects, so only object groups count; an unknown object is no match.
    """

    def __init__(self, events, registry=None):
        self.events = events
        self.registry, self.matcher = registry, None

    def group(self, record):
        if self.matcher is None:  # built on first use: most entries never need it
            self.registry = self.registry if self.registry is not None else mg.load_registry()
            self.matcher = mg.GroupMatcher(self.registry, self.events)
        group = self.matcher.membership.get(record["id"])
        if group is None and record["hint"]:
            group = mg.find_group_by_name(self.registry, self.matcher.events, record["hint"], record["event"])
        elif group is None:
            group, _ = self.matcher.match(record["event"])
        return group if group is not None and group["level"] == "object" else None

    def __call__(self, record, known):
        group = self.group(record)
        return group is not None and group is self.group(known)


def entry_damage(entry):
    """Why the entry's text is broken by an encoding error, or None (tools/text_integrity.py)."""
    for path, value, reason in find_damage(entry, "entry"):
        return (f"{path[len('entry.'):]} is {reason}: {value[:40]!r}. Write the input file as "
                "UTF-8 with a file editor or a script file, not as text inside a PowerShell command")
    return None


def build_source(entry, today):
    source = entry.get("source") or {}
    url = (source.get("url") or "").strip()
    if not url:
        return None
    publisher = source.get("publisher") or source.get("name") or "Unknown publisher"
    date_part = (entry.get("date") or today).replace("-", "_")
    return {
        "sourceId": f"source_{slugify(publisher, 24)}_{date_part}",
        "sourceName": source.get("name") or f"{publisher} report, {entry.get('date') or today}",
        "publisher": publisher,
        "sourceType": source.get("type") or "MEDIA_REPORT",
        "country": source.get("country") or "Ukraine",
        "language": source.get("language") or "uk",
        "reliabilityScore": int(source.get("reliabilityScore") or 3),
        "lastChecked": today,
        "usedInRecordsCount": 0,
        "sourceDescription": source.get("description")
            or "Weekly OSINT intake source; verify against the original publication.",
        "allowedUse": "Public citation with attribution.",
        "reliabilityNote": source.get("reliabilityNote")
            or "Registered through the weekly intake pipeline.",
        "sourceUrl": url,
    }


def build_event(entry, event_id, source_ids, now_iso):
    category = normalize_category(entry.get("category"))
    scope_default, theater_default, precision_default = CATEGORY_DEFAULTS[category]

    title_uk = (entry.get("objectNameUk") or entry.get("objectName") or "").strip()
    title_en = (entry.get("objectNameEn") or title_uk).strip()

    # Collapse to one of the six canonical map categories (keyword-aware, so an
    # oil refinery tagged INDUSTRIAL becomes OIL and a tanker becomes shadow fleet).
    canonical = tax.canonical_category(
        category, text=f"{title_uk} {title_en} {entry.get('impactTags') or ''}")
    location_uk = (entry.get("locationLabelUk") or "Російська Федерація (узагальнено)").strip()
    location_en = (entry.get("locationLabelEn") or location_uk).strip()

    severity = str(entry.get("severity") or "MEDIUM").upper()
    if severity not in SEVERITIES:
        severity = "MEDIUM"
    verification = str(entry.get("verificationStatus")
                       or "MEDIA_REPORTED_WITH_OFFICIAL_REFERENCE").upper()
    if verification not in VERIFICATION_STATUSES:
        verification = "MEDIA_REPORTED_WITH_OFFICIAL_REFERENCE"

    return {
        "id": event_id,
        "status": "PUBLISHED",
        "titleEn": title_en,
        "titleUk": title_uk,
        "date": entry["date"],
        "datePrecision": "DAY",
        "category": canonical,
        "eventScope": entry.get("eventScope") or scope_default,
        "theater": entry.get("theater") or theater_default,
        "regionId": entry.get("regionId"),
        "federalDistrictId": entry.get("federalDistrictId"),
        "maritimeAreaId": entry.get("maritimeAreaId"),
        "sanctionsJurisdictionId": entry.get("sanctionsJurisdictionId"),
        "approximateLocationLabelEn": location_en,
        "approximateLocationLabelUk": location_uk,
        "lat": float(entry["lat"]),
        "lng": float(entry["lng"]),
        "radiusKm": int(entry.get("radiusKm") or 35),
        "precision": entry.get("precision") or precision_default,
        "assetId": entry.get("assetId"),
        "actor": entry.get("actor") or "UNATTRIBUTED",
        "actorConfidence": entry.get("actorConfidence") or "MEDIA_REPORTED",
        "actorNote": entry.get("actorNote") or "",
        "verificationStatus": verification,
        "severity": severity,
        "summaryEn": entry.get("summaryEn") or entry.get("summaryUk") or title_en,
        "summaryUk": entry.get("summaryUk") or title_uk,
        "impactTags": entry.get("impactTags") or category.replace("_", " ").title(),
        "sources": ", ".join(source_ids),
        "safetyNotes": entry.get("safetyNotes")
            or "Location generalized. No exact coordinates or tactical details.",
        "createdAt": now_iso,
        "updatedAt": now_iso,
    }


def print_map_groups(new_events, hints):
    """Preview how finalize will file the new records on the map (nothing is written)."""
    registry = copy.deepcopy(mg.load_registry())
    library = load_json(FINAL_EVENTS).get("events", []) if FINAL_EVENTS.is_file() else []
    known = {e["id"] for e in library}
    events = library + [e for e in new_events if e["id"] not in known]
    by_id = {e["id"]: e for e in events}
    print("Map markers:")
    for event, group, reason, created in mg.assign_events(registry, events, hints=hints):
        if event["id"] not in {e["id"] for e in new_events}:
            continue
        where = "NEW MARKER" if created else "joins marker"
        icon = group.get("markerIcon") or mg.group_icon(group, [by_id[i] for i in group["eventIds"] if i in by_id])
        print(f"  > {event['titleUk']} -> {where} «{group['nameUk']}» ({reason}; icon {icon})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Weekly input JSON file")
    parser.add_argument("--dry-run", action="store_true", help="Validate and report only")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        sys.exit(f"Input file not found: {input_path}")

    payload = load_json(input_path)
    entries = payload.get("entries") or []
    if not entries:
        sys.exit("Input file has no 'entries'.")

    now = dt.datetime.now(dt.timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    today = now.strftime("%Y-%m-%d")

    manual = load_json(MANUAL_ADDITIONS) if MANUAL_ADDITIONS.is_file() else {
        "schemaVersion": 1, "generatedAt": now_iso, "sourceFile": "weekly_intake",
        "importTarget": "Room EventEntity", "recordCount": 0, "skippedCount": 0, "events": [],
    }
    known_keys = {dedupe_key(e.get("date"), e.get("titleUk")) for e in manual.get("events", [])}
    known_ids = {e.get("id") for e in manual.get("events", [])}

    sources_snapshot = load_json(FINAL_SOURCES) if FINAL_SOURCES.is_file() else {
        "schemaVersion": 1, "recordCount": 0, "sources": [],
    }
    sources_by_url = {s.get("sourceUrl"): s for s in sources_snapshot.get("sources", [])}
    sources_by_id = {s.get("sourceId"): s for s in sources_snapshot.get("sources", [])}

    def cited_urls(event):
        ids = [x.strip() for x in str(event.get("sources") or "").split(",") if x.strip()]
        return [sources_by_id[x].get("sourceUrl") for x in ids if x in sources_by_id]

    # Per-date spatial/token index for the fuzzy duplicate check.
    index_by_date = {}

    def index_event(event, hint=None):
        record = dedup_record(event, hint, cited_urls(event))
        if record is not None:
            index_by_date.setdefault(record["date"], []).append(record)

    library = {}
    for event in manual.get("events", []):
        index_event(event)
        library[event.get("id")] = event
    if FINAL_EVENTS.is_file():
        for event in load_json(FINAL_EVENTS).get("events", []):
            known_keys.add(dedupe_key(event.get("date"), event.get("titleUk")))
            known_ids.add(event.get("id"))
            index_event(event)
            library[event.get("id")] = event
    same_object = RegistryIdentity(list(library.values()))

    added, skipped, errors = [], [], []
    new_events, hints = [], {}
    for index, entry in enumerate(entries, start=1):
        label = entry.get("objectNameUk") or entry.get("objectName") or f"entry #{index}"
        damage = entry_damage(entry)
        if damage:
            errors.append(f"entry #{index} ({entry.get('objectNameEn') or 'no objectNameEn'}): {damage}")
            continue

        category = normalize_category(entry.get("category"))
        if category is None:
            errors.append(f"{label}: unknown category '{entry.get('category')}'")
            continue
        entry["category"] = category

        date = str(entry.get("date") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            errors.append(f"{label}: date must be YYYY-MM-DD, got '{date}'")
            continue
        entry["date"] = date

        if not (entry.get("objectNameUk") or entry.get("objectName")):
            errors.append(f"entry #{index}: objectNameUk is required")
            continue
        if entry.get("lat") is None or entry.get("lng") is None:
            errors.append(f"{label}: lat/lng are required for the map")
            continue

        key = dedupe_key(date, entry.get("objectNameUk") or entry.get("objectName"))
        if key in known_keys:
            skipped.append(f"{label} ({date}): already present, skipped")
            continue

        base_event_id = f"event_{date.replace('-', '')}_wk_{slugify(entry.get('objectNameEn') or label)}"
        event_id = base_event_id
        suffix = 2
        while event_id in known_ids:
            event_id = f"{base_event_id}_{suffix}"
            suffix += 1
        event = build_event(entry, event_id, [], now_iso)
        hint = str(entry.get("mapGroupUk") or "").strip()
        record = dedup_record(event, hint, [(entry.get("source") or {}).get("url")])
        repeated = is_fuzzy_duplicate(record, index_by_date, same_object) if record is not None else None
        if repeated:
            skipped.append(f"{label} ({date}): near-duplicate of {repeated}, skipped")
            continue

        new_source = build_source(entry, today)
        source_ids = []
        if new_source is not None:
            existing = sources_by_url.get(new_source["sourceUrl"])
            if existing is not None:
                existing["usedInRecordsCount"] = int(existing.get("usedInRecordsCount") or 0) + 1
                existing["lastChecked"] = today
                source_ids.append(existing["sourceId"])
            else:
                base_id = new_source["sourceId"]
                suffix = 2
                while new_source["sourceId"] in sources_by_id:
                    new_source["sourceId"] = f"{base_id}_{suffix}"
                    suffix += 1
                new_source["usedInRecordsCount"] = 1
                sources_snapshot["sources"].append(new_source)
                sources_by_url[new_source["sourceUrl"]] = new_source
                sources_by_id[new_source["sourceId"]] = new_source
                source_ids.append(new_source["sourceId"])
        else:
            errors.append(f"{label}: source.url is required")
            continue

        event["sources"] = ", ".join(source_ids)
        manual["events"].append(event)
        new_events.append(event)
        if hint:
            hints[event_id] = {"nameUk": hint,
                               "nameEn": str(entry.get("mapGroupEn") or entry.get("objectNameEn") or "").strip()}
        known_keys.add(key)
        known_ids.add(event_id)
        if record is not None:
            index_by_date.setdefault(date, []).append(record)
        added.append(f"{event_id}: {label} ({date})")

    print(f"Input entries: {len(entries)}")
    print(f"Added events:  {len(added)}")
    for line in added:
        print(f"  + {line}")
    if new_events:
        print_map_groups(new_events, hints)
    if skipped:
        print(f"Skipped (duplicates): {len(skipped)}")
        for line in skipped:
            print(f"  = {line}")
    if errors:
        print(f"Errors: {len(errors)}")
        for line in errors:
            print(f"  ! {line}")

    if args.dry_run:
        print("Dry run: nothing written.")
        return 1 if errors else 0

    if errors and not added:
        sys.exit("All entries failed validation; nothing written.")

    manual["recordCount"] = len(manual["events"])
    manual["generatedAt"] = now_iso
    save_json(MANUAL_ADDITIONS, manual)
    print(f"Updated {MANUAL_ADDITIONS}")

    if hints:
        stored = load_json(MAP_GROUP_HINTS) if MAP_GROUP_HINTS.is_file() else {}
        stored.update(hints)
        save_json(MAP_GROUP_HINTS, stored)
        print(f"Updated {MAP_GROUP_HINTS}")

    sources_snapshot["recordCount"] = len(sources_snapshot["sources"])
    save_json(FINAL_SOURCES, sources_snapshot)
    save_json(ASSET_SOURCES, sources_snapshot)
    print(f"Updated {FINAL_SOURCES}")
    print(f"Updated {ASSET_SOURCES}")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
