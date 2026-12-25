-- 06: JSON and Parquet loads for the same ERP sample rows.
-- Both files were generated from one seed, so they hold the same 120 lines in two formats.
-- Expected after both loads: 240 rows and 60 distinct journals (120 lines per file, each file loaded once).
-- Files live under the stage path test/ in bucket <bucket>:
--   erp_gl_journal_lines_sample.json      (newline-delimited JSON)
--   erp_gl_journal_lines_sample.parquet   (typed Parquet)

CREATE TABLE IF NOT EXISTS S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES_FMT
  LIKE S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES;

LIST @S3COMPAT_POC.PUBLIC.OCI_STAGE PATTERN = '.*erp_gl_journal_lines_sample[.]json';
LIST @S3COMPAT_POC.PUBLIC.OCI_STAGE PATTERN = '.*erp_gl_journal_lines_sample[.]parquet';

COPY INTO S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES_FMT
  FROM @S3COMPAT_POC.PUBLIC.OCI_STAGE
  PATTERN = '.*erp_gl_journal_lines_sample[.]json'
  FILE_FORMAT = (TYPE = JSON)
  MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
  ON_ERROR = ABORT_STATEMENT;

COPY INTO S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES_FMT
  FROM @S3COMPAT_POC.PUBLIC.OCI_STAGE
  PATTERN = '.*erp_gl_journal_lines_sample[.]parquet'
  FILE_FORMAT = (TYPE = PARQUET USE_VECTORIZED_SCANNER = TRUE)
  MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
  ON_ERROR = ABORT_STATEMENT;

SELECT COUNT(*) AS line_count, COUNT(DISTINCT JOURNAL_ID) AS journal_count,
       SUM(ENTERED_DR) AS total_dr, SUM(ENTERED_CR) AS total_cr
FROM S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES_FMT;
