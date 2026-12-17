# Productization audit and release readiness

Date: 17 December 2026. Branch: `satra-enterprise-foundation`, from `main` at `5b35a93`. Not pushed, merged or deployed.
No production configuration or database was touched.

## 1. Release decision

**Not ready for commercial production.** Suitable now for a supervised demonstration. A controlled pilot with one
customer becomes possible after items 1 to 4 in section 11.

## 2. What existed before this work

Streamlit (Python) single application: interface and server in one process. No separate HTTP API.

| Layer | Implementation |
|---|---|
| Interface | `app.py`, `src/ui/`, Arabic (RTL) and English |
| Satellite | `src/data_acquisition.py` (Google Earth Engine: Sentinel-2 L2A, Landsat 8/9) |
| Priority engine | `src/priority.py` (rule-based and statistical), Isolation Forest as a capped secondary signal (`src/ml.py`) |
| Workflow | `src/ops.py`: alert, task, inspection, verification, trial metrics |
| Storage | `src/records.py`: one table, SQLite or Supabase, keyed by workspace |
| Reports | `src/reports.py`: PDF, Excel, CSV |
| Access | Roles in `src/access.py`; optional accounts typed into server secrets |

All six project documents named in the mandate were available and had been reviewed
([requirements matrix](01_requirements_audit.md)).

## 3. Audit findings and what was done

| Risk | Finding | Resolution |
|---|---|---|
| P0 | Permissions were enforced only by hiding controls | Every change goes through `src/service.py`, which checks role, site scope and ownership |
| P0 | Inspector and verifier names were free text | With accounts, identity comes from the session; nobody verifies their own inspection |
| P0 | A stale page or double click could create duplicate tasks or inspections | Revision-checked writes; alert and inspection ids derived from their source |
| P0 | Internal cost estimates were shown in the app; in open mode anyone could choose the admin role | Section removed |
| P0 | Known vulnerabilities in Pillow 12.3.0, which decodes uploaded photos | Pillow 13.0.0, with Streamlit 1.68.0 (required by it). `pip-audit`: none known |
| P1 | Alerts did not record source, resolution, data quality or processing time | Stored with each alert and shown with its evidence |
| P2 | No organizations, registration or user management | Opt-in database accounts (`src/accounts.py`) |
| P2 | No overdue filter; no reporting period | Both added |
| P3 | At about 1000 to 1370 px wide, page content dropped under the sidebar and overlapped it (already on `main`) | Layout rule fixed; checked at 1024 and 1366 px |

### Removed or hidden

| What | Where | Why |
|---|---|---|
| Business cost estimates | Administration page | Internal information |
| Count of the earlier inspection log | Administration page | Counted all workspaces together |
| Demonstration site and Hail test scenes | Customer (organization) workspaces only | Demonstration data kept apart from customer data |
| "How it works" and prototype status lists | Customer overview only | Presentation material, not operations |

No stored records are deleted by any of these. The overview, administration and welcome screens were viewed or
rendered after the changes; only the overview and welcome screens were inspected visually on a phone width.

## 4. Feature classification

Statuses: **IT** implemented and tested · **INT** implemented, not fully tested · **P** partially implemented ·
**SIM** simulated or demonstration only · **NI** not implemented · **B** blocked by external access or configuration.

| Mandate area | Feature | Status | Evidence or gap |
|---|---|---|---|
| SaaS | Organization registration | IT | `test_accounts`, `e2e_test`, browser |
| SaaS | Tenant separation (application level) | IT | Cross-organization tests. The database itself does not separate tenants |
| SaaS | Login, logout, password change, forced change | IT | Unit and end-to-end tests |
| SaaS | Password reset by administrator | IT | Unit tests |
| SaaS | Password reset by e-mail | NI | No e-mail service |
| SaaS | Lockout and idle timeout | P | Lockout tested; the 30-minute timeout has no automated test |
| SaaS | Seven roles | IT | Platform administrator is separate and defined only in secrets |
| SaaS | Site-level access per user | P | Secrets accounts only; not editable for database accounts |
| SaaS | Company profile and settings, subscription | P | Name, user and site counts. No billing |
| Data | Persistence | P | SQLite survives restarts on a normal server, not on Streamlit Community Cloud |
| Data | Supabase storage and accounts | B | Request format tested against a stand-in; never run against a live project. Migration needs approval |
| Satellite | Acquisition, masking, indicators, baseline | B | Code unchanged; not re-run live here (no Earth Engine credentials) |
| Satellite | Priority engine, alert generation, duplicates | IT | Unit tests on fixtures |
| Satellite | Field validation and accuracy | NI | No independent field data |
| Alerts | Lifecycle and history | P | New, acknowledged, tasked, closed, plus task states. No separate "rejected" state: a false positive closes the alert |
| Field | Assign, inspect, photos, GPS, verify, history | IT | End-to-end test. GPS is typed, not read from the device. Photo upload tested at function level |
| GIS | Register sites, GeoJSON boundary, priority map | IT | Interface and unit tests |
| GIS | Edit or delete sites, several boundaries, overlays | NI | |
| Reports | PDF, Excel, CSV, record period | IT | PDF and Excel need satellite results for the site |
| Reports | Recurring-anomaly view | NI | Alert history exists per zone |
| UX | Arabic and English, responsive | P | Every page renders in both; no user testing or accessibility audit. Browser number fields show Arabic-Indic digits |
| Demo | Demonstration site and example records | SIM | Labelled on every screen |
| AI | Random Forest, LSTM, CNN | NI | Planned only |

