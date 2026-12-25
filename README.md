# OCI BICC to Snowflake ingestion: S3-compatible stage interoperability test

Load Oracle Fusion (BICC) extract files into Snowflake straight from OCI Object Storage, without an intermediate bucket in another cloud.

![Before-and-after comparison of the Oracle BICC data path](article/oci-snowflake-data-path-before-after.png)

## Status

| Question | Answer |
|---|---|
| Does it work? | Yes, for the tested OCI endpoint, after Snowflake Support enabled it |
| Formats tested | CSV, newline-delimited JSON, Parquet, all synthetic |
| Real BICC output | Not tested. The stage and format tests use synthetic files only. BICC's ZIP and manifest output is documented by Oracle but was not run here |
| Vendor support | None. This is an interoperability test, not a Snowflake or Oracle certification |
| Event-driven loads | Not supported on S3-compatible stages. Loads are manual or scheduled |

Read `docs/evidence-ledger.md` for what is proven, what is documented only, and what is not tested.

## Start here

| If you want to | Read |
|---|---|
| Understand the story and the results | `article/medium_article.md` |
| Repeat the setup | `docs/runbook.md` |
| Avoid the mistakes I made | `docs/gotchas.md` |
| Open the Snowflake Support case | `docs/support-case-template.md` |
| Check a claim against its source | `docs/evidence-ledger.md` |

## What is in here

| Path | What it is |
|---|---|
| `article/` | The Medium article and its four visuals |
| `docs/` | Runbook, evidence ledger, gotchas, Support case template |
| `scripts/s3compat_poc.py` | One script for data generation, OCI check, deployment, task run and cleanup |
| `sql/` | The same Snowflake objects as plain SQL. `06_json_parquet.sql` loads JSON and Parquet |
| `tests/` | 26 unit tests (one skips without pyarrow) |
| `data/` | Empty. Generated sample files land here and are git-ignored |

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

`--make-data` and `--make-format-samples` only write files into `data/`. Put them in your bucket yourself, or let BICC deliver real files. The script never uploads anything to OCI.

The CSV task loads CSV files only. JSON and Parquet have separate load statements in `sql/06_json_parquet.sql`.

## Safety

- Without `--approve`, every command that changes Snowflake only prints the SQL, with the keys redacted.
- The stage stores the OCI key inside Snowflake. Use a key whose OCI policy allows only `read buckets` and `read objects`, and drop the stage when you are done.
- `.env`, key files and token files are git-ignored. A test checks that the repo has no private key blocks.
- Snowflake authentication stays in your Snowflake CLI connection. This repo never reads Snowflake credentials.

## License and use

Synthetic data only. No customer data is included. Adjust object names and the key policy to your own standards before using any of this beyond a proof of concept.
