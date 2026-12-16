# C. Scientific validation report

**Short answer:** the calculations are verified. The usefulness of the priorities is not: no field data exist, so no
accuracy figure can be given.

## What was verified

**Index calculation.** Raw Sentinel-2 bands were downloaded for 18 cases (3 test scenes, 3 dates, 2 zones) and the indices were
recomputed separately, without SATRA's index, mask or averaging code.

| Index | Largest difference | Mean difference |
|---|---|---|
| NDVI | 0.013 | 0.005 |
| NDRE | 0.009 | 0.003 |
| NDMI | 0.006 | 0.003 |

The remaining differences are consistent with the two methods treating pixel edges differently. They are well below the
smallest decline the engine treats as notable (10% for NDVI and NDRE, 0.03 for NDMI).

**Rules.** Unit tests on constructed series confirm that a sustained decline in several indicators ranks first; a single
image can never give high priority; Isolation Forest or temperature alone never raises an alert; bare soil, cloud and
short records give no priority.

## Sensitivity on real data

Run on 16 December 2026, 150 days, 16 zones per scene. The scenes are irrigated farmland, not afforestation.

| Scene | High / review / normal / no vegetation (60-day baseline) | Same category with 30 days | Same category with 90 days |
|---|---|---|---|
| 1 | 2 / 8 / 6 / 0 | 8 of 16 | 13 of 16 |
| 2 | 2 / 5 / 9 / 0 | 13 of 16 | 12 of 16 |
| 3 | 2 / 1 / 11 / 2 | 15 of 16 | 12 of 16 |

**Categories depend on the baseline length.** Across the three scenes, 12 of 48 zones change category with a 30-day baseline and
11 of 48 with a 90-day one. The 60-day default is a provisional choice, and the trial should fix it in advance.
Scene 1 has many flagged zones because cropping cycles look like decline; an afforestation site should behave
differently, but this is untested.

## Claims

| Claim | Can it be made today? |
|---|---|
| SATRA retrieves and processes real Sentinel-2 and Landsat data | Yes |
| SATRA ranks zones by change against their own history and explains why | Yes |
| High priority means deterioration, stress or tree death | **No.** It means "inspect" |
| NDMI shows soil water | **No.** It relates to water in the canopy |
| 80% accuracy, 30% and 25% time savings | **No.** Targets of the proposed trial |
| Random Forest, LSTM or CNN are in use | **No.** Not trained or not implemented |
| The method works on young or sparse plantations | **Unknown.** At 10–20 m, small trees may not be visible |

## Known limits

- Weights and thresholds are expert-style starting values, not calibrated.
- One season of history: normal seasonal change is only partly removed.
- The 4×4 grid is not planting blocks; a cell can mix planted and bare ground.
- Landsat temperature is 100 m and from other dates than Sentinel-2. It is a supporting signal.
- Dust that the cloud mask misses on the latest image cannot be recognised until the next image.
- Possible causes in inspection records are observations, not laboratory diagnoses.

## What the field trial must provide

1. One afforestation site with its owner's written approval and its real boundary.
2. Timed baseline of the current procedure before SATRA is used.
3. Inspection of every flagged zone **and** a random sample of unflagged zones.
4. Specialist ratings recorded before the specialist sees SATRA's score.
5. At least 30 conclusive verified zones. Even then, the 95% range is wide: 24 correct of 30 (80%) gives about 63–90%.
