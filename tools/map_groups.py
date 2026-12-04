"""Shared map-marker grouping: places, icons, object types and the matcher for new records.

The group registry (`data/map_object_groups.json.txt`) is the source of truth for markers.
It starts from the curated workbook and grows as the pipeline files every new record:

* into an existing object group (same asset, same name, or the same distinctive name
  in a compatible place and of a compatible kind),
* into an existing type or topic group when the record names no specific object,
* otherwise into a new object group, which becomes a new marker.

Each group gets its icon once, when it is created, from the icon types the map knows;
a record that fits none of them gets the general marker.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = REPO_ROOT / "data" / "map_object_groups.json.txt"
APP_ASSETS = REPO_ROOT / "app" / "src" / "main" / "assets"
GENERAL_ICON = "fire_marker.png"


# --------------------------------------------------------------------------- text

def normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").lower().replace("ё", "е")
    value = value.replace("’", "'").replace("`", "'").replace("ʼ", "'")
    value = re.sub(r"[^0-9a-zа-яіїєґ'\s]+", " ", value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip()


def quoted_names(*titles: str) -> set[str]:
    names = set()
    for title in titles:
        for match in re.finditer(r"[«\"“]([^»\"”]{2,})[»\"”]", title or ""):
            name = normalize_title(match.group(1))
            if name:
                names.add(name)
    return names


def stem(token: str) -> str:
    return token[:6]


# --------------------------------------------------------------------------- places

# Region names for "type · region" marker titles. REGION_LABEL_MATCH lists label fragments
# used to place records that carry no regionId but name their region in the location label.
REGION_NAMES = {
    "ru_amur_oblast": ("Амурська область", "Amur Oblast"),
    "ru_astrakhan_oblast": ("Астраханська область", "Astrakhan Oblast"),
    "ru_bashkortostan": ("Башкортостан", "Bashkortostan"),
    "ru_belgorod_oblast": ("Бєлгородська область", "Belgorod Oblast"),
    "ru_bryansk_oblast": ("Брянська область", "Bryansk Oblast"),
    "ru_chechnya": ("Чечня", "Chechnya"),
    "ru_chelyabinsk_oblast": ("Челябінська область", "Chelyabinsk Oblast"),
    "ru_chuvashia": ("Чувашія", "Chuvashia"),
    "ru_dagestan": ("Дагестан", "Dagestan"),
    "ru_irkutsk_oblast": ("Іркутська область", "Irkutsk Oblast"),
    "ru_ivanovo_oblast": ("Івановська область", "Ivanovo Oblast"),
    "ru_kaluga_oblast": ("Калузька область", "Kaluga Oblast"),
    "ru_karelia": ("Карелія", "Karelia"),
    "ru_kirov_oblast": ("Кіровська область", "Kirov Oblast"),
    "ru_komi": ("Комі", "Komi"),
    "ru_kostroma_oblast": ("Костромська область", "Kostroma Oblast"),
    "ru_krasnodar_krai": ("Краснодарський край", "Krasnodar Krai"),
    "ru_krasnoyarsk_krai": ("Красноярський край", "Krasnoyarsk Krai"),
    "ru_kursk_oblast": ("Курська область", "Kursk Oblast"),
    "ru_leningrad_oblast": ("Ленінградська область", "Leningrad Oblast"),
    "ru_lipetsk_oblast": ("Липецька область", "Lipetsk Oblast"),
    "ru_mordovia": ("Мордовія", "Mordovia"),
    "ru_moscow": ("Москва", "Moscow"),
    "ru_moscow_oblast": ("Московська область", "Moscow Oblast"),
    "ru_murmansk_oblast": ("Мурманська область", "Murmansk Oblast"),
    "ru_nizhny_novgorod_oblast": ("Нижньогородська область", "Nizhny Novgorod Oblast"),
    "ru_north_ossetia_alania": ("Північна Осетія", "North Ossetia"),
    "ru_novgorod_oblast": ("Новгородська область", "Novgorod Oblast"),
    "ru_omsk_oblast": ("Омська область", "Omsk Oblast"),
    "ru_orenburg_oblast": ("Оренбурзька область", "Orenburg Oblast"),
    "ru_oryol_oblast": ("Орловська область", "Oryol Oblast"),
    "ru_penza_oblast": ("Пензенська область", "Penza Oblast"),
    "ru_perm_krai": ("Пермський край", "Perm Krai"),
    "ru_pskov_oblast": ("Псковська область", "Pskov Oblast"),
    "ru_rostov_oblast": ("Ростовська область", "Rostov Oblast"),
    "ru_ryazan_oblast": ("Рязанська область", "Ryazan Oblast"),
    "ru_saint_petersburg": ("Санкт-Петербург", "Saint Petersburg"),
    "ru_samara_oblast": ("Самарська область", "Samara Oblast"),
    "ru_saratov_oblast": ("Саратовська область", "Saratov Oblast"),
    "ru_smolensk_oblast": ("Смоленська область", "Smolensk Oblast"),
    "ru_stavropol_krai": ("Ставропольський край", "Stavropol Krai"),
    "ru_sverdlovsk_oblast": ("Свердловська область", "Sverdlovsk Oblast"),
    "ru_tambov_oblast": ("Тамбовська область", "Tambov Oblast"),
    "ru_tatarstan": ("Татарстан", "Tatarstan"),
    "ru_tula_oblast": ("Тульська область", "Tula Oblast"),
    "ru_tver_oblast": ("Тверська область", "Tver Oblast"),
    "ru_tyumen_oblast": ("Тюменська область", "Tyumen Oblast"),
    "ru_ulyanovsk_oblast": ("Ульяновська область", "Ulyanovsk Oblast"),
    "ru_vladimir_oblast": ("Владимирська область", "Vladimir Oblast"),
    "ru_volgograd_oblast": ("Волгоградська область", "Volgograd Oblast"),
    "ru_vologda_oblast": ("Вологодська область", "Vologda Oblast"),
    "ru_voronezh_oblast": ("Воронезька область", "Voronezh Oblast"),
    "ru_yamalo_nenets": ("Ямало-Ненецький округ", "Yamalo-Nenets Okrug"),
    "ru_yaroslavl_oblast": ("Ярославська область", "Yaroslavl Oblast"),
    "ru_zabaykalsky_krai": ("Забайкальський край", "Zabaykalsky Krai"),
}
REGION_LABEL_MATCH = {"ru_nizhny_novgorod_oblast": ("Нижньогородськ", "Нижегородськ"),
                      "ru_yamalo_nenets": ("Ямало-Ненецьк",), "ru_moscow": ("Москва (",)}
SEA_NAMES = {
    "black_sea_general": ("Чорне море", "Black Sea"),
    "azov_sea_general": ("Азовське море", "Sea of Azov"),
    "baltic_sea_general": ("Балтійське море", "Baltic Sea"),
    "kerch_strait_maritime_area": ("Керченська протока", "Kerch Strait"),
    "novorossiysk_maritime_area": ("Новоросійськ (акваторія)", "Novorossiysk waters"),
    "general_maritime_area": ("Інші акваторії", "Other waters"),
}
THEATER_AREAS = {"BLACK_SEA": "black_sea_general", "AZOV_SEA": "azov_sea_general",
                 "BALTIC_SEA": "baltic_sea_general", "MARITIME_GENERAL": "general_maritime_area"}
THEATER_NAMES = {
    "RUSSIA_INTERNAL": ("Росія", "Russia"), "CASPIAN_REGION": ("Каспійське море", "Caspian Sea"),
    "EUROPEAN_WATERS": ("Європейські води", "European waters"),
    "INTERNATIONAL_WATERS": ("Міжнародні води", "International waters"),
    "GLOBAL_SHIPPING": ("Світове судноплавство", "Global shipping"),
    "SANCTIONS_JURISDICTION": ("Санкційні юрисдикції", "Sanctions jurisdictions"),
}
# Places too broad to tell two objects apart.
VAGUE_AREAS = {"RUSSIA_INTERNAL", "UNKNOWN_OR_GENERAL", "general_maritime_area", "GLOBAL_SHIPPING",
               "SANCTIONS_JURISDICTION", "INTERNATIONAL_WATERS", "EUROPEAN_WATERS"}
GEO_STEMS = ({stem(normalize_title(word)) for names in (*REGION_NAMES.values(), *SEA_NAMES.values())
              for name in names for word in name.split() if len(word) > 3}
             | {"азовсь", "чорном", "чорног", "балтій", "каспій", "russia", "federa", "rf"}) - {"област", "oblast"}


def map_area(event: dict[str, Any]) -> str:
    """Region or sea a record belongs to."""
    if event.get("maritimeAreaId"):
        return event["maritimeAreaId"]
    if event.get("regionId"):
        return event["regionId"]
    label = str(event.get("approximateLocationLabelUk") or "")
    hits = []
    for region, (name_uk, _) in REGION_NAMES.items():
        for fragment in REGION_LABEL_MATCH.get(region, (name_uk,)):
            if (index := label.find(fragment)) >= 0:
                hits.append((index, region))
    if hits:
        return min(hits)[1]
    theater = str(event.get("theater") or "UNKNOWN_OR_GENERAL")
    return THEATER_AREAS.get(theater, theater)


def area_names(area: str) -> tuple[str, str]:
    for table in (REGION_NAMES, SEA_NAMES, THEATER_NAMES):
        if area in table:
            return table[area]
    readable = area.removeprefix("ru_").replace("_", " ").title()
    return readable, readable


# --------------------------------------------------------------------------- icons

L = r"[^\W\d_]"  # a letter (JavaScript \p{L})
NOT_L = r"[\W\d_]"  # anything but a letter (JavaScript [^\p{L}])
SANCTIONS_CATEGORIES = {
    "SANCTIONS_IMPACT", "SHADOW_FLEET_SANCTIONS", "VESSEL_SEIZURE_OR_DETENTION",
    "VESSEL_DEREGISTRATION", "VESSEL_INSPECTION", "VESSEL_FINE",
}
VESSEL_ICONS = {"map_marker_tanker.png", "map_marker_warship_v2.png", "map_marker_submarine.png",
                "map_marker_moskva.png", "map_marker_civilian_vessel.png"}


def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern.replace(r"[^\p{L}]", NOT_L).replace(r"\p{L}", L), re.IGNORECASE)


_TANKER = r"(?:(?:oil|product|crude(?: oil)?|lng|lpg|gas)\s+)?tankers?|(?:lng|lpg|gas)\s+carriers?"
_FACILITY_WORDS = r"terminal|port|berth|dock|facility|depot|refinery|pipeline|station"
TANKER_IN_TITLE = _rx(rf"\b(?:{_TANKER})\b")
LEADING_TANKER = _rx(rf"^(?:(?:strike|attack)\s+on\s+(?:the\s+)?)?(?:{_TANKER})\b(?!\s+(?:{_FACILITY_WORDS})\b)")
TRAILING_TANKER = _rx(rf"\b(?:{_TANKER})$")
UK_TANKER = _rx(r"^(?:(?:удар по|атака на|ураження)\s+)?(?:(?:нафтов[а-яіїєґ]+|газов[а-яіїєґ]+)\s+)?"
                r"(?:танкер|газовоз)(?:и|а|ів|у|ах|і|ом)?(?=$|[^\p{L}])")
NAVAL_CATEGORIES = {"MARITIME_ASSET_DISRUPTION", "NAVAL_VESSEL_DAMAGE", "NAVAL_VESSEL_LOSS",
                    "SHADOW_FLEET_DISRUPTION"}

# Title rules for object kinds, checked in order. A record that matches none of these and
# none of the scope/category rules below gets GENERAL_ICON.
TITLE_ICON_RULES = [
    ("legend/radar.webp", _rx(r"\b(?:radars?|radar station)\b|радіолокаційн|радіолокац|(?:^|[^\p{L}])(?:рлс|рлк)(?=$|[^\p{L}])")),
    ("legend/air-defense.webp", _rx(
        r"\b(?:air defen[cs]e|surface-to-air|manpads|electronic warfare|sam system|sam regiment)\b|протиповітрян|зенітн|"
        r"(?:^|[^\p{L}])(?:ппо|зрк|пзрк|реб|зргк)(?=$|[^\p{L}])")),
    ("legend/port.webp", _rx(
        r"\b(?:seaport|sea port|port infrastructure|berth|quay)\b|морськ\p{L}*\s+(?:торгов\p{L}*\s+)?порт|"
        r"портов\p{L}*\s+(?:інфраструктур|термінал|зон)|причал")),
    ("map_marker_chemical_plant.png", _rx(
        r"\b(?:chemical (?:plant|factory|complex|works)|petrochemical (?:plant|factory|complex|company))\b|хімзавод|"
        r"хімічн\p{L}*\s+(?:завод|комбінат|комплекс|компані)")),
    ("loss_fuel_infrastructure_damaged_v3.png", _rx(
        r"\b(?:refinery|oil depot|fuel depot|oil terminal|oil port|pumping station|compressor station|gas pipeline|"
        r"gas processing|oil platform|tank farm|fuel storage|oil storage)\b|"
        r"нафтобаз|нафтосховищ|нпз|нафтопереробн|нафтоперекачувальн|нафтоналивн|нафтов\p{L}*\s+(?:термінал|порт|станц|платформ|інфраструктур|об)|"
        r"(?:^|[^\p{L}])(?:лвдс|лпдс|нпс|пмм)(?=$|[^\p{L}])|паливн\p{L}*\s+склад|склад\p{L}*\s+(?:пмм|палива)|"
        r"компресорн\p{L}*\s+станц|газопровод|газопровід|газоперекачувальн|газорозподільн|газокомпресорн|газопереробн|"
        r"газов\p{L}*\s+(?:термінал|завод)|перекачувальн\p{L}*\s+станц|товарн\p{L}*\s+парк|нафтовидобувн|платформ\p{L}*\s+родовищ")),
    ("legend/electricity.webp", _rx(
        r"\b(?:power station|power plant|substation|power lines?|electrical transformer|chp)\b|електростанц|підстанці|"
        r"теплоелектро|(?:^|[^\p{L}])(?:тец|тес|дрес|аес|гес|леп)(?=$|[^\p{L}])")),
    ("legend/railway.webp", _rx(
        r"\b(?:railway|railroad|rail yard|rail station|marshalling yard|locomotive depot)\b|залізниц|залізничн|"
        r"локомотивн\p{L}*\s+депо|сортувальн\p{L}*\s+станц")),
    ("map_marker_distillery.png", _rx(r"\b(?:distiller(?:y|ies)|ethanol plant|alcohol plant)\b|спиртзавод|спиртов\p{L}*\s+завод")),
    ("map_marker_military_depot.png", _rx(
        r"\b(?:military (?:base|unit|site|facility|school)|(?:ammunition|munitions|missile) (?:depot|storage|arsenal|base)|"
        r"arsenal|regiment|brigade|barracks|training (?:ground|range)|test range|command post)\b|"
        r"військов\p{L}*\s+(?:баз|частин|об'єкт|об’єкт|полігон|училищ)|арсенал|склад\p{L}*\s+(?:боєприпас|ракет)|"
        r"(?:^|[^\p{L}])(?:полігон\p{L}*|бригад\p{L}*|полк\p{L}*|казарм\p{L}*|дислокац\p{L}*)(?=$|[^\p{L}])|"
        r"командн\p{L}*\s+пункт|пункт\p{L}*\s+(?:управління|матеріального)|база\s+боєприпас")),
    ("legend/logistics.webp", _rx(
        r"\b(?:warehouse|logistics (?:hub|cent(?:er|re)|complex|terminal)|distribution cent(?:er|re)|sorting cent(?:er|re)|"
        r"data cent(?:er|re)|telecommunications|communications (?:hub|cent(?:er|re))|tv tower|repeater)\b|"
        r"(?:^|[^\p{L}])склад|логістичн|розподільч|сортувальн\p{L}*\s+центр|дата[- ]центр|телекомунікаці|"
        r"зв['’]язку|телевеж|ретранслятор")),
    ("map_marker_factory.png", _rx(
        r"\b(?:plant|factory|works|enterprise|design bureau|research institute|mine)\b|завод|комбінат|підприємств|"
        r"(?:^|[^\p{L}])(?:нді|мкб|кб)(?=$|[^\p{L}])|конструкторськ|шахт|технопарк|птахофабрик|виробнич\p{L}*\s+комплекс")),
]


def is_tanker_title(title_en: str, title_uk: str, maritime: bool) -> bool:
    en = title_en.strip()
    describes_facility = re.search(rf"\b(?:{_FACILITY_WORDS})\b", en, re.IGNORECASE)
    return bool(LEADING_TANKER.search(en)
                or (not describes_facility and (TANKER_IN_TITLE if maritime else TRAILING_TANKER).search(en))
                or UK_TANKER.search(title_uk.strip()))


def classify_icon(event: dict[str, Any], *, sanctions: bool = False) -> str:
    """Icon of the object a record describes; GENERAL_ICON when it fits no icon type.

    Mirrors the map's own icon rules (map.html eventMarkerImage), with object-kind words in
    the title taking precedence over a record's reporting scope. Sanctions actions are styled
    by the map at display time, so a group's stored icon describes the object itself.
    """
    title_en = str(event.get("titleEn") or "")
    title_uk = str(event.get("titleUk") or "")
    title = f"{title_en} {title_uk}"
    scope = event.get("eventScope")
    category = event.get("category")
    if sanctions and (scope == "SANCTIONS_ENFORCEMENT" or category in SANCTIONS_CATEGORIES):
        return "map_marker_sanctions.png"
    if "wildberries" in title.lower():
        return "wildberries_marker_logo_v1.png"
    if re.search(r"\bozon\b", title, re.IGNORECASE):
        return "legend/ozon.webp"
    if (event.get("assetId") == "asset_crimean_bridge"
            or re.search(r"\b(?:crimean|kerch) bridge\b", title_en, re.IGNORECASE)
            or _rx(r"(?:кримськ|керченськ)[а-яіїєґ]*\s+(?:міст|мост[а-яіїєґ]*)").search(title_uk)):
        return "map_marker_crimean_bridge.png"
    if scope != "PORT_INFRASTRUCTURE" and category in NAVAL_CATEGORIES:
        if (event.get("assetId") == "asset_ru_navy_moskva"
                or re.search(r"\bcruiser\s+[\"“]?(?:moskva|moscow)\b|\bmoskva\s+(?:missile\s+)?cruiser\b", title_en, re.I)
                or _rx(r"крейсер[а-яіїєґ]*\s+[«\"]?москва").search(title_uk)):
            return "map_marker_moskva.png"
        vessel_en = re.sub(r"\banti[- ]?submarine\b", "", title_en, flags=re.IGNORECASE)
        if (re.search(r"\bsubmarines?\b", vessel_en, re.IGNORECASE)
                or _rx(r"підводн[а-яіїєґ]*\s+(?:чов[а-яіїєґ]+|субмарин[а-яіїєґ]*)|субмарин[а-яіїєґ]*").search(title_uk)):
            return "map_marker_submarine.png"
        if is_tanker_title(title_en, title_uk, True):
            return "map_marker_tanker.png"
        civilian = category == "SHADOW_FLEET_DISRUPTION" or _rx(
            r"\b(?:civilian ship|cargo ship|container ship|bulk carrier|freighter|tug|tugboat|ferry)\b|"
            r"суховантаж|контейнеровоз|буксир|пором|вантажн\p{L}*\s+судн").search(title)
        return "map_marker_civilian_vessel.png" if civilian else "map_marker_warship_v2.png"
    if (re.search(r"\b(?:bridges?|overpass(?:es)?|viaducts?)\b", title_en, re.IGNORECASE)
            or _rx(r"(?:^|[^а-яіїєґ])(?:міст|мост(?:у|а|ом|і)|мости|шляхопровід|естакада)(?:$|[^а-яіїєґ])").search(title_uk)):
        return "map_marker_bridge.png"
    if _rx(r"\b(?:drone[ -]?port|drone airport)\b|дронопорт").search(title):
        return "legend/droneport.webp"
    if (scope in {"MILITARY_AVIATION", "MILITARY_TRANSPORT_AVIATION"}
            or re.search(r"\b(?:airfields?|airbases?|air base|aerodromes?|airports?)\b", title_en, re.IGNORECASE)
            or _rx(r"аеродром|авіабаз|аеропорт").search(title_uk)):
        return "map_marker_airfield.png"
    if is_tanker_title(title_en, title_uk, scope == "MARITIME"):
        return "map_marker_tanker.png"
    if scope in {"MARITIME", "GLOBAL_SHIPPING"}:
        return "map_marker_civilian_vessel.png"
    if _rx(r"\b(?:fuel shortage|fuel crisis|fuel restrictions?)\b|паливн\p{L}*\s+(?:криз|обмежен)|дефіцит\s+(?:пальн|бензин)").search(title):
        return "map_marker_fuel_crisis.png"
    for icon, pattern in TITLE_ICON_RULES:
        if pattern.search(title):
            return icon
    if scope in {"REGIONAL_INDICATOR", "ECONOMIC_INDICATOR"} or category in {
            "OFFICIAL_STATEMENT", "ECONOMIC_INDICATOR_UPDATE", "CORRECTION", "RETRACTION"}:
        return "map_marker_information.png"
    if scope == "PORT_INFRASTRUCTURE" or category == "PORT_LOGISTICS_DISRUPTION":
        return "legend/port.webp"
    if category in {"FUEL_SUPPLY_DISRUPTION", "ENERGY_EXPORT_DISRUPTION"}:
        return "loss_fuel_infrastructure_damaged_v3.png"
    if category in {"INDUSTRIAL_DISRUPTION", "DEFENSE_INDUSTRIAL_DISRUPTION"}:
        return "map_marker_factory.png"
    if scope == "AMMUNITION_LOGISTICS":
        return "map_marker_military_depot.png"
    if scope == "LOGISTICS_ROUTE":
        return "legend/logistics.webp"
    return GENERAL_ICON


def icon_family(icon: str) -> str:
    return "vessel" if icon in VESSEL_ICONS else icon


def is_sanctions(event: dict[str, Any]) -> bool:
    return event.get("eventScope") == "SANCTIONS_ENFORCEMENT" or event.get("category") in SANCTIONS_CATEGORIES


# --------------------------------------------------------------------------- types and topics

def _type(name, icon, pattern, mobile=False, vessel=False, topic=False):
    return {"nameUk": name, "icon": icon, "pattern": _rx(pattern), "mobile": mobile, "vessel": vessel,
            "topic": topic}


# Types and topics of the curated workbook, in matching order. A record that names no specific
# object joins the first type whose pattern matches it. `mobile` types (equipment, unnamed
# vessels) are grouped by type even when the record names the village or town it was hit in.
TYPE_RULES = [
    _type("Газові танкери", "map_marker_tanker.png",
          r"газовоз|\b(?:lng|lpg|gas)\s+(?:tanker|carrier)|(?:^|[^\p{L}])(?:lng|спг)(?=$|[^\p{L}])", mobile=True, vessel=True),
    _type("Нафтові танкери", "map_marker_tanker.png", r"танкер|\btankers?\b", mobile=True, vessel=True),
    _type("Буксири, пороми та допоміжні судна", "map_marker_civilian_vessel.png",
          r"буксир|пором|\b(?:tugs?|ferry|ferries|auxiliary)\b", mobile=True, vessel=True),
    _type("Військові кораблі та катери", "map_marker_warship_v2.png",
          r"корабл|катер|корвет|фрегат|тральщик|\b(?:warships?|boats?|corvette|frigate|minesweeper|landing craft)\b",
          mobile=True, vessel=True),
    _type("Вантажні судна та тіньовий флот", "map_marker_civilian_vessel.png",
          r"суховантаж|судн|\b(?:cargo|vessels?|ships?|freighter)\b", mobile=True, vessel=True),
    _type("Морські події та судноплавство", "map_marker_warship_v2.png",
          r"морськ\p{L}*\s+інцидент|судноплавств|\b(?:maritime incident|shipping)\b", topic=True),
    _type("РЛС", "legend/radar.webp", r"радіолокац|(?:^|[^\p{L}])(?:рлс|рлк)(?=$|[^\p{L}])|\bradars?\b", mobile=True),
    _type("РЕБ", "legend/air-defense.webp",
          r"(?:^|[^\p{L}])реб(?=$|[^\p{L}])|радіоелектронн\p{L}*\s+боротьб|\belectronic warfare\b", mobile=True),
    _type("ППО / ЗРК", "legend/air-defense.webp",
          r"(?:^|[^\p{L}])(?:ппо|зрк|зргк|пзрк)(?=$|[^\p{L}])|зенітн|панцир|с-300|с-400|тор-м|бук-м|\b(?:air defen[cs]e|sam)\b",
          mobile=True),
    _type("Ракетні комплекси", "map_marker_military_depot.png",
          r"іскандер|пусков\p{L}*\s+установ|ракетн\p{L}*\s+комплекс|\b(?:iskander|launchers?)\b", mobile=True),
    _type("Військова авіація", "map_marker_airfield.png",
          r"літак|винищувач|бомбардувальник|гелікоптер|(?:^|[^\p{L}])(?:су|міг|ту|іл|ка|мі)-\d|\b(?:aircraft|fighters?|bombers?|helicopters?)\b",
          mobile=True),
    _type("Об’єкти та склади БпЛА", "legend/droneport.webp",
          r"бпла|дрон|безпілотн|\b(?:uavs?|drones?)\b", mobile=True),
    _type("Військові об’єкти та частини", "map_marker_military_depot.png",
          r"військов\p{L}*\s+(?:частин|об)|пункт\p{L}*\s+управління|зосередження|\b(?:military unit|command post)\b", mobile=True),
    _type("Постачання та ринок пального", "map_marker_fuel_crisis.png",
          r"дефіцит|ліміт|обмежен\p{L}*\s+(?:продаж|відпуск)|черг\p{L}*\s+на\s+азс|заборон\p{L}*\s+(?:на\s+)?експорт|"
          r"виробництв\p{L}*\s+(?:бензин|пальн|дизел)|видобут\p{L}*\s+нафт|експорт\p{L}*\s+(?:нафт|бензин|дизел|пальн)|"
          r"\b(?:fuel (?:shortage|limits?|sales|crisis)|export ban|oil (?:output|exports?))\b", topic=True),
    _type("Авіасполучення та робота аеропортів", "map_marker_airfield.png",
          r"авіарух|авіасполуч|рейс|повітрян\p{L}*\s+простор|аеропорт\p{L}*.*(?:обмеж|призупин|закри)|\b(?:air traffic|flights|airspace)\b",
          topic=True),
    _type("Економічні та санкційні повідомлення", "map_marker_information.png",
          r"акці\p{L}*\s|біржі|біржа|експорт|санкці|\b(?:shares|exports?|sanctions?)\b", topic=True),
    _type("Ozon — загальні повідомлення", "legend/ozon.webp",
          r"(?:акці|котирув|біржі)\p{L}*.*\bozon\b|\bozon\b.*(?:акці|котирув|біржі)|\bozon (?:shares|stock)", topic=True),
    _type("Логістичні склади та хаби Wildberries", "wildberries_marker_logo_v1.png", r"wildberries"),
    _type("Автозаправні станції", "loss_fuel_infrastructure_damaged_v3.png",
          r"(?:^|[^\p{L}])азс(?=$|[^\p{L}])|автозаправн|\b(?:gas|fuel|filling) stations?\b"),
    _type("НПЗ", "loss_fuel_infrastructure_damaged_v3.png", r"нпз|нафтопереробн|\brefiner(?:y|ies)\b"),
    _type("Нафтобази та паливні склади", "loss_fuel_infrastructure_damaged_v3.png",
          r"нафтобаз|паливн\p{L}*\s+склад|склад\p{L}*\s+(?:пмм|палива)|\b(?:oil|fuel) (?:depots?|storage)\b"),
    _type("Нафтові та газові станції", "loss_fuel_infrastructure_damaged_v3.png",
          r"(?:^|[^\p{L}])(?:нпс|лвдс|лпдс)(?=$|[^\p{L}])|перекачувальн|компресорн|\b(?:pumping|compressor) stations?\b"),
    _type("Нафтогазова інфраструктура", "loss_fuel_infrastructure_damaged_v3.png",
          r"нафт|(?:^|[^\p{L}])газ\p{L}*|\b(?:oil|gas)\b"),
    _type("Електростанції та енергооб’єкти", "legend/electricity.webp",
          r"підстанц|електро|енерг|(?:^|[^\p{L}])(?:тец|тес|дрес|аес|гес|леп)(?=$|[^\p{L}])|\b(?:power|substations?|energy)\b"),
    _type("Залізнична інфраструктура", "legend/railway.webp", r"залізниц|залізничн|\b(?:railway|railroad)\b"),
    _type("Портова інфраструктура", "legend/port.webp", r"(?:^|[^\p{L}])порт\p{L}*|термінал|причал|\b(?:ports?|terminals?)\b"),
    _type("Телекомунікаційна інфраструктура", "legend/logistics.webp", r"зв['’]язк|телеком|телевеж|\b(?:telecom|communications?)\b"),
    _type("Спиртзаводи", "map_marker_distillery.png", r"спиртзавод|спиртов|\bdistiller"),
    _type("Оборонні підприємства", "map_marker_factory.png", r"оборонн\p{L}*\s+(?:підприємств|завод)|\bdefen[cs]e (?:plant|enterprise)\b"),
    _type("Промислові підприємства", "map_marker_factory.png", r"завод|комбінат|підприємств|\b(?:plant|factory)\b"),
    _type("Логістичні склади та хаби", "legend/logistics.webp", r"склад|логістичн|\b(?:warehouse|logistics)\b"),
    _type("Аеродроми та авіаційна інфраструктура", "map_marker_airfield.png", r"аеродром|авіабаз|\b(?:airfield|air base)\b"),
    _type("Цивільна інфраструктура", GENERAL_ICON,
          r"житлов|будин|багатоповерх|трц|лікарн|школ|університет|\b(?:residential|building|hospital|school)\b"),
    _type("Повідомлення про атаки та вибухи", GENERAL_ICON, r"вибух|атак|пожеж|наслідк|\b(?:explosions?|attacks?|fire)\b",
          topic=True),
]
TYPE_BY_NAME = {rule["nameUk"]: rule for rule in TYPE_RULES}

# Words that describe what happened or where, not which object it was.
STOPWORDS = {
    "у", "в", "на", "біля", "поблизу", "під", "до", "та", "і", "й", "з", "із", "зі", "по", "за", "від", "для", "про",
    "район", "районі", "району", "області", "область", "обл", "краю", "край", "республіці", "республіка", "республіки",
    "місті", "місто", "селі", "село", "селищі", "селище", "округ", "окрузі", "околицях", "околиці", "території",
    "пожежа", "пожежу", "ураження", "уражено", "атака", "атаку", "атаки", "удар", "удари", "вибух", "вибухи",
    "пошкодження", "пошкоджено", "наслідки", "дронів", "дрони", "безпілотників", "рф", "росії", "російськ", "росія",
    "the", "a", "an", "of", "in", "at", "on", "near", "and", "to", "fire", "strike", "attack", "damage", "damaged",
    "region", "oblast", "krai", "russian", "russia", "federation", "untitled", "unnamed", "без", "назви", "name",
    "через", "річку", "річці", "річки", "інші", "інших", "other", "others", "кілька", "двох", "два", "дві", "three",
    "інфраструктура", "інфраструктури", "інфраструктуру", "infrastructure", "об'єкт", "об'єкти", "об'єкта",
    "об'єктів", "facility", "facilities", "site", "енергетична", "енергетичної", "energy",
    # Kinds of vessel: the name in quotes, not the kind, identifies a ship.
    "судно", "судна", "суден", "суднах", "танкер", "танкери", "танкерів", "газовоз", "суховантаж", "буксир",
    "пором", "корабель", "кораблі", "кораблів", "катер", "катери", "тіньового", "флоту", "флот",
    "vessel", "vessels", "ship", "ships", "tanker", "tankers", "shadow", "fleet", "cargo", "tug", "ferry",
}


def name_tokens(*titles: str) -> list[str]:
    tokens = []
    for title in titles:
        title = re.sub(r"\([^)]*\)", " ", title or "")
        tokens += [t for t in normalize_title(title).split() if len(t) >= 3 and not t.isdigit()]
    return tokens


@lru_cache(maxsize=None)
def is_kind_word(token: str) -> bool:
    """A word naming a kind of object ("підстанція", "аеродром", "refinery"), not one object."""
    # Kind roots start the word: "шахта" is a kind, "Новошахтинський" is a name.
    return any(rule["pattern"].match(token) for rule in TYPE_RULES if not rule["topic"]) or any(
        pattern.match(token) for _, pattern in TITLE_ICON_RULES)


def identity_stems(*titles: str) -> set[str]:
    return {stem(t) for t in name_tokens(*titles) if not is_kind_word(t)}


# --------------------------------------------------------------------------- registry

def load_registry(path: Path = REGISTRY_PATH) -> dict:
    if not path.exists():
        return {"schemaVersion": 2, "groups": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_registry(registry: dict, path: Path = REGISTRY_PATH) -> None:
    registry["schemaVersion"] = 2
    registry["groupCount"] = len(registry["groups"])
    registry["eventCount"] = sum(len(g["eventIds"]) for g in registry["groups"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def group_key(level: str, name_uk: str, salt: str = "") -> str:
    return f"{level}_" + hashlib.sha256(f"{level}|{name_uk}{salt}".encode("utf-8")).hexdigest()[:12]


def group_icon(group: dict, members: list[dict]) -> str:
    """Icon a group keeps for good: its type's icon, or the icon type of the object."""
    if group["level"] != "object":
        rule = TYPE_BY_NAME.get(group["nameUk"])
        return rule["icon"] if rule else GENERAL_ICON
    facts = [m for m in members if not is_sanctions(m)] or members
    # A record about the vessel itself says what the object is better than a port/infra one.
    naval = [m for m in facts if m.get("category") in NAVAL_CATEGORIES]
    category = Counter(m.get("category") for m in (naval or facts)).most_common(1)[0][0] if facts else None
    scope = Counter(m.get("eventScope") for m in facts).most_common(1)[0][0] if facts else None
    asset = next((m.get("assetId") for m in facts if m.get("assetId")), None)
    icon = classify_icon({"titleUk": group["nameUk"], "titleEn": group.get("nameEn") or "",
                          "category": category, "eventScope": scope, "assetId": asset})
    if icon not in {GENERAL_ICON, "map_marker_information.png"}:
        return icon
    # The name says too little, or only how the record was reported: ask the records.
    votes = Counter(classify_icon(m) for m in facts)
    for weak in (GENERAL_ICON, "map_marker_information.png"):
        votes.pop(weak, None)
    return votes.most_common(1)[0][0] if votes else icon


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- matcher

