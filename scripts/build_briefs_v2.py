"""Build deterministic writer briefs for benchmark v2 specifications.

Usage:
    .venv\\Scripts\\python.exe scripts/build_briefs_v2.py --specs FILE --out FILE
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from build_benchmark import BenchmarkError, load_seed, sha256_text

ROOT = Path(__file__).resolve().parents[1]

STYLES: tuple[tuple[str, str], ...] = (
    ("chat", "A short chat message to a coworker. Informal. Two sentences are fine."),
    ("email", "A polite request inside an email, with one sentence of context first."),
    ("voice", "A voice note turned into text: spoken, a little loose, still clear."),
    ("analyst", "Short and dry, as one analyst writes to another."),
    ("order", "An instruction, not a question."),
    ("reversed", "First the companies and the date, and the request at the end."),
    ("reporter", "A journalist who checks a fact before publishing."),
    ("form", "A line in a task list: a title and the details, in fragments."),
)

WORDS_GROUPS: tuple[tuple[str, str], ...] = (
    ("usual", "Use one of the usual names of the figure."),
    (
        "other_name",
        "Use none of the usual names of the figure. Use another name that finance people accept for exactly the same figure.",
    ),
    (
        "described",
        "Do not name the figure and do not use finance terms. Say in everyday words what it measures.",
    ),
)

METRIC_NAMES: dict[str, str] = {
    "total_assets": "total assets",
    "total_assets_prev": "total assets",
    "current_assets": "total current assets",
    "current_liabilities": "total current liabilities",
    "equity": "equity",
    "cash": "cash and cash equivalents on the balance sheet",
    "net_income": "net income of the year",
    "operating_cash_flow": "net cash from operating activities over the year",
    "revenue": "net revenue of the year",
    "current_ratio": "current ratio",
    "return_on_assets": "return on assets",
    "equity_ratio": "equity ratio",
    "asset_growth": "growth of total assets over the year",
    "net_margin": "net margin",
}

COUNT_ASKS: dict[str, str] = {
    "net_income": "How many of the companies lost money in the year, with negative net income.",
    "operating_cash_flow": "How many of the companies had negative net cash from operating activities in the year.",
    "asset_growth": "How many of the companies ended the year with fewer total assets than they started.",
}

MONTH_NAMES: tuple[str, ...] = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

SPEC_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "block",
        "type",
        "source",
        "metric",
        "first_metric",
        "condition",
        "date",
        "companies",
    }
)
COMPANY_KEYS: frozenset[str] = frozenset({"source", "company_id", "name"})
ID_LABELS: dict[str, str] = {"sec": "CIK", "cvm": "CNPJ"}
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class BriefError(Exception):
    """Raised when brief generation receives invalid input or cannot write output."""


@dataclass(frozen=True)
class SpecCompany:
    source: str
    company_id: str
    name: str


@dataclass(frozen=True)
class SpecItem:
    id: str
    block: str
    qtype: str
    source: str
    metric: str
    first_metric: str | None
    condition: str | None
    date: str
    companies: tuple[SpecCompany, ...]


def collapse_spaces(text: str) -> str:
    """Collapse repeated whitespace to single spaces and strip ends."""
    return " ".join(text.split())


def format_when(date_iso: str) -> str:
    """Format YYYY-MM-DD as '31 December 2025' without locale dependence."""
    if not isinstance(date_iso, str) or ISO_DATE_RE.match(date_iso) is None:
        raise BriefError("invalid ISO date format")
    try:
        parsed = dt.date.fromisoformat(date_iso)
    except ValueError as exc:
        raise BriefError("invalid calendar date") from exc
    return f"{parsed.day} {MONTH_NAMES[parsed.month - 1]} {parsed.year}"


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, val in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = val
    return result


def _split_jsonl_lines(raw_text: str) -> list[str]:
    if not raw_text:
        return []
    if raw_text.endswith("\n"):
        raw_text = raw_text[:-1]
    return [line[:-1] if line.endswith("\r") else line for line in raw_text.split("\n")]


def _parse_company(raw: Any, path: Path, line_no: int) -> SpecCompany:
    if not isinstance(raw, dict) or set(raw) != COMPANY_KEYS:
        raise BriefError(f"{path}:{line_no}: invalid company object")
    source = raw["source"]
    company_id = raw["company_id"]
    name = raw["name"]
    if not isinstance(source, str) or source not in ID_LABELS:
        raise BriefError(f"{path}:{line_no}: unknown company source")
    if not isinstance(company_id, str) or not company_id.strip():
        raise BriefError(f"{path}:{line_no}: invalid company_id")
    if not isinstance(name, str) or not name.strip():
        raise BriefError(f"{path}:{line_no}: empty company name")
    return SpecCompany(source=source, company_id=company_id, name=name)


def _parse_spec_line(line: str, path: Path, line_no: int) -> SpecItem:
    try:
        obj = json.loads(line, object_pairs_hook=_no_duplicate_keys)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise BriefError(f"{path}:{line_no}: invalid JSON") from exc
    if not isinstance(obj, dict) or set(obj) != SPEC_KEYS:
        raise BriefError(f"{path}:{line_no}: unexpected keys")
    qid = obj["id"]
    if not isinstance(qid, str) or not qid.strip():
        raise BriefError(f"{path}:{line_no}: invalid id")
    block = obj["block"]
    if block not in ("R", "D"):
        raise BriefError(f"{path}:{line_no}: invalid block")
    qtype = obj["type"]
    source = obj["source"]
    metric = obj["metric"]
    first_metric = obj["first_metric"]
    condition = obj["condition"]
    date = obj["date"]
    companies_raw = obj["companies"]
    if not isinstance(qtype, str) or not isinstance(source, str) or not isinstance(metric, str):
        raise BriefError(f"{path}:{line_no}: invalid string field")
    if first_metric is not None and not isinstance(first_metric, str):
        raise BriefError(f"{path}:{line_no}: invalid first_metric")
    if condition is not None and not isinstance(condition, str):
        raise BriefError(f"{path}:{line_no}: invalid condition")
    format_when(date)
    if not isinstance(companies_raw, list) or not companies_raw:
        raise BriefError(f"{path}:{line_no}: companies must be a non-empty list")
    companies = tuple(_parse_company(c, path, line_no) for c in companies_raw)
    return SpecItem(
        id=qid,
        block=block,
        qtype=qtype,
        source=source,
        metric=metric,
        first_metric=first_metric,
        condition=condition,
        date=date,
        companies=companies,
    )


def load_specs(path: Path) -> list[SpecItem]:
    """Load and validate a v2 specs JSONL file."""
    if not path.is_file():
        raise BriefError(f"missing specs file: {path}")
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            raw_text = handle.read()
    except UnicodeDecodeError as exc:
        raise BriefError(f"specs file is not valid UTF-8: {path}") from exc
    lines = _split_jsonl_lines(raw_text)
    if not lines:
        raise BriefError(f"empty specs file: {path}")
    items: list[SpecItem] = []
    seen_ids: set[str] = set()
    for line_no, line in enumerate(lines, 1):
        item = _parse_spec_line(line, path, line_no)
        if item.id in seen_ids:
            raise BriefError(f"{path}:{line_no}: duplicate id")
        seen_ids.add(item.id)
        items.append(item)
    return items


def assign_styles(ids: list[str], seed: str) -> dict[str, tuple[str, str]]:
    """Assign styles deterministically by SHA-256 of '{seed}:v2:style:{id}'."""
    ordered = sorted(ids, key=lambda qid: sha256_text(f"{seed}:v2:style:{qid}"))
    return {qid: STYLES[idx % len(STYLES)] for idx, qid in enumerate(ordered)}


def assign_words(specs: list[SpecItem], seed: str) -> dict[str, tuple[str, str]]:
    """Assign figure-naming groups by (block, type, SHA-256 of '{seed}:v2:words:{id}')."""
    ordered = sorted(
        specs,
        key=lambda spec: (
            spec.block,
            spec.qtype,
            sha256_text(f"{seed}:v2:words:{spec.id}"),
        ),
    )
    return {
        spec.id: WORDS_GROUPS[idx % len(WORDS_GROUPS)]
        for idx, spec in enumerate(ordered)
    }


def format_ask(spec: SpecItem) -> str:
    """Build the English ask description from a spec item."""
    if spec.metric not in METRIC_NAMES:
        raise BriefError(f"{spec.id}: unknown metric")
    name = METRIC_NAMES[spec.metric]
    if spec.qtype in ("direct", "calculation", "no_answer"):
        return f"The {name} of the company."
    if spec.qtype in ("comparison", "cross"):
        return f"Which of the companies has the highest {name}."
    if spec.qtype in ("two_step", "trap"):
        if spec.first_metric not in METRIC_NAMES:
            raise BriefError(f"{spec.id}: invalid first_metric")
        first_name = METRIC_NAMES[spec.first_metric]
        return (
            f"Two steps. First, find the company with the highest {first_name}. "
            f"Then, the {name} of that company."
        )
    if spec.qtype == "restated":
        return (
            f"By how much the {name} for 2024 changed "
            "between the 2024 filing and the 2025 filing."
        )
    if spec.qtype == "count":
        if spec.condition != "negative" or spec.metric not in COUNT_ASKS:
            raise BriefError(f"{spec.id}: unsupported count spec")
        return COUNT_ASKS[spec.metric]
    raise BriefError(f"{spec.id}: unknown spec type")


def format_companies(spec: SpecItem) -> list[str]:
    """Format company names, appending CIK/CNPJ only in Block R."""
    if spec.block == "R":
        return [
            f"{collapse_spaces(c.name)} ({ID_LABELS[c.source]} {c.company_id})"
            for c in spec.companies
        ]
    return [collapse_spaces(c.name) for c in spec.companies]


def _write_jsonl_atomic(out_path: Path, records: list[dict[str, Any]]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".briefs_v2_tmp_",
            dir=out_path.parent,
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            for rec in records:
                handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
        tmp_path.rename(out_path)
    except BaseException as exc:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError as cleanup_exc:
                exc.add_note(f"cleanup failed for {tmp_path}: {cleanup_exc}")
        raise


def build_briefs(root: Path, specs_path: Path, out_path: Path) -> int:
    """Generate one brief per spec in input order and write atomically to out_path."""
    if out_path.exists():
        raise BriefError(f"output file already exists: {out_path}")
    seed = load_seed(root / "data" / "manifest.json")
    specs = load_specs(specs_path)
    styles = assign_styles([s.id for s in specs], seed)
    words = assign_words(specs, seed)
    records = [
        {
            "id": spec.id,
            "style": styles[spec.id][0],
            "style_text": styles[spec.id][1],
            "words": words[spec.id][0],
            "words_text": words[spec.id][1],
            "ask": format_ask(spec),
            "when": format_when(spec.date),
            "companies": format_companies(spec),
        }
        for spec in specs
    ]
    _write_jsonl_atomic(out_path, records)
    return len(records)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(
        description="Build deterministic writer briefs from v2 benchmark specs."
    )
    parser.add_argument("--specs", required=True, help="Input specs JSONL file")
    parser.add_argument("--out", required=True, help="Output briefs JSONL file (must not exist)")
    args = parser.parse_args(argv)
    try:
        count = build_briefs(root, Path(args.specs), Path(args.out))
    except (BriefError, BenchmarkError, OSError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    print(f"OK  wrote {count} briefs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
