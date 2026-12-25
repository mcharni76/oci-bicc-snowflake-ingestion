#!/usr/bin/env python3
"""OCI Object Storage -> Snowflake S3-compatible stage proof of concept.

Safe by default: every command that would change Snowflake only prints the SQL
(secrets redacted) unless you add --approve. Nothing is uploaded to OCI; files
arrive from BICC or by hand.

  python3 scripts/s3compat_poc.py --make-data [--batch 1|2]   Write synthetic ERP GL CSV files locally
  python3 scripts/s3compat_poc.py --make-format-samples       Write the same kind of data as JSON (NDJSON) and Parquet
  python3 scripts/s3compat_poc.py --check-oci [--batch 1|2]   Signed read-only check of a file in the bucket
  python3 scripts/s3compat_poc.py --print-sql                 Show every SQL statement, secrets redacted
  python3 scripts/s3compat_poc.py --deploy [--approve]        Create stage, table and manual task
  python3 scripts/s3compat_poc.py --run-task [--approve]      EXECUTE TASK ... AWAIT, then verify counts
  python3 scripts/s3compat_poc.py --verify                    Read-only counts and COPY history
  python3 scripts/s3compat_poc.py --task-history              Read-only task run history
  python3 scripts/s3compat_poc.py --cleanup [--approve]       Drop task, table and stage

Settings come from a .env file (see .env.example) or environment variables.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import random
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = REPO_ROOT / ".env"
DATA_DIR = REPO_ROOT / "data"

BATCHES = {
    1: dict(file="erp_gl_journal_lines.csv", seed=2026, months=list(range(1, 11)),
            per_month=16, journal_start=0, line_start=1000),
    2: dict(file="erp_gl_journal_lines_batch2.csv", seed=2027, months=[11],
            per_month=120, journal_start=1000, line_start=2000),
}
FILE_PATTERN = ".*erp_gl_journal_lines.*[.]csv"

COLUMNS = [
    ("JOURNAL_LINE_ID", "NUMBER"), ("JOURNAL_ID", "VARCHAR"), ("LEDGER_NAME", "VARCHAR"),
    ("PERIOD_NAME", "VARCHAR"), ("JOURNAL_DATE", "DATE"), ("JE_SOURCE", "VARCHAR"),
    ("JE_CATEGORY", "VARCHAR"), ("LINE_NUM", "NUMBER"), ("ACCOUNT_CODE", "VARCHAR"),
    ("ACCOUNT_NAME", "VARCHAR"), ("COST_CENTER", "VARCHAR"), ("CURRENCY_CODE", "VARCHAR"),
    ("ENTERED_DR", "NUMBER(18,2)"), ("ENTERED_CR", "NUMBER(18,2)"), ("CREATED_BY", "VARCHAR"),
    ("LINE_DESCRIPTION", "VARCHAR"),
]
ACCOUNTS = [
    ("1010-00-0000", "Cash - Operating Bank"), ("1200-00-0000", "Accounts Receivable"),
    ("2010-00-0000", "Accounts Payable"), ("2300-00-0000", "Accrued Liabilities"),
    ("4000-00-0000", "Revenue - Services"), ("5100-00-0000", "Cost of Services"),
    ("6100-00-0000", "Salaries Expense"), ("6200-00-0000", "Rent Expense"),
    ("6300-00-0000", "IT and Software"), ("6400-00-0000", "Travel and Entertainment"),
    ("6500-00-0000", "Professional Fees"), ("7000-00-0000", "Depreciation Expense"),
]
COST_CENTERS = ["CC100-Finance", "CC200-Operations", "CC300-Sales", "CC400-IT", "CC500-HR"]
SOURCES = [("Payables", "Purchase Invoices"), ("Receivables", "Customer Invoices"),
           ("General Ledger", "Manual"), ("Payroll", "Payroll Accrual"), ("Fixed Assets", "Depreciation")]
USERS = ["AP_CLERK_01", "AR_ANALYST_02", "GL_ACCT_03", "PAYROLL_04", "FA_OPS_05"]

ERROR_CODES = (
    b"SignatureDoesNotMatch", b"InvalidAccessKeyId", b"AccessDenied", b"NoSuchBucket",
    b"NoSuchKey", b"(403)", b"(404)", b"SSL validation failed", b"Could not connect",
)


@dataclass
class Config:
    endpoint_host: str
    region: str
    bucket: str
    prefix: str
    access_key: str
    secret_key: str
    connection: str
    database: str
    schema: str
    warehouse: str

    @property
    def stage(self):
        return f"{self.database}.{self.schema}.OCI_STAGE"

    @property
    def table(self):
        return f"{self.database}.{self.schema}.ERP_GL_JOURNAL_LINES"

    @property
    def task(self):
        return f"{self.database}.{self.schema}.ERP_GL_LOAD_TASK"


def fail(message):
    print(f"FAIL: {message}", flush=True)
    sys.exit(1)


def step(message):
    print(f"\n== {message}", flush=True)


def parse_env_file(path):
    values = {}
    path = Path(path)
    if not path.exists():
        return values
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_config(env_file=DEFAULT_ENV_FILE, environ=None):
    environ = os.environ if environ is None else environ
    values = parse_env_file(env_file)
    values.update({k: v for k, v in environ.items() if k in REQUIRED_KEYS or k in OPTIONAL_DEFAULTS})
    missing = [k for k in REQUIRED_KEYS if not values.get(k)]
    if missing:
        fail("missing settings: " + ", ".join(missing) + ". Copy .env.example to .env and fill it in.")
    host = values["OCI_S3_ENDPOINT"].replace("https://", "").rstrip("/")
    prefix = values.get("OCI_PREFIX", OPTIONAL_DEFAULTS["OCI_PREFIX"])
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    return Config(
        endpoint_host=host,
        region=values["OCI_REGION"],
        bucket=values["OCI_BUCKET"],
        prefix=prefix,
        access_key=values["OCI_S3_ACCESS_KEY_ID"],
        secret_key=values["OCI_S3_SECRET_KEY"],
        connection=values["SNOWFLAKE_CONNECTION"],
        database=values.get("SF_DATABASE", OPTIONAL_DEFAULTS["SF_DATABASE"]),
        schema=values.get("SF_SCHEMA", OPTIONAL_DEFAULTS["SF_SCHEMA"]),
        warehouse=values.get("SF_WAREHOUSE", OPTIONAL_DEFAULTS["SF_WAREHOUSE"]),
    )


REQUIRED_KEYS = ["OCI_S3_ENDPOINT", "OCI_REGION", "OCI_BUCKET", "OCI_S3_ACCESS_KEY_ID",
                 "OCI_S3_SECRET_KEY", "SNOWFLAKE_CONNECTION"]
OPTIONAL_DEFAULTS = {"OCI_PREFIX": "erp/", "SF_DATABASE": "S3COMPAT_POC",
                     "SF_SCHEMA": "PUBLIC", "SF_WAREHOUSE": "COMPUTE_WH"}


def generate_rows(batch):
    gen = BATCHES[batch] if isinstance(batch, int) else batch
    rng = random.Random(gen["seed"])
    rows, line_id, journal_no = [], gen["line_start"], gen["journal_start"]
    for month in gen["months"]:
        period = f"2026-{month:02d}"
        for _ in range(gen["per_month"]):
            journal_no += 1
            source, category = rng.choice(SOURCES)
            journal_date = dt.date(2026, month, rng.randint(1, 26)).isoformat()
            journal_id = f"JE-{period.replace('-', '')}-{journal_no:05d}"
            amount = round(rng.uniform(250, 48000), 2)
            debit_account, credit_account = rng.sample(ACCOUNTS, 2)
            cost_center = rng.choice(COST_CENTERS)
            user = rng.choice(USERS)
            description = f"{category} - {debit_account[1]} / {credit_account[1]}"
            legs = [(debit_account, amount, None), (credit_account, None, amount)]
            for line_num, (account, debit, credit) in enumerate(legs, start=1):
                line_id += 1
                rows.append([line_id, journal_id, "DEMO_PRIMARY_LEDGER", period, journal_date, source, category,
                             line_num, account[0], account[1], cost_center, "USD",
                             f"{debit:.2f}" if debit is not None else "0.00",
                             f"{credit:.2f}" if credit is not None else "0.00",
                             user, description])
    return [name for name, _ in COLUMNS], rows


def make_data(batch, out_dir=DATA_DIR):
    step(f"Generate synthetic Oracle ERP GL journal lines, batch {batch} (local only)")
    out_dir = Path(out_dir)
    out_dir.mkdir(exist_ok=True)
    header, rows = generate_rows(batch)
    target = out_dir / BATCHES[batch]["file"]
    with target.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    debits = round(sum(float(r[12]) for r in rows), 2)
    credits = round(sum(float(r[13]) for r in rows), 2)
    print(f"PASS: wrote {len(rows)} lines across {len(rows) // 2} journals to {target}")
    print(f"Balance: debits {debits:,.2f} vs credits {credits:,.2f} ({'balanced' if debits == credits else 'NOT balanced'})")
    return target


FORMAT_SAMPLE = dict(seed=2028, months=[12], per_month=60, journal_start=2000, line_start=5000)
FORMAT_SAMPLE_STEM = "erp_gl_journal_lines_sample"


def typed_records(header, rows):
    kinds = dict(COLUMNS)
    records = []
    for row in rows:
        record = {}
        for name, value in zip(header, row):
            kind = kinds[name]
            if kind == "NUMBER":
                record[name] = int(value)
            elif kind == "DATE":
                record[name] = dt.date.fromisoformat(value)
            elif kind.startswith("NUMBER("):
                record[name] = Decimal(value)
            else:
                record[name] = value
        records.append(record)
    return records


def write_json_sample(records, path):
    with Path(path).open("w") as handle:
        for record in records:
            handle.write(json.dumps({k: (v.isoformat() if isinstance(v, dt.date) else float(v) if isinstance(v, Decimal) else v)
                                     for k, v in record.items()}) + "\n")


def make_format_samples(out_dir=DATA_DIR):
    step("Generate JSON and Parquet samples of the same ERP data (local only)")
    out_dir = Path(out_dir)
    out_dir.mkdir(exist_ok=True)
    header, rows = generate_rows(FORMAT_SAMPLE)
    records = typed_records(header, rows)

    json_path = out_dir / f"{FORMAT_SAMPLE_STEM}.json"
    write_json_sample(records, json_path)
    print(f"PASS: wrote {len(records)} newline-delimited JSON records to {json_path}")

    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        fail("Parquet needs pyarrow. Create a venv and run: pip install pyarrow")
    arrow_types = {"NUMBER": pa.int64(), "VARCHAR": pa.string(), "DATE": pa.date32()}
    schema = pa.schema([(name, pa.decimal128(18, 2) if kind.startswith("NUMBER(") else arrow_types[kind])
                        for name, kind in COLUMNS])
    parquet_path = out_dir / f"{FORMAT_SAMPLE_STEM}.parquet"
    pq.write_table(pa.Table.from_pylist(records, schema=schema), parquet_path)
    check = pq.read_table(parquet_path)
    print(f"PASS: wrote {check.num_rows} rows and {check.num_columns} columns to {parquet_path}")
    return json_path, parquet_path


def aws_env(cfg, config_dir):
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWS_")}
    config = Path(config_dir) / "config"
    config.write_text("[default]\ns3 =\n    addressing_style = virtual\n    signature_version = s3v4\n")
    env.update(AWS_ACCESS_KEY_ID=cfg.access_key, AWS_SECRET_ACCESS_KEY=cfg.secret_key,
               AWS_SHARED_CREDENTIALS_FILE="/dev/null", AWS_CONFIG_FILE=str(config),
               AWS_EC2_METADATA_DISABLED="true", AWS_MAX_ATTEMPTS="1", AWS_PAGER="")
    return env


def aws_call(cfg, env, args):
    cmd = ["aws", "--endpoint-url", f"https://{cfg.endpoint_host}", "--region", cfg.region, "--no-cli-pager",
           "--cli-connect-timeout", "10", "--cli-read-timeout", "30"] + args
    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, timeout=120)
    except FileNotFoundError:
        fail("the AWS CLI ('aws') is not installed or not on PATH")
    except subprocess.TimeoutExpired:
        return None, "timed out"
    if proc.returncode:
        reason = next((c.decode() for c in ERROR_CODES if c in proc.stderr), "unclassified error (output withheld)")
        return None, f"{reason} (exit {proc.returncode})"
    return proc.stdout, None


def check_oci(cfg, batch):
    step("OCI signed read-only check")
    key = cfg.prefix + BATCHES[batch]["file"]
    with tempfile.TemporaryDirectory(prefix="s3compat-poc-") as config_dir:
        env = aws_env(cfg, config_dir)
        listing, error = aws_call(cfg, env, ["s3api", "list-objects-v2", "--bucket", cfg.bucket, "--prefix", key,
                                             "--no-paginate", "--query", f"Contents[?Key==`{key}`].Key", "--output", "text"])
        if error:
            fail(f"LIST {key}: {error}")
        if listing.strip() != key.encode():
            fail(f"LIST returned no exact match for {key}")
        print(f"PASS: LIST found {key}")
        body, error = aws_call(cfg, env, ["s3", "cp", f"s3://{cfg.bucket}/{key}", "-", "--only-show-errors", "--no-progress"])
        if error:
            fail(f"READ {key}: {error}")
    rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    print(f"PASS: read {len(rows) - 1} data rows; header starts {rows[0][:3]}")


def stage_sql(cfg):
    return (
        f"CREATE OR REPLACE STAGE {cfg.stage}\n"
        f"  URL = 's3compat://{cfg.bucket}/{cfg.prefix}'\n"
        f"  ENDPOINT = '{cfg.endpoint_host}'\n"
        f"  CREDENTIALS = (AWS_KEY_ID = '{cfg.access_key}' AWS_SECRET_KEY = '{cfg.secret_key}');"
    )


def table_sql(cfg):
    columns = ",\n  ".join(f"{name} {kind}" for name, kind in COLUMNS)
    return (f"CREATE TABLE IF NOT EXISTS {cfg.table} (\n  {columns},\n"
            f"  LOADED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()\n);")


def copy_sql(cfg):
    columns = ", ".join(name for name, _ in COLUMNS)
    return (f"COPY INTO {cfg.table} ({columns}) FROM @{cfg.stage} PATTERN = '{FILE_PATTERN}' "
            f"FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '\"') "
            f"ON_ERROR = ABORT_STATEMENT;")


def task_sql(cfg):
    return f"CREATE OR REPLACE TASK {cfg.task}\n  WAREHOUSE = {cfg.warehouse}\nAS\n  {copy_sql(cfg)}"


def verify_sql(cfg):
    return [
        f"SELECT COUNT(*) AS line_count, COUNT(DISTINCT JOURNAL_ID) AS journal_count, "
        f"SUM(ENTERED_DR) AS total_dr, SUM(ENTERED_CR) AS total_cr FROM {cfg.table};",
        f"SELECT PERIOD_NAME, COUNT(*) AS lines FROM {cfg.table} GROUP BY PERIOD_NAME ORDER BY PERIOD_NAME;",
        f"SELECT FILE_NAME, STATUS, ROW_COUNT, LAST_LOAD_TIME FROM TABLE({cfg.database}.INFORMATION_SCHEMA.COPY_HISTORY("
        f"TABLE_NAME => '{cfg.table}', START_TIME => DATEADD(day, -7, CURRENT_TIMESTAMP()))) ORDER BY LAST_LOAD_TIME;",
    ]


def history_sql(cfg):
    return (f"SELECT NAME, STATE, SCHEDULED_TIME, COMPLETED_TIME, ERROR_MESSAGE FROM TABLE("
            f"{cfg.database}.INFORMATION_SCHEMA.TASK_HISTORY(TASK_NAME => 'ERP_GL_LOAD_TASK', RESULT_LIMIT => 10)) "
            f"ORDER BY SCHEDULED_TIME DESC;")


def deploy_statements(cfg):
    return [
        f"CREATE DATABASE IF NOT EXISTS {cfg.database};",
        f"CREATE SCHEMA IF NOT EXISTS {cfg.database}.{cfg.schema};",
        stage_sql(cfg),
        f"LIST @{cfg.stage};",
        table_sql(cfg),
        task_sql(cfg),
    ]


def cleanup_statements(cfg):
    return [f"DROP TASK IF EXISTS {cfg.task};", f"DROP TABLE IF EXISTS {cfg.table};",
            f"DROP STAGE IF EXISTS {cfg.stage};"]


def redact(cfg, text):
    return text.replace(cfg.access_key, "<OCI_ACCESS_KEY_ID>").replace(cfg.secret_key, "<OCI_SECRET_KEY>")


def run_snow(cfg, sql_text):
    with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as handle:
        handle.write(sql_text)
        path = handle.name
    os.chmod(path, 0o600)
    try:
        return subprocess.run(["snow", "sql", "-c", cfg.connection, "--format", "JSON", "-f", path],
                              capture_output=True, text=True, timeout=600)
    except FileNotFoundError:
        fail("the Snowflake CLI ('snow') is not installed or not on PATH")
    finally:
        os.remove(path)


def execute(cfg, statements, approve, label):
    sql_text = "\n".join(statements)
    if not approve:
        print(f"Dry run for {label}. Nothing was sent to Snowflake. Statements (secrets redacted):\n")
        print(redact(cfg, sql_text))
        print(f"\nRun again with --approve to execute {label}.")
        return None
    proc = run_snow(cfg, sql_text)
    if proc.returncode:
        message = redact(cfg, (proc.stderr.strip() or proc.stdout.strip())[:800])
        fail(f"{label} failed:\n{message}")
    print(proc.stdout.strip())
    return proc.stdout


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    for flag in ("make-data", "make-format-samples", "check-oci", "print-sql", "deploy", "run-task", "verify", "task-history", "cleanup"):
        group.add_argument(f"--{flag}", action="store_true")
    parser.add_argument("--batch", type=int, choices=sorted(BATCHES), default=1)
    parser.add_argument("--approve", action="store_true", help="allow changes in Snowflake")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE))
    args = parser.parse_args(argv)

    if args.make_format_samples:
        make_format_samples()
        return
    if args.make_data:
        make_data(args.batch)
        return
    cfg = load_config(args.env_file)
    if args.print_sql:
        execute(cfg, deploy_statements(cfg) + [f"EXECUTE TASK {cfg.task} AWAIT;"] + verify_sql(cfg), False, "the full deployment")
    elif args.deploy:
        step("Create stage, table and manual task")
        execute(cfg, deploy_statements(cfg), args.approve, "deployment")
    elif args.run_task:
        step("Run the load task now and verify")
        execute(cfg, [f"EXECUTE TASK {cfg.task} AWAIT;"] + verify_sql(cfg), args.approve, "the manual task run")
    elif args.verify:
        step("Read-only verification")
        execute(cfg, verify_sql(cfg), True, "verification")
    elif args.task_history:
        step("Task run history (read-only)")
        execute(cfg, [history_sql(cfg)], True, "task history")
    elif args.cleanup:
        step("Drop task, table and stage")
        execute(cfg, cleanup_statements(cfg), args.approve, "cleanup")
    else:
        check_oci(cfg, args.batch)


if __name__ == "__main__":
    main()
