# Progress

## 2026-12-28: project setup

**Done**

- Git repo initialized and linked to GitHub.
- Folder skeleton, ruff and pytest configuration, `.gitignore`, `.env.example`.
- Python 3.11 environment with the planned stack, locked in `uv.lock`.
- Smoke tests for DuckDB and lifelines.
- Java for Synthea: Eclipse Temurin JDK 17.0.21.1 installed.

- Phase 1 plan approved: simulated add-on treatment on Synthea patients (see `decisions.md`).
- Phase 1 step 1, the 1,000-patient pilot, is done. Results are in `decisions.md`.
- 50,000 patients generated with `data/generate.py` and checked (2026-12-29). Results are in
  `decisions.md`.

- Treatment simulator built and run (2026-12-29): 1,379 starters, 30,072 fills. Assumptions and output
  are in `simulator_assumptions.md`.

**Next: Phase 1, step 3, OMOP conversion in DuckDB**

- Leave out Synthea's own canagliflozin and liraglutide records, then add `fills.csv`. Filter
  Synthea's file only: simulated canagliflozin uses the same RxNorm code.
- The observation period must run to death or 2025-12-31. ETL-Synthea bases it on visits, which could
  cut off simulated fills.
- `truth.csv` holds the hidden true stop days. The study must never read it.
- Athena vocabularies are in `data/vocab/` (release v5.0 29-AUG-26, checked 2026-12-29). RxNorm maps
  all pilot drug records. SNOMED plus ICD10CM maps 99.3% of pilot condition records.
- ATC is not in the bundle. Proposed: define drug classes from RxNorm ingredients instead.
- ETL must map both SNOMED and ICD10CM condition codes: Synthea writes some of each.

**Open questions**

- Generation took 68 minutes, against a 10-minute rebuild target. Proposed: publish the generated
  files as a GitHub release for `data/build.py` to download. Not published yet.
