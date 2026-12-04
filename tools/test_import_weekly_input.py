"""The near-duplicate check of the weekly import: same event, other words; or another object."""

import importlib.util
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
_spec = importlib.util.spec_from_file_location("import_weekly_input", TOOLS / "import-weekly-input.py")
wk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wk)

STERLITAMAK = ("Стерлітамак, Башкортостан (узагальнено)", "Sterlitamak, Bashkortostan (generalized)")
RYAZAN = ("Рязань, Рязанська область (узагальнено)", "Ryazan, Ryazan Oblast (generalized)")


def event(row_id, title_uk, title_en, place, category="INDUSTRIAL_DISRUPTION", day="2026-09-04",
          lat=53.63, lng=55.95):
    return dict(id=row_id, date=day, titleUk=title_uk, titleEn=title_en, category=category,
                approximateLocationLabelUk=place[0], approximateLocationLabelEn=place[1],
                lat=lat, lng=lng, eventScope="TERRITORIAL_RUSSIA", theater="RUSSIA_INTERNAL")


def index(*events):
    by_date = {}
    for known in events:
        record = wk.dedup_record(known)
        by_date.setdefault(record["date"], []).append(record)
    return by_date


SNKHZ = event("snkhz", "Стерлітамацький нафтохімічний завод (СНХЗ)",
              "Sterlitamak Petrochemical Plant (SNKhZ)", STERLITAMAK)
AVANGARD = event("avangard", "Завод ФКП «Авангард» у Стерлітамаку", "FKP Avangard plant in Sterlitamak",
                 STERLITAMAK)


class NearDuplicateTest(unittest.TestCase):
    def duplicate(self, new, *known, same_object=None, hint=None):
        return wk.is_fuzzy_duplicate(wk.dedup_record(new, hint), index(*known), same_object)

    def test_two_named_plants_in_one_city_are_two_events(self):
        # They share only the city's name, and the registry does not file them together.
        self.assertFalse(self.duplicate(AVANGARD, SNKHZ))
        self.assertFalse(self.duplicate(AVANGARD, SNKHZ, same_object=lambda record, known: False))

    def test_the_same_object_in_other_words_is_one_event(self):
        known = event("r1", "Рязанський НПЗ", "Refinery in Ryazan", RYAZAN, lat=54.6, lng=39.7)
        new = event("r2", "НПЗ у Рязані", "Ryazan oil refinery", RYAZAN, lat=54.62, lng=39.72)
        self.assertTrue(self.duplicate(new, known))  # names nothing but its place
        quoted = event("k1", "Нафтобаза «Кристал»", "Kristal oil depot", RYAZAN, lat=54.6, lng=39.7)
        retold = event("k2", "Пожежа на нафтобазі «Кристал» у Рязані", "Fire at the Kristal oil depot",
                       RYAZAN, lat=54.6, lng=39.7)
        self.assertTrue(self.duplicate(retold, quoted))  # a shared word that names the object

    def test_other_words_for_one_registry_object_are_one_event(self):
        new = event("s2", "СНХЗ у Стерлітамаку", "SNKhZ in Sterlitamak", STERLITAMAK)
        renamed = dict(SNKHZ, titleUk="Нафтохімічний завод у Стерлітамаку",
                       titleEn="Petrochemical plant in Sterlitamak")
        self.assertTrue(self.duplicate(new, renamed, same_object=lambda record, known: True))
        self.assertFalse(self.duplicate(new, renamed, same_object=lambda record, known: False))

    def test_guards_on_day_category_and_distance_still_hold(self):
        self.assertFalse(self.duplicate(dict(SNKHZ, id="x", date="2026-09-05"), SNKHZ))
        self.assertFalse(self.duplicate(dict(SNKHZ, id="x", category="INFRASTRUCTURE_DISRUPTION"), SNKHZ))
        self.assertFalse(self.duplicate(dict(SNKHZ, id="x", lat=54.5), SNKHZ))
        self.assertTrue(self.duplicate(dict(SNKHZ, id="x"), SNKHZ))


class RegistryIdentityTest(unittest.TestCase):
    def setUp(self):
        self.old = event("a0", "Ракетобудівне підприємство АТ «Авангард»", "Avangard missile plant",
                         STERLITAMAK, day="2025-01-04")
        self.registry = {"groups": [
            dict(key="o_snkhz", level="object", nameUk=SNKHZ["titleUk"], nameEn=SNKHZ["titleEn"],
                 eventIds=["snkhz"], markerIcon="fire_marker.png"),
            dict(key="o_avangard", level="object", nameUk=self.old["titleUk"], nameEn=self.old["titleEn"],
                 eventIds=["a0"], markerIcon="fire_marker.png"),
            dict(key="t_fire", level="topic", nameUk="Повідомлення про атаки та вибухи", nameEn="Attacks",
                 eventIds=["f1", "f2"], markerIcon="fire_marker.png"),
        ]}
        self.same = wk.RegistryIdentity([SNKHZ, self.old], registry=self.registry)

    def test_a_record_goes_where_its_group_name_or_the_matcher_files_it(self):
        snkhz = wk.dedup_record(SNKHZ)
        self.assertFalse(self.same(wk.dedup_record(AVANGARD, "Ракетобудівне підприємство АТ «Авангард»"), snkhz))
        self.assertTrue(self.same(wk.dedup_record(dict(AVANGARD, id="n1"), SNKHZ["titleUk"]), snkhz))
        # The agent named a group the registry does not have: a new object.
        self.assertFalse(self.same(wk.dedup_record(dict(AVANGARD, id="n2"), "Завод «Авангард»"), snkhz))

    def test_a_topic_group_is_not_one_object(self):
        f1 = event("f1", "Вибухи у Стерлітамаку", "Explosions in Sterlitamak", STERLITAMAK)
        f2 = event("f2", "Пожежа у Стерлітамаку", "Fire in Sterlitamak", STERLITAMAK)
        self.assertFalse(self.same(wk.dedup_record(f1), wk.dedup_record(f2)))


