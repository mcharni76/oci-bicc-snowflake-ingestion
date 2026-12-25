import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import s3compat_poc as poc  # noqa: E402

try:
    import pyarrow  # noqa: F401
    HAS_PYARROW = True
except ImportError:
    HAS_PYARROW = False

ENV = {
    "OCI_S3_ENDPOINT": "https://vhcompat.objectstorage.example-region.oci.customer-oci.com/",
    "OCI_REGION": "example-region",
    "OCI_BUCKET": "demo-bucket",
    "OCI_S3_ACCESS_KEY_ID": "AKIDEXAMPLE",
    "OCI_S3_SECRET_KEY": "SECRETEXAMPLE",
    "SNOWFLAKE_CONNECTION": "demo",
}


def config(**overrides):
    values = dict(ENV)
    values.update(overrides)
    with tempfile.TemporaryDirectory() as tmp:
        return poc.load_config(Path(tmp) / "missing.env", environ=values)


def _generate_json_only(out_dir):
    header, rows = poc.generate_rows(poc.FORMAT_SAMPLE)
    poc.write_json_sample(poc.typed_records(header, rows), out_dir / f"{poc.FORMAT_SAMPLE_STEM}.json")


class DataGenerationTests(unittest.TestCase):
    def test_each_batch_has_at_least_100_lines(self):
        for batch in poc.BATCHES:
            _, rows = poc.generate_rows(batch)
            self.assertGreaterEqual(len(rows), 100, f"batch {batch}")

    def test_journals_balance_line_by_line(self):
        for batch in poc.BATCHES:
            _, rows = poc.generate_rows(batch)
            totals = {}
            for row in rows:
                debit, credit = totals.get(row[1], (0.0, 0.0))
                totals[row[1]] = (debit + float(row[12]), credit + float(row[13]))
            for journal, (debit, credit) in totals.items():
                self.assertAlmostEqual(debit, credit, places=2, msg=journal)

    def test_batches_do_not_overlap(self):
        _, first = poc.generate_rows(1)
        _, second = poc.generate_rows(2)
        self.assertFalse({r[1] for r in first} & {r[1] for r in second})
        self.assertFalse({r[0] for r in first} & {r[0] for r in second})

    def test_generation_is_deterministic(self):
        self.assertEqual(poc.generate_rows(1), poc.generate_rows(1))

    def test_header_matches_table_columns(self):
        header, rows = poc.generate_rows(1)
        self.assertEqual(header, [name for name, _ in poc.COLUMNS])
        self.assertTrue(all(len(row) == len(header) for row in rows))

    def test_make_data_writes_a_csv_file(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            target = poc.make_data(2, out_dir=Path(tmp))
            self.assertTrue(target.exists())
            self.assertEqual(target.name, "erp_gl_journal_lines_batch2.csv")


class ConfigTests(unittest.TestCase):
    def test_endpoint_scheme_and_slash_are_removed(self):
        self.assertEqual(config().endpoint_host, "vhcompat.objectstorage.example-region.oci.customer-oci.com")

    def test_prefix_gets_trailing_slash(self):
        self.assertEqual(config(OCI_PREFIX="erp").prefix, "erp/")

    def test_missing_settings_stop_with_a_message(self):
        values = dict(ENV)
        del values["OCI_BUCKET"]
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit):
                poc.load_config(Path(tmp) / "missing.env", environ=values)
        self.assertIn("OCI_BUCKET", out.getvalue())

    def test_defaults_apply(self):
        cfg = config()
        self.assertEqual((cfg.database, cfg.schema, cfg.warehouse), ("S3COMPAT_POC", "PUBLIC", "COMPUTE_WH"))


