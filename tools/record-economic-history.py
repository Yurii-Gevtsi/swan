#!/usr/bin/env python3
"""Keep a dated history of the regional economic layers (fuel restrictions, budgets).

Each layer is a snapshot of all 83 regions as of the file's `asOf`; a monthly update edits
the values in place. So that earlier states are not lost, every region keeps `history`:
its states in date order, each dated with the `asOf` of the snapshot it was recorded from.
publish-weekly.ps1 runs this before publishing, so every published snapshot is recorded:

- the region's current state is recorded under the snapshot's `asOf`; a correction made
  under the same `asOf` replaces that entry;
- a state equal to the one before it is not repeated, so an entry means "this state from
  this date until the next entry", and the last entry is always the current state.

`--seed` adds an older (or same-date) snapshot file of a layer (for example a backup taken before an
update) under its own `asOf`. The app's region card lists the history, latest first.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS = REPO_ROOT / "app" / "src" / "main" / "assets"
LAYERS = ("fuel_shortage_regions_2026.json", "regional_budget_stress_2026.json")
# A region's identity and placement, not its state.
IDENTITY = {"regionId", "regionNameUk", "regionNameEn", "iso", "lat", "lng", "history"}


def state(region: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in region.items() if key not in IDENTITY}


def same_state(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return {k: v for k, v in a.items() if k != "asOf"} == {k: v for k, v in b.items() if k != "asOf"}


def merge(history: list[dict[str, Any]], entry: dict[str, Any]) -> list[dict[str, Any]]:
    """History with `entry` recorded: one entry per date, no repeated consecutive state."""
    entries = sorted([e for e in history if e.get("asOf") != entry["asOf"]] + [entry], key=lambda e: e["asOf"])
    merged: list[dict[str, Any]] = []
    for item in entries:
        if not (merged and same_state(merged[-1], item)):
            merged.append(item)
    return merged


def record(snapshot: dict[str, Any], seeds: list[dict[str, Any]] = ()) -> int:
    """Record the seeds' and the snapshot's states into each region's history; returns regions changed."""
    as_of = snapshot["asOf"]
    for seed in seeds:
        if seed["asOf"] > as_of:  # a seed of the same date yields to the snapshot's own state
            raise ValueError(f"seed asOf {seed['asOf']} is newer than the snapshot's {as_of}")
    seed_regions = [(seed["asOf"], {r["iso"]: r for r in seed.get("regions", [])}) for seed in seeds]
    changed = 0
    for region in snapshot["regions"]:
        before = region.get("history") or []
        history = list(before)
        for seed_as_of, by_iso in seed_regions:
            if region["iso"] in by_iso:
                history = merge(history, {"asOf": seed_as_of, **state(by_iso[region["iso"]])})
        history = merge(history, {"asOf": as_of, **state(region)})
        region["history"] = history
        changed += history != before
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--assets", default=str(ASSETS), help="folder with the two layer files")
    parser.add_argument("--seed", action="append", default=[],
                        help="an older snapshot file of one of the layers, recorded under its own asOf")
    args = parser.parse_args()

    seeds = [json.loads(Path(path).read_text(encoding="utf-8-sig")) for path in args.seed]
    used = set()
    for name in LAYERS:
        path = Path(args.assets) / name
        snapshot = json.loads(path.read_text(encoding="utf-8-sig"))
        layer_seeds = [s for s in seeds if s.get("datasetId") == snapshot.get("datasetId")]
        used.update(id(s) for s in layer_seeds)
        changed = record(snapshot, layer_seeds)
        if changed:
            path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        entries = sum(len(r["history"]) for r in snapshot["regions"])
        print(f"{name}: asOf {snapshot['asOf']}, history updated for {changed} regions, {entries} entries in all")
    unused = [path for path, seed in zip(args.seed, seeds) if id(seed) not in used]
    if unused:
        print(f"Seed files that match no layer: {unused}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
