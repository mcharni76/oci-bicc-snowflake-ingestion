# Testing Oracle OCI Object Storage with Snowflake's S3-Compatible External Stages

*How OCI's virtual-hosted endpoint enabled a provider-specific interoperability test, what Snowflake Support required, and what worked with synthetic ERP files and a real BICC validation.*

*This story was written with the assistance of an AI writing program, Cortex Code. I built and tested the setup myself. Every number comes from my own runs, the test log, the Snowflake Support reply, or the vendor docs. Links are at the end.*

Oracle Fusion pushes its finance data out through BICC. Today that data hops through a GCP bucket and custom code before Snowflake sees it. A partner asked a simple question: could Snowflake read the OCI bucket directly and skip the hop?

I worked through it step by step. The answer is yes, with one gate you do not control and one detail that will bite you if you miss it.

**The short version:** create the bucket through the S3 API, pass Snowflake's public test suite, ask Support to enable the endpoint, then load with `COPY INTO`. Each step is below, with what failed and what I saw.

## At a glance

| Question | Answer | What I tested |
|---|---|---|
| Can Snowflake read files in an OCI bucket? | Yes, through a provider-enabled S3-compatible stage | `LIST` and `COPY INTO` |
| Which formats did I test? | CSV, newline-delimited JSON, and Parquet | CSV task plus separate JSON and Parquet loads |
| Does this prove direct BICC ingestion? | The real BICC flow worked, but the repository contains the stage and format tests, not the BICC processing code | Real BICC validation plus synthetic format samples |
| Can loads start when a file lands? | **No event triggers.** Auto-ingest and auto-refresh are not supported on these stages | Documented, not tested |
| Can I use a bucket I created in the Console? | **No** for virtual-hosted access. Create it through the S3 API | Documented by Oracle, and a bucket I made outside the S3 API failed in my earlier test |

## The path we wanted to delete

The GCP bucket and the custom code only exist to move files across clouds. If Snowflake can read the OCI bucket itself, both disappear. For BICC extracts, keep the ZIP and manifest processing step visible in the design rather than implying that `COPY INTO` reads the ZIP directly. The diagram under "The flow after enablement" shows both paths side by side.

## What Snowflake needs before it will try

Snowflake reads an S3-compatible store through an external stage with an `s3compat://` URL. The [S3-compatible storage requirements](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-storage) set the bar:

- The endpoint must pass Snowflake's [public S3 compatibility test suite](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite).
- Requests must be virtual-hosted style, over HTTPS with a valid certificate.
- Credentials are direct: an access key and secret. Storage integrations are not supported.
- The endpoint cannot contain a port.

