# F. Readiness assessment

| Area | Verdict | Why |
|---|---|---|
| Official requirements | PARTIALLY READY | Software requirements are covered. Trial results, partners and calibration need work outside the software ([matrix](01_requirements_audit.md)) |
| Technical functionality | READY | All features work in automated tests and a local real browser; not yet run on the hosting service |
| Scientific credibility | PARTIALLY READY | Calculations verified and limits stated; no field validation, and categories depend on the baseline length |
| Operational workflow | READY | Alert → task → inspection → verification works end to end |
| User experience | PARTIALLY READY | Works in both languages and on all sizes; no real user has tried it |
| Data integrity | PARTIALLY READY | Data classes enforced and old records untouched; on the hosting service, records are lost on restart until permanent storage is approved |
| Field-trial readiness | NOT READY | Needs a site, its owner's approval, its boundary, named inspectors, accounts and permanent storage |
| Institutional demo readiness | PARTIALLY READY | Ready to show locally; the public app still runs the earlier version |

## Before merging

1. Review this pull request. Merging to `main` redeploys the public app automatically.
2. Decide on permanent storage: approve and run `db/migrations/2026-12_platform_records.sql`, or accept temporary records.
3. Open demonstration mode has no real access control. Configure accounts before entering any real site.

## Before the field trial

1. Written approval from one site owner, and the site's boundary file.
2. Fix the baseline length and thresholds in advance, and do not change them during the trial.
3. Time the current inspection procedure first.
4. Name the inspectors and the specialist, and create their accounts.
