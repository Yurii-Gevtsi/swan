"""Regression checks for the distinction between a record, a date and an object."""

import runpy
import unittest
from pathlib import Path


builder = runpy.run_path(str(Path(__file__).with_name("build-map-event-groups.py")))
build_groups = builder["build_groups"]
EMPTY_REPORTS = {"sources": {}, "dailyReports": [], "periodReports": []}


def record(row_id, day, title, asset=None, lat=0.0):
    return dict(id=row_id, date=day, datePrecision="DAY", titleUk=title, titleEn=title,
                category="EXAMPLE", assetId=asset, regionId="example", lat=lat, lng=0.0)


class MapGroupTest(unittest.TestCase):
    def test_two_aliases_one_day_and_a_repeat_on_another_day(self):
        rows = [record("1", "2020-01-01", "Example works", "A"),
                record("2", "2020-01-01", "Example factory", "A", lat=0.1),
                record("3", "2020-01-02", "Another label", "A", lat=0.2)]
        group, = build_groups(rows, EMPTY_REPORTS)
        self.assertEqual(group["eventIds"], ["1", "2", "3"])
        self.assertEqual(group["hitCount"], 2)
        self.assertEqual(group["aliasDuplicateCount"], 1)
        by_id = {e["id"]: e["date"] for e in rows}
        self.assertEqual([by_id[i] for i in group["occurrenceEventIds"]], ["2020-01-02", "2020-01-01"])
        self.assertEqual(build_groups(rows[::-1], EMPTY_REPORTS), [group])
        self.assertEqual(build_groups(rows[:1], EMPTY_REPORTS)[0]["id"], group["id"])

    def test_shared_display_point_cannot_join_different_ids_through_an_unkeyed_row(self):
        rows = [record("1", "2020-01-01", "Example works", "A"),
                record("2", "2020-01-01", "Example works", "B"),
                record("3", "2020-01-01", "Example works"),
                record("4", "2020-01-01", "Example chemical works")]
        groups = build_groups(rows, EMPTY_REPORTS)
        self.assertEqual(sorted(g["eventIds"] for g in groups), [["1"], ["2"], ["3"], ["4"]])

    def test_different_vessel_types_with_the_same_quoted_name_remain_separate(self):
        rows = [record("1", "2020-01-01", 'Tanker "Example"'), record("2", "2020-01-02", 'Tug "Example"')]
        for row in rows:
            row.update(category="SHADOW_FLEET_DISRUPTION", maritimeAreaId="black_sea_general")
        self.assertEqual(len(build_groups(rows, EMPTY_REPORTS)), 2)

    def test_vessel_quantities_use_daily_evidence_and_preserve_period_rows(self):
        rows = [record(str(i), "2020-01-01" if i < 5 else "2020-01-02", "Tanker (unnamed)") for i in range(6)]
        for row in rows:
            row.update(category="SHADOW_FLEET_DISRUPTION", maritimeAreaId="black_sea_general")
        reports = dict(sources={"s": "https://example.org/report"},
                       dailyReports=[dict(date="2020-01-01", area="black", count=2, source="s", summary="0")],
                       periodReports=[dict(start="2019-12-25", end="2020-01-01", source="s", summary="3", derivedRows=["4"])])
        groups = build_groups(rows, reports)
        known = next(g for g in groups if "0" in g["eventIds"])
        self.assertEqual(known["eventIds"], ["0", "1", "2"])
        self.assertEqual(known["reportedVesselCount"], 2)
        self.assertEqual(known["hitCount"], 1)
        period = next(g for g in groups if g["aggregationType"] == "PERIOD_REPORT")
        self.assertEqual(period["eventIds"], ["3", "4"])
        unknown = next(g for g in groups if "5" in g["eventIds"])
        self.assertEqual(unknown["aggregationType"], "VESSEL_DAY")
        self.assertIsNone(unknown.get("reportedVesselCount"))


class CuratedGroupTest(unittest.TestCase):
    def curated(self, key, level, name, ids, name_en=None):
        return dict(key=key, level=level, nameUk=name, nameEn=name_en or name, eventIds=ids)

    def test_one_object_becomes_one_marker_whatever_the_labels(self):
        rows = [record("1", "2020-01-01", "Example refinery", lat=0.0),
                record("2", "2020-02-01", "Fire at the works", lat=0.3),
                record("3", "2020-02-01", "Russian Federation, Example", lat=5.0)]
        rows[2].update(regionId=None, precision="REGION_LEVEL")
        rows[0].update(precision="CITY_OR_REGION_ANCHOR")
        group, = build_groups(rows, EMPTY_REPORTS, [self.curated("o1", "object", "Example works", ["1", "2", "3"])])
        self.assertEqual(group["titleUk"], "Example works")
        self.assertEqual(group["groupingBasis"], "curated_object")
        self.assertEqual(group["hitCount"], 2)
        self.assertEqual(group["representativeEventId"], "1")  # the precisely placed record

    def test_type_groups_split_by_area_and_count_every_record(self):
        rows = [record(str(i), "2020-01-01", f"Radar {i}") for i in range(3)]
        rows[0]["regionId"] = rows[1]["regionId"] = "ru_bryansk_oblast"
        rows[2].update(regionId=None, approximateLocationLabelUk="Таганрог, Ростовська область (узагальнено)")
        groups = build_groups(rows, EMPTY_REPORTS, [self.curated("t1", "type", "РЛС", ["0", "1", "2"], "Radar stations")])
        by_title = {g["titleUk"]: g for g in groups}
        self.assertEqual(sorted(by_title), ["РЛС · Брянська область", "РЛС · Ростовська область"])
        bryansk = by_title["РЛС · Брянська область"]
        self.assertEqual((bryansk["hitCount"], bryansk["aliasDuplicateCount"]), (2, 0))
        self.assertEqual(bryansk["titleEn"], "Radar stations · Bryansk Oblast")
        self.assertEqual(bryansk["markerIcon"], "legend/radar.webp")

    def test_curated_grouping_overrides_daily_vessel_aggregation(self):
        rows = [record(str(i), "2020-01-01", "Tanker (unnamed)") for i in range(2)]
        for row in rows:
            row.update(category="SHADOW_FLEET_DISRUPTION", maritimeAreaId="black_sea_general")
        group, = build_groups(rows, EMPTY_REPORTS, [self.curated("t", "type", "Нафтові танкери", ["0", "1"])])
        self.assertIsNone(group["aggregationType"])
        self.assertEqual(group["titleUk"], "Нафтові танкери · Чорне море")


if __name__ == "__main__":
    unittest.main()