class GroupMatcher:
    """Finds the registry group a new record belongs to."""

    def __init__(self, registry: dict, events: Iterable[dict]):
        self.registry = registry
        self.events = {e["id"]: e for e in events}
        self.groups = registry["groups"]
        self.by_key = {g["key"]: g for g in self.groups}
        self.membership = {eid: g for g in self.groups for eid in g["eventIds"]}
        self._index()

    def _index(self) -> None:
        self.asset_owner, self.alias_owner, self.profiles = {}, {}, {}
        self.type_area = {}
        df, quote_df = Counter(), Counter()
        for group in self.groups:
            members = [self.events[i] for i in group["eventIds"] if i in self.events]
            if group["level"] != "object":
                for member in members:
                    self.type_area.setdefault((group["nameUk"], map_area(member)), group)
                self.type_area.setdefault((group["nameUk"], None), group)
                continue
            titles = [group["nameUk"], group.get("nameEn") or ""]
            titles += [t for m in members for t in (m.get("titleUk") or "", m.get("titleEn") or "")]
            areas = {map_area(m) for m in members}
            stems = identity_stems(*titles)
            vessel = icon_family(group.get("markerIcon") or "") == "vessel" or any(
                m.get("category") in NAVAL_CATEGORIES for m in members)
            name_stems = [identity_stems(name) for name in (group["nameUk"], group.get("nameEn") or "")]
            self.profiles[group["key"]] = dict(group=group, areas=areas, stems=stems, vessel=vessel,
                                               name_stems=name_stems, prefixes={s[:5] for s in stems},
                                               quotes=quoted_names(*titles), icon=group.get("markerIcon") or GENERAL_ICON)
            df.update(stems)
            quote_df.update(self.profiles[group["key"]]["quotes"])
            for member in members:
                if member.get("assetId"):
                    self.asset_owner.setdefault(member["assetId"], group)
            for title in titles:
                if normalize_title(title):
                    self.alias_owner.setdefault(normalize_title(title), []).append(group)
        # Stems shared by many objects ("завод", "нафтобаза", region words) do not identify one.
        self.common = {s for s, n in df.items() if n >= 6} | {stem(w) for w in STOPWORDS} | GEO_STEMS
        # A quoted name several objects carry is an operator or brand («Яндекс»), not an object.
        self.brand_quotes = {q for q, n in quote_df.items() if n >= 2}

    def add(self, group: dict) -> None:
        self.groups.append(group)
        self.by_key[group["key"]] = group
        for eid in group["eventIds"]:
            self.membership[eid] = group
        self._index()

    @staticmethod
    def _area_ok(area: str, areas: set[str]) -> bool:
        # A broad place cannot rule an object out; two specific places must agree.
        return area in areas or area in VAGUE_AREAS or not (areas - VAGUE_AREAS)

    def identity(self, event: dict) -> tuple[set[str], set[str]]:
        """(distinctive name stems, quoted names) a record identifies its object by."""
        title_uk, title_en = event.get("titleUk") or "", event.get("titleEn") or ""
        own = identity_stems(title_uk, title_en) - self.common
        return own, quoted_names(title_uk, title_en)

    def match(self, event: dict) -> tuple[dict | None, str]:
        """(group, reason) for an existing group, or (None, reason) when a new group is needed."""
        title_uk, title_en = event.get("titleUk") or "", event.get("titleEn") or ""
        area = map_area(event)
        icon = classify_icon(event)
        vessel = event.get("category") in NAVAL_CATEGORIES or icon_family(icon) == "vessel"

        def compatible(profile) -> bool:
            if vessel != profile["vessel"]:
                return False
            if not vessel and not self._area_ok(area, profile["areas"]):
                return False
            ours, theirs = icon_family(icon), icon_family(profile["icon"])
            return GENERAL_ICON in (icon, profile["icon"]) or ours == theirs

        if event.get("assetId") and (group := self.asset_owner.get(event["assetId"])):
            return group, "asset"
        own, quotes = self.identity(event)
        if own or quotes:  # a bare "oil depot" or "Russian Federation, X" names no object
            for title in (title_uk, title_en):
                candidates = {g["key"]: g for g in self.alias_owner.get(normalize_title(title), [])
                              if compatible(self.profiles[g["key"]])}
                if len(candidates) == 1:
                    return next(iter(candidates.values())), "name"
            scored = []
            for profile in self.profiles.values():
                if not compatible(profile):
                    continue
                shared_quotes = quotes & profile["quotes"]
                if quotes and profile["quotes"] and not shared_quotes:
                    continue  # both name an object, and the names differ
                # Share of the group's own name (in either language) that the record repeats.
                covered = max((len(own & (names - self.common)) / len(names - self.common)
                               for names in profile["name_stems"] if names - self.common), default=0.0)
                shared = own & (profile["stems"] - self.common)
                naming = shared_quotes - self.brand_quotes
                # Half a name plus a word this object's records never use is another object
                # ("Delta Harmony" is not "Delta Supreme", «Яндекс» in Володимир is not in Калуга).
                # (compared on a shorter prefix, so a case ending — "центр"/"центрі" — is no new word)
                stray = {w for w in own - profile["stems"] if w[:5] not in profile["prefixes"]}
                if not naming and not (shared and covered >= 0.5 and (covered == 1 or not stray)):
                    continue
                scored.append((3 * len(naming) + len(shared_quotes - naming) + len(shared) + covered, profile))
            if scored:
                top = max(score for score, _ in scored)
                best = [p for score, p in scored if score == top]
                if len(best) > 1:
                    best = [p for p in best if area in p["areas"]]
                if len(best) == 1:
                    return best[0]["group"], "distinctive name"

        rule = self.type_rule(event, own, quotes)
        if rule and (group := self.type_area.get((rule["nameUk"], None))):
            return group, f"type {rule['nameUk']}"
        return None, "new object"

    def type_rule(self, event: dict, own: set[str], quotes: set[str]) -> dict | None:
        """The type or topic of a record that names no specific object, if any."""
        text = f"{event.get('titleUk') or ''} {event.get('titleEn') or ''}"
        naval = event.get("category") in NAVAL_CATEGORIES
        for rule in TYPE_RULES:
            if not rule["pattern"].search(text) or rule["vessel"] != naval:
                continue
            if rule["topic"]:
                return rule
            # Words that only restate the type ("підстанція", "нафтобаза") do not name an object.
            named = {t for t in name_tokens(event.get("titleUk") or "", event.get("titleEn") or "")
                     if stem(t) in own and not rule["pattern"].search(t)}
            if rule["vessel"]:
                unnamed = re.search(r"без назви|untitled|unnamed|#\d", text, re.IGNORECASE)
                return rule if unnamed or not (quotes or named) else None
            if rule["mobile"] and not quotes:
                return rule
            return None if (quotes or named) else rule
        return None


