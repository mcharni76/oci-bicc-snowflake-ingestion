# OCI BICC to Snowflake ingestion: S3-compatible stage interoperability test

Load Oracle Fusion (BICC) extract files into Snowflake straight from OCI Object Storage, without an intermediate bucket in another cloud. The repo holds the stage script, SQL, tests, runbook and the Medium article that explain the interoperability test.

## Status

Technically feasible for the tested OCI endpoint, enabled by Snowflake Support, and tested with synthetic Oracle ERP general ledger data plus separate JSON and Parquet stage loads. This is a provider-specific interoperability test, not a Snowflake or Oracle vendor certification. Real BICC ZIP and manifest processing was validated outside this repository; the repository contains the reproducible stage and format-load paths. Read `docs/evidence-ledger.md` for what is proven and what is not.

## What is in here

| Path | What it is |
|---|---|
| `article/medium_article.md` | The article, with the AI-assistance disclosure Medium expects |
| `docs/runbook.md` | The steps in order: bucket, read-only identity, test suite, Support case, deploy, run |
| `docs/evidence-ledger.md` | Every claim in the article with its source |
| `docs/gotchas.md` | Problems hit along the way and how to avoid them |
| `docs/support-case-template.md` | A template for the Snowflake Support case |
| `scripts/s3compat_poc.py` | One script for data generation, OCI check, deployment, task run and cleanup |
| `sql/` | The same Snowflake objects as plain SQL |
| `tests/` | 26 unit tests (one skips without pyarrow) |

## Quick start

You need Python 3.10 or newer, the AWS CLI, the Snowflake CLI with a named connection, and an endpoint that Snowflake Support has enabled for your account.

```
cp .env.example .env            # fill in endpoint, bucket, read-only key, connection name
python3 -m unittest discover -s tests
python3 scripts/s3compat_poc.py --make-data
# optional: JSON and Parquet samples (Parquet needs pyarrow, see requirements-parquet.txt)
.venv/bin/python scripts/s3compat_poc.py --make-format-samples
python3 scripts/s3compat_poc.py --print-sql
python3 scripts/s3compat_poc.py --deploy --approve
python3 scripts/s3compat_poc.py --run-task --approve
python3 scripts/s3compat_poc.py --verify
```

`--make-data` and `--make-format-samples` only write files into `data/`. Put them in your bucket yourself, or let BICC deliver real files. The script never uploads anything to OCI. CSV is used for the task and duplicate-load test; JSON and Parquet have separate format-specific load SQL in `sql/06_json_parquet.sql`. The real BICC ZIP and manifest flow was validated separately and is not included as data or executable processing code in this repository.

## Safety

- Without `--approve`, every command that changes Snowflake only prints the SQL, with the keys redacted.
- The stage stores the OCI key inside Snowflake. Use a key whose OCI policy allows only `read buckets` and `read objects`, and drop the stage when you are done.
- `.env`, key files and token files are git-ignored. A test checks that the repo has no private key blocks.
- Snowflake authentication stays in your Snowflake CLI connection. This repo never reads Snowflake credentials.

## License and use

Synthetic data only. No customer data is included. Adjust object names and the key policy to your own standards before using any of this beyond a proof of concept.
