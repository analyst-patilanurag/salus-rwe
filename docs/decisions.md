# Decisions

Design choices and the reason for each, with a published source where there is one.

## Setup

- **matplotlib, not plotly.** The stack allowed either. lifelines already depends on matplotlib, and
  static figures work in the README and results page as well as the app.
- **Application, not a package.** Modules are imported from the repo root (`package = false`), so
  there is nothing to build or install when the app is deployed.
- **Locked dependencies.** `uv.lock` is committed so results can be reproduced with the same versions.

## Phase 1: data

- **Add-on treatment is simulated (approved 2026-12-28).** Synthea has no DPP-4 inhibitor or
  sulfonylurea. Its diabetes module follows a fixed severity ladder: metformin, then liraglutide at
  level 3, then canagliflozin at level 4. No pair of its add-on classes gives comparable groups. We
  keep Synthea's patients and conditions, and replace its add-on drugs with simulated SGLT2 and
  DPP-4 dispensings. Drug choice will depend on patient characteristics, so there is confounding for
  matching to remove.
- **What the study can claim.** The true effect is chosen by us, so the study tests whether the
  methods recover a known effect. It is not evidence about the real drugs. The README, app and
  assistant must say so.
- **Synthea v3.3.0.** The newest version ETL-Synthea lists as supported.
- **Conversion in Python and DuckDB, not R.** ETL-Synthea's documented example targets PostgreSQL,
  which would add a database server. We port only the tables we need from its SQL (Apache 2.0) and
  credit it.
- **Fixed end date, 2025-12-31.** The last full calendar year. Synthea also rejects future dates.

Sources: [Synthea v3.3.0 medication module](https://github.com/synthetichealth/synthea/blob/v3.3.0/src/main/resources/modules/metabolic_syndrome/medications.json),
[ETL-Synthea](https://github.com/OHDSI/ETL-Synthea).

### Pilot results (Synthea v3.3.0, seed 20261228)

| Measure | Result |
| --- | --- |
| Patients | 1,180 (1,000 alive, 180 dead) |
| Type 2 diabetes | 90 |
| Ever on metformin | 53, all with use in 2014 or later |
| Canagliflozin / liraglutide / DPP-4 | 0 / 2 / 0 patients |
| Metformin refills after a gap of more than 60 days | 0.2% of 3,995 |
| Run time, 10 threads, all CSV files | 108 seconds |
| Same seed run twice (60 patients) | Identical |

- Metformin gaps are almost all zero, so Synthea's own refills cannot support an adherence analysis.
- Some metformin records start in 1960, before it was in use in the US. The index period must be
  restricted.
- The CSV file filter works only from a config file (`-c`), not from command-line options.

### Full generation (50,000 living patients, 2026-12-29)

Ten batches of 5,000, seeds 20261228 to 20261237, using `data/generate.py`.

| Measure | Result |
| --- | --- |
| Patients | 58,257 (50,000 alive, 8,257 dead), no duplicate IDs |
| Type 2 diabetes | 4,248 |
| On metformin in 2015 or later | 2,165, all with type 2 diabetes |
| Canagliflozin / liraglutide / DPP-4 | 3 / 38 / 0 patients |
| Run time, 10 threads | 68 minutes |
| Size | 2.9 GB |

- **12 years of history.** Covers 2014 onwards, after the first SGLT2 inhibitor was approved in the US
  (2013). Synthea still keeps some older records, so the study period must be limited in conversion.
- **Batches of 5,000.** Each Synthea start costs about 18 seconds, and a finished batch survives an
  interrupted run.
