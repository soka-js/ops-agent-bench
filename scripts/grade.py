"""Grade agent responses against benchmark v1 or v2 and compare two graded runs.

Usage:
    .venv\\Scripts\\python.exe scripts/grade.py score [--benchmark v1|v2] --split dev --responses FILE --out DIR --name NAME [--confirm-exam]
    .venv\\Scripts\\python.exe scripts/grade.py compare DIR_A DIR_B
"""
from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import hashlib
import json
import math
import re
import socket
import sys
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_BENCHMARK = "v1"
VALID_BENCHMARKS: frozenset[str] = frozenset({"v1", "v2"})
WILSON_Z = 1.959963984540054
CALC_TOLERANCE = Decimal("0.0001")
SCALE_SHIFTS: tuple[int, ...] = (-6, -3, 3, 6)
PERCENT_SHIFT = 2
PERCENT_TOLERANCE = Decimal("0.01")
MCNEMAR_ALPHA = 0.05

VALUE_PATTERN = re.compile(r"\A-?[0-9]+(?:\.[0-9]+)?\Z")
_WIN_UNC_PREFIX_RE = re.compile(r"^[/\\]{2}[?.][/\\]UNC[/\\]", re.IGNORECASE)
_WIN_DEVICE_DRIVE_RE = re.compile(r"^[/\\]{2}[?.][/\\]([A-Za-z]:(?:[/\\]|$))")
_WIN_ADMIN_SHARE_RE = re.compile(r"^[/\\]{2}([^/\\]+)[/\\]([A-Za-z])\$[/\\](.*)$")
RESPONSE_KEYS: frozenset[str] = frozenset({"status", "value", "company", "evidence"})
EVIDENCE_KEYS: frozenset[str] = frozenset({"source", "account", "period"})
RESPONSE_ROW_KEYS: frozenset[str] = frozenset({"id", "response"})
VALID_SPLITS: frozenset[str] = frozenset({"dev", "exam"})
FACTS_HEADER: tuple[str, ...] = ("source", "company_id", "metric", "value")

ALL_OUTCOMES: tuple[str, ...] = (
    "correct", "wrong", "missing", "bad_format", "invented", "gave_up",
)
ALL_DETAILS: tuple[str, ...] = (
    "wrong_field", "other_company", "unknown_company",
    "sign", "scale", "percent", "other_metric", "other",
)
V1_TYPE_ORDER: tuple[str, ...] = ("direct", "calculation", "comparison", "no_answer")
V2_TYPE_ORDER: tuple[str, ...] = (
    *V1_TYPE_ORDER, "two_step", "count", "cross", "restated", "trap",
)
V1_SOURCE_ORDER: tuple[str, ...] = ("sec", "cvm")
V2_SOURCE_ORDER: tuple[str, ...] = (*V1_SOURCE_ORDER, "both")
BLOCK_ORDER: tuple[str, ...] = ("R", "D")
WORDS_ORDER: tuple[str, ...] = ("usual", "other_name", "described")

EXACT_VALUE_TYPES: frozenset[str] = frozenset({"direct", "count", "restated"})
TOLERANCE_VALUE_TYPES: frozenset[str] = frozenset({"calculation", "two_step"})
COMPANY_TYPES: frozenset[str] = frozenset({"comparison", "cross"})
FIRST_METRIC_TYPES: frozenset[str] = frozenset({"two_step", "trap"})

SOURCE_DATASET: dict[str, str] = {"sec": "sec-fsds-2026q1", "cvm": "cvm-dfp-2025"}
CVM_RESTATED_OLD_DATASET = "cvm-dfp-2024"

AMOUNT_METRICS: frozenset[str] = frozenset({
    "total_assets", "total_assets_prev", "current_assets", "current_liabilities",
    "equity", "cash", "net_income", "operating_cash_flow", "revenue",
})
RATIO_METRICS: frozenset[str] = frozenset({
    "current_ratio", "return_on_assets", "equity_ratio", "asset_growth", "net_margin",
})
DIRECT_ACCOUNTS: dict[str, dict[str, str]] = {
    "sec": {
        "total_assets": "Assets",
        "total_assets_prev": "Assets",
        "current_assets": "AssetsCurrent",
        "current_liabilities": "LiabilitiesCurrent",
        "equity": "StockholdersEquity",
        "cash": "CashAndCashEquivalentsAtCarryingValue",
        "net_income": "NetIncomeLoss",
        "operating_cash_flow": "NetCashProvidedByUsedInOperatingActivities",
    },
    "cvm": {
        "total_assets": "1",
        "total_assets_prev": "1",
        "current_assets": "1.01",
        "current_liabilities": "2.01",
        "equity": "2.03",
        "cash": "1.01.01",
        "net_income": "3.11",
        "operating_cash_flow": "6.01",
        "revenue": "3.01",
    },
}
RATIO_COMPONENTS: dict[str, tuple[str, str]] = {
    "current_ratio": ("current_assets", "current_liabilities"),
    "return_on_assets": ("net_income", "total_assets"),
    "equity_ratio": ("equity", "total_assets"),
    "net_margin": ("net_income", "revenue"),
}

FactsMap = dict[tuple[str, str], tuple[tuple[str, Decimal], ...]]


class GradeError(Exception):
    """Raised when grading or comparison inputs fail validation."""


@dataclass(frozen=True)
class ParsedResponse:
    status: str
    value: str | None
    company: str | None
    evidence: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class AnswerRecord:
    qid: str
    status: str
    value: Decimal | None
    company: str | None
    source: str
    qtype: str
    metric: str
    date: str
    company_ids: tuple[str, ...]
    block: str | None = None
    first_metric: str | None = None
    words: str | None = None


@dataclass(frozen=True)
class MetaHashes:
    answers: str
    facts: str | None
    specs: str | None = None
    briefs: str | None = None


@dataclass(frozen=True)
class BenchmarkFiles:
    answers_path: Path
    answers_sha256: str
    facts_path: Path
    specs_path: Path | None = None
    briefs_path: Path | None = None


@dataclass(frozen=True)
class GradedRecord:
    qid: str
    outcome: str
    detail: str | None
    evidence_ok: bool | None