## 5. Security review

Done: PBKDF2-SHA256 (310,000 iterations); new passwords of 10 or more characters; disabled, reset or suspended users
lose their session on the next action; user text escaped in pages and neutralised in spreadsheets; photos re-encoded,
which removes metadata; no secrets in tracked files (test); dependency scan of `requirements.txt`.

Open, in order of risk:

1. The database is reached with one server key; a defect in application code could cross tenants. No row-level
   policy per user.
2. No multi-factor authentication or e-mail verification.
3. Registration, when enabled, is open to anyone who can reach the app (10 per hour per server process).
4. Five wrong passwords lock that username for 15 minutes, so someone who knows a username can lock it on purpose.
5. A workflow step writes two records without a transaction. A failure between them can leave an alert marked as
   tasked with no task.
6. Open demonstration mode has no access control: anyone with the full link sees that workspace.
7. The activity log is an ordinary table, not tamper-evident, and does not record user management or sign-ins.
8. No penetration test.

## 6. Test results (17 December 2026, Windows, Python 3.12)

| Command | Result |
|---|---|
| `python -m pytest tests -q` | 90 passed |
| `python -m tests.ui_test` | 227 checks passed |
| `python -m tests.e2e_test` | 44 checks passed |
| `python -m tests.core_test`, `tests.smoke_test` | passed |
| `pip-audit -r requirements.txt` | no known vulnerabilities |
| `ruff --select E9,F` | passed |
| `python -m tests.ee_check` | **not run**: no credentials |

Not tested: load and performance, backup restore, concurrent users against a live database, Streamlit Community Cloud
with the upgraded libraries.

### End-to-end scenario

Company registers, adds users, site and project, observations produce a priority alert, evidence is reviewed, a task is
assigned, the inspector records and submits, a specialist verifies, reports are offered and the stored records are
checked. It runs through the real forms, permissions, database and engine. **The satellite download is replaced by a
generated series**, so the step "processes satellite observations" is not verified with real imagery.

## 7. External access still needed

| Need | For |
|---|---|
| Earth Engine project and service account | Real analysis of customer sites |
| Approval to run `db/migrations/2026-12_platform_records.sql` on a Supabase project | Permanent records and accounts |
| Server secrets: `[satra] accounts`, `[satra_platform]` | Customer accounts and platform administration |
| E-mail service | Self-service password reset and verification |
| A site owner, specialists and inspectors | Field validation |

## 8. Deployment checklist

1. Review and merge only with explicit approval. A merge to `main` redeploys the public app.
2. The deployed app stays in open demonstration mode unless accounts are configured.
3. To enable customer accounts: configure Supabase first, run the migration, then add `[satra] accounts = "database"`.
4. Set `self_registration = false` if organizations should not register themselves.
5. After deployment, open every page in both languages and run one full workflow.
6. Run `tests.ee_check` with the production project.

**Rollback:** revert the merge commit and redeploy. No schema change was made, and new fields are extra keys inside the
stored JSON, which the previous version ignores. Organization accounts would be unavailable after a rollback.

## 9. Backup and recovery

- Supabase: enable daily backups (plan dependent) and restore one into a test project before the pilot.
- SQLite: copy `data/user_data/ray.db` while the app is stopped; restore by putting the file back.
- Neither procedure has been exercised.

## 10. Known limitations

Streamlit keeps the sign-in in the page connection, so reloading signs out. The interface is not an installable or
offline field app. Photos are stored inside database rows, which will not scale to heavy use. The 16 cells are an
analysis grid, not planting blocks. Some repository screenshots predate this work, including one that shows the
removed estimates.

## 11. Remaining work, by business risk

1. Permanent database, with a restore test.
2. Live satellite verification on an actual afforestation site.
3. Field validation of the priority categories with specialists.
4. HTTPS hosting suited to customer data, then multi-factor sign-in and e-mail reset.
5. Database-level tenant policies, transactional workflow writes, fuller audit log.
6. Site editing, per-user site access, recurring-anomaly reporting.
7. Accessibility review, usability test with inspectors, mobile offline capture.
8. Billing and subscription.
