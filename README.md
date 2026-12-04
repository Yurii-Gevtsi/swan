<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://ai.google.dev/static/site-assets/images/share-ais-513315318.png" />
</div>

# Run and deploy your AI Studio app

This contains everything you need to run your app locally.

View your app in AI Studio: https://ai.studio/apps/ac2fac60-5953-464e-9b6b-d9223101899b

## Run Locally

**Prerequisites:**  [Android Studio](https://developer.android.com/studio)

1. Open Android Studio and import the project folder.
2. Create a file named `.env` in the project root and set `GEMINI_API_KEY` in it, or let the helper script create the placeholder file from `.env.example`.
3. Run `run-local.bat` from the project root for a one-command local build. If a device or emulator is connected, it will install the app; otherwise it will assemble the debug APK.
4. The data merge helper writes its output to `data/merged/merged_deduped.json` and the duplicate report to `data/merged/duplicate_groups.txt`.

## Wikipedia 2026 attack totals

Refresh the 2026 UAV strike snapshot and rebuild app events with one command (the attack-totals region layer is rebuilt from the events, see below):

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\update-from-wikipedia-uav-strikes.ps1 -Year 2026
```

The narrative event register is stored in `data/final/special_events_2022_2025.json` and bundled as `app/src/main/assets/special_events_2022_2025.json`. It contains grouped narrative events plus a dedicated `operations` list for the Total -> Special operations tab, including MoLoCHKa, Operation Spiderweb, Crimean Bridge strikes, and other curated special operations without importing article tables.

## Map filters and impact layers

The type chips above the map (Oil, Military targets, Shadow fleet, Naval fleet,
Industrial, Infrastructure) carry the marker icon that stands for the type. The
period menu offers the last 1–3 weeks or months, the weeks of the current month,
the months of the current year and whole years (`PeriodFilter` in
`ui/viewmodel/PeriodFilter.kt`); markers and the attack-totals layer follow it.

`Attack totals` counts, per Russian region, the days with strikes and the strike
records the map shows (no sanctions actions, fuel or information reports; records
at sea belong to no region). `tools/build-region-attack-totals.py` rebuilds it
from the events on every publish (`finalize-data.ps1`), into
`data/final/region_attack_totals_2026.json` and the bundled asset, so it always
agrees with the markers.

`Fuel restrictions` and `Budget deficit` are dated snapshots of all 83 regions
(`fuel_shortage_regions_2026.json`, `regional_budget_stress_2026.json`). The
search pipeline collects fuel and budget reports on every run, together with the
strikes (report section 2), and the processing step applies them before each
publish (`ECONOMIC_UPDATE_INSTRUCTIONS.md` in the pipeline); `asOf` is the date
the reports were last checked, and the budget file's `figuresAsOf` is the date
of its budget and debt figures. Both are validated on every publish
(`tools/validate-economic-snapshots.py`). Every region
keeps a `history` of its earlier states, each dated with the `asOf` of the
snapshot it came from: `tools/record-economic-history.py` records the current
state on every publish (`publish-weekly.ps1`) and skips unchanged states, so an
entry holds from its date until the next one. The region card lists the earlier
entries under "History", latest first, as the attack-totals card lists its days.

## OpenAI Luna data pipeline

Weekly OSINT intake and the cumulative losses snapshot are operated by the
OpenAI/Codex agent using model `gpt-6-luna`. The agent contracts are:

- [`data/weekly/AGENT_INSTRUCTIONS.md`](data/weekly/AGENT_INSTRUCTIONS.md) for event collection, validation, and publishing;
- [`LOSS_TOTALS_INSTRUCTIONS.md`](LOSS_TOTALS_INSTRUCTIONS.md) for the cumulative Total-tab figures.

Each run searches from the previous report's end date inclusive, so the import
drops what it already has. A weekly record is skipped as a repeat of a known record
of the same day and category when it has the same Ukrainian title; when it lies
within 25 km and names the same object (a shared object word, or the map registry
files both under one object); or when it cites the same source URL and the registry
files both under one object, wherever each is placed (one copy may be generalized
to the region's centre). A shared source alone is not a repeat: one article often
covers several objects. The import report names the record each skipped entry
repeats.

The model prepares source-backed input only. Use
`tools/import-weekly-input.py`, `tools/update-loss-totals.py`, and
`tools/publish-weekly.ps1` as the controlled entry points for agent-prepared
data; their validation guards must pass before deployment.

## Map marker grouping

Map markers follow a curated grouping workbook ("Записи та джерела згруповано").
It is imported into `data/map_object_groups.json.txt` with English group names
from `data/map_object_group_names_en.tsv`:

```
python tools/import-map-object-groups.py --xlsx "<workbook>.xlsx"
```

The registry is the single source of map membership. `finalize-data.ps1` runs
two steps on every publish:

1. `tools/assign-map-groups.py` files each record that is not yet in the
   registry. It joins an existing group when it shares the group's `assetId`,
   its exact name, or its distinctive name (same region or sea, same kind of
   object), or when it is an unnamed record of a known object type or topic
   (e.g. "РЛС", "нафтобаза" without a name). Such records only extend the
   group's details. Anything else starts a new object group, which means a new
   marker. A weekly record can name its group explicitly with `mapGroupUk`
   (see `data/weekly/AGENT_INSTRUCTIONS.md`). Filed records never move. The run
   log is `data/final/map_group_assignments.txt`.
2. `tools/build-map-event-groups.py` shows one marker per object group, and one
   marker per region or sea for type and topic groups.

Each group stores its icon (`markerIcon`) once, when the group is created: the
type's icon for a type/topic group; for a new object, the icon type its name
and records fit (airfield, oil depot, port, warship, …), otherwise the general
marker (`fire_marker.png`). Shared rules live in `tools/map_groups.py`; tests are
`tools/test_map_groups.py`.

## Map marker layout

How markers share the screen is one standard for every zoom step
(`layoutMarkers` in `app/src/main/assets/map.html`; tests in
`tools/test_map_marker_zoom.cjs`, run with `node --test`). It is recomputed
from scratch at each step.

Every marker, ring and stack occupies a round footprint, and footprints never
overlap (6 px gap). A place is drawn in the first form that fits:

1. **Open**: a marker whose footprint touches no other stands alone at its own
   location.
2. **Ring**: markers that touch form one place. It is drawn as a ring with one
   icon per type, at most ten types, most frequent first. Untyped markers and
   further types go in the centre under the general marker. Tapping a type
   lists only its markers. The ring tries full-size icons first, then compact
   ones (12 px smaller, at least 24 px). If neither fits, the places in its way
   join it into one ring, if the joint ring fits and no marker moves more than
   1.5 footprints from its location.
3. **Stack**: a compact fan with a count, where no ring fits. Tapping it zooms
   in; from zoom 8 a stack that never opens lists its markers.

Places that touch merge, most overlapping first, until none do. Bigger places
claim room first.

**Load** decides whether joining is allowed. A place's load is the share of the
circle around it (radius: two full ten-type rings) covered by other places. In
a crowded area places neither join others nor are taken in.

| Zoom      | Icon  | Crowded above load |
|-----------|-------|--------------------|
| below 5   | 28 px | 0.10               |
| 5 to 6    | 30 px | 0.15               |
| 6 to 8    | 34 px | 0.30               |
| 8 and up  | 38 px | 0.30               |

All thresholds are the `MARKER_*` constants at the top of the script in
`map.html`.

## Public website

The Firebase Hosting site is in `site/` and includes the public legal and methodology pages:

- `/`
- `/privacy-policy.html`
- `/terms.html`
- `/methodology.html`
- `/app-ads.txt`

Firebase Hosting is configured in `firebase.json` for the `gy-signal-studio` project. Authenticate once, then deploy:

```powershell
firebase.cmd login
firebase.cmd deploy --only hosting
```

`deploy-hosting.bat` runs the deployment command after Firebase CLI is installed and authenticated. The initial Hosting URL is expected to be `https://gy-signal-studio.web.app`. Before enabling an ad network, replace the placeholder in `site/app-ads.txt` with that network's verified seller declaration.

## Localization guardrails

All human-readable text files and published JSON snapshots must stay in UTF-8. Before publishing or after changing localized text, run:

```powershell
python .\tools\validate-localization.py
python .\tools\validate-map-coverage.py
```

The validator fails on:

- text broken by an encoding error, in any string of the data files, the map
  marker registry and the agent instructions: mojibake (UTF-8 read as
  cp1251/latin-1, U+FFFD) and Cyrillic letters lost as runs of question marks
  (what Windows PowerShell 5.1 does to Cyrillic passed inside a command line).
  The check is `tools/text_integrity.py`; the weekly import, the economic layer
  validator and the package validator apply the same check, so broken text is
  never imported or deployed;
- English `*En` fields that still contain Cyrillic;
- empty or obviously untranslated `*En` fields when a paired `*Uk` field already has text.

`validate-map-coverage.py` fails if an event from the final data package is no
longer represented by the generated map marker groups or if a group points to a
missing event id.