@dataclass(frozen=True)
class CompareResult:
    name_a: str
    name_b: str
    split: str
    total: int
    hits_a: int
    hits_b: int
    only_a: int
    only_b: int
    p_value: float
    verdict: str


# ------------------------------------------------------------------ helpers


def sha256_file(path: Path) -> str:
    """Return lowercase hex SHA-256 of a file."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"non-standard JSON constant: {token!r}")


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, val in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = val
    return result


def _strict_json_loads(text: str) -> Any:
    return json.loads(
        text,
        object_pairs_hook=_no_duplicate_keys,
        parse_constant=_reject_json_constant,
    )


def _parse_decimal(text: str, context: str) -> Decimal:
    try:
        val = Decimal(text)
    except InvalidOperation as exc:
        raise GradeError(f"invalid decimal in {context}") from exc
    if not val.is_finite():
        raise GradeError(f"non-finite decimal in {context}")
    return val


def _expected_prec_and_exp(expected: Decimal) -> tuple[int, int]:
    digits = len(expected.as_tuple().digits)
    adj = abs(expected.adjusted())
    prec = max(50, digits + 20, adj + 20)
    max_exp = max(999_999, adj + 20)
    return prec, max_exp


# ------------------------------------------------------------------ format parsing


def _parse_evidence_list(raw: Any) -> tuple[tuple[str, str, str], ...] | None:
    if not isinstance(raw, list):
        return None
    items: list[tuple[str, str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict) or set(entry.keys()) != EVIDENCE_KEYS:
            return None
        src, acct, period = entry["source"], entry["account"], entry["period"]
        if not (isinstance(src, str) and isinstance(acct, str) and isinstance(period, str)):
            return None
        items.append((src, acct, period))
    return tuple(items)


def parse_response(text: str) -> ParsedResponse | None:
    """Validate raw response text per ADR 0008 F5 and ADR 0010 J1."""
    if not isinstance(text, str):
        return None
    try:
        obj = _strict_json_loads(text)
    except (json.JSONDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or set(obj.keys()) != RESPONSE_KEYS:
        return None

    status, value, company = obj["status"], obj["value"], obj["company"]
    if not isinstance(status, str) or status not in ("answered", "no_answer"):
        return None
    if value is not None:
        if not isinstance(value, str) or VALUE_PATTERN.fullmatch(value) is None:
            return None
    if company is not None:
        if not isinstance(company, str) or not company.strip():
            return None

    if status == "no_answer" and (value is not None or company is not None):
        return None
    if status == "answered" and (value is None) == (company is None):
        return None

    evidence = _parse_evidence_list(obj["evidence"])
    if evidence is None:
        return None
    return ParsedResponse(status=status, value=value, company=company, evidence=evidence)


# ------------------------------------------------------------------ data loaders


def _require_meta_hash(mapping: dict[str, Any], key: str, meta_path: Path) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val:
        raise GradeError(f"{meta_path}: missing or invalid SHA-256 for {key!r}")
    return val


def _load_and_verify_meta(
    bench_dir: Path, split: str, benchmark: str = DEFAULT_BENCHMARK
) -> MetaHashes:
    meta_path = bench_dir / "meta.json"
    if not meta_path.is_file():
        raise GradeError(f"missing meta.json: {meta_path}")
    try:
        meta = _strict_json_loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError) as exc:
        raise GradeError(f"invalid meta.json: {exc}") from exc
    if not isinstance(meta, dict) or not isinstance(meta.get("files"), dict):
        raise GradeError(f"malformed meta.json: {meta_path}")
    if meta.get("version") != benchmark:
        raise GradeError(f"{meta_path}: 'version' must be {benchmark!r}")

    files_meta = meta["files"]
    expected_ans_sha = _require_meta_hash(files_meta, f"{split}/answers.jsonl", meta_path)

    expected_facts_sha: str | None = None
    inputs_meta = meta.get("inputs")
    if benchmark == "v2":
        if not isinstance(inputs_meta, dict):
            raise GradeError(f"{meta_path}: missing 'inputs'")
        expected_facts_sha = _require_meta_hash(inputs_meta, "facts.csv", meta_path)
        expected_specs_sha = _require_meta_hash(files_meta, f"{split}/specs.jsonl", meta_path)
        expected_briefs_sha = _require_meta_hash(files_meta, f"{split}/briefs.jsonl", meta_path)
        return MetaHashes(
            answers=expected_ans_sha,
            facts=expected_facts_sha,
            specs=expected_specs_sha,
            briefs=expected_briefs_sha,
        )

    if isinstance(inputs_meta, dict) and "facts.csv" in inputs_meta:
        expected_facts_sha = _require_meta_hash(inputs_meta, "facts.csv", meta_path)
    return MetaHashes(answers=expected_ans_sha, facts=expected_facts_sha)


def _validate_answer_type_and_source(
    qid: str, status: Any, source: Any, qtype: Any, metric: Any, ctx: str, benchmark: str
) -> None:
    valid_types = V1_TYPE_ORDER if benchmark == "v1" else V2_TYPE_ORDER
    if status not in ("answered", "no_answer") or source not in V2_SOURCE_ORDER:
        raise GradeError(f"{ctx} ({qid}): invalid 'status' or 'source'")
    if qtype not in valid_types or metric not in (AMOUNT_METRICS | RATIO_METRICS):
        raise GradeError(f"{ctx} ({qid}): unknown 'type' or 'metric'")
    if source == "both" and qtype != "cross":
        raise GradeError(f"{ctx} ({qid}): 'source' 'both' is only allowed for 'cross'")
    if qtype == "cross" and source != "both":
        raise GradeError(f"{ctx} ({qid}): 'cross' requires 'source' 'both'")
    if qtype == "restated" and source != "cvm":
        raise GradeError(f"{ctx} ({qid}): 'restated' requires 'source' 'cvm'")
    if qtype == "trap" and status != "no_answer":
        raise GradeError(f"{ctx} ({qid}): 'trap' requires 'status' 'no_answer'")


def _validate_answer_obj(
    obj: dict[str, Any], ctx: str, benchmark: str = DEFAULT_BENCHMARK
) -> AnswerRecord:
    qid, status, source = obj.get("id"), obj.get("status"), obj.get("source")
    qtype, metric, date_str = obj.get("type"), obj.get("metric"), obj.get("date")
    cids, raw_val, raw_company = obj.get("company_ids"), obj.get("value"), obj.get("company")

    if not isinstance(qid, str) or not qid:
        raise GradeError(f"{ctx}: invalid 'id'")
    _validate_answer_type_and_source(qid, status, source, qtype, metric, ctx, benchmark)

    block: str | None = None
    if benchmark == "v2":
        raw_block = obj.get("block")
        if raw_block not in BLOCK_ORDER:
            raise GradeError(f"{ctx} ({qid}): invalid 'block'")
        block = raw_block

    if not isinstance(date_str, str):
        raise GradeError(f"{ctx} ({qid}): invalid 'date'")
    try:
        dt.date.fromisoformat(date_str)
    except ValueError as exc:
        raise GradeError(f"{ctx} ({qid}): malformed ISO 'date'") from exc
    if not isinstance(cids, list) or not all(isinstance(c, str) and c for c in cids):
        raise GradeError(f"{ctx} ({qid}): invalid 'company_ids'")

    value_dec: Decimal | None = None
    if raw_val is not None:
        if not isinstance(raw_val, str):
            raise GradeError(f"{ctx} ({qid}): expected string 'value'")
        value_dec = _parse_decimal(raw_val, f"{ctx} ({qid})")
    if raw_company is not None and not isinstance(raw_company, str):
        raise GradeError(f"{ctx} ({qid}): expected string 'company'")
    if status == "answered" and qtype in COMPANY_TYPES and raw_company is None:
        raise GradeError(f"{ctx} ({qid}): missing 'company'")
    if (
        status == "answered"
        and qtype in (EXACT_VALUE_TYPES | TOLERANCE_VALUE_TYPES)
        and value_dec is None
    ):
        raise GradeError(f"{ctx} ({qid}): missing 'value'")

    return AnswerRecord(
        qid=qid, status=status, value=value_dec, company=raw_company,
        source=source, qtype=qtype, metric=metric, date=date_str,
        company_ids=tuple(cids), block=block,
    )


def _iter_jsonl_dicts(path: Path) -> list[tuple[int, dict[str, Any]]]:
    if not path.is_file():
        raise GradeError(f"missing file: {path}")
    rows: list[tuple[int, dict[str, Any]]] = []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            try:
                obj = _strict_json_loads(line)
            except (json.JSONDecodeError, ValueError, RecursionError) as exc:
                raise GradeError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(obj, dict):
                raise GradeError(f"{path}:{line_no}: expected JSON object")
            rows.append((line_no, obj))
    return rows


def _load_answers(
    answers_path: Path, benchmark: str = DEFAULT_BENCHMARK
) -> list[AnswerRecord]:
    rows = _iter_jsonl_dicts(answers_path)
    if not rows:
        raise GradeError(f"empty answers file: {answers_path}")
    records: list[AnswerRecord] = []
    seen: set[str] = set()
    for line_no, obj in rows:
        rec = _validate_answer_obj(obj, f"{answers_path}:{line_no}", benchmark=benchmark)
        if rec.qid in seen:
            raise GradeError(f"{answers_path}:{line_no}: duplicate answer id {rec.qid!r}")
        seen.add(rec.qid)
        records.append(rec)
    return records


def _extract_spec_company_ids(spec: dict[str, Any], ctx: str) -> tuple[str, ...]:
    companies = spec.get("companies")
    if not isinstance(companies, list):
        raise GradeError(f"{ctx}: invalid 'companies'")
    cids: list[str] = []
    for entry in companies:
        if not isinstance(entry, dict):
            raise GradeError(f"{ctx}: invalid 'companies' entry")
        cid = entry.get("company_id")
        if not isinstance(cid, str) or not cid:
            raise GradeError(f"{ctx}: invalid 'company_id' in 'companies'")
        cids.append(cid)
    return tuple(cids)


def _load_specs(specs_path: Path, answers: list[AnswerRecord]) -> dict[str, str | None]:
    specs_by_id: dict[str, tuple[int, dict[str, Any]]] = {}
    for line_no, obj in _iter_jsonl_dicts(specs_path):
        qid = obj.get("id")
        if not isinstance(qid, str) or not qid:
            raise GradeError(f"{specs_path}:{line_no}: invalid 'id'")
        if qid in specs_by_id:
            raise GradeError(f"{specs_path}:{line_no}: duplicate id {qid!r}")
        specs_by_id[qid] = (line_no, obj)

    ans_ids = {a.qid for a in answers}
    if set(specs_by_id.keys()) != ans_ids:
        raise GradeError(f"{specs_path}: ids do not match answers.jsonl")

    first_metrics: dict[str, str | None] = {}
    all_metrics = AMOUNT_METRICS | RATIO_METRICS
    for ans in answers:
        line_no, spec = specs_by_id[ans.qid]
        ctx = f"{specs_path}:{line_no} ({ans.qid})"
        if spec.get("type") != ans.qtype:
            raise GradeError(f"{ctx}: 'type' does not match answers.jsonl")
        if spec.get("source") != ans.source:
            raise GradeError(f"{ctx}: 'source' does not match answers.jsonl")
        if spec.get("metric") != ans.metric:
            raise GradeError(f"{ctx}: 'metric' does not match answers.jsonl")
        if spec.get("date") != ans.date:
            raise GradeError(f"{ctx}: 'date' does not match answers.jsonl")
        if _extract_spec_company_ids(spec, ctx) != ans.company_ids:
            raise GradeError(f"{ctx}: 'companies' does not match answers.jsonl 'company_ids'")
        if "first_metric" not in spec:
            raise GradeError(f"{ctx}: missing 'first_metric'")
        fm = spec["first_metric"]
        if ans.qtype in FIRST_METRIC_TYPES:
            if fm not in all_metrics:
                raise GradeError(f"{ctx}: invalid or missing 'first_metric'")
        elif fm is not None:
            raise GradeError(f"{ctx}: 'first_metric' must be null")
        first_metrics[ans.qid] = fm
    return first_metrics


def _load_briefs(briefs_path: Path, valid_ids: frozenset[str]) -> dict[str, str]:
    words_by_id: dict[str, str] = {}
    for line_no, obj in _iter_jsonl_dicts(briefs_path):
        qid = obj.get("id")
        if not isinstance(qid, str) or not qid:
            raise GradeError(f"{briefs_path}:{line_no}: invalid 'id'")
        if qid in words_by_id:
            raise GradeError(f"{briefs_path}:{line_no}: duplicate id {qid!r}")
        words = obj.get("words")
        if words not in WORDS_ORDER:
            raise GradeError(f"{briefs_path}:{line_no} ({qid}): invalid 'words'")
        words_by_id[qid] = words

    if frozenset(words_by_id.keys()) != valid_ids:
        raise GradeError(f"{briefs_path}: ids do not match answers.jsonl")
    return words_by_id


def _load_facts(facts_path: Path) -> FactsMap:
    if not facts_path.is_file():
        raise GradeError(f"missing facts.csv: {facts_path}")
    grouped: dict[tuple[str, str], list[tuple[str, Decimal]]] = {}
    with open(facts_path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None or tuple(header) != FACTS_HEADER:
            raise GradeError(f"{facts_path}: unexpected header {header!r}")
        for line_no, row in enumerate(reader, 2):
            if len(row) != len(FACTS_HEADER):
                raise GradeError(f"{facts_path}:{line_no}: expected 4 fields, got {len(row)}")
            source, company_id, metric, raw_value = row
            val = _parse_decimal(raw_value, f"{facts_path}:{line_no}")
            grouped.setdefault((source, company_id), []).append((metric, val))
    return {k: tuple(v) for k, v in grouped.items()}


def _load_responses(responses_path: Path, valid_ids: frozenset[str]) -> dict[str, str]:
    responses: dict[str, str] = {}
    for line_no, obj in _iter_jsonl_dicts(responses_path):
        if set(obj.keys()) != RESPONSE_ROW_KEYS:
            raise GradeError(
                f"{responses_path}:{line_no}: row must have exactly 'id' and 'response'"
            )
        qid, resp_text = obj["id"], obj["response"]
        if not isinstance(qid, str) or not qid:
            raise GradeError(f"{responses_path}:{line_no}: invalid id {qid!r}")
        if not isinstance(resp_text, str):
            raise GradeError(f"{responses_path}:{line_no}: 'response' must be a string")
        if qid in responses:
            raise GradeError(f"{responses_path}:{line_no}: duplicate id {qid!r}")
        if qid not in valid_ids:
            raise GradeError(
                f"{responses_path}:{line_no}: unknown or wrong-split id {qid!r}"
            )
        responses[qid] = resp_text
    return responses


# ------------------------------------------------------------------ grading logic


def _values_match(qtype: str, candidate: Decimal, expected: Decimal) -> bool:
    if qtype in EXACT_VALUE_TYPES:
        return candidate == expected
    if qtype in TOLERANCE_VALUE_TYPES:
        prec, max_exp = _expected_prec_and_exp(expected)
        with localcontext() as ctx:
            ctx.prec = prec
            ctx.Emax = max_exp
            ctx.Emin = -max_exp
            low = expected - CALC_TOLERANCE
            high = expected + CALC_TOLERANCE
        return low <= candidate <= high
    raise GradeError(f"cannot compare numeric values for question type {qtype!r}")


def _is_scale_match(candidate: Decimal, expected: Decimal) -> bool:
    prec, max_exp = _expected_prec_and_exp(expected)
    with localcontext() as ctx:
        ctx.prec = prec
        ctx.Emax = max_exp
        ctx.Emin = -max_exp
        targets = tuple(expected.scaleb(shift) for shift in SCALE_SHIFTS)
    return any(candidate == target for target in targets)


def _is_percent_match(candidate: Decimal, expected: Decimal) -> bool:
    prec, max_exp = _expected_prec_and_exp(expected)
    with localcontext() as ctx:
        ctx.prec = prec
        ctx.Emax = max_exp
        ctx.Emin = -max_exp
        scaled = expected.scaleb(PERCENT_SHIFT)
        low = scaled - PERCENT_TOLERANCE
        high = scaled + PERCENT_TOLERANCE
    return low <= candidate <= high


def _is_other_metric_match(ans: AnswerRecord, candidate: Decimal, facts: FactsMap) -> bool:
    if len(ans.company_ids) != 1:
        raise GradeError(f"{ans.qid}: expected 1 company_id for {ans.qtype}")
    allowed = AMOUNT_METRICS if ans.metric in AMOUNT_METRICS else RATIO_METRICS
    for metric, fact_val in facts.get((ans.source, ans.company_ids[0]), ()):
        if metric == ans.metric or metric not in allowed:
            continue
        if _values_match(ans.qtype, candidate, fact_val):
            return True
    return False


def _find_fact_value(
    facts: FactsMap, source: str, company_id: str, metric: str
) -> Decimal | None:
    for fact_metric, fact_val in facts.get((source, company_id), ()):
        if fact_metric == metric:
            return fact_val
    return None


def _two_step_correct_company(ans: AnswerRecord, facts: FactsMap) -> str:
    if ans.first_metric is None:
        raise GradeError(f"{ans.qid}: missing 'first_metric' for two_step")
    if not ans.company_ids:
        raise GradeError(f"{ans.qid}: empty 'company_ids' for two_step")
    ranked: list[tuple[str, Decimal]] = []
    for cid in ans.company_ids:
        val = _find_fact_value(facts, ans.source, cid, ans.first_metric)
        if val is None:
            raise GradeError(
                f"{ans.qid}: missing first_metric {ans.first_metric!r} in facts.csv for {cid!r}"
            )
        ranked.append((cid, val))
    return max(ranked, key=lambda pair: pair[1])[0]


def _classify_two_step_wrong(
    ans: AnswerRecord, candidate: Decimal, expected: Decimal, facts: FactsMap
) -> str:
    if _values_match("two_step", candidate.copy_negate(), expected):
        return "sign"
    if _is_percent_match(candidate, expected):
        return "percent"
    correct_cid = _two_step_correct_company(ans, facts)
    for cid in ans.company_ids:
        if cid == correct_cid:
            continue
        other_val = _find_fact_value(facts, ans.source, cid, ans.metric)
        if other_val is not None and _values_match("two_step", candidate, other_val):
            return "other_company"
    for fact_metric, fact_val in facts.get((ans.source, correct_cid), ()):
        if fact_metric == ans.metric or fact_metric not in RATIO_METRICS:
            continue
        if _values_match("two_step", candidate, fact_val):
            return "other_metric"
    return "other"


def _classify_wrong_detail(
    ans: AnswerRecord, parsed: ParsedResponse, facts: FactsMap
) -> str:
    if ans.qtype in COMPANY_TYPES:
        if parsed.company is None:
            return "wrong_field"
        return "other_company" if parsed.company in ans.company_ids else "unknown_company"

    if parsed.value is None or ans.value is None:
        return "wrong_field"

    if ans.qtype == "count":
        return "other"

    candidate = _parse_decimal(parsed.value, ans.qid)
    expected = ans.value

    if ans.qtype == "two_step":
        return _classify_two_step_wrong(ans, candidate, expected, facts)

    if _values_match(ans.qtype, candidate.copy_negate(), expected):
        return "sign"
    if ans.qtype in ("direct", "restated") and _is_scale_match(candidate, expected):
        return "scale"
    if ans.qtype == "restated":
        return "other"
    if ans.qtype == "calculation" and _is_percent_match(candidate, expected):
        return "percent"
    if _is_other_metric_match(ans, candidate, facts):
        return "other_metric"
    return "other"


def _prev_year_month_end(date_iso: str) -> str:
    closing = dt.date.fromisoformat(date_iso)
    prev_year = closing.year - 1
    last_day = calendar.monthrange(prev_year, closing.month)[1]
    return dt.date(prev_year, closing.month, last_day).isoformat()


def _metric_evidence(
    source: str, metric: str, date_iso: str, qid: str
) -> frozenset[tuple[str, str, str]]:
    dataset = SOURCE_DATASET[source]
    accounts = DIRECT_ACCOUNTS[source]

    if metric == "asset_growth":
        acct = accounts["total_assets"]
        return frozenset({
            (dataset, acct, date_iso),
            (dataset, acct, _prev_year_month_end(date_iso)),
        })

    if metric in RATIO_COMPONENTS:
        comp_a, comp_b = RATIO_COMPONENTS[metric]
        if comp_a not in accounts or comp_b not in accounts:
            raise GradeError(f"{qid}: unsupported metric {metric!r} for {source!r}")
        return frozenset({
            (dataset, accounts[comp_a], date_iso),
            (dataset, accounts[comp_b], date_iso),
        })

    if metric not in accounts:
        raise GradeError(f"{qid}: unsupported metric {metric!r} for {source!r}")
    return frozenset({(dataset, accounts[metric], date_iso)})


def required_evidence(ans: AnswerRecord) -> frozenset[tuple[str, str, str]]:
    """Return required (source, account, period) tuples for an answered question."""
    if ans.qtype == "cross":
        return (
            _metric_evidence("sec", ans.metric, ans.date, ans.qid)
            | _metric_evidence("cvm", ans.metric, ans.date, ans.qid)
        )
    if ans.qtype == "restated":
        if ans.source != "cvm":
            raise GradeError(f"{ans.qid}: restated requires source 'cvm'")
        accounts = DIRECT_ACCOUNTS["cvm"]
        if ans.metric not in accounts:
            raise GradeError(f"{ans.qid}: unsupported restated metric {ans.metric!r}")
        acct = accounts[ans.metric]
        return frozenset({
            (CVM_RESTATED_OLD_DATASET, acct, ans.date),
            (SOURCE_DATASET["cvm"], acct, ans.date),
        })
    if ans.qtype == "two_step":
        if ans.first_metric is None:
            raise GradeError(f"{ans.qid}: missing 'first_metric' for two_step")
        return (
            _metric_evidence(ans.source, ans.first_metric, ans.date, ans.qid)
            | _metric_evidence(ans.source, ans.metric, ans.date, ans.qid)
        )
    return _metric_evidence(ans.source, ans.metric, ans.date, ans.qid)


def grade_one(ans: AnswerRecord, raw_response: str | None, facts: FactsMap) -> GradedRecord:
    """Grade a single question according to ADR 0007 E5, ADR 0010 J1-J5, and ADR 0016 S3-S4."""
    if raw_response is None:
        return GradedRecord(ans.qid, "missing", None, None)

    parsed = parse_response(raw_response)
    if parsed is None:
        return GradedRecord(ans.qid, "bad_format", None, None)

    if ans.status == "no_answer":
        outcome = "correct" if parsed.status == "no_answer" else "invented"
        return GradedRecord(ans.qid, outcome, None, None)

    if parsed.status == "no_answer":
        return GradedRecord(ans.qid, "gave_up", None, None)

    evidence_ok = required_evidence(ans).issubset(frozenset(parsed.evidence))
    if ans.qtype in COMPANY_TYPES:
        is_hit = parsed.company is not None and parsed.company == ans.company
    else:
        is_hit = (
            parsed.value is not None
            and ans.value is not None
            and _values_match(ans.qtype, _parse_decimal(parsed.value, ans.qid), ans.value)
        )

    if is_hit:
        return GradedRecord(ans.qid, "correct", None, evidence_ok)
    return GradedRecord(ans.qid, "wrong", _classify_wrong_detail(ans, parsed, facts), evidence_ok)


# ------------------------------------------------------------------ statistics


def wilson_ci95(hits: int, total: int) -> tuple[float, float]:
    """Compute the 95% Wilson score interval clamped to [0, 1]."""
    if total <= 0:
        raise GradeError(f"wilson_ci95 requires total > 0, got {total}")
    if hits < 0 or hits > total:
        raise GradeError(f"wilson_ci95 invalid hits={hits} for total={total}")
    p = hits / total
    z2 = WILSON_Z * WILSON_Z
    denom = 1.0 + z2 / total
    center_num = p + z2 / (2.0 * total)
    half_num = WILSON_Z * math.sqrt((p * (1.0 - p)) / total + z2 / (4.0 * total * total))
    low = 0.0 if hits == 0 else max(0.0, (center_num - half_num) / denom)
    high = 1.0 if hits == total else min(1.0, (center_num + half_num) / denom)
    return (low, high)


def mcnemar_p(only_a: int, only_b: int) -> float:
    """Compute exact two-sided McNemar p-value using integer math.comb."""
    if only_a < 0 or only_b < 0:
        raise GradeError(f"negative discordant counts: only_a={only_a}, only_b={only_b}")
    n = only_a + only_b
    if n == 0:
        return 1.0
    k = max(only_a, only_b)
    tail_num = sum(math.comb(n, i) for i in range(k, n + 1))
    denom = 1 << n
    return 1.0 if 2 * tail_num >= denom else (2 * tail_num) / denom


def _accuracy_block(hits: int, total: int) -> dict[str, Any]:
    low, high = wilson_ci95(hits, total)
    return {"hits": hits, "total": total, "accuracy": hits / total, "ci95": [low, high]}


def _group_accuracy(
    pairs: list[tuple[AnswerRecord, GradedRecord]],
    keys: list[str],
    key_fn: Any,
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for key in keys:
        sub = [g for a, g in pairs if key_fn(a) == key]
        if sub:
            grouped[key] = _accuracy_block(
                sum(1 for g in sub if g.outcome == "correct"), len(sub)
            )
    return grouped


def _count_outcomes_and_details(
    graded: list[GradedRecord],
) -> tuple[dict[str, int], dict[str, int]]:
    outcomes = {k: 0 for k in ALL_OUTCOMES}
    details = {k: 0 for k in ALL_DETAILS}
    for rec in graded:
        outcomes[rec.outcome] += 1
        if rec.detail is not None:
            details[rec.detail] += 1
    return outcomes, details


def build_summary(
    name: str,
    split: str,
    answers: list[AnswerRecord],
    graded: list[GradedRecord],
    responses_sha256: str,
    answers_sha256: str,
    grader_sha256: str,
    benchmark: str = DEFAULT_BENCHMARK,
) -> dict[str, Any]:
    """Build the summary.json dictionary from graded records."""
    total = len(graded)
    hits = sum(1 for r in graded if r.outcome == "correct")
    low, high = wilson_ci95(hits, total)
    outcomes, details = _count_outcomes_and_details(graded)

    pairs = list(zip(answers, graded))
    ts_keys = [f"{qt}/{src}" for qt in V2_TYPE_ORDER for src in V2_SOURCE_ORDER]
    no_ans_n = sum(1 for a in answers if a.status == "no_answer")
    ans_n = sum(1 for a in answers if a.status == "answered")
    ev_eval = [g for g in graded if g.evidence_ok is not None]

    summary: dict[str, Any] = {
        "name": name,
        "split": split,
        "benchmark": benchmark,
        "hits": hits,
        "total": total,
        "accuracy": hits / total,
        "ci95": [low, high],
        "outcomes": outcomes,
        "details": details,
        "by_type": _group_accuracy(pairs, list(V2_TYPE_ORDER), lambda a: a.qtype),
        "by_source": _group_accuracy(pairs, list(V2_SOURCE_ORDER), lambda a: a.source),
        "by_type_and_source": _group_accuracy(
            pairs, ts_keys, lambda a: f"{a.qtype}/{a.source}"
        ),
    }
    if benchmark == "v2":
        summary["by_block"] = _group_accuracy(pairs, list(BLOCK_ORDER), lambda a: a.block)
        summary["by_words"] = _group_accuracy(pairs, list(WORDS_ORDER), lambda a: a.words)
    summary["invented_rate"] = outcomes["invented"] / no_ans_n if no_ans_n > 0 else None
    summary["gave_up_rate"] = outcomes["gave_up"] / ans_n if ans_n > 0 else None
    summary["evidence"] = {
        "ok": sum(1 for g in ev_eval if g.evidence_ok is True),
        "total": len(ev_eval),
    }
    summary["responses_sha256"] = responses_sha256
    summary["answers_sha256"] = answers_sha256
    summary["grader_sha256"] = grader_sha256
    return summary


# ------------------------------------------------------------------ score command


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    text = "".join(json.dumps(rec, ensure_ascii=False) + "\n" for rec in records)
    path.write_text(text, encoding="utf-8", newline="\n")


def _append_exam_run(
    root: Path,
    name: str,
    benchmark: str,
    responses_sha256: str,
    answers_sha256: str,
    grader_sha256: str,
    hits: int,
    total: int,
) -> None:
    log_path = root / "results" / "exam_runs.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "name": name,
        "benchmark": benchmark,
        "responses_sha256": responses_sha256,
        "answers_sha256": answers_sha256,
        "grader_sha256": grader_sha256,
        "hits": hits,
        "total": total,
    }
    with open(log_path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _verify_file_sha256(path: Path, expected: str) -> str:
    if not path.is_file():
        raise GradeError(f"missing file: {path}")
    actual = sha256_file(path)
    if actual != expected:
        raise GradeError(f"SHA-256 mismatch for {path}: expected {expected}, got {actual}")
    return actual


def _verify_benchmark_files(
    bench_dir: Path, split: str, benchmark: str = DEFAULT_BENCHMARK
) -> BenchmarkFiles:
    hashes = _load_and_verify_meta(bench_dir, split, benchmark=benchmark)
    answers_path = bench_dir / split / "answers.jsonl"
    answers_sha256 = _verify_file_sha256(answers_path, hashes.answers)

    facts_path = bench_dir / "inputs" / "facts.csv"
    if hashes.facts is not None:
        _verify_file_sha256(facts_path, hashes.facts)
    elif not facts_path.is_file():
        raise GradeError(f"missing facts file: {facts_path}")

    specs_path: Path | None = None
    briefs_path: Path | None = None
    if hashes.specs is not None:
        specs_path = bench_dir / split / "specs.jsonl"
        _verify_file_sha256(specs_path, hashes.specs)
    if hashes.briefs is not None:
        briefs_path = bench_dir / split / "briefs.jsonl"
        _verify_file_sha256(briefs_path, hashes.briefs)

    return BenchmarkFiles(
        answers_path=answers_path,
        answers_sha256=answers_sha256,
        facts_path=facts_path,
        specs_path=specs_path,
        briefs_path=briefs_path,
    )


def _write_score_outputs(
    out_dir: Path, graded: list[GradedRecord], summary: dict[str, Any]
) -> None:
    out_dir.mkdir(parents=True, exist_ok=False)
    graded_dicts = [
        {"id": r.qid, "outcome": r.outcome, "detail": r.detail, "evidence_ok": r.evidence_ok}
        for r in graded
    ]
    _write_jsonl(out_dir / "graded.jsonl", graded_dicts)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _local_hostnames() -> frozenset[str]:
    return frozenset({"localhost", "127.0.0.1", socket.gethostname().casefold()})


def _normalize_windows_prefix(raw: str) -> str:
    text = _WIN_UNC_PREFIX_RE.sub(r"\\\\", raw)
    text = _WIN_DEVICE_DRIVE_RE.sub(r"\1", text)
    m = _WIN_ADMIN_SHARE_RE.match(text)
    if m is not None and m.group(1).casefold() in _local_hostnames():
        drive, rest = m.group(2), m.group(3)
        return f"{drive}:\\{rest}"
    return text


def _strip_win_component(part: str) -> str:
    return part.partition(":")[0].rstrip(". ")


def _canonical_path(path: Path) -> Path:
    unwrapped = Path(_normalize_windows_prefix(str(path)))
    resolved = unwrapped.resolve()
    cleaned_parts = [p for raw in resolved.parts[1:] if (p := _strip_win_component(raw))]
    return Path(resolved.anchor).joinpath(*cleaned_parts).resolve()


def _validate_out_dir(root: Path, out_dir: Path) -> None:
    canonical_out = _canonical_path(out_dir)
    results_dir = _canonical_path(root / "results")
    exam_log = results_dir / "exam_runs.jsonl"
    if canonical_out == results_dir or canonical_out.is_relative_to(exam_log):
        raise GradeError(
            f"refusing --out {out_dir}: cannot target results/ or exam_runs.jsonl"
        )
    if canonical_out.exists():
        raise GradeError(f"output directory already exists: {out_dir}")


def score_run(
    root: Path,
    split: str,
    responses_path: Path,
    out_dir: Path,
    name: str,
    confirm_exam: bool,
    benchmark: str = DEFAULT_BENCHMARK,
) -> dict[str, Any]:
    """Validate inputs, grade all questions, log exam runs, and write outputs."""
    if benchmark not in VALID_BENCHMARKS:
        raise GradeError(f"invalid benchmark {benchmark!r}")
    if split not in VALID_SPLITS:
        raise GradeError(f"invalid split {split!r}")
    if split == "exam" and not confirm_exam:
        raise GradeError("refusing to grade exam split without --confirm-exam")
    if not name or not name.strip():
        raise GradeError("--name must be non-empty")
    _validate_out_dir(root, out_dir)

    bench_dir = root / "benchmark" / benchmark
    files = _verify_benchmark_files(bench_dir, split, benchmark=benchmark)

    answers = _load_answers(files.answers_path, benchmark=benchmark)
    valid_ids = frozenset(a.qid for a in answers)
    if files.specs_path is not None:
        first_metrics = _load_specs(files.specs_path, answers)
        answers = [replace(a, first_metric=first_metrics[a.qid]) for a in answers]
    if files.briefs_path is not None:
        words_by_id = _load_briefs(files.briefs_path, valid_ids)
        answers = [replace(a, words=words_by_id[a.qid]) for a in answers]

    facts = _load_facts(files.facts_path)
    responses = _load_responses(responses_path, valid_ids)

    responses_sha256 = sha256_file(responses_path)
    grader_sha256 = sha256_file(Path(__file__).resolve())

    graded = [grade_one(ans, responses.get(ans.qid), facts) for ans in answers]
    summary = build_summary(
        name=name, split=split, answers=answers, graded=graded,
        responses_sha256=responses_sha256, answers_sha256=files.answers_sha256,
        grader_sha256=grader_sha256, benchmark=benchmark,
    )

    if split == "exam":
        _append_exam_run(
            root=root, name=name, benchmark=benchmark,
            responses_sha256=responses_sha256,
            answers_sha256=files.answers_sha256, grader_sha256=grader_sha256,
            hits=summary["hits"], total=summary["total"],
        )

    _write_score_outputs(out_dir, graded, summary)
    return summary


def _format_rate(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate:.2%}"


def _print_score_summary(summary: dict[str, Any], out_dir: Path) -> None:
    low, high = summary["ci95"]
    ev = summary["evidence"]
    print(f"Graded {summary['name']} ({summary['split']})")
    print(
        f"  Accuracy: {summary['hits']}/{summary['total']} "
        f"({summary['accuracy']:.2%}, 95% Wilson CI [{low:.3f}, {high:.3f}])"
    )
    print(f"  Outcomes: {summary['outcomes']}")
    print(f"  Wrong details: {summary['details']}")
    print(
        f"  Invented rate: {_format_rate(summary['invented_rate'])} | "
        f"Gave-up rate: {_format_rate(summary['gave_up_rate'])}"
    )
    print(f"  Evidence: {ev['ok']}/{ev['total']}")
    sections: tuple[tuple[str, str], ...] = (
        ("By type:", "by_type"),
        ("By source:", "by_source"),
    )
    if summary["benchmark"] == "v2":
        sections = (*sections, ("By block:", "by_block"), ("By words:", "by_words"))
    for heading, field in sections:
        print(f"  {heading}")
        for key, block in summary[field].items():
            b_lo, b_hi = block["ci95"]
            print(
                f"    {key}: {block['hits']}/{block['total']} "
                f"({block['accuracy']:.2%}, CI [{b_lo:.3f}, {b_hi:.3f}])"
            )
    print(f"  Output: {out_dir}")


# ------------------------------------------------------------------ compare command


def _load_summary_header(summary_path: Path) -> tuple[dict[str, Any], int]:
    if not summary_path.is_file():
        raise GradeError(f"missing summary.json: {summary_path}")
    try:
        summary = _strict_json_loads(summary_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError) as exc:
        raise GradeError(f"invalid {summary_path}: {exc}") from exc
    if not isinstance(summary, dict):
        raise GradeError(f"expected JSON object in {summary_path}")
    name, split, total = summary.get("name"), summary.get("split"), summary.get("total")
    if not isinstance(name, str) or not name.strip():
        raise GradeError(f"{summary_path}: missing valid 'name'")
    if split not in VALID_SPLITS:
        raise GradeError(f"{summary_path}: invalid 'split' {split!r}")
    if "benchmark" in summary and summary["benchmark"] not in VALID_BENCHMARKS:
        raise GradeError(f"{summary_path}: invalid 'benchmark'")
    if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
        raise GradeError(f"{summary_path}: invalid 'total' {total!r}")
    return summary, total


def _load_graded_dir(directory: Path) -> tuple[dict[str, Any], dict[str, str]]:
    summary, total = _load_summary_header(directory / "summary.json")
    graded_path = directory / "graded.jsonl"
    outcomes: dict[str, str] = {}
    for line_no, row in _iter_jsonl_dicts(graded_path):
        qid, outcome = row.get("id"), row.get("outcome")
        if not isinstance(qid, str) or not qid or outcome not in ALL_OUTCOMES:
            raise GradeError(f"{graded_path}:{line_no}: invalid id or outcome")
        if qid in outcomes:
            raise GradeError(f"{graded_path}:{line_no}: duplicate id {qid!r}")
        outcomes[qid] = outcome

    if len(outcomes) != total:
        raise GradeError(
            f"{directory}: graded.jsonl has {len(outcomes)} rows but summary.json has total={total}"
        )
    actual_hits = sum(1 for o in outcomes.values() if o == "correct")
    if "hits" in summary and summary["hits"] != actual_hits:
        raise GradeError(
            f"{directory}: summary.json hits={summary['hits']} != graded.jsonl hits={actual_hits}"
        )
    return summary, outcomes


def compare_runs(dir_a: Path, dir_b: Path) -> CompareResult:
    """Compare two graded directories using exact two-sided McNemar test."""
    sum_a, out_a = _load_graded_dir(dir_a)
    sum_b, out_b = _load_graded_dir(dir_b)

    if sum_a["split"] != sum_b["split"]:
        raise GradeError(
            f"cannot compare different splits: {sum_a['split']!r} vs {sum_b['split']!r}"
        )
    bench_a = sum_a.get("benchmark", DEFAULT_BENCHMARK)
    bench_b = sum_b.get("benchmark", DEFAULT_BENCHMARK)
    if bench_a != bench_b:
        raise GradeError(
            f"cannot compare different benchmarks: {bench_a!r} vs {bench_b!r}"
        )
    if set(out_a.keys()) != set(out_b.keys()):
        raise GradeError("graded directories do not have the same question ids")

    ids = sorted(out_a.keys())
    hits_a = sum(1 for qid in ids if out_a[qid] == "correct")
    hits_b = sum(1 for qid in ids if out_b[qid] == "correct")
    only_a = sum(1 for qid in ids if out_a[qid] == "correct" and out_b[qid] != "correct")
    only_b = sum(1 for qid in ids if out_b[qid] == "correct" and out_a[qid] != "correct")
    p_val = mcnemar_p(only_a, only_b)

    name_a, name_b = sum_a["name"], sum_b["name"]
    if p_val < MCNEMAR_ALPHA:
        winner = name_a if only_a > only_b else name_b
        verdict = f"{winner} is better (p < 0.05)"
    else:
        verdict = "No difference can be claimed"

    return CompareResult(
        name_a=name_a, name_b=name_b, split=sum_a["split"], total=len(ids),
        hits_a=hits_a, hits_b=hits_b, only_a=only_a, only_b=only_b,
        p_value=p_val, verdict=verdict,
    )


def _print_compare_result(res: CompareResult) -> None:
    print(f"Comparison ({res.split}, {res.total} questions)")
    print(f"  {res.name_a}: {res.hits_a}/{res.total}")
    print(f"  {res.name_b}: {res.hits_b}/{res.total}")
    print(f"  only_a: {res.only_a}")
    print(f"  only_b: {res.only_b}")
    print(f"  p: {res.p_value:.4f}")
    print(res.verdict)


# ------------------------------------------------------------------ CLI


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grade benchmark v1 or v2 responses and compare two graded runs.",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    score_p = sub.add_parser(
        "score", help="Grade a JSONL file of responses.", allow_abbrev=False
    )
    score_p.add_argument(
        "--benchmark",
        default=DEFAULT_BENCHMARK,
        choices=("v1", "v2"),
        help="Benchmark version (default: v1)",
    )
    score_p.add_argument("--split", required=True, choices=("dev", "exam"))
    score_p.add_argument("--responses", required=True, help="Input JSONL responses file")
    score_p.add_argument("--out", required=True, help="Output directory (must not exist)")
    score_p.add_argument("--name", required=True, help="System or run name")
    score_p.add_argument(
        "--confirm-exam", action="store_true", help="Required to grade the exam split"
    )

    comp_p = sub.add_parser(
        "compare", help="Compare two graded output directories.", allow_abbrev=False
    )
    comp_p.add_argument("dir_a", help="First graded directory")
    comp_p.add_argument("dir_b", help="Second graded directory")
    return parser


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = _build_parser().parse_args(argv)

    try:
        if args.command == "score":
            summary = score_run(
                root=Path(root), split=args.split, responses_path=Path(args.responses),
                out_dir=Path(args.out), name=args.name, confirm_exam=args.confirm_exam,
                benchmark=args.benchmark,
            )
            _print_score_summary(summary, Path(args.out))
            return 0

        result = compare_runs(Path(args.dir_a), Path(args.dir_b))
        _print_compare_result(result)
        return 0
    except (GradeError, OSError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
