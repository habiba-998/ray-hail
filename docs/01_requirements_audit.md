# A. Requirements audit and traceability

Audit date: 16 December 2026. Branch: `satra-afforestation-platform`.

## Documents reviewed

| Code | Document | Pages | Read |
|---|---|---|---|
| D1 | First deliverable (completed) | 8 | Yes |
| D2 | Second deliverable | 14 | Yes |
| R1 | Presentation, linked from D2 p.13 | 6 slides | Yes |
| R2 | Solution flow image, linked from D2 p.13 | 1 | Yes |
| R3 | Illustrative diagrams, linked from D2 p.13 | 1 file | Yes |
| R4 | Supporting research brief, linked from D2 p.13 | 3 | Yes |
| MP | Master execution prompt (21 sections) | – | Yes |

**Missing files: none.** No separate ministry guideline was supplied; ministry requirements were taken only from the
template questions and text inside D1 and D2.

## Inconsistencies between the documents (for the team to resolve)

1. R1 p.3 presents Random Forest, LSTM and CNN as part of the solution. D1 p.4 and D2 p.4 say they are planned. Only
   Isolation Forest runs. The app follows D1 and D2.
2. R1 p.1 carries the earlier agricultural tagline. D1 and D2 define the project as afforestation and vegetation cover.
3. D2 Fig. 1 marks field inspection as "under development". This branch implements it; the public app changes only after a merge.
4. D1 p.6 quotes 40M ha for the Saudi Green Initiative. D2 p.6 gives the later figure, 74.8M ha. Use the D2 figure.

## Traceability matrix

Status: ✅ implemented and tested · ◐ partly · ⏳ needs people or field work outside the software.

| # | Requirement | Source | Before this branch | Change made | Priority | Verification | Status |
|---|---|---|---|---|---|---|---|
| 1 | Serve afforestation and vegetation cover, not general crops | D1 p.1, D2 p.3, MP §1 | Farm irrigation app | New positioning, pages, vocabulary and site types | Critical | `ui_test` every page; screenshots | ✅ |
| 2 | Show on a map where to start and why | D1 p.3–4, D2 p.2 | Zone map, farm wording | Priority map, zone panel, reasons | Critical | `ui_test` map; `real_map_en.png` | ✅ |
| 3 | Priority from severity, persistence and site importance | D1 p.6, D2 p.8 | Thresholds on one date | `src/priority.py`: score with published components | Critical | 11 unit tests | ✅ |
| 4 | Explain every alert | D1 p.2, D2 p.8 | Partly | Reasons built only from that zone's own values | Critical | `test_reasons_use_only_the_zones_own_numbers` | ✅ |
| 5 | Link alert, field task and verification result | D1 p.2 and 6, D2 p.5 and 10 | Missing (a free log only) | `src/ops.py`, alerts, tasks and records pages | Critical | Journeys A–C; full-chain unit test | ✅ |
| 6 | Retrieve and process imagery, compute indicators | D2 p.10, MP §4 | Yes | Zone time series, haze filter, tile-edge fix | Critical | `ee_check`; independent recomputation | ✅ |
| 7 | Cloud filtering and seasonality | R4 | Cloud only | Site-wide decline discounted by half and disclosed | High | Unit tests | ◐ no multi-year baseline |
| 8 | Multi-date imagery | D2 p.5 | One previous date | 150-day series, 60-day baseline, persistence over 4 images | High | Analysis page | ✅ |
| 9 | Current, previous, change, trend, interpretation, source, date, quality | MP §5 | Partly | Analysis table and charts | High | `real_analysis_ar.png` | ✅ |
| 10 | Dataset source, dates, coverage, resolution, quality, status | MP §4 | Partly | Data page | High | `real_data_en.png` | ✅ |
| 11 | Isolation Forest as secondary signal; no RF/LSTM/CNN claim | D1 p.4, R4, MP §6 | Yes | Capped at 10 of 100 points; statuses shown | High | `test_isolation_forest_alone_never_raises_an_alert` | ✅ |
| 12 | No invented boundaries | MP §7 | Yes | Grid labelled; GeoJSON boundary upload | High | Unit tests | ✅ |
| 13 | Task statuses, verification outcomes, history | MP §8 | Missing | Six statuses, outcomes, timestamps, activity log | Critical | Unit tests; journeys | ✅ |
| 14 | Inspect all flagged zones and a sample of unflagged zones | D2 p.5 | Missing | Random control sample | High | Unit and UI tests | ✅ tool, ⏳ trial |
| 15 | KPIs computed from records | D2 p.6, MP §9 | Missing | 12 figures and 3 charts | High | Unit and UI tests | ✅ |
| 16 | Eight-week trial at one approved site | D1 p.7–8, D2 p.4–5 | Missing | Trial plan, timing records, method | High | UI test | ✅ tool, ⏳ trial |
| 17 | ≥80%, −30%, −25% shown as targets only | D1 p.8, D2 p.2, MP §10 | Not shown | Fixed note; simulated or small samples can never read "met" | Critical | `test_targets_are_never_reported_as_met…` | ✅ |
| 18 | Report confirmed-alert ratio and false alarms | D1 p.8 | Count only | Confusion counts, 95% range, specialist agreement | High | Unit tests | ✅ |
| 19 | Human review before decisions | D1 p.7 | Text only | Specialist role verifies; satellites never close alerts | Critical | Unit tests | ✅ |
| 20 | Protect sensitive site data | D1 p.7 | One open app | Accounts, roles, organisation and site limits | High | Sign-in UI test | ◐ accounts must be configured |
| 21 | Multiple sites, projects, organisations, six roles | MP §12 | Missing | `src/sites.py`, `src/access.py` | High | Unit and UI tests | ✅ |
| 22 | Reports in PDF and Excel/CSV | MP §11 | Missing | `src/reports.py`, Arabic and English | High | Unit tests; visual check | ✅ |
| 23 | Arabic and English on every page, RTL and LTR | MP §13 | Arabic only | All 11 pages | High | Every page × language | ✅ |
| 24 | Data class always visible | MP §15 | Partly | Chip in the header and on every record | Critical | Every page × language | ✅ |
| 25 | Financial estimates internal only | D2 p.10–11, MP §12 | Not shown | Administration page, labelled | Medium | Role test | ◐ open demo mode lets anyone choose the admin role |
| 26 | Keep existing records; permanent storage | MP §8, §19 | SQLite or Supabase | One additive table; old log untouched | High | `test_new_table_leaves…` | ◐ migration awaits approval |
| 27 | Calibration by vegetation type and season | D2 p.5 | No | Vegetation type recorded, not used in the score | Medium | – | ⏳ needs labelled field data |
| 28 | Irrigation or sensor integration, long-range forecasting | D2 p.10 (deferred) | Guidance page | Irrigation page retired; not implemented | Low | – | Deferred by D2 |
| 29 | Partners, interviews, letters of interest | D2 p.8–9 | None | None claimed anywhere in the app | – | – | ⏳ team |
