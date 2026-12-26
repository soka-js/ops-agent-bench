"""Check v2 benchmark questions and independent reader outputs against specs.

Usage:
    .venv\\Scripts\\python.exe scripts/check_questions_v2.py text --specs FILE --questions FILE --briefs FILE --out FILE
    .venv\\Scripts\\python.exe scripts/check_questions_v2.py reading --specs FILE --readings FILE --out FILE
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FORBIDDEN_PHRASES: tuple[str, ...] = (
    "according to the 10-k filing of",
    "according to the consolidated 2025 annual statements",
    "according to their",
    "which of these five companies had the highest",
    "defined as",
    "divided by",
    "for the fiscal year ended",
    "in units, not thousands",
    "give a decimal rounded to 4 places",
    "give the exact amount in",
    "answer with the cik",
    "answer with the cnpj",
)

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
QUESTION_KEYS: frozenset[str] = frozenset({"id", "question"})
BRIEF_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "style",
        "style_text",
        "words",
        "words_text",
        "ask",
        "when",
        "companies",
    }
)
WORDS_GROUPS: frozenset[str] = frozenset({"usual", "other_name", "described"})

USUAL_NAMES: dict[str, tuple[str, ...]] = {
    "total_assets": ("total assets",),
    "total_assets_prev": ("total assets",),
    "current_assets": ("current assets",),
    "current_liabilities": ("current liabilities",),
    "equity": ("equity",),
    "cash": ("cash and cash equivalents",),
    "net_income": ("net income",),
    "revenue": ("revenue",),
    "operating_cash_flow": (
        "operating cash flow",
        "cash from operating activities",
        "cash flow from operating activities",
        "cash flows from operating activities",
        "cash provided by operating activities",
    ),
    "current_ratio": ("current ratio",),
    "return_on_assets": ("return on assets", "roa"),
    "equity_ratio": ("equity ratio",),
    "asset_growth": ("total assets", "asset growth"),
    "net_margin": ("net margin",),
}

OTHER_NAMES: dict[str, tuple[str, ...]] = {
    "total_assets": ("balance sheet total",),
    "total_assets_prev": ("balance sheet total",),
    "current_assets": ("short term assets",),
    "current_liabilities": ("short term liabilities",),
    "equity": ("net worth", "shareholders funds"),
    "cash": ("cash and equivalents",),
    "net_income": ("net profit", "net earnings", "net loss", "bottom line"),
    "revenue": ("net sales", "turnover"),
    "operating_cash_flow": (
        "cash flow from operations",
        "cash from operations",
    ),
    "current_ratio": (
        "working capital ratio",
        "current assets to current liabilities",
    ),
    "return_on_assets": (
        "net income to assets",
        "net income to total assets",
        "net profit to assets",
        "net profit to total assets",
    ),
    "equity_ratio": (
        "equity to assets",
        "equity to total assets",
        "net worth to assets",
        "net worth to total assets",
    ),
    "asset_growth": (
        "balance sheet growth",
        "balance sheet total growth",
        "growth in balance sheet total",
        "growth in the balance sheet total",
        "growth of the balance sheet total",
    ),
    "net_margin": ("net profit margin",),
}

DESCRIBED_TERMS: tuple[str, ...] = (
    "asset",
    "liability",
    "liabilities",
    "equity",
    "ratio",
    "margin",
    "income",
    "revenue",
    "balance sheet",
    "cash flow",
    "net worth",
    "liquidity",
    "solvency",
    "leverage",
    "roa",
)

FILING_TERMS: tuple[str, ...] = (
    "filing",
    "annual report",
    "annual statement",
    "financial statement",
    "10 k",
    "dfp",
)
READING_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "asks",
        "metric",
        "first_metric",
        "condition",
        "date",
        "companies",
        "doubt",
    }
)

READER_ASKS: frozenset[str] = frozenset(
    {
        "value",
        "highest",
        "lowest",
        "highest_then_value",
        "how_many",
        "change_between_filings",
        "total",
        "other",
    }
)
READER_METRICS: frozenset[str] = frozenset(
    {
        "total_assets",
        "current_assets",
        "noncurrent_assets",
        "total_liabilities",
        "current_liabilities",
        "equity",
        "cash",
        "net_income",
        "operating_income",
        "gross_profit",
        "revenue",
        "operating_cash_flow",
        "free_cash_flow",
        "current_ratio",
        "quick_ratio",
        "return_on_assets",
        "return_on_equity",
        "equity_ratio",
        "debt_to_equity",
        "asset_growth",
        "revenue_growth",
        "net_margin",
        "operating_margin",
        "other",
    }
)
READER_CONDITIONS: frozenset[str] = frozenset({"negative", "positive"})

TYPE_TO_ASKS: dict[str, str] = {
    "direct": "value",
    "calculation": "value",
    "no_answer": "value",
    "comparison": "highest",
    "cross": "highest",
    "two_step": "highest_then_value",
    "trap": "highest_then_value",
    "count": "how_many",
    "restated": "change_between_filings",
}

MIN_MASK_LENGTH = 25
MAX_MASK_LENGTH = 600
START_WORD_COUNT = 5
MIN_START_LIMIT = 2
START_DIVISOR = 30

ISO_DATE_EXACT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATE_TEXT_RE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
CIK_CNPJ_WORD_RE = re.compile(r"\b(?:cik|cnpj)\b")
NUMBER_RE = re.compile(r"\d+")
NON_ALNUM_RE = re.compile(r"[\W_]+")
STEP_NUMBER_RE = re.compile(r"(?<![\w.])[1-9][.)] ")


class CheckInputError(Exception):
    """Raised when input files or arguments are malformed or output already exists."""


@dataclass(frozen=True)
class SpecCompany:
    source: str
    company_id: str
    name: str


@dataclass(frozen=True)
class SpecRecord:
    id: str
    block: str
    qtype: str
    source: str
    metric: str
    first_metric: str | None
    condition: str | None
    date: str
    companies: tuple[SpecCompany, ...]


@dataclass(frozen=True)
class ReadingRecord:
    id: str
    asks: str
    metric: str
    first_metric: str | None
    condition: str | None
    date: str | None
    companies: tuple[str, ...]
    doubt: str | None


def normalize_text(text: str) -> str:
    """Casefold text and collapse repeated whitespace to single spaces."""
    return " ".join(text.casefold().split())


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


def _read_jsonl_objects(path: Path, label: str) -> list[tuple[int, dict[str, Any]]]:
    if not path.is_file():
        raise CheckInputError(f"missing {label} file: {path}")
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            raw_text = handle.read()
    except UnicodeDecodeError as exc:
        raise CheckInputError(f"{label} file is not valid UTF-8") from exc
    lines = _split_jsonl_lines(raw_text)
    if not lines:
        raise CheckInputError(f"empty {label} file")
    records: list[tuple[int, dict[str, Any]]] = []
    for line_no, line in enumerate(lines, 1):
        try:
            obj = json.loads(line, object_pairs_hook=_no_duplicate_keys)
        except (json.JSONDecodeError, ValueError, RecursionError) as exc:
            raise CheckInputError(f"{path}:{line_no}: invalid JSON") from exc
        if not isinstance(obj, dict):
            raise CheckInputError(f"{path}:{line_no}: expected JSON object")
        records.append((line_no, obj))
    return records


def _parse_iso_date(value: Any, context: str) -> dt.date:
    if not isinstance(value, str) or ISO_DATE_EXACT_RE.match(value) is None:
        raise CheckInputError(f"{context}: invalid ISO date")
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise CheckInputError(f"{context}: invalid calendar date") from exc


def load_specs(path: Path) -> dict[str, SpecRecord]:
    """Load and validate specs JSONL into an id-keyed mapping."""
    specs: dict[str, SpecRecord] = {}
    for line_no, obj in _read_jsonl_objects(path, "specs"):
        if set(obj) != SPEC_KEYS:
            raise CheckInputError(f"specs line {line_no}: unexpected keys")
        qid = obj["id"]
        if not isinstance(qid, str) or not qid.strip():
            raise CheckInputError(f"specs line {line_no}: invalid id")
        if qid in specs:
            raise CheckInputError(f"{path}:{line_no}: duplicate id")
        block = obj["block"]
        if block not in ("R", "D"):
            raise CheckInputError(f"specs line {line_no}: invalid block")
        qtype = obj["type"]
        if not isinstance(qtype, str) or qtype not in TYPE_TO_ASKS:
            raise CheckInputError(f"specs line {line_no}: invalid type")
        source = obj["source"]
        metric = obj["metric"]
        first_metric = obj["first_metric"]
        condition = obj["condition"]
        if not isinstance(source, str) or not isinstance(metric, str):
            raise CheckInputError(f"specs line {line_no}: invalid string field")
        if first_metric is not None and not isinstance(first_metric, str):
            raise CheckInputError(f"specs line {line_no}: invalid first_metric")
        if condition is not None and not isinstance(condition, str):
            raise CheckInputError(f"specs line {line_no}: invalid condition")
        _parse_iso_date(obj["date"], f"specs line {line_no}")
        companies_raw = obj["companies"]
        if not isinstance(companies_raw, list) or not companies_raw:
            raise CheckInputError(f"specs line {line_no}: invalid companies list")
        companies: list[SpecCompany] = []
        for comp in companies_raw:
            if not isinstance(comp, dict) or set(comp) != COMPANY_KEYS:
                raise CheckInputError(f"specs line {line_no}: invalid company object")
            if comp["source"] not in ("sec", "cvm"):
                raise CheckInputError(f"specs line {line_no}: invalid company source")
            if not isinstance(comp["company_id"], str) or not comp["company_id"].strip():
                raise CheckInputError(f"specs line {line_no}: invalid company_id")
            if not isinstance(comp["name"], str) or not comp["name"].strip():
                raise CheckInputError(f"specs line {line_no}: invalid company name")
            companies.append(
                SpecCompany(
                    source=comp["source"],
                    company_id=comp["company_id"],
                    name=comp["name"],
                )
            )
        specs[qid] = SpecRecord(
            id=qid,
            block=block,
            qtype=qtype,
            source=source,
            metric=metric,
            first_metric=first_metric,
            condition=condition,
            date=obj["date"],
            companies=tuple(companies),
        )
    return specs


def _verify_matching_ids(spec_ids: set[str], input_ids: set[str], label: str) -> None:
    missing = spec_ids - input_ids
    extra = input_ids - spec_ids
    if missing or extra:
        raise CheckInputError(
            f"{label} id mismatch: {len(missing)} missing, {len(extra)} extra"
        )


def load_questions(path: Path, spec_ids: set[str]) -> dict[str, str]:
    """Load and validate questions JSONL against expected spec ids."""
    questions: dict[str, str] = {}
    for line_no, obj in _read_jsonl_objects(path, "questions"):
        if set(obj) != QUESTION_KEYS:
            raise CheckInputError(f"questions line {line_no}: unexpected keys")
        qid = obj["id"]
        text = obj["question"]
        if not isinstance(qid, str) or not qid.strip():
            raise CheckInputError(f"questions line {line_no}: invalid id")
        if qid in questions:
            raise CheckInputError(f"{path}:{line_no}: duplicate id")
        if not isinstance(text, str) or not text.strip():
            raise CheckInputError(f"questions line {line_no}: empty or invalid question")
        questions[qid] = text
    _verify_matching_ids(spec_ids, set(questions), "questions")
    return questions


def load_briefs(path: Path, spec_ids: set[str]) -> dict[str, str]:
    """Load and validate briefs JSONL against expected spec ids and words groups."""
    briefs: dict[str, str] = {}
    for line_no, obj in _read_jsonl_objects(path, "briefs"):
        if set(obj) != BRIEF_KEYS:
            raise CheckInputError(f"briefs line {line_no}: unexpected keys")
        qid = obj["id"]
        if not isinstance(qid, str) or not qid.strip():
            raise CheckInputError(f"briefs line {line_no}: invalid id")
        if qid in briefs:
            raise CheckInputError(f"{path}:{line_no}: duplicate id")
        words = obj["words"]
        if not isinstance(words, str) or words not in WORDS_GROUPS:
            raise CheckInputError(f"briefs line {line_no}: invalid words value")
        briefs[qid] = words
    _verify_matching_ids(spec_ids, set(briefs), "briefs")
    return briefs


def load_readings(path: Path, spec_ids: set[str]) -> dict[str, ReadingRecord]:
    """Load and validate readings JSONL against expected spec ids and reader enums."""
    readings: dict[str, ReadingRecord] = {}
    for line_no, obj in _read_jsonl_objects(path, "readings"):
        if set(obj) != READING_KEYS:
            raise CheckInputError(f"readings line {line_no}: unexpected keys")
        qid = obj["id"]
        if not isinstance(qid, str) or not qid.strip():
            raise CheckInputError(f"readings line {line_no}: invalid id")
        if qid in readings:
            raise CheckInputError(f"{path}:{line_no}: duplicate id")
        asks = obj["asks"]
        if not isinstance(asks, str) or asks not in READER_ASKS:
            raise CheckInputError(f"readings line {line_no}: invalid asks value")
        metric = obj["metric"]
        if not isinstance(metric, str) or metric not in READER_METRICS:
            raise CheckInputError(f"readings line {line_no}: invalid metric value")
        first_metric = obj["first_metric"]
        if first_metric is not None and (
            not isinstance(first_metric, str) or first_metric not in READER_METRICS
        ):
            raise CheckInputError(f"readings line {line_no}: invalid first_metric value")
        condition = obj["condition"]
        if condition is not None and (
            not isinstance(condition, str) or condition not in READER_CONDITIONS
        ):
            raise CheckInputError(f"readings line {line_no}: invalid condition value")
        date = obj["date"]
        if date is not None and (not isinstance(date, str) or not date.strip()):
            raise CheckInputError(f"readings line {line_no}: invalid date value")
        companies_raw = obj["companies"]
        if not isinstance(companies_raw, list) or any(
            not isinstance(name, str) or not name.strip() for name in companies_raw
        ):
            raise CheckInputError(f"readings line {line_no}: invalid companies list")
        doubt = obj["doubt"]
        if doubt is not None and (not isinstance(doubt, str) or not doubt.strip()):
            raise CheckInputError(f"readings line {line_no}: invalid doubt value")
        readings[qid] = ReadingRecord(
            id=qid,
            asks=asks,
            metric=metric,
            first_metric=first_metric,
            condition=condition,
            date=date,
            companies=tuple(companies_raw),
            doubt=doubt,
        )
    _verify_matching_ids(spec_ids, set(readings), "readings")
    return readings


def _has_standalone_number(text: str, number: str) -> bool:
    return re.search(rf"(?<!\d){re.escape(number)}(?!\d)", text) is not None


def _appears_in_plain(plain_padded: str, name: str) -> bool:
    return f" {name} " in plain_padded or f" {name}s " in plain_padded


def _spec_figures(spec: SpecRecord) -> tuple[str, ...]:
    figures = (
        (spec.metric,)
        if spec.first_metric is None
        else (spec.metric, spec.first_metric)
    )
    for fig in figures:
        if fig not in USUAL_NAMES:
            raise CheckInputError("specs: unknown metric for text check")
    return figures


def _has_words_problem(
    figures: tuple[str, ...], words_group: str, plain_padded: str
) -> bool:
    if words_group == "usual":
        return any(
            not any(_appears_in_plain(plain_padded, name) for name in USUAL_NAMES[fig])
            for fig in figures
        )
    has_usual = any(
        _appears_in_plain(plain_padded, name)
        for fig in figures
        for name in USUAL_NAMES[fig]
    )
    if words_group == "other_name":
        return has_usual or any(
            not any(_appears_in_plain(plain_padded, name) for name in OTHER_NAMES[fig])
            for fig in figures
        )
    has_other = any(
        _appears_in_plain(plain_padded, name)
        for fig in figures
        for name in OTHER_NAMES[fig]
    )
    return (
        has_usual
        or has_other
        or any(_appears_in_plain(plain_padded, term) for term in DESCRIBED_TERMS)
    )


def _check_single_question_text(
    spec: SpecRecord, question: str, words_group: str
) -> tuple[set[str], str]:
    figures = _spec_figures(spec)
    norm_q = normalize_text(question)
    codes: set[str] = set()
    mask = norm_q

    names = sorted(
        (normalize_text(c.name) for c in spec.companies),
        key=len,
        reverse=True,
    )
    for name in names:
        if name not in mask:
            codes.add("name")
        mask = mask.replace(name, "#")

    cids = sorted(
        (normalize_text(c.company_id) for c in spec.companies),
        key=len,
        reverse=True,
    )
    for cid in cids:
        pat = re.compile(rf"(?<!\d){re.escape(cid)}(?!\d)")
        found = pat.search(mask) is not None
        if spec.block == "R" and not found:
            codes.add("company_id")
        if spec.block == "D" and found:
            codes.add("company_id")
        mask = pat.sub("#", mask)

    if spec.block == "D" and CIK_CNPJ_WORD_RE.search(mask) is not None:
        codes.add("company_id")

    parsed_date = dt.date.fromisoformat(spec.date)
    required_years = (
        (str(parsed_date.year), "2025")
        if spec.qtype == "restated"
        else (str(parsed_date.year),)
    )
    if any(not _has_standalone_number(mask, year) for year in required_years):
        codes.add("year")

    if not (parsed_date.month == 12 and parsed_date.day == 31):
        full_month = MONTH_NAMES[parsed_date.month - 1].casefold()
        abbr_month = full_month[:3]
        if re.search(rf"\b(?:{full_month}|{abbr_month})\b", mask) is None:
            codes.add("month")

    if any(phrase in norm_q for phrase in FORBIDDEN_PHRASES):
        codes.add("phrase")

    if ISO_DATE_TEXT_RE.search(norm_q) is not None:
        codes.add("iso_date")

    if len(mask) < MIN_MASK_LENGTH or len(mask) > MAX_MASK_LENGTH:
        codes.add("length")

    plain_padded = f" {NON_ALNUM_RE.sub(' ', mask)} "
    if _has_words_problem(figures, words_group, plain_padded):
        codes.add("words")
    if _appears_in_plain(plain_padded, "step") or STEP_NUMBER_RE.search(mask) is not None:
        codes.add("steps")
    if spec.qtype != "restated" and any(
        _appears_in_plain(plain_padded, term) for term in FILING_TERMS
    ):
        codes.add("filing")

    skeleton = NUMBER_RE.sub("0", mask)
    return codes, skeleton


def check_text_records(
    specs: dict[str, SpecRecord],
    questions: dict[str, str],
    briefs: dict[str, str],
) -> list[dict[str, Any]]:
    """Evaluate all text rules and return sorted problem records."""
    codes_by_id: dict[str, set[str]] = {}
    skeletons: dict[str, str] = {}
    prefixes: dict[str, tuple[str, ...]] = {}

    for qid, spec in specs.items():
        codes, skeleton = _check_single_question_text(spec, questions[qid], briefs[qid])
        codes_by_id[qid] = codes
        skeletons[qid] = skeleton
        prefixes[qid] = tuple(skeleton.split()[:START_WORD_COUNT])

    skeleton_counts = Counter(skeletons.values())
    prefix_counts = Counter(prefixes.values())
    start_limit = max(MIN_START_LIMIT, len(specs) // START_DIVISOR)

    for qid in specs:
        if skeleton_counts[skeletons[qid]] > 1:
            codes_by_id[qid].add("skeleton")
        if prefix_counts[prefixes[qid]] > start_limit:
            codes_by_id[qid].add("start")

    return [
        {"id": qid, "codes": sorted(codes)}
        for qid, codes in sorted(codes_by_id.items())
        if codes
    ]


def check_reading_records(
    specs: dict[str, SpecRecord], readings: dict[str, ReadingRecord]
) -> list[dict[str, Any]]:
    """Compare reader outputs against specs and return sorted problem records."""
    problems: list[dict[str, Any]] = []
    for qid, spec in sorted(specs.items()):
        reading = readings[qid]
        codes: set[str] = set()
        if reading.asks != TYPE_TO_ASKS[spec.qtype]:
            codes.add("asks")
        expected_metric = (
            "total_assets" if spec.metric == "total_assets_prev" else spec.metric
        )
        if reading.metric != expected_metric:
            codes.add("metric")
        if reading.first_metric != spec.first_metric:
            codes.add("first_metric")
        if reading.condition != spec.condition:
            codes.add("condition")
        if reading.date != spec.date:
            codes.add("date")
        spec_companies = sorted(normalize_text(c.name) for c in spec.companies)
        reading_companies = sorted(normalize_text(name) for name in reading.companies)
        if reading_companies != spec_companies:
            codes.add("companies")
        if reading.doubt is not None:
            codes.add("doubt")
        if codes:
            problems.append({"id": qid, "codes": sorted(codes)})
    return problems


def _write_jsonl_atomic(out_path: Path, records: list[dict[str, Any]]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".check_v2_tmp_",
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


def run_text(
    specs_path: Path, questions_path: Path, briefs_path: Path, out_path: Path
) -> tuple[int, list[dict[str, Any]]]:
    """Validate inputs, run text checks, and write problems atomically."""
    if out_path.exists():
        raise CheckInputError(f"output file already exists: {out_path}")
    specs = load_specs(specs_path)
    questions = load_questions(questions_path, set(specs))
    briefs = load_briefs(briefs_path, set(specs))
    problems = check_text_records(specs, questions, briefs)
    _write_jsonl_atomic(out_path, problems)
    return len(specs), problems


def run_reading(specs_path: Path, readings_path: Path, out_path: Path) -> tuple[int, list[dict[str, Any]]]:
    """Validate inputs, run reading checks, and write problems atomically."""
    if out_path.exists():
        raise CheckInputError(f"output file already exists: {out_path}")
    specs = load_specs(specs_path)
    readings = load_readings(readings_path, set(specs))
    problems = check_reading_records(specs, readings)
    _write_jsonl_atomic(out_path, problems)
    return len(specs), problems


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check v2 questions text or independent readings against specs."
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    p_text = sub.add_parser("text", help="Check question text against specs.")
    p_text.add_argument("--specs", required=True, help="Specs JSONL file")
    p_text.add_argument("--questions", required=True, help="Questions JSONL file")
    p_text.add_argument("--briefs", required=True, help="Briefs JSONL file")
    p_text.add_argument("--out", required=True, help="Output problems JSONL file (must not exist)")

    p_read = sub.add_parser("reading", help="Check reader JSONL against specs.")
    p_read.add_argument("--specs", required=True, help="Specs JSONL file")
    p_read.add_argument("--readings", required=True, help="Readings JSONL file")
    p_read.add_argument("--out", required=True, help="Output problems JSONL file (must not exist)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.mode == "text":
            total, problems = run_text(
                Path(args.specs),
                Path(args.questions),
                Path(args.briefs),
                Path(args.out),
            )
        else:
            total, problems = run_reading(Path(args.specs), Path(args.readings), Path(args.out))
    except (CheckInputError, OSError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 2

    if not problems:
        print(f"OK  checked {total}: 0 problems")
        return 0
    print(f"PROBLEMS  {len(problems)}/{total}")
    for rec in problems:
        print(f"  {rec['id']}: {', '.join(rec['codes'])}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