class SqlTests(unittest.TestCase):
    def setUp(self):
        self.cfg = config()

    def test_stage_url_ends_with_slash_and_has_no_port(self):
        sql = poc.stage_sql(self.cfg)
        self.assertIn("URL = 's3compat://demo-bucket/erp/'", sql)
        self.assertNotRegex(sql, r"ENDPOINT = '[^']*:\d+")

    def test_pattern_starts_with_wildcard(self):
        self.assertTrue(poc.FILE_PATTERN.startswith(".*"))
        self.assertIn(f"PATTERN = '{poc.FILE_PATTERN}'", poc.copy_sql(self.cfg))

    def test_pattern_matches_both_batches_and_ignores_others(self):
        regex = re.compile(poc.FILE_PATTERN)
        for batch in poc.BATCHES.values():
            self.assertTrue(regex.fullmatch(f"erp/{batch['file']}"))
        self.assertFalse(regex.fullmatch("erp/sample.csv"))

    def test_copy_never_forces_a_reload(self):
        self.assertNotIn("FORCE", poc.copy_sql(self.cfg).upper())

    def test_task_has_no_schedule_and_no_double_semicolon(self):
        sql = poc.task_sql(self.cfg)
        self.assertNotIn("SCHEDULE", sql.upper())
        self.assertNotIn(";;", sql)

    def test_every_statement_ends_with_one_semicolon(self):
        for statement in poc.deploy_statements(self.cfg) + poc.verify_sql(self.cfg) + poc.cleanup_statements(self.cfg):
            self.assertTrue(statement.rstrip().endswith(";"), statement[:40])
            self.assertFalse(statement.rstrip().endswith(";;"), statement[:40])

    def test_copy_history_uses_a_qualified_table_name(self):
        self.assertIn("TABLE_NAME => 'S3COMPAT_POC.PUBLIC.ERP_GL_JOURNAL_LINES'", poc.verify_sql(self.cfg)[2])

    def test_redaction_removes_credentials(self):
        text = poc.redact(self.cfg, poc.stage_sql(self.cfg))
        self.assertNotIn("AKIDEXAMPLE", text)
        self.assertNotIn("SECRETEXAMPLE", text)

    def test_dry_run_sends_nothing_and_redacts(self):
        out = io.StringIO()
        with redirect_stdout(out):
            result = poc.execute(self.cfg, poc.deploy_statements(self.cfg), False, "deployment")
        self.assertIsNone(result)
        self.assertIn("Nothing was sent to Snowflake", out.getvalue())
        self.assertNotIn("SECRETEXAMPLE", out.getvalue())


class FormatSampleTests(unittest.TestCase):
    def test_json_sample_is_valid_ndjson_with_at_least_100_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            _generate_json_only(Path(tmp))
            lines = (Path(tmp) / f"{poc.FORMAT_SAMPLE_STEM}.json").read_text().splitlines()
        self.assertGreaterEqual(len(lines), 100)
        first = json.loads(lines[0])
        self.assertEqual(list(first), [name for name, _ in poc.COLUMNS])
        self.assertIsInstance(first["JOURNAL_LINE_ID"], int)
        self.assertRegex(first["JOURNAL_DATE"], r"^\d{4}-\d{2}-\d{2}$")

    def test_format_sample_does_not_overlap_csv_batches_and_is_balanced(self):
        _, sample = poc.generate_rows(poc.FORMAT_SAMPLE)
        _, first = poc.generate_rows(1)
        _, second = poc.generate_rows(2)
        taken = {r[1] for r in first} | {r[1] for r in second}
        self.assertFalse({r[1] for r in sample} & taken)
        self.assertAlmostEqual(sum(float(r[12]) for r in sample), sum(float(r[13]) for r in sample), places=2)

    def test_csv_task_pattern_ignores_json_and_parquet_samples(self):
        regex = re.compile(poc.FILE_PATTERN)
        self.assertFalse(regex.fullmatch(f"erp/{poc.FORMAT_SAMPLE_STEM}.json"))
        self.assertFalse(regex.fullmatch(f"erp/{poc.FORMAT_SAMPLE_STEM}.parquet"))

    @unittest.skipUnless(HAS_PYARROW, "pyarrow not installed")
    def test_parquet_sample_has_typed_columns(self):
        import pyarrow.parquet as pq
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            _, parquet_path = poc.make_format_samples(Path(tmp))
            table = pq.read_table(parquet_path)
        self.assertGreaterEqual(table.num_rows, 100)
        self.assertEqual(table.column_names, [name for name, _ in poc.COLUMNS])
        self.assertEqual(str(table.schema.field("JOURNAL_DATE").type), "date32[day]")
        self.assertEqual(str(table.schema.field("ENTERED_DR").type), "decimal128(18, 2)")


class RepoHygieneTests(unittest.TestCase):
    def tracked_text_files(self):
        for path in REPO.rglob("*"):
            if path.is_file() and not ({".git", ".venv", "__pycache__"} & set(path.parts)) and path.suffix in {
                    ".py", ".md", ".sql", ".example", ".txt", ""}:
                yield path

    def test_gitignore_covers_secret_files(self):
        text = (REPO / ".gitignore").read_text()
        for pattern in (".env", "*.p8", "*.token"):
            self.assertIn(pattern, text)

    def test_no_em_dashes(self):
        for path in self.tracked_text_files():
            self.assertNotIn("\u2014", path.read_text(errors="ignore"), str(path))

    def test_no_private_key_material(self):
        block = re.compile(r"^-----BEGIN (ENCRYPTED )?PRIVATE KEY-----", re.MULTILINE)
        for path in self.tracked_text_files():
            self.assertIsNone(block.search(path.read_text(errors="ignore")), str(path))


if __name__ == "__main__":
    unittest.main()
