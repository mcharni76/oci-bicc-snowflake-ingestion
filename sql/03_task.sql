-- 03: load task. No SCHEDULE on purpose, so it runs only when you trigger it.
-- PATTERN is matched against the full path, so it needs the leading .* (without it, zero files match).
-- COPY INTO remembers which files it loaded, so re-running skips files that were already loaded.
-- Do not add FORCE = TRUE unless you want already-loaded files to load again.

CREATE OR REPLACE TASK S3COMPAT_POC.PUBLIC.ERP_GL_LOAD_TASK
  WAREHOUSE = COMPUTE_WH
AS
  COPY INTO S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES (
    JOURNAL_LINE_ID, JOURNAL_ID, LEDGER_NAME, PERIOD_NAME, JOURNAL_DATE, JE_SOURCE, JE_CATEGORY,
    LINE_NUM, ACCOUNT_CODE, ACCOUNT_NAME, COST_CENTER, CURRENCY_CODE, ENTERED_DR, ENTERED_CR,
    CREATED_BY, LINE_DESCRIPTION)
  FROM @S3COMPAT_POC.PUBLIC.OCI_STAGE
  PATTERN = '.*erp_gl_journal_lines.*[.]csv'
  FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"')
  ON_ERROR = ABORT_STATEMENT;

-- Run it now and wait for the result:
-- EXECUTE TASK S3COMPAT_POC.PUBLIC.ERP_GL_LOAD_TASK AWAIT;

-- To schedule it later (every 60 minutes), alter the task, then resume it:
-- ALTER TASK S3COMPAT_POC.PUBLIC.ERP_GL_LOAD_TASK SET SCHEDULE = '60 MINUTE';
-- ALTER TASK S3COMPAT_POC.PUBLIC.ERP_GL_LOAD_TASK RESUME;
