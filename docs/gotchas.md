# Gotchas

Problems hit during the PoC, in the order they appeared.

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

Anyone who can `DESCRIBE` or use the stage can reach the bucket with that key. Keep the OCI policy read-only, restrict stage privileges, and drop the stage when a PoC ends.

## `COMPRESSION` and BICC output

BICC output is compressed CSV. Snowflake's CSV `COMPRESSION` list has no ZIP. This was not tested here.
