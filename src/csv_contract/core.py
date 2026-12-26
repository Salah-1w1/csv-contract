"""Streaming CSV validation against a small, explicit JSON contract format."""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, TextIO


SUPPORTED_TYPES = {"string", "integer", "number", "boolean", "date"}


def _reject_nonstandard_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant {value}")


class ContractError(ValueError):
    """The contract is malformed or uses unsupported settings."""


@dataclass(frozen=True)
class Issue:
    row: int
    column: str
    code: str
    message: str


@dataclass
class ValidationReport:
    file: str
    rows_checked: int = 0
    valid_rows: int = 0
    invalid_rows: int = 0
    errors: list[Issue] = field(default_factory=list)
    truncated: bool = False
    fatal_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["errors"] = [asdict(issue) for issue in self.errors]
        return result

    @property
    def ok(self) -> bool:
        return self.fatal_error is None and not self.errors and self.invalid_rows == 0


def load_contract(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as stream:
            contract = json.load(stream, parse_constant=_reject_nonstandard_constant)
    except (OSError, ValueError) as exc:
        raise ContractError(f"cannot read contract: {exc}") from exc
    if (
        not isinstance(contract, dict)
        or type(contract.get("version")) is not int
        or contract["version"] != 1
    ):
        raise ContractError("contract must be a JSON object with version: 1")
    fields = contract.get("fields")
    if not isinstance(fields, dict) or not fields:
        raise ContractError("contract fields must be a non-empty object")
    for name, spec in fields.items():
        if not isinstance(name, str) or not name:
            raise ContractError("field names must be non-empty strings")
        if not isinstance(spec, dict):
            raise ContractError(f"field {name!r} must have an object specification")
        kind = spec.get("type", "string")
        if not isinstance(kind, str) or kind not in SUPPORTED_TYPES:
            raise ContractError(f"field {name!r} has unsupported type {kind!r}")
        for flag in ("required", "nullable", "trim"):
            if flag in spec and not isinstance(spec[flag], bool):
                raise ContractError(f"field {name!r}: {flag} must be true or false")
        if "enum" in spec and (not isinstance(spec["enum"], list) or not spec["enum"]):
            raise ContractError(f"field {name!r}: enum must be a non-empty array")
        if "pattern" in spec:
            if not isinstance(spec["pattern"], str):
                raise ContractError(f"field {name!r}: pattern must be a string")
            try:
                re.compile(spec["pattern"])
            except re.error as exc:
                raise ContractError(f"field {name!r}: invalid pattern: {exc}") from exc
        for bound in ("min", "max"):
            if bound in spec and (isinstance(spec[bound], bool) or not isinstance(spec[bound], (int, float))):
                raise ContractError(f"field {name!r}: {bound} must be a number")
            if bound in spec and isinstance(spec[bound], float) and not math.isfinite(spec[bound]):
                raise ContractError(f"field {name!r}: {bound} must be finite")
            if bound in spec and kind in {"boolean", "date"}:
                raise ContractError(f"field {name!r}: {bound} is not supported for {kind} values")
        if "min" in spec and "max" in spec and spec["min"] > spec["max"]:
            raise ContractError(f"field {name!r}: min cannot be greater than max")
    return contract


def _coerce(value: str, kind: str) -> int | float | bool | date | str:
    if kind == "string":
        return value
    if kind == "integer":
        if not re.fullmatch(r"[+-]?\d+", value):
            raise ValueError("expected an integer")
        return int(value)
    if kind == "number":
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            raise ValueError("expected a finite number")
        return number
    if kind == "boolean":
        normalized = value.casefold()
        if normalized not in {"true", "false"}:
            raise ValueError("expected true or false")
        return normalized == "true"
    if kind == "date":
        return date.fromisoformat(value)
    raise ValueError(f"unsupported type {kind!r}")


def _validate_value(value: str, spec: dict[str, Any]) -> list[tuple[str, str]]:
    if spec.get("trim", True):
        value = value.strip()
    if value == "":
        if spec.get("nullable", True):
            return []
        return [("null", "empty value is not allowed")]
    kind = spec.get("type", "string")
    try:
        converted = _coerce(value, kind)
    except (ValueError, OverflowError) as exc:
        return [("type", str(exc))]
    problems: list[tuple[str, str]] = []
    if "enum" in spec and value not in spec["enum"]:
        problems.append(("enum", f"value must be one of {spec['enum']!r}"))
    if "pattern" in spec and re.fullmatch(spec["pattern"], value) is None:
        problems.append(("pattern", f"value does not match {spec['pattern']!r}"))
    if "min" in spec or "max" in spec:
        comparable = len(value) if kind == "string" else converted
        if "min" in spec and comparable < spec["min"]:
            problems.append(("min", f"value must be at least {spec['min']}"))
        if "max" in spec and comparable > spec["max"]:
            problems.append(("max", f"value must be at most {spec['max']}"))
    return problems


def validate_stream(
    stream: TextIO,
    *,
    filename: str,
    contract: dict[str, Any],
    max_errors: int = 100,
) -> ValidationReport:
    report = ValidationReport(file=filename)
    fields: dict[str, dict[str, Any]] = contract["fields"]
    try:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames
        if headers is None:
            report.fatal_error = "CSV is empty or has no header row"
            return report
        if len(headers) != len(set(headers)):
            report.fatal_error = "CSV header contains duplicate column names"
            return report
        missing = sorted(name for name, spec in fields.items() if spec.get("required", True) and name not in headers)
        if missing:
            report.fatal_error = "missing required columns: " + ", ".join(missing)
            return report

        for row in reader:
            report.rows_checked += 1
            row_number = report.rows_checked + 1
            row_issues: list[Issue] = []
            if None in row:
                row_issues.append(Issue(row_number, "<extra>", "extra", "row contains more values than the header"))
            for name, spec in fields.items():
                if name not in headers:
                    continue
                value = row.get(name)
                if value is None:
                    row_issues.append(Issue(row_number, name, "missing", "field is absent from this row"))
                    continue
                for code, message in _validate_value(value, spec):
                    row_issues.append(Issue(row_number, name, code, message))
            if row_issues:
                report.invalid_rows += 1
                room = max_errors - len(report.errors)
                report.errors.extend(row_issues[:room])
                if len(row_issues) > room or len(report.errors) >= max_errors:
                    report.truncated = True
                    break
            else:
                report.valid_rows += 1
    except (csv.Error, UnicodeError) as exc:
        report.fatal_error = f"cannot parse CSV: {exc}"
    return report


def validate_file(csv_path: Path, contract: dict[str, Any], max_errors: int = 100) -> ValidationReport:
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
            return validate_stream(stream, filename=str(csv_path), contract=contract, max_errors=max_errors)
    except (OSError, UnicodeError) as exc:
        return ValidationReport(file=str(csv_path), fatal_error=f"cannot read CSV: {exc}")