def new_object_group(event: dict, name_uk: str | None = None, name_en: str | None = None,
                     origin: str = "auto") -> dict:
    name_uk = (name_uk or event.get("titleUk") or event.get("titleEn") or event["id"]).strip()
    name_en = (name_en or event.get("titleEn") or name_uk).strip()
    group = {"key": group_key("object", name_uk, "|" + event["id"]), "level": "object",
             "nameUk": name_uk, "nameEn": name_en, "eventIds": [event["id"]],
             "origin": origin, "createdAt": now_iso()}
    group["markerIcon"] = group_icon(group, [event])
    return group


def find_group_by_name(registry: dict, events: dict, name_uk: str, event: dict) -> dict | None:
    """Existing group with this exact name; among namesakes, the one in the record's place."""
    named = [g for g in registry["groups"] if g["nameUk"].strip() == name_uk.strip()]
    if len(named) <= 1:
        return named[0] if named else None
    area = map_area(event)
    local = [g for g in named if g["level"] != "object"
             or area in {map_area(events[i]) for i in g["eventIds"] if i in events}]
    return local[0] if len(local) == 1 else None


def assign_events(registry: dict, events: list[dict], skip_ids: set[str] = frozenset(),
                  hints: dict[str, dict] | None = None) -> list[tuple[dict, dict, str, bool]]:
    """File every unfiled record into the registry; returns (event, group, reason, created)."""
    hints = hints or {}
    by_id = {e["id"]: e for e in events}
    matcher = GroupMatcher(registry, events)
    results = []
    for event in sorted(events, key=lambda e: (e["date"], e["id"])):
        if event["id"] in matcher.membership or event["id"] in skip_ids:
            continue
        hint = hints.get(event["id"]) or {}
        group, reason, created = None, "", False
        if hint.get("nameUk"):
            group = find_group_by_name(registry, by_id, hint["nameUk"], event)
            reason = "agent named an existing group" if group else "agent named a new group"
            if group is None:
                group, created = new_object_group(event, hint["nameUk"], hint.get("nameEn"), "agent"), True
        if group is None:
            group, reason = matcher.match(event)
        if group is None:
            group, created = new_object_group(event), True
        if created:
            matcher.add(group)
        else:
            group["eventIds"].append(event["id"])
            matcher.membership[event["id"]] = group
            if group["level"] == "object":
                matcher._index()
        results.append((event, group, reason, created))
    return results
