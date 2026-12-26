# csv-contract

`csv-contract` is a small Python command-line tool for checking incoming CSV files against a version-controlled JSON contract. It streams rows, reports actionable row and column errors, and uses only the Python standard library at runtime.

## Problem

CSV files often arrive without an enforced schema. A renamed column or malformed value can quietly break a downstream import. This tool checks headers and values before the file enters the next stage of a data workflow.

## Features

- Validate required headers and each row in a streaming pass.
- Check `string`, `integer`, `number`, `boolean`, and ISO `date` values.
- Apply nullability, enumerations, full-match regular expressions, and minimum/maximum constraints.
- Detect duplicate headers and rows with extra values.
- Emit readable text or machine-readable JSON reports with stable exit codes.
- Cap diagnostic output for files with many errors.
- Accept UTF-8 files with or without a byte-order mark.

## Scope and alternatives

CSV validation is an established problem with mature tools. [qsv](https://github.com/dathere/qsv) includes CSV validation, schema inference, and a broader high-performance toolkit. The [Data Contract CLI](https://github.com/datacontract/datacontract-cli) supports the Open Data Contract Standard and many data sources. Focused validators such as [data-contract-checker](https://github.com/hieutran-tud/data-contract-checker) cover similar checks.

`csv-contract` is a deliberately small offline option for a single CSV and an explicit JSON contract: it has no runtime dependencies, streams rows, and caps stored diagnostics. It does not implement full JSON Schema, schema inference, Parquet, or remote data sources. Choose a broader tool when those features matter.

## Requirements and installation

- Python 3.10 or later.
- Runtime dependencies: none outside the Python standard library.
- Tests use Python's built-in `unittest` module.

From a clone:

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .
```

## Usage

The repository includes a contract and sample data:

```bash
csv-contract examples/students.csv --schema examples/schema.json
```

Print a JSON report for automation:

```bash
python -m csv_contract input.csv --schema schema.json --format json
```

Limit diagnostics:

```bash
csv-contract input.csv --schema schema.json --max-errors 25
```

Exit codes are `0` when the file passes, `1` when CSV content violates the contract, and `2` when the contract or input cannot be processed.

## Contract format

Each contract is a JSON object with `version: 1` and a non-empty `fields` object. Field names must match the CSV header exactly.

```json
{
  "version": 1,
  "fields": {
    "student_id": {
      "type": "integer",
      "required": true,
      "nullable": false,
      "min": 1
    },
    "status": {
      "type": "string",
      "enum": ["enrolled", "graduated"]
    }
  }
}
```

Supported types are `string`, `integer`, `number`, `boolean` (`true` or `false`), and `date` (ISO `YYYY-MM-DD`). `required` controls whether the header must exist and defaults to `true`. `nullable` controls whether an empty cell is accepted and defaults to `true`. Whitespace is trimmed by default; set `trim` to `false` to preserve it. `enum` restricts exact values. `pattern` uses Python regular-expression full matching. For strings, `min` and `max` constrain character count; for numeric types they constrain the converted numeric value. A missing optional column is skipped.

## Architecture

The CLI parses arguments and formats output. Contract loading validates the contract once, then the core reads the CSV with `csv.DictReader` and checks one row at a time. The report holds only counters and a capped list of issues, so memory use does not grow with file size. Reported row numbers count CSV records, with the header as row 1; embedded newlines inside a quoted field do not increment the record number.

## Tests and CI

```bash
python -m unittest discover -s tests -v
```

GitHub Actions runs the suite on Python 3.10, 3.12, and 3.14 for pushes and pull requests.

## Project structure

```text
src/csv_contract/  validator and CLI
tests/             unit and CLI tests
examples/          sample contract and CSV file
.github/workflows/ GitHub Actions CI
```

## Limitations and future work

The first version supports UTF-8 input and a single header row. It does not infer schemas, rewrite data, or implement the full JSON Schema standard. Future work could add configurable delimiters, schema comparison between files, and optional output formats.

## License and maintainer

Released under the MIT License. Project owner and maintainer: [Salah-1w1](https://github.com/Salah-1w1).

