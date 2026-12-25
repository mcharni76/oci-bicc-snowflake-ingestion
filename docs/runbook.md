# Runbook: OCI Object Storage to Snowflake through an S3-compatible stage

Follow these steps in order. Steps 1 to 3 happen in OCI, step 4 involves Snowflake Support, and steps 5 to 8 happen in Snowflake.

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

Run it with `-DPAGE_LISTING_TOTAL_SIZE=1005` so the pagination test creates more than 1,000 objects. Note that the suite writes and deletes objects, so run it with a key that has write access, not the read-only key.

In the PoC the log showed 9 tests, 3 failures and 0 errors. All three failures were negative-path checks: two returned `SignatureDoesNotMatch` where `InvalidAccessKeyId` was expected, and one returned HTTP 404 where 403 was expected. See `docs/evidence-ledger.md` for what is and is not proven.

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

To try this without BICC, `--make-data` writes two synthetic ERP files (320 and 240 lines, balanced debits and credits) into `data/`. `--make-format-samples` adds a JSON and a Parquet file (120 records each). Put them in the bucket yourself.

## 8. Schedule it, or clean up

To run on a timer, alter the task (see `sql/03_task.sql`). When you are done with a PoC:

```
python3 scripts/s3compat_poc.py --cleanup --approve
```

Then delete the Customer Secret Key in OCI and remove `.env`.

## What this PoC did not test

- BICC's real output. BICC writes compressed CSV, and Snowflake's CSV `COMPRESSION` option lists GZIP, BZ2, BROTLI, ZSTD, DEFLATE, RAW_DEFLATE, NONE and AUTO but not ZIP. Check the exact format and compression your BICC job produces before you rely on this design.
- Private connectivity between Snowflake and OCI, volume or throughput, and cost.
- Auto-ingest. It is not supported for S3-compatible stages. Loads are scheduled or manual batches.
