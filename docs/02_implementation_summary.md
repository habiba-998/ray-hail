# B. Implementation summary

## What changed

| Area | Files | Summary |
|---|---|---|
| Priority engine | `src/priority.py` | Compares each zone with its own baseline. Score = severity 40 + persistence 30 + agreement 20 + unusual pattern 10, times importance (0.9 / 1.0 / 1.15) |
| Satellite series | `src/data_acquisition.py` | Zone series for Sentinel-2 and Landsat; overlapping tiles combined consistently |
| Operations | `src/ops.py`, `src/records.py` | Alerts, tasks, inspections, verification, KPIs, trial metrics; SQLite or Supabase |
| Access | `src/access.py`, `tools/make_password_hash.py` | Six roles, optional accounts, organisation and site limits |
| Sites | `src/sites.py`, `src/demo_data.py` | Three real test scenes, one simulated afforestation site, user-added sites with optional boundary |
| Reports | `src/reports.py`, `assets/fonts/` | PDF, Excel and CSV in both languages |
| Interface | `app.py`, `src/ui/` | Eleven sections, Arabic and English, desktop to phone |

## Retired

The farmer pages (irrigation guidance, crop problems) and their modules were removed because they present SATRA as a
crop application. They remain in Git history. `analysis.py`, `fusion.py`, `knowledge.py`, `validation.py` and
`storage.py` are kept with their tests; the earlier inspection log is still readable and its count appears in Administration.

## Defects found and fixed during testing

1. **Zones at a Sentinel-2 tile edge lost their data.** In test scene 3, 12 of 16 zones had no observation because an
   empty row from the neighbouring tile replaced the valid one. Fixed, with a regression test.
2. **Overlapping tiles were chosen arbitrarily** when equally clear (NDVI differed by up to 0.04). They are now averaged.
3. **Text typed by users could run as a formula** when an export was opened in Excel. Such cells are now neutralised.
4. **A database without the new table stopped the whole app.** It now works on temporary storage and shows a warning.
5. Single site-wide haze dates distorted trends. They are excluded and listed on the analysis page.

## Not changed

Production, the `main` branch, secrets and the database were not touched. The migration
`db/migrations/2026-12_platform_records.sql` has **not** been run.
