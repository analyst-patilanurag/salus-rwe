# Progress

## 2026-12-28: project setup

**Done**

- Git repo initialized and linked to GitHub.
- Folder skeleton, ruff and pytest configuration, `.gitignore`, `.env.example`.
- Python 3.11 environment with the planned stack, locked in `uv.lock`.
- Smoke tests for DuckDB and lifelines.

**Next: Phase 1, data**

- Agree the Phase 1 plan before writing code.
- Install Java (JDK), which Synthea needs. It is not on this machine.
- Request the vocabularies (at least RxNorm and SNOMED) from OHDSI Athena. This needs a personal
  account.

**Open questions**

- ETL-Synthea in R, or a Python conversion of the needed tables? R 4.3.2 is installed; Rtools was
  not found, so R packages that compile from source may fail.
- Does the Synthea data contain enough SGLT2 and DPP-4 initiators? Check before fixing the design.
