# Evidence ledger

Every factual claim in the article, with where it comes from. "Observed" means I saw it in my own runs. Documentation and source checks were redone on 2026-12-25.

**Status key:** Documented (vendor docs or source) | Observed (my own run) | Confirmed by Snowflake Support | Not tested.

| Claim | Status | Source |
|---|---|---|
| Endpoint must be virtual-hosted, HTTPS with a valid TLS certificate, use direct credentials, and have no port | Documented | Snowflake docs, "Work with Amazon S3-compatible storage" |
| Endpoints containing `r2.cloudflarestorage.com` are enabled by default; others need Snowflake Support | Documented | Same page |
| The public test suite must be run before a request | Documented | Same page |
| Snowflake does not test third-party products, and Oracle is not in the vendor list | Documented | Same page (15 vendors listed, none is Oracle) |
| Auto-refresh of directory tables and external tables is not supported | Documented | Same page |
| Snowpipe auto-ingest and storage integrations are not supported | Documented | Snowflake Knowledge Base article on enabling S3-compatible endpoints |
| The Snowpipe REST API works with S3-compatible stages | Documented | Snowflake docs, same page |
| Virtual-hosted buckets must be created with the S3 API or an S3 SDK, not the Console or CLI | Documented | Oracle release notes, "Object Storage Supports Amazon S3 Virtual-Hosted Style URLs" |
| A Customer Secret Key's secret cannot be retrieved after creation | Documented | Oracle S3 Compatibility API docs |
| BICC can write extracts to OCI Object Storage | Documented | Oracle documentation for BICC external storage |
| CSV `COMPRESSION` accepts AUTO, GZIP, BZ2, BROTLI, ZSTD, DEFLATE, RAW_DEFLATE, NONE | Documented | Snowflake `CREATE FILE FORMAT` reference |
| Suite run: 9 tests, 3 failures, 0 errors | Observed (log) | Test suite output log |
| The three failures were `getBucketLocation` and `putObject` returning `SignatureDoesNotMatch` instead of `InvalidAccessKeyId`, and `getObject` returning 404 instead of 403 | Observed (log) | Test suite output log |
| The remaining 6 tests passed, including pagination over 1,005 objects | Confirmed by Snowflake Support | Support reply to the case. The log itself only prints failures |
| The three deviations are negative-path checks and need no fix before enablement | Confirmed by Snowflake Support | Support reply to the case |
| Before enablement, `CREATE STAGE` returned `Endpoint ... not allowed` | Observed | My runs |
| After enablement, the stage was created, `LIST` returned the file, and `COPY INTO` loaded it | Observed | My runs |
| 320 rows loaded, then 560 after the second file; the first file was not loaded again | Observed | My runs (an 880-row result would have meant a reload) |
| Debits equal credits in both files | Observed | My runs |
| A stage `PATTERN` without a leading `.*` matched zero files and the task still reported success | Observed | `LIST ... PATTERN` before and after the fix |
| A new Customer Secret Key took about 15 minutes to become usable | Observed once | My runs |
| OCI added virtual-hosted-style URLs on 2026-02-10 | Documented | Oracle release note, "Object Storage Supports Amazon S3 Virtual-Hosted Style URLs" |
| Snowflake S3-compatible stages went generally available in June 2023 | Documented | Snowflake June 2023 release notes |
| Load metadata expires after 64 days; `LOAD_UNCERTAIN_FILES` loads older files | Documented, not tested | Snowflake docs, "Loading data" |
| The test suite was rewritten on AWS SDK v2, replacing `getBucketLocation` with `getBucketRegion` | Documented | Test suite repo, pull request 119 |
| Private connectivity for S3-compatible stages needs Business Critical or higher | Documented | Snowflake docs, "Private connectivity to S3-compatible stage" |
| BICC output is ZIP files plus a `MANIFEST-<timestamp>.MF` file | Documented | Oracle BICC documentation, external storage and manifest files |

## Not claimed

- No cost, throughput or latency numbers. I did not measure them.
- No claim about BICC compression ratios or ZIP sizes on any specific job.
- No claim that OCI is supported by Snowflake. Support enabled the endpoint and accepted the test results. That is not the same as a vendor support statement.
- No claim about the amounts in the PoC files. The repo regenerates the same row counts and balanced journals, but batch 1 amounts differ from the file I originally loaded because I changed the day range after generating it.

## Format and bucket tests

| Claim | Status | Source |
|---|---|---|
| A bucket created outside the S3 API did not work with this setup | Author-reported earlier test, not re-run in this session | Matches Oracle's release note on virtual-hosted buckets |
| JSON and Parquet sample files exist and read back correctly | Observed locally | `--make-format-samples`, tests |
| JSON and Parquet files load through the stage | Observed: JSON 120 of 120 rows, Parquet 120 of 120 rows, 0 errors, 240 rows and 60 journals in total | `sql/06_json_parquet.sql` run on 2026-11-30 |
| Real BICC ZIP and manifest flow validated before loading extracted files | Observed in the tested environment. Production extracts are not in this repository | Author's BICC validation. **Open:** file count, row count and unpacking method still to be added by the author |
| The Snowpipe REST API loads from this stage | **Not tested** | Documented by Snowflake only |