ROSTOV = ("Ростовська область (узагальнено)", "Rostov Oblast (generalized)")
AZOV_PORT = ("Порт Азов, Ростовська область (узагальнено)", "Port of Azov, Rostov Oblast (generalized)")
ARTICLE = "https://www.pravda.com.ua/news/2026/12/02/8065593/"


class OneReportCollectedTwiceTest(unittest.TestCase):
    """2026-12-02 was collected twice (the search window overlaps the last report by a day)."""

    def setUp(self):
        self.first = event("azov_port", "Два комерційні судна в порту Азов",
                           "Two commercial vessels in the Port of Azov", AZOV_PORT,
                           category="INFRASTRUCTURE_DISRUPTION", day="2026-12-02", lat=47.1, lng=39.4)
        # The second copy was generalized to the oblast centre, ~150 km from the port.
        self.again = event("azov_oblast", "Комерційні судна пошкоджено в порту Азов",
                           "Commercial vessels damaged at the Port of Azov", ROSTOV,
                           category="INFRASTRUCTURE_DISRUPTION", day="2026-12-02", lat=47.72, lng=41.14)

    def repeated(self, new, known, new_urls=(ARTICLE,), known_urls=(ARTICLE,), same=True):
        by_date = {known["date"]: [wk.dedup_record(known, sources=known_urls)]}
        record = wk.dedup_record(new, sources=new_urls)
        return wk.is_fuzzy_duplicate(record, by_date, same_object=lambda record, known: same)

    def test_one_article_about_one_object_is_one_event_wherever_it_is_placed(self):
        self.assertGreater(wk.haversine_km(47.1, 39.4, 47.72, 41.14), wk.FUZZY_KM)
        self.assertEqual(self.repeated(self.again, self.first), "azov_port")
        # The same article written another way (no scheme, "www." or trailing slash).
        self.assertEqual(self.repeated(self.again, self.first,
                                       new_urls=("pravda.com.ua/news/2026/12/02/8065593",)), "azov_port")

    def test_far_apart_without_a_shared_source_stays_two_events(self):
        self.assertIsNone(self.repeated(self.again, self.first,
                                        new_urls=("https://www.kommersant.ru/doc/1",)))
        self.assertIsNone(self.repeated(self.again, self.first, new_urls=()))

    def test_one_article_about_two_objects_keeps_both(self):
        # The registry files them under two objects: one article, two events.
        self.assertIsNone(self.repeated(self.again, self.first, same=False))
        refinery = event("r1", "Рязанський НПЗ", "Refinery in Ryazan", RYAZAN, lat=54.6, lng=39.7)
        depot = event("k1", "Нафтобаза «Кристал»", "Kristal oil depot", RYAZAN, lat=54.6, lng=39.7)
        self.assertIsNone(self.repeated(depot, refinery, same=False))

    def test_day_and_category_guards_still_hold(self):
        self.assertIsNone(self.repeated(dict(self.again, date="2026-12-03"), self.first))
        self.assertIsNone(self.repeated(dict(self.again, category="MILITARY_ASSET_DISRUPTION"), self.first))

    def test_a_type_or_topic_group_is_not_one_object(self):
        # Two unnamed tankers from one article share a topic group, not an object.
        f1 = event("f1", "Танкер тіньового флоту", "Shadow fleet tanker", ROSTOV,
                   category="SHADOW_FLEET_DISRUPTION", day="2026-12-02", lat=47.1, lng=39.4)
        f2 = event("f2", "Ще один танкер тіньового флоту", "Another shadow fleet tanker", ROSTOV,
                   category="SHADOW_FLEET_DISRUPTION", day="2026-12-02", lat=46.0, lng=37.0)
        registry = {"groups": [dict(key="t_tankers", level="topic", nameUk="Нафтові танкери",
                                    nameEn="Oil tankers", eventIds=["f1", "f2"],
                                    markerIcon="fire_marker.png")]}
        same = wk.RegistryIdentity([f1, f2], registry=registry)
        by_date = {"2026-12-02": [wk.dedup_record(f1, sources=(ARTICLE,))]}
        self.assertIsNone(wk.is_fuzzy_duplicate(wk.dedup_record(f2, sources=(ARTICLE,)), by_date, same))


if __name__ == "__main__":
    unittest.main()
