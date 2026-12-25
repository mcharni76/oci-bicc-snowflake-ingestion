# Gotchas

Problems hit during the PoC, in the order they appeared. Each entry has the symptom as the heading and the fix underneath.

## `Endpoint ... not allowed` on `CREATE STAGE`

The endpoint is not enabled for your account until Snowflake Support enables it. Run the public suite first and attach the log to the case. Nothing in the stage definition can fix this.

## `SignatureDoesNotMatch` right after creating a key

A new OCI Customer Secret Key can take several minutes to work. Before concluding the key is wrong, wait and retry. After that, check that the access key ID and secret came from the same key.

## `LIST ... PATTERN` returns nothing, and the task still succeeds

The stage `PATTERN` is matched against the full path. `erp_gl_journal_lines.*[.]csv` matched nothing, while `.*erp_gl_journal_lines.*[.]csv` matched both files. A task whose `COPY INTO` finds zero files reports success and loads zero rows, so check the row count, not the task status.

## `COPY_HISTORY` says the table does not exist

`TABLE_NAME` needs the fully qualified name when your session has no current database or schema.

## A `COPY INTO` followed by a `SELECT` without a semicolon

The two statements are parsed as one and fail with a syntax error at `SELECT`. End every statement with a semicolon when you run a file.

## The stage stores the key

Anyone with `USAGE` on the stage can load from the bucket with that key. Keep the OCI policy read-only, restrict stage privileges, and drop the stage when a PoC ends.

## `COMPRESSION` and BICC output

BICC writes ZIP files plus a manifest. Snowflake's CSV `COMPRESSION` list has no ZIP, so unpack before loading and keep manifest files out of the `PATTERN`. The ZIP flow was validated in the tested environment, but the processing code is not in this repo.

## The compatibility suite output differs from the article

The suite was rewritten on AWS SDK v2 after the PoC run. `getBucketLocation` is now `getBucketRegion`, and the auth negative tests accept any 4xx. The pagination prefix must already hold more than 1,000 objects. Record the suite commit you ran.

## Old files are skipped

Load metadata expires after 64 days. A staged file older than that, with no known load, is skipped by default. Set `LOAD_UNCERTAIN_FILES = TRUE` to load it. Not tested here.
