# D. Testing report

Run on 16 December 2026, Windows 11, Python 3.12, against this branch.

| Suite | Command | Result |
|---|---|---|
| Unit tests | `python -m pytest tests -q` | 78 passed |
| Earlier core checks | `python -m tests.core_test` | All pass |
| Simulated pipeline | `python -m tests.smoke_test` | Pass |
| Real Earth Engine path | `python -m tests.ee_check PROJECT` | Pass |
| Interface, simulated data | `python -m tests.ui_test` | 228 checks, all pass |
| Interface, with a real scene added | `python -m tests.ui_test PROJECT` | 318 checks, all pass |
| Dependencies | `pip check` | No conflicts |
| Independent index recomputation | see [validation report](03_scientific_validation.md) | Largest NDVI difference 0.013 |

## Coverage of the requested checks

| Check | Where | Result |
|---|---|---|
| All 11 pages in Arabic and English | Interface tests, simulated and real | Pass |
| Arabic right-to-left, English left-to-right | Real browser screenshots | Pass |
| Desktop 1440, tablet 820, phone 390 px | Edge, 29 page captures | No horizontal page overflow, no console errors |
| Navigation, filters, map layers, zone selection | Interface tests | Pass |
| Task creation, assignment, inspection, verification | Journeys A–C; real browser run incl. photo upload | Pass |
| Invalid forms refused with named fields | Journey B; real browser | Pass |
| KPI and trial calculations | Unit tests | Pass |
| PDF, Excel, CSV | Generated in both languages; PDFs inspected by eye | Pass |
| Satellite service failure | Every page with an invalid project | Clear message, no simulated values |
| Database without the new table | Interface test | Works, warns that storage is temporary |
| Sign-in, fixed role, site limit, organisation separation | Interface test | Pass |
| Secrets in the repository | Unit test scanning text files | None found |

## User journeys

| Journey | Steps exercised | Result |
|---|---|---|
| A. Project manager | Overview → reason → acknowledge → assign → reports | Pass |
| B. Field inspector (Arabic) | Receive task → start → incomplete form refused → submit | Pass; cannot assign or verify |
| C. Environmental specialist | Indicators → other period → verify → alert closes → trial page | Pass |
| D. Evaluator (Arabic) | Reads all pages; no editing controls offered | Pass |

Journeys are automated software tests with test entries. **No real person has tested the app**, and no test entry is a field result.

## Not tested

- Streamlit Community Cloud with this branch (not deployed).
- Supabase with the new table (the migration needs approval); only the request format was tested, with a stand-in.
- iPhone Safari, Firefox and physical phones; phone sizes were emulated in Edge.
- Many simultaneous users. Two people editing the same record at once: the last save wins.
- Screen readers.
