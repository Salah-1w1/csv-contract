import io
import json

import tempfile
import unittest
from pathlib import Path

from csv_contract.core import ContractError, load_contract, validate_file, validate_stream


def contract():
    return {
        "version": 1,
        "fields": {
            "id": {"type": "integer", "required": True, "nullable": False, "min": 1},
            "email": {"type": "string", "required": True, "nullable": False, "pattern": r"[^@]+@[^@]+\.[^@]+"},
            "active": {"type": "boolean", "required": True, "nullable": False},
        },
    }


class ContractValidationTests(unittest.TestCase):
    def test_accepts_valid_values(self):
        report = validate_stream(io.StringIO("id,email,active\n7,student@example.org,true\n"), filename="memory.csv", contract=contract())
        self.assertTrue(report.ok)
        self.assertEqual((report.rows_checked, report.valid_rows, report.invalid_rows), (1, 1, 0))

    def test_reports_multiple_field_errors_and_counts_invalid_row(self):
        report = validate_stream(io.StringIO("id,email,active\nzero,no,false-ish\n"), filename="memory.csv", contract=contract())
        self.assertFalse(report.ok)
        self.assertEqual(report.invalid_rows, 1)
        self.assertEqual({(issue.column, issue.code) for issue in report.errors}, {("id", "type"), ("email", "pattern"), ("active", "type")})

    def test_detects_missing_header_and_duplicate_header(self):
        missing = validate_stream(io.StringIO("id,email\n1,a@b.co\n"), filename="x", contract=contract())
        duplicate = validate_stream(io.StringIO("id,email,email,active\n1,a@b.co,a@b.co,true\n"), filename="x", contract=contract())
        self.assertIn("missing required columns", missing.fatal_error)
        self.assertIn("duplicate", duplicate.fatal_error)

    def test_detects_extra_values_and_caps_recorded_errors(self):
        report = validate_stream(io.StringIO("id,email,active\n0,bad,no,unexpected\n0,bad,no,unexpected\n"), filename="x", contract=contract(), max_errors=2)
        self.assertEqual(report.invalid_rows, 1)
        self.assertEqual(len(report.errors), 2)
        self.assertTrue(report.truncated)

    def test_accepts_utf8_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "input.csv"
            schema = Path(directory) / "schema.json"
            data.write_text("\ufeffid,email,active\n8,test@example.org,false\n", encoding="utf-8")
            schema.write_text(json.dumps(contract()), encoding="utf-8")
            report = validate_file(data, load_contract(schema))
        self.assertEqual(report.to_dict()["valid_rows"], 1)

    def test_rejects_invalid_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "schema.json"
            path.write_text('{"version": 1, "fields": {"x": {"type": "complex"}}}', encoding="utf-8")
            with self.assertRaises(ContractError):
                load_contract(path)

    def test_validate_file_missing_path_is_fatal(self):
        with tempfile.TemporaryDirectory() as directory:
            report = validate_file(Path(directory) / "absent.csv", contract())
        self.assertTrue(report.fatal_error.startswith("cannot read CSV:"))


if __name__ == "__main__":
    unittest.main()

