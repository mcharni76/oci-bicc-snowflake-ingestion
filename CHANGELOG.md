# Changelog

## 0.1.0

- Config-driven script `scripts/s3compat_poc.py`: synthetic Oracle ERP general ledger data (two batches), signed read-only OCI check, stage, table and manual task deployment, task run with verification, cleanup. Every Snowflake change is a dry run unless `--approve` is passed.
- Standalone SQL in `sql/`.
- 22 unit tests in `tests/`, including checks that the repo holds no key material and no em dashes.
- Docs: runbook, evidence ledger, gotchas, Support case template.
- Medium article draft in `article/`.

## 0.2.0

- `--make-format-samples` writes 120 records as newline-delimited JSON and Parquet (typed columns), kept out of the CSV task pattern.
- `sql/06_json_parquet.sql`: JSON and Parquet stage-load validation for the generated format samples.
- Optional `requirements-parquet.txt` for pyarrow, installed into a git-ignored `.venv`.
- Tests: 26 (JSON validity, balance, no overlap with the CSV batches, pattern isolation, Parquet types).

## 0.3.0

- Article reframed as a provider-specific OCI interoperability test, with four visuals replacing the Mermaid diagrams.
- Docs updated for the current test suite and the 64-day load metadata limit. Real BICC ZIP and manifest output is documented, not tested.
- Account identifiers removed from `sql/06_json_parquet.sql`. Repository published as `oci-bicc-snowflake-ingestion`.
