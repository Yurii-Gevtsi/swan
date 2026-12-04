"""Filing new records into map groups, and the icon a new group gets."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_groups as mg  # noqa: E402


def record(row_id, title, region="ru_rostov_oblast", category="FUEL_SUPPLY_DISRUPTION", day="2026-12-01", **extra):
    return dict(id=row_id, date=day, titleUk=title, titleEn=extra.pop("en", title), category=category,
                eventScope="CIVILIAN_INFRASTRUCTURE", regionId=region, theater="RUSSIA_INTERNAL", **extra)


def group(key, level, name, ids, name_en=None, icon=None):
    return dict(key=key, level=level, nameUk=name, nameEn=name_en or name, eventIds=list(ids),
                origin="workbook", markerIcon=icon)


class FilingTest(unittest.TestCase):
    def setUp(self):
        self.library = [
            record("a1", "Новошахтинський НПЗ", en="Novoshakhtinsk oil refinery"),
            record("a2", "Новошахтинський завод нафтопродуктів"),
            record("b1", "Електропідстанція «Сулин»", category="INFRASTRUCTURE_DISRUPTION"),
            record("c1", "Радіолокаційна станція у Брянській області", region="ru_bryansk_oblast",
                   category="MILITARY_ASSET_DISRUPTION"),
            record("d1", "Ухтинський НПЗ", region="ru_komi", assetId="asset_ukhta"),
        ]
        groups = [group("o_nov", "object", "Новошахтинський НПЗ", ["a1", "a2"], "Novoshakhtinsk oil refinery"),
                  group("o_sul", "object", "Електропідстанція «Сулин»", ["b1"]),
                  group("t_rls", "type", "РЛС", ["c1"]),
                  group("o_ukh", "object", "Ухтинський НПЗ", ["d1"])]
        self.registry = {"groups": groups}
        by_id = {e["id"]: e for e in self.library}
        for g in groups:
            g["markerIcon"] = mg.group_icon(g, [by_id[i] for i in g["eventIds"]])

    def file(self, *new, hints=None):
        results = mg.assign_events(self.registry, self.library + list(new), hints=hints)
        return {e["id"]: (g["nameUk"], created) for e, g, _, created in results}

    def test_a_known_object_joins_its_marker(self):
        filed = self.file(record("n1", "Пожежа на Новошахтинському НПЗ", day="2026-12-02"),
                          record("n2", "Удар по НПЗ у Новошахтинську", day="2026-12-03"),
                          record("n3", "Нафтопереробний завод", region="ru_komi", assetId="asset_ukhta"))
        self.assertEqual(filed["n1"], ("Новошахтинський НПЗ", False))
        self.assertEqual(filed["n2"], ("Новошахтинський НПЗ", False))
        self.assertEqual(filed["n3"], ("Ухтинський НПЗ", False))  # same asset
        self.assertIn("n1", self.registry["groups"][0]["eventIds"])

    def test_an_unknown_object_starts_a_new_marker_with_its_icon(self):
        filed = self.file(record("n1", "Аеродром «Міллерово»", category="MILITARY_ASSET_DISRUPTION"),
                          record("n2", "Аеродром «Міллерово»", category="MILITARY_ASSET_DISRUPTION", day="2026-12-05"),
                          record("n3", "Будівля адміністрації", category="MILITARY_ASSET_DISRUPTION"))
        self.assertEqual(filed["n1"], ("Аеродром «Міллерово»", True))
        self.assertEqual(filed["n2"], ("Аеродром «Міллерово»", False))  # the new group is found next time
        new = {g["nameUk"]: g for g in self.registry["groups"] if g.get("origin") == "auto"}
        self.assertEqual(new["Аеродром «Міллерово»"]["markerIcon"], "map_marker_airfield.png")
        self.assertEqual(new["Будівля адміністрації"]["markerIcon"], mg.GENERAL_ICON)

    def test_same_name_elsewhere_or_a_different_kind_is_a_different_object(self):
        filed = self.file(record("n1", "Новошахтинський НПЗ", region="ru_samara_oblast"),
                          record("n2", "Електропідстанція в Новошахтинську", category="INFRASTRUCTURE_DISRUPTION"),
                          record("n3", "Електропідстанція «Тамань»", category="INFRASTRUCTURE_DISRUPTION",
                                 region="ru_krasnodar_krai"))
        self.assertTrue(all(created for _, created in filed.values()))

    def test_a_shared_brand_or_half_a_name_is_not_the_same_object(self):
        self.library += [record("y1", "Дата-центр «Яндекса» у Калузі", region="ru_kaluga_oblast"),
                         record("y2", "Дата-центр «Яндекса» у Сасово", region="ru_kaluga_oblast"),
                         record("t1", "Танкер Delta Supreme", region="ru_kaluga_oblast")]
        self.registry["groups"] += [group("o_y1", "object", "Дата-центр «Яндекса» у Калузі", ["y1"]),
                                    group("o_y2", "object", "Дата-центр «Яндекса» у Сасово", ["y2"]),
                                    group("o_t1", "object", "Танкер Delta Supreme", ["t1"])]
        filed = self.file(record("n1", "Дата-центр «Яндекса» у Володимирі", region="ru_kaluga_oblast"),
                          record("n2", "Танкер Delta Harmony", region="ru_kaluga_oblast"),
                          record("n3", "Пожежа в дата-центрі «Яндекса» у Калузі", region="ru_kaluga_oblast"))
        self.assertTrue(filed["n1"][1])
        self.assertTrue(filed["n2"][1])
        self.assertEqual(filed["n3"], ("Дата-центр «Яндекса» у Калузі", False))

    def test_a_record_naming_no_object_joins_its_type(self):
        filed = self.file(record("n1", "РЛС у Брянській області (район Трубчевська)", region="ru_bryansk_oblast",
                                 category="MILITARY_ASSET_DISRUPTION"),
                          record("n2", "нафтобаза", region="ru_rostov_oblast"))
        self.assertEqual(filed["n1"], ("РЛС", False))
        self.assertTrue(filed["n2"][1])  # no "Нафтобази" type in this registry: a new marker

    def test_the_agent_can_name_the_group(self):
        filed = self.file(record("n1", "Атака на завод у Новошахтинську", day="2026-12-04"),
                          record("n2", "Нова ціль", region="ru_kursk_oblast"),
                          hints={"n1": {"nameUk": "Новошахтинський НПЗ"},
                                 "n2": {"nameUk": "Курська ТЕЦ-1", "nameEn": "Kursk CHP-1"}})
        self.assertEqual(filed["n1"], ("Новошахтинський НПЗ", False))
        self.assertEqual(filed["n2"], ("Курська ТЕЦ-1", True))
        created = next(g for g in self.registry["groups"] if g["nameUk"] == "Курська ТЕЦ-1")
        self.assertEqual((created["origin"], created["nameEn"], created["markerIcon"]),
                         ("agent", "Kursk CHP-1", "legend/electricity.webp"))

    def test_records_already_filed_never_move(self):
        before = [list(g["eventIds"]) for g in self.registry["groups"]]
        self.assertEqual(self.file(), {})
        self.assertEqual([g["eventIds"] for g in self.registry["groups"]], before)


class IconTest(unittest.TestCase):
    def icon(self, title, category="INFRASTRUCTURE_DISRUPTION", scope="CIVILIAN_INFRASTRUCTURE", en=""):
        return mg.classify_icon(dict(titleUk=title, titleEn=en, category=category, eventScope=scope))

    def test_object_kinds(self):
        self.assertEqual(self.icon("Кримський міст"), "map_marker_crimean_bridge.png")
        self.assertEqual(self.icon("Аеродром «Енгельс»"), "map_marker_airfield.png")
        self.assertEqual(self.icon("Танкер «Аура»", "SHADOW_FLEET_DISRUPTION", "MARITIME"), "map_marker_tanker.png")
        self.assertEqual(self.icon("Нафтобаза «Брянськ»", "MILITARY_ASSET_DISRUPTION"),
                         "loss_fuel_infrastructure_damaged_v3.png")
        self.assertEqual(self.icon("Мічурінська ТЕЦ", "FUEL_SUPPLY_DISRUPTION"), "legend/electricity.webp")
        self.assertEqual(self.icon("Завод «Енергія» (Єлець)", "MILITARY_ASSET_DISRUPTION"), "map_marker_factory.png")
        self.assertEqual(self.icon("Хімічний завод «Азот»"), "map_marker_chemical_plant.png")

    def test_an_oil_depot_in_a_regional_report_keeps_its_kind(self):
        self.assertEqual(self.icon("Склад ПММ у Борисівці", "FUEL_SUPPLY_DISRUPTION", "REGIONAL_INDICATOR"),
                         "loss_fuel_infrastructure_damaged_v3.png")
        self.assertEqual(self.icon("Скорочення експорту", "FUEL_SUPPLY_DISRUPTION", "ECONOMIC_INDICATOR"),
                         "map_marker_information.png")

    def test_anything_else_gets_the_general_marker(self):
        self.assertEqual(self.icon("Будівля адміністрації", "MILITARY_ASSET_DISRUPTION"), mg.GENERAL_ICON)


if __name__ == "__main__":
    unittest.main()
