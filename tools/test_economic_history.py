"""The economic layers keep each region's earlier states, dated by the snapshot they came from."""

import importlib.util
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("economic_history", TOOLS / "record-economic-history.py")
eh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eh)


def region(severity, text="", iso="RU-KR", **extra):
    return dict(regionId="indicator_" + iso, regionNameUk="Карелія", regionNameEn="Karelia", iso=iso,
                lat=63.0, lng=33.0, severity=severity, restrictionEn=text or f"level {severity}", **extra)


def snapshot(as_of, *regions):
    return {"datasetId": "fuel", "asOf": as_of, "regions": [dict(r) for r in regions]}


class EconomicHistoryTest(unittest.TestCase):
    def test_a_changed_state_is_appended_and_the_last_entry_is_current(self):
        snap = snapshot("2026-12-02", region(3, history=[{"asOf": "2026-07-17", "severity": 4, "restrictionEn": "QR"}]))
        self.assertEqual(eh.record(snap), 1)
        history = snap["regions"][0]["history"]
        self.assertEqual([(e["asOf"], e["severity"]) for e in history], [("2026-07-17", 4), ("2026-12-02", 3)])
        self.assertNotIn("iso", history[-1])  # identity and placement are not part of a state

    def test_an_unchanged_state_keeps_its_first_date(self):
        snap = snapshot("2026-12-02", region(0, "none", history=[{"asOf": "2026-07-17", "severity": 0,
                                                                  "restrictionEn": "none"}]))
        self.assertEqual(eh.record(snap), 0)
        self.assertEqual([e["asOf"] for e in snap["regions"][0]["history"]], ["2026-07-17"])

    def test_a_correction_under_the_same_date_replaces_the_entry(self):
        snap = snapshot("2026-12-02", region(2, history=[{"asOf": "2026-07-17", "severity": 4, "restrictionEn": "QR"},
                                                         {"asOf": "2026-12-02", "severity": 3, "restrictionEn": "x"}]))
        eh.record(snap)
        self.assertEqual([(e["asOf"], e["severity"]) for e in snap["regions"][0]["history"]],
                         [("2026-07-17", 4), ("2026-12-02", 2)])

    def test_recording_twice_changes_nothing(self):
        snap = snapshot("2026-12-02", region(3))
        eh.record(snap)
        self.assertEqual(eh.record(snap), 0)

    def test_an_older_snapshot_seeds_the_history(self):
        snap = snapshot("2026-12-02", region(3), region(0, "none", iso="RU-ALT"))
        seed = snapshot("2026-07-17", region(4), region(0, "none", iso="RU-ALT"))
        eh.record(snap, [seed])
        by_iso = {r["iso"]: [e["asOf"] for e in r["history"]] for r in snap["regions"]}
        self.assertEqual(by_iso, {"RU-KR": ["2026-07-17", "2026-12-02"], "RU-ALT": ["2026-07-17"]})
        eh.record(snap, [snapshot("2026-12-02", region(1))])  # same date: the snapshot's own state wins
        self.assertEqual(snap["regions"][0]["history"][-1]["severity"], 3)
        with self.assertRaises(ValueError):
            eh.record(snap, [snapshot("2026-12-03", region(1))])


if __name__ == "__main__":
    unittest.main()