Two facts changed the plan. Endpoints are off by default. Snowflake Support has to enable yours, through a [Support case](https://docs.snowflake.com/en/user-guide/ui-support). Oracle is also not on Snowflake's list of vendors that have tested their products, so this is a provider-specific interoperability test, not a vendor certification. OCI's February 2026 support for virtual-hosted-style URLs is what made this endpoint a candidate for testing.

## The bucket has to be born on the right endpoint

Virtual-hosted URLs put the bucket name in the host name. OCI supports that on a separate `vhcompat` endpoint. Oracle's [release note on virtual-hosted URLs](https://docs.oracle.com/en-us/iaas/releasenotes/objectstorage/S3-virtual-hosted.htm) says to create such a bucket through the S3 API or an S3 SDK. A bucket made in the Console or with the OCI CLI only works with path-style URLs. That matters for scope: that bucket cannot use this setup.

So I created the bucket through the S3 API. The [Customer Secret Key](https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/s3compatibleapi.htm) that signs those requests needed about 15 minutes before it worked. During that wait I saw `SignatureDoesNotMatch`, which looks like a wrong secret but was only timing.

![OCI bucket creation and Snowflake Support prerequisites for using an S3-compatible external stage.](oci-snowflake-enablement-gates.png)

## Snowflake's own test suite is the first gate

Snowflake publishes the [S3 compatibility suite on GitHub](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite). I ran it in OCI Cloud Shell with a 1,005-object pagination setting. Snowflake lists stages page by page, so a broken page token can silently drop files.

The log says 9 tests ran, 3 failed, 0 errors. All three failures were negative-path checks:

| Test | Expected | Got |
|---|---|---|
| `getBucketLocation` | `InvalidAccessKeyId` | `SignatureDoesNotMatch` |
| `putObject` | `InvalidAccessKeyId` | `SignatureDoesNotMatch` |
| `getObject` | HTTP 403 | HTTP 404 |

I sent the log to Snowflake Support. Their reply said the 404 instead of 403 is an acceptable deviation. It also said the two signature results need no fix before enablement. The passing results, including pagination over 1,005 objects, are what matter for reliable loads.

The suite has changed since my run. A recent rewrite on AWS SDK v2 ([pull request 119](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite/pull/119)) replaced `getBucketLocation` with `getBucketRegion` and made the auth negative tests accept any 4xx response. Run the current version and expect different output from the table above.

![Summary of the S3 compatibility test results, including the three negative-path deviations and pagination test.](s3-compatibility-test-evidence.png)

## Before the gate opens, CREATE STAGE tells you so

I tried a `CREATE STAGE` with dummy credentials before Support closed the case. Snowflake returned:

```
Endpoint vhcompat.objectstorage.<region>.oci.customer-oci.com not allowed.
```

That answer points at the endpoint, not your keys, so you stop debugging credentials that were never checked.

I attached my test log to the enablement case and put the business impact in the first message.

## The flow after enablement

![Before-and-after comparison of the Oracle BICC data path, showing the GCP bucket and custom copy code removed in the tested OCI-to-Snowflake flow.](oci-snowflake-data-path-before-after.png)

`LIST` returned the file, and `COPY INTO` loaded it. A 23-byte sample proves the path but not a finance workload, so I generated Oracle ERP general ledger data: journal lines with periods, sources, accounts, cost centers, and debit and credit amounts. The first file has 320 lines across 160 journals, and every journal balances.

I built the CSV load as a task with no schedule, so I trigger it myself. JSON and Parquet use separate format-specific `COPY INTO` statements in `sql/06_json_parquet.sql`; they are not selected by the CSV task pattern. The [COPY INTO reference](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table) covers the `PATTERN` and file format options:

```sql
CREATE OR REPLACE TASK S3COMPAT_POC.PUBLIC.ERP_GL_LOAD_TASK
  WAREHOUSE = COMPUTE_WH
AS
  COPY INTO S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES (...)
  FROM @S3COMPAT_POC.PUBLIC.OCI_STAGE
  PATTERN = '.*erp_gl_journal_lines.*[.]csv'
  FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"')
  ON_ERROR = ABORT_STATEMENT;
```

## The test that decides whether this is safe

A load that reprocesses every file every hour is a bug that stays quiet. So I added a second file: 240 lines across 120 journals, and I ran the task by hand.

The table went from 320 to 560 rows. A reload would have shown 880. The load history listed only the new file. Snowflake keeps load metadata per table and skips files it already loaded.

That protection has limits. Load metadata expires after 64 days, and a file that Snowflake can no longer match is skipped by default unless you set `LOAD_UNCERTAIN_FILES`. I did not test this. Read the [loading considerations](https://docs.snowflake.com/en/user-guide/data-load-considerations-load) before you rely on it for long-lived buckets.

![Two-batch load test showing 320 rows after the first run and 560 total after the second, with the prior file skipped.](snowflake-duplicate-load-safety-check.png)

## The task said success and loaded nothing

My first run succeeded and loaded zero rows. The pattern was missing a leading `.*`, so it matched no files, and Snowflake treats "no files" as a clean finish.

I only caught it by checking row counts, which still read 320. Run `LIST @stage PATTERN = '...'` before you trust a pattern. It shows what the pattern matches.

## What I tested and what remains open

I validated CSV, newline-delimited JSON, and typed Parquet through the OCI-backed stage. I used CSV for the task and duplicate-load test. I loaded JSON and Parquet separately with format-specific `COPY INTO` statements. I did not test Avro.

I also validated the real BICC ZIP and manifest flow outside this repository. I processed the ZIP and manifest before loading the extracted files through the stage. [AUTHOR: say where the ZIP was unpacked (OCI, a container, a local script), how the manifest checksums were checked, and the file count and row count from the real run.] The repository does not include production BICC files or an executable ZIP-processing workflow. Treat that part as an environment validation, not a turnkey repository feature.

I did not measure throughput, latency or cost. Before production use, measure ZIP processing, OCI transfer, Snowflake warehouse time, and the time from BICC completion to table availability.

Snowflake documents a [private option for S3-compatible stages](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-private). I used the public internet. Private connectivity requires Business Critical or higher and a provider endpoint that supports the required private networking path. I did not establish that path for OCI.

## Trade-offs to raise with your customer

- The stage stores a static access key. Give that key only `read buckets` and `read objects`, rotate it on a schedule, and drop the stage when a test ends.
- No event triggers. Auto-ingest and auto-refresh are not supported on S3-compatible stages. Loads run on a schedule or by hand, so the delay from file arrival to table is whatever your schedule says. Snowflake documents the Snowpipe REST API for these stages; I did not test it.
- OCI is not a vendor-tested combination. Support accepted the test results, which is not the same as a vendor statement.
- The reward is real: you delete an intermediate bucket and the code that moves files through it.

## When to skip this

If you can already land the BICC output in a bucket that Snowflake reads natively, use that. If you need instant triggers on file arrival, this design will not give you them. If Support will not enable the endpoint for your account, you have your answer.

## Run it yourself

The repo has the script, the SQL, 26 unit tests, a runbook, an evidence ledger that ties each claim to a source, and a Support case template. It includes reproducible CSV, JSON, and Parquet stage tests. I performed the real BICC ZIP and manifest validation separately, and I describe it here without including production extracts. Nothing touches Snowflake unless you pass `--approve`, and `.env` stays out of git.

Repo: <https://github.com/mcharni76/oci-bicc-snowflake-ingestion>

Start with `docs/runbook.md`. Run the public suite, send the log to Support, and write down the first thing that fails. That is your real starting point.

## Resources

**Snowflake**
- [Work with Amazon S3-compatible storage](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-storage): requirements, vendor list, stage example
- [Private connectivity to S3-compatible stage](https://docs.snowflake.com/en/user-guide/data-load-s3-compatible-private)
- [Manage Snowflake Support cases](https://docs.snowflake.com/en/user-guide/ui-support): how to open a case and attach files
- [COPY INTO `<table>`](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table)
- [CREATE FILE FORMAT](https://docs.snowflake.com/en/sql-reference/sql/create-file-format)
- [Public S3 compatibility test suite (GitHub)](https://github.com/snowflakedb/snowflake-s3compat-api-test-suite)

**Oracle**
- [Object Storage supports S3 virtual-hosted style URLs](https://docs.oracle.com/en-us/iaas/releasenotes/objectstorage/S3-virtual-hosted.htm)
- [Amazon S3 Compatibility API](https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/s3compatibleapi.htm): Customer Secret Keys and endpoints
- [Fusion Applications using BICC](https://docs.oracle.com/en-us/iaas/Content/data-integration/using/data-assets-create-fusion-applications.htm)

**Publishing**
- [Medium: Artificial Intelligence (AI) content policy](https://help.medium.com/hc/en-us/articles/22576852947223)

**Repo**
- <https://github.com/mcharni76/oci-bicc-snowflake-ingestion>: script, SQL, tests, runbook, evidence ledger
