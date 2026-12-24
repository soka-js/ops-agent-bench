"""Compare two calculation output directories per ADR 0008.

Usage:
    .venv\\Scripts\\python.exe scripts/compare.py DIR_A DIR_B
"""
from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

COMPANIES_HEADER = [
    "source",
    "company_id",
    "name",
    "closing_date",
    "missing_current_ratio",
    "missing_2022",
]
FACTS_HEADER = ["source", "company_id", "metric", "value"]

AMOUNT_METRICS: frozenset[str] = frozenset(
    {
        "total_assets",
        "total_assets_prev",
        "current_assets",
        "current_liabilities",
        "equity",
        "cash",
        "net_income",
        "operating_cash_flow",
        "revenue",
    }
)
RATIO_METRICS: frozenset[str] = frozenset(
    {
        "current_ratio",
        "return_on_assets",
        "equity_ratio",
        "asset_growth",
        "net_margin",
    }
)

RATIO_TOLERANCE = Decimal("1e-9")
MAX_EXAMPLES = 20


class CompareError(Exception):
    """Raised when an input file is missing or malformed."""


@dataclass(frozen=True)
class DiffReport:
    companies_count: int
    facts_count: int
    different_companies: int
    only_in_a: int
    only_in_b: int
    different_amounts: int
    different_ratios: int
    examples: tuple[str, ...]

    @property
    def is_match(self) -> bool:
        return (
            self.different_companies == 0
            and self.only_in_a == 0
            and self.only_in_b == 0
            and self.different_amounts == 0
            and self.different_ratios == 0
        )


def _require_file(path: Path) -> Path:
    if not path.is_file():
        raise CompareError(f"missing file: {path}")
    return path


