"""Command-line interface for csv-contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import ContractError, load_contract, validate_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="csv-contract", description="Validate a CSV file against a JSON data contract.")
    parser.add_argument("csv_file", type=Path, help="CSV file to inspect")
    parser.add_argument("--schema", type=Path, required=True, help="Path to a version 1 JSON contract")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="report format (default: text)")
    parser.add_argument("--max-errors", type=int, default=100, help="maximum recorded field errors (default: 100)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_errors < 1:
        parser.error("--max-errors must be at least 1")
    try:
        contract = load_contract(args.schema)
    except ContractError as exc:
        print(f"contract error: {exc}", file=sys.stderr)
        return 2
    report = validate_file(args.csv_file, contract, args.max_errors)
    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"File: {report.file}")
        if report.fatal_error:
            print(f"ERROR: {report.fatal_error}")
        else:
            print(f"Rows checked: {report.rows_checked} ({report.valid_rows} valid, {report.invalid_rows} invalid)")
            for issue in report.errors:
                print(f"row {issue.row}, {issue.column}: [{issue.code}] {issue.message}")
            if report.truncated:
                print(f"Stopped after recording {args.max_errors} errors.")
            if report.ok:
                print("Contract check passed.")
    if report.fatal_error:
        return 2
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

