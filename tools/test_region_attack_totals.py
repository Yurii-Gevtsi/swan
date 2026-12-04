"""The attack-totals region layer counts the strike records the map shows, by region."""

import importlib.util
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
_spec = importlib.util.spec_from_file_location("region_attack_totals", TOOLS / "build-region-attack-totals.py")
rat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rat)


def square(iso, west, south, size):
    ring = [[west, south], [west + size, south], [west + size, south + size], [west, south + size], [west, south]]
    points = ring[:-1]
    return {"iso": iso, "name": iso, "polygons": [[ring]],
            "bbox": (west, south, west + size, south + size),
            "center": (sum(p[1] for p in points) / 4, sum(p[0] for p in points) / 4)}


def event(row_id, day, lat, lng, title="Нафтобаза", category="FUEL_SUPPLY_DISRUPTION", **extra):
    return dict(id=row_id, date=day, lat=lat, lng=lng, titleUk=title, titleEn=extra.pop("en", "Oil depot"),
                category=category, eventScope=extra.pop("scope", "CIVILIAN_INFRASTRUCTURE"), **extra)


class RegionAttackTotalsTest(unittest.TestCase):
    def setUp(self):
        # RU-AD is enclosed by RU-KDA, like Adygea inside Krasnodar Krai.
        self.regions = [square("RU-AD", 1.0, 1.0, 1.0), square("RU-KDA", 0.0, 0.0, 3.0)]
        self.regions.sort(key=lambda r: r["iso"])  # the enclosed region is tested first

    def build(self, *events):
        layer = rat.build(list(events), self.regions, {"RU-KDA": "Краснодарський край"})
        return layer, {r["iso"]: r for r in layer["regions"]}

    def test_days_and_records_per_region(self):
        layer, regions = self.build(
            event("a", "2026-11-01", 0.5, 0.5), event("b", "2026-11-01", 2.5, 2.5),
            event("c", "2026-11-03", 0.4, 2.6))
        kda = regions["RU-KDA"]
        self.assertEqual((kda["attackCount"], kda["targetCount"]), (2, 3))
        self.assertEqual([d["targetCount"] for d in kda["dates"]], [2, 1])
        self.assertEqual(kda["dates"][0]["eventIds"], ["a", "b"])
        self.assertEqual(kda["regionNameUk"], "Краснодарський край")
        self.assertEqual(layer["targetRowCount"], 3)

    def test_only_strikes_on_land_count(self):
        layer, regions = self.build(
            event("a", "2026-11-01", 0.5, 0.5),
            event("s", "2026-11-01", 0.5, 0.5, scope="SANCTIONS_ENFORCEMENT", category="SHADOW_FLEET_DISRUPTION"),
            event("f", "2026-11-02", 0.5, 0.5, title="Паливна криза", en="Fuel crisis"),
            event("sea", "2026-11-02", 9.0, 9.0, title="Танкер «Ока»", en="Tanker Oka",
                  category="SHADOW_FLEET_DISRUPTION", scope="MARITIME"))
        self.assertEqual(regions["RU-KDA"]["targetCount"], 1)
        self.assertEqual(layer["skippedRowsWithoutRussianRegion"], 1)  # the tanker at sea

    def test_a_record_counts_in_the_region_it_names(self):
        _, regions = self.build(
            event("a", "2026-11-01", 0.5, 0.5, regionId="ru_krasnodar_krai"),
            event("b", "2026-11-02", 2.5, 0.5, regionId="ru_krasnodar_krai"),
            event("scattered", "2026-11-03", 1.5, 1.5, regionId="ru_krasnodar_krai"),
            event("adygea", "2026-11-03", 1.5, 1.6))
        self.assertEqual(regions["RU-KDA"]["targetCount"], 3)
        self.assertEqual(regions["RU-AD"]["targetCount"], 1)


if __name__ == "__main__":
    unittest.main()
