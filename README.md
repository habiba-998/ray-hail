<p align="center"><img src="assets/branding/satra-logo-ar.svg" alt="ساترا" width="340">&nbsp;&nbsp;<img src="assets/branding/satra-logo-en.svg" alt="SATRA" width="380"></p>

# ساترا | SATRA

**Satellite-powered environmental monitoring and field-inspection prioritisation for afforestation projects and vegetation-cover management in Saudi Arabia.**

Large planting sites cannot be inspected everywhere every week. SATRA compares each zone of a site with its own satellite
history, ranks the zones that changed, explains why, and follows the field inspection until a specialist confirms or rejects the alert.

It serves environmental authorities, municipalities, afforestation project owners and operators, and field teams.

> SATRA is a prototype. An alert means "inspect here". It does not identify a cause or prove deterioration. The method has been
> run on real imagery of farmland test scenes and on a simulated site; it has **not** been validated on an afforestation site.
> SATRA claims no accuracy figure, customer, partner or endorsement.

![Monitoring map on real satellite data](docs/screenshots/platform/real_map_en.png)

## Sections (Arabic and English)

| Section | Purpose |
|---|---|
| Executive overview | First zone to inspect, figures computed from records, what works and what still needs validation |
| Sites and projects | Sites, vegetation type, importance, optional GeoJSON boundary |
| Monitoring map | Priorities and indicators by date, zone details, next action |
| Vegetation analysis | NDVI, NDRE, NDMI and LST: current, previous, baseline, trend, interpretation |
| Alerts and priorities | Evidence, acknowledgement, conversion to a task |
| Field tasks | Assignment, status, inspection form, random control sample |
| Inspection records | Satellite signal beside field finding; specialist verification |
| Trial and impact | Eight-week trial, targets, measurements, method |
| Reports and exports | PDF, Excel, CSV |
| Data and methods | Datasets, processing steps, models in use, limits |
| Organization and users | Members, roles, temporary passwords (organization accounts only) |
| Administration | Roles, storage, activity log |

## How priority is calculated

1. Sentinel-2 images with less than 60% cloud are masked; a zone needs 60% clear pixels on a date.
2. The latest images are compared with the zone's own baseline: 60 days, ending 15 days before the latest image.
3. Half of a decline shared by the whole site is removed, because season and weather affect every zone.
4. Score (0–100) = severity 40 + persistence 30 + agreement of indicators 20 + unusual pattern (Isolation Forest) 10, times importance (0.9, 1.0 or 1.15).
5. High priority needs a score of 60, two consecutive images and two indicators. One image can only ask for a review.

The score orders zones. It is not a probability. Weights and thresholds are provisional (`src/priority.py`).
Random Forest is not trained; LSTM and CNN are not implemented.

## Data

| Dataset | Earth Engine ID | Resolution | Use |
|---|---|---|---|
| Sentinel-2 L2A | `COPERNICUS/S2_SR_HARMONIZED` | 10–20 m | NDVI, NDRE, NDMI, image |
| Landsat 8/9 C2 L2 | `LANDSAT/LC08/C02/T1_L2`, `LANDSAT/LC09/C02/T1_L2` | 100 m | Surface temperature (supporting signal) |
| ERA5-Land | `ECMWF/ERA5_LAND/DAILY_AGGR` | about 11 km | Weather context only, not in the score |

Every screen, record and file carries its data class: real, demonstration (simulated), pending validation, field-verified or
unavailable. If real data cannot be loaded, SATRA says so and never substitutes simulated values.

## Run

Python 3.12.

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Without Earth Engine credentials only the simulated site can be analysed.

| Setting | Where | Purpose |
|---|---|---|
| `EE_PROJECT`, `EE_SERVICE_ACCOUNT_JSON` or `[ee_service_account]` | Environment or Streamlit Secrets | Earth Engine |
| `[supabase]` `url`, `service_key` | Streamlit Secrets | Permanent records (needs the database migration) |
| `[satra_users.<name>]` | Streamlit Secrets | Accounts; without them the app runs in open demonstration mode |
| `SATRA_DATA_DIR` | Environment | Local SQLite folder |

Examples: `.streamlit/secrets.toml.example`. Deployment: [DEPLOYMENT.md](DEPLOYMENT.md). Never commit secrets.

## Demonstration content

The simulated site and its example records are hidden by default. Show them only for rehearsals or tests with
`[satra] demo = true` in secrets or `SATRA_DEMO=1`.

## Accounts

Three modes, chosen by Streamlit Secrets (template: `.streamlit/secrets.toml.example`):

| Mode | Set | Behaviour |
|---|---|---|
| Open demonstration (default) | nothing | No sign-in; roles are simulated; private workspace per browser link |
| Fixed accounts | `[satra_users.<name>]` | Sign-in; accounts edited in secrets |
| Organization accounts | `[satra] accounts = "database"` | Registration, user management, forced change of temporary passwords; demonstration and test scenes are hidden from customer workspaces |

A forgotten password is reset by the organization administrator; there is no e-mail service. Sessions end after
30 minutes without activity, and on page reload.

## Test

```bash
python -m pytest tests -q
python -m tests.core_test
python -m tests.smoke_test
python -m tests.ui_test [EARTH_ENGINE_PROJECT]
python -m tests.e2e_test [EARTH_ENGINE_PROJECT]  # company registers ... verified report; real imagery with a project
python -m tests.auth_test                     # registration, reset, roles
python -m tests.satellite_audit EARTH_ENGINE_PROJECT   # recompute indicators from raw bands
python -m tests.ee_check EARTH_ENGINE_PROJECT
```

On Windows set `PYTHONUTF8=1`.

## Documents

[Requirements audit](docs/01_requirements_audit.md) · [Implementation](docs/02_implementation_summary.md) ·
[Scientific validation](docs/03_scientific_validation.md) · [Testing](docs/04_testing_report.md) ·
[Release readiness](docs/06_productization_report.md) ·
[Readiness](docs/05_readiness.md) · [Screenshots](docs/screenshots.md)

## Layout

```
app.py                  configuration, user, site, analysis, alerts, page
src/priority.py         priority engine and explanations
src/data_acquisition.py Earth Engine queries        src/demo_data.py  simulated site
src/ops.py              alerts, tasks, inspections, verification, KPIs, trial metrics
src/records.py          storage (SQLite, Supabase)  src/access.py     roles and sign-in
src/sites.py            site registry               src/reports.py    PDF, Excel, CSV
src/labels.py           shared Arabic and English vocabulary
src/ui/                 pages and components
src/analysis.py, fusion.py, knowledge.py, validation.py, storage.py   earlier version, not used for priorities
db/                     schema and additive migrations
```

The repository, app address (`ray-hail`), Cloud project and SQLite file keep their original names so that nothing existing breaks.

---
*Contains modified Copernicus Sentinel data. Landsat courtesy of the U.S. Geological Survey. ERA5-Land: Copernicus Climate Change Service. Background imagery © Esri. Font: IBM Plex Sans Arabic (SIL OFL).*