def _parse_decimal(text: str, context: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise CompareError(f"invalid decimal {text!r} in {context}") from exc
    if not value.is_finite():
        raise CompareError(f"non-finite decimal {text!r} in {context}")
    return value


def _load_companies(path: Path) -> tuple[bytes, dict[tuple[str, str], tuple[str, ...]]]:
    _require_file(path)
    raw_bytes = path.read_bytes()
    rows: dict[tuple[str, str], tuple[str, ...]] = {}
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header != COMPANIES_HEADER:
            raise CompareError(f"{path}: unexpected header {header!r}")
        for line_no, row in enumerate(reader, 2):
            if len(row) != len(COMPANIES_HEADER):
                raise CompareError(f"{path}:{line_no}: expected 6 fields, got {len(row)}")
            key = (row[0], row[1])
            if key in rows:
                raise CompareError(f"{path}:{line_no}: duplicate company key {key!r}")
            rows[key] = tuple(row)
    return raw_bytes, rows


def _load_facts(path: Path) -> dict[tuple[str, str, str], str]:
    _require_file(path)
    rows: dict[tuple[str, str, str], str] = {}
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header != FACTS_HEADER:
            raise CompareError(f"{path}: unexpected header {header!r}")
        for line_no, row in enumerate(reader, 2):
            if len(row) != len(FACTS_HEADER):
                raise CompareError(f"{path}:{line_no}: expected 4 fields, got {len(row)}")
            source, company_id, metric, value = row
            if metric not in AMOUNT_METRICS and metric not in RATIO_METRICS:
                raise CompareError(f"{path}:{line_no}: unknown metric {metric!r}")
            _parse_decimal(value, f"{path}:{line_no}")
            key = (source, company_id, metric)
            if key in rows:
                raise CompareError(f"{path}:{line_no}: duplicate fact key {key!r}")
            rows[key] = value
    return rows


def _record_example(examples: list[str], message: str) -> None:
    if len(examples) < MAX_EXAMPLES:
        examples.append(message)


def _compare_companies(
    bytes_a: bytes,
    comp_a: dict[tuple[str, str], tuple[str, ...]],
    bytes_b: bytes,
    comp_b: dict[tuple[str, str], tuple[str, ...]],
    examples: list[str],
) -> int:
    different = 0
    for key in sorted(comp_a.keys() | comp_b.keys()):
        row_a, row_b = comp_a.get(key), comp_b.get(key)
        if row_a is None:
            different += 1
            _record_example(examples, f"company only in B: {key[0]} {key[1]}")
        elif row_b is None:
            different += 1
            _record_example(examples, f"company only in A: {key[0]} {key[1]}")
        elif row_a != row_b:
            different += 1
            _record_example(examples, f"company differs {key[0]} {key[1]}: A={row_a} B={row_b}")

    if different == 0 and bytes_a != bytes_b:
        different = 1
        _record_example(
            examples,
            "companies.csv bytes differ (row order, quoting, or line endings differ)",
        )
    return different


def _compare_facts(
    facts_a: dict[tuple[str, str, str], str],
    facts_b: dict[tuple[str, str, str], str],
    examples: list[str],
) -> tuple[int, int, int, int]:
    only_in_a = only_in_b = different_amounts = different_ratios = 0
    for key in sorted(facts_a.keys() | facts_b.keys()):
        val_a, val_b = facts_a.get(key), facts_b.get(key)
        source, company_id, metric = key
        if val_b is None:
            only_in_a += 1
            _record_example(examples, f"only in A: {source} {company_id} {metric}={val_a}")
            continue
        if val_a is None:
            only_in_b += 1
            _record_example(examples, f"only in B: {source} {company_id} {metric}={val_b}")
            continue

        dec_a, dec_b = Decimal(val_a), Decimal(val_b)
        if metric in AMOUNT_METRICS:
            if val_a != val_b or dec_a != dec_b:
                different_amounts += 1
                _record_example(
                    examples,
                    f"amount differs {source} {company_id} {metric}: A={val_a} B={val_b}",
                )
        else:
            delta = abs(dec_a - dec_b)
            if delta > RATIO_TOLERANCE:
                different_ratios += 1
                _record_example(
                    examples,
                    f"ratio differs {source} {company_id} {metric}: A={val_a} B={val_b} diff={delta}",
                )
    return only_in_a, only_in_b, different_amounts, different_ratios


def compare_dirs(dir_a: Path, dir_b: Path) -> DiffReport:
    """Compare companies.csv and facts.csv between dir_a and dir_b."""
    bytes_a, comp_a = _load_companies(dir_a / "companies.csv")
    bytes_b, comp_b = _load_companies(dir_b / "companies.csv")
    facts_a = _load_facts(dir_a / "facts.csv")
    facts_b = _load_facts(dir_b / "facts.csv")

    examples: list[str] = []
    different_companies = _compare_companies(bytes_a, comp_a, bytes_b, comp_b, examples)
    only_in_a, only_in_b, different_amounts, different_ratios = _compare_facts(
        facts_a, facts_b, examples
    )

    return DiffReport(
        companies_count=len(comp_a),
        facts_count=len(facts_a),
        different_companies=different_companies,
        only_in_a=only_in_a,
        only_in_b=only_in_b,
        different_amounts=different_amounts,
        different_ratios=different_ratios,
        examples=tuple(examples),
    )


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Compare two calculation output directories per ADR 0008."
    )
    parser.add_argument("dir_a", help="First calculation output directory")
    parser.add_argument("dir_b", help="Second calculation output directory")
    args = parser.parse_args(argv)

    try:
        report = compare_dirs(Path(args.dir_a), Path(args.dir_b))
    except (CompareError, OSError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1

    if report.is_match:
        print(f"MATCH  {report.companies_count} companies, {report.facts_count} facts")
        return 0

    print("DIFF")
    print(f"  different companies: {report.different_companies}")
    print(f"  facts only in A: {report.only_in_a}")
    print(f"  facts only in B: {report.only_in_b}")
    print(f"  different amounts: {report.different_amounts}")
    print(f"  ratios differing by > 1e-9: {report.different_ratios}")
    print(f"Examples (up to {MAX_EXAMPLES}):")
    for item in report.examples:
        print(f"  - {item}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
