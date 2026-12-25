# Runbook: OCI Object Storage to Snowflake through an S3-compatible stage

Follow these steps in order.

| Steps | Where | What happens |
|---|---|---|
| 1 to 3 | OCI | Bucket, read-only identity, compatibility test suite |
| 4 | Snowflake Support | Endpoint enablement |
| 5 to 8 | Snowflake | Deploy, load, verify, clean up |

![OCI bucket creation and Snowflake Support prerequisites](../article/oci-snowflake-enablement-gates.png)

## 0. Prerequisites

- A Snowflake account with a role that can create a database, stage, table and task (this repo uses ACCOUNTADMIN for the PoC).
- An OCI tenancy and an admin who can create buckets, users, groups and policies.
- Python 3.10 or newer, the AWS CLI, and the Snowflake CLI (`snow`) with a working named connection.
- Authentication for the Snowflake CLI stays in that connection. This repo never reads Snowflake credentials.

## 1. Create the bucket through the S3 API

Oracle documents that virtual-hosted-style URLs only work for buckets created with the S3 API or an S3 SDK, not with the OCI Console or the OCI CLI. Create the bucket with any S3 client against the virtual-hosted compatibility endpoint:

`https://<bucket>.vhcompat.objectstorage.<region>.oci.customer-oci.com`

Use a DNS-safe name (lowercase, no underscores, 3 to 63 characters). Turn on versioning only if you need it.

## 2. Create a read-only identity for Snowflake

Snowflake needs one thing from OCI: list and read objects. Keep it that way.

1. Create a group, a user, and add the user to the group.
2. Create a policy with exactly these two statements, scoped to the compartment that holds the bucket:
   - `Allow group <group> to read buckets in compartment <compartment>`
   - `Allow group <group> to read objects in compartment <compartment>`
3. Create a Customer Secret Key for the user. The secret is shown once, so store it right away. A new key can take several minutes to become usable (about 15 minutes in the original PoC). `SignatureDoesNotMatch` during that window is normal.

BICC writes through its own OCI connection and credentials. Do not reuse the read-only Snowflake identity for BICC.

## 3. Run the public compatibility test suite

Snowflake asks you to run its public test suite before it enables a custom endpoint:
`github.com/snowflakedb/snowflake-s3compat-api-test-suite`

Run the current version of the suite. Set `PREFIX_FOR_PAGE_LISTING` to a prefix that already holds more than 1,000 objects and `PAGE_LISTING_TOTAL_SIZE=1005`, because the pagination test only reads that prefix. The suite also writes and deletes objects elsewhere in the bucket, so run it with a key that has write access, not the read-only key. Record the suite commit you ran in the Support case.

In the original PoC, an earlier suite version logged 9 tests, 3 failures and 0 errors. All three failures were negative-path checks: two returned `SignatureDoesNotMatch` where `InvalidAccessKeyId` was expected, and one returned HTTP 404 where 403 was expected. A later rewrite on AWS SDK v2 replaced `getBucketLocation` with `getBucketRegion`, so current output differs. See `docs/evidence-ledger.md` for what is and is not proven.

## 4. Ask Snowflake Support to enable the endpoint

S3-compatible endpoints are not enabled for every account by default. Until Support enables yours, `CREATE STAGE` fails with `Endpoint <host> not allowed.`

Open a case with: the account name and cloud region, the endpoint host (no scheme, no port), the storage vendor, and the test suite log. Say which test failures you saw and whether they are the expected negative-path kind. `docs/support-case-template.md` has a ready template.

## 5. Configure the repo

```
cp .env.example .env
```

Fill in the endpoint host, region, bucket, prefix and the read-only key pair, plus the name of your Snowflake CLI connection. `.env` is git-ignored.

## 6. Preview, then deploy

```
python3 scripts/s3compat_poc.py --print-sql
python3 scripts/s3compat_poc.py --deploy --approve
```

`--print-sql` redacts the keys. `--deploy` creates the database, schema, stage, table and a task with no schedule. The stage stores the key inside Snowflake, so treat the stage as a secret-bearing object.

## 7. Land files and run the task

Files arrive from BICC (or by hand) into the bucket prefix. Then:

```
python3 scripts/s3compat_poc.py --check-oci
python3 scripts/s3compat_poc.py --run-task --approve
python3 scripts/s3compat_poc.py --verify
```

The task runs `COPY INTO` with a `PATTERN`. Snowflake remembers which files a table already loaded, so a second run skips them.

To try this without BICC, `--make-data` writes two synthetic ERP files (320 and 240 lines, balanced debits and credits) into `data/`. `--make-format-samples` adds a JSON and a Parquet file (120 records each). Put them in the bucket yourself. The CSV task pattern ignores the JSON and Parquet files. Load those with `sql/06_json_parquet.sql`.

![Duplicate-load safety check](../article/snowflake-duplicate-load-safety-check.png)

### Real BICC output

BICC writes ZIP files plus a `MANIFEST-<timestamp>.MF` file, per Oracle's documentation. Snowflake's CSV `COMPRESSION` option has no ZIP, so unpack the ZIP and check the manifest checksums before `COPY INTO`. Keep manifest files out of the task `PATTERN`. The ZIP and manifest flow was validated in the tested environment. The processing code is not part of this repo.

## 8. Schedule it, or clean up

To run on a timer, alter the task (see `sql/03_task.sql`). When you are done with a PoC:

```
python3 scripts/s3compat_poc.py --cleanup --approve
```

Then delete the Customer Secret Key in OCI and remove `.env`.

## What this PoC did not test

- Throughput, latency and cost, including OCI egress and the time spent unpacking BICC ZIP files.
- Private connectivity. It needs Business Critical or higher and a provider-side private endpoint. Nothing here shows OCI offers one.
- The Snowpipe REST API, and Avro files.
- Auto-ingest. It is not supported for S3-compatible stages. Loads are scheduled or manual batches.
- Load metadata older than 64 days. Files outside that window are skipped unless `LOAD_UNCERTAIN_FILES` is set.
