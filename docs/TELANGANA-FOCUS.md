# Telangana Focus tab (31 Dec 2026)

New tab only. Present Dashboard, Map and district screens are
unchanged except the new "Telangana Focus" nav item.

- All 33 Telangana districts present at district level.
- Medchal-Malkajgiri (15 mandals) and Rangareddy (27 mandals)
  drill down State > District > Mandal > Village, with
  government/private hospital demo beds.
- Drill-down numbers are DEMO data from the 31 Dec demo pack:
  every row `is_test=true`, source `DEMO - NOT REAL DATA`, big
  red banner on screen. Demo data never feeds the forecast,
  alerts or any real view. No real alert is sent.
- Real context is a separate labelled section: NCVBDC
  Telangana dengue 2023 8,016 / 2024 10,077 / 2025 8,412 cases,
  Nipah Telangana Dec 2026 7 cases / 5 deaths (WHO), HDI
  Telangana government beds 29,063 (2024-25), ABDM-based
  hospital counts. Real state data is never split into
  districts, mandals or villages.
- Real mandal/village patient data needs IHIP permission.

Built locally only; not pushed or deployed. Screenshots:
`workspace/your_files/telangana-focus-screenshots/` (01-08) and
`workspace/your_files/iomp-telangana-focus-output-31dec.pdf`.

## Telangana district map (31 Dec 2026, later same day)

User asked districts to show like in a Telangana map, with two
views like the India map. Added in this tab only:

- `TelanganaMap.tsx`: MapLibre map, Streets (OpenStreetMap) /
  Satellite (Esri World Imagery) toggle, same pattern as the
  India RiskMap. Present Dashboard/India map unchanged.
- Boundaries: `public/data/telangana_districts.geojson`, filtered
  from the existing BharAtlas LGD districts 2026 file
  (`india_districts.geojson`, CC-BY-4.0). All 33 Telangana
  districts drawn; names normalised (Ranga Reddy -> Rangareddy,
  Medchal Malkajgiri -> Medchal-Malkajgiri, Jangoan -> Jangaon,
  Kumuram -> Komaram Bheem Asifabad, Jagitial -> Jagtial) and
  verified against the 33 demo-pack district names.
- District fill = DEMO risk colour (High red / Medium amber /
  Low green), legend beside map. Medchal-Malkajgiri and
  Rangareddy have thick dark-red outlines and name labels.
- Click a district: focus districts drill to mandal/village
  sections below; other districts show district summary beside
  the map. Hover shows demo cases/deaths in plain words.
- Screenshots 09-14 in
  `workspace/your_files/telangana-focus-screenshots/`; PDF updated.
  Note: in the sandbox, OSM/Esri tile hosts are unreachable, so
  screenshots show district shapes on the plain background (the
  toggle still switches background/opacity/attribution). On a
  normal network the tiles load under the shapes, exactly like
  the India map.

## Realistic map like India map (31 Dec 2026, evening)

User: "map should be more realistic like how it is for inida".
Telangana Focus tab only; present Dashboard/India map unchanged.

- Satellite (Esri World Imagery) is now the default, like the
  Dashboard India map. Streets uses Esri World Street Map
  (roads + labels); OSM volunteer tiles returned 418 blocked
  in bulk screenshot runs, so they are no longer used here.
- District DEMO fill is semi-transparent (0.38 satellite /
  0.42 streets) so terrain, roads and towns show through.
- Esri World Boundaries and Places reference labels sit above
  the fill on both views; all 33 district names are labelled
  with halo text (MapLibre demo glyphs), focus districts first.
- Boundaries: dark casing under white line; Medchal-Malkajgiri
  and Rangareddy keep thick dark-red outlines, selected district
  teal outline. Fit padding 28px, whole Telangana in frame.
- Screenshots 15-20 show realistic satellite/streets, Rangareddy
  and Medchal-Malkajgiri selected, mobile, and present Dashboard
  unchanged (36 / 786 / 0 / 43.9%, India satellite map). Sandbox
  Chromium tile requests fail through its tunnel, so screenshot
  runs fetched the same public tiles via Node proxy and fulfilled
  them to the browser; app code uses the normal tile URLs.

## Real data expanded (2 Jan 2027)

User: "Update how much real data is possible that much".
Telangana Focus REAL section only; present Dashboard/Map/district
screens unchanged; DEMO banner and drill-down unchanged.

Added, every number with source and date on screen:
- Medchal-Malkajgiri dengue snapshot timeline: 165 (1 Jan-15 Aug
  2022), 405 (to 21 Aug 2024), 426 (to 25 Aug 2024), 475 (to
  30 Aug 2024), 136 in 7 days to 6 Aug 2026. Official snapshots,
  not a weekly series; +21 in 4 days and +49 in 5 days labelled
  derived from cumulative snapshots.
- Rangareddy dengue snapshots: 222 (to 21 Aug 2024), 260 (to
  30 Aug 2024), 196 in 7 days to 6 Aug 2026; +38 in 9 days
  derived. Verified in the same DPH / Health Minister / state
  surveillance releases.
- Top-10 district dengue tables for 21 Aug 2024 and 30 Aug 2024,
  and districts named for 7 days to 6 Aug 2026. Districts not
  named in a release are "not in this release", never zero.
- NCVBDC Telangana yearly 2021-2026 provisional (230 till
  28 Feb 2026); deaths conflict kept separate: NCVBDC 1 death
  2021-2025 vs MCCD 270 in 2021-2024, never merged.
- EpiClim Telangana totals, IDSP Rangareddy event (48 ADD cases,
  26 Jun 2024), Nipah 7/5 Jagtial-Karimnagar, mandal/village
  structure counts, ABDM hospital counts with duplicate /
  self-reported / lower-limit caveats, HDI state beds 29,063.
- Gaps box: no public weekly one-year series, mandal/village
  patient counts, district dengue deaths or live free beds;
  IHIP / District Surveillance Officer permission needed.
Real data never feeds the district forecast or alerts.
Screenshots 21-23 in
`workspace/your_files/telangana-focus-screenshots/`.
