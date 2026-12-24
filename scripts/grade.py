"""Grade agent responses against benchmark v1 and compare two graded runs.

Usage:
    .venv\\Scripts\\python.exe scripts/grade.py score --split dev --responses FILE --out DIR --name NAME [--confirm-exam]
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
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

BENCHMARK_VERSION = "v1"
WILSON_Z = 1.959963984540054
CALC_TOLERANCE = Decimal("0.0001")
SCALE_SHIFTS: tuple[int, ...] = (-6, -3, 3, 6)
PERCENT_SHIFT = 2
PERCENT_TOLERANCE = Decimal("0.01")
MCNEMAR_ALPHA = 0.05

VALUE_PATTERN = re.compile(r"\A-?[0-9]+(?:\.[0-9]+)?\Z")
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
TYPE_ORDER: tuple[str, ...] = ("direct", "calculation", "comparison", "no_answer")
SOURCE_ORDER: tuple[str, ...] = ("sec", "cvm")
SOURCE_DATASET: dict[str, str] = {"sec": "sec-fsds-2026q1", "cvm": "cvm-dfp-2025"}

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
        raise GradeError(f"invalid decimal {text!r} in {context}") from exc
    if not val.is_finite():
        raise GradeError(f"non-finite decimal {text!r} in {context}")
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


def _load_and_verify_meta(bench_dir: Path, split: str) -> tuple[str, str | None]:
    meta_path = bench_dir / "meta.json"
    if not meta_path.is_file():
        raise GradeError(f"missing meta.json: {meta_path}")
    try:
        meta = _strict_json_loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError) as exc:
        raise GradeError(f"invalid meta.json: {exc}") from exc
    if not isinstance(meta, dict) or not isinstance(meta.get("files"), dict):
        raise GradeError(f"malformed meta.json: {meta_path}")

    ans_rel = f"{split}/answers.jsonl"
    expected_ans_sha = meta["files"].get(ans_rel)
    if not isinstance(expected_ans_sha, str) or not expected_ans_sha:
        raise GradeError(f"meta.json missing SHA-256 for {ans_rel}")

    expected_facts_sha: str | None = None
    inputs_meta = meta.get("inputs")
    if isinstance(inputs_meta, dict) and "facts.csv" in inputs_meta:
        val = inputs_meta["facts.csv"]
        if not isinstance(val, str) or not val:
            raise GradeError("meta.json has invalid inputs['facts.csv']")
        expected_facts_sha = val
    return expected_ans_sha, expected_facts_sha


def _validate_answer_obj(obj: dict[str, Any], ctx: str) -> AnswerRecord:
    qid, status, source = obj.get("id"), obj.get("status"), obj.get("source")
    qtype, metric, date_str = obj.get("type"), obj.get("metric"), obj.get("date")
    cids, raw_val, raw_company = obj.get("company_ids"), obj.get("value"), obj.get("company")

    if not isinstance(qid, str) or not qid:
        raise GradeError(f"{ctx}: invalid id")
    if status not in ("answered", "no_answer") or source not in SOURCE_DATASET:
        raise GradeError(f"{ctx}: invalid status or source")
    if qtype not in TYPE_ORDER or metric not in (AMOUNT_METRICS | RATIO_METRICS):
        raise GradeError(f"{ctx}: unknown type or metric")
    if not isinstance(date_str, str):
        raise GradeError(f"{ctx}: invalid date {date_str!r}")
    try:
        dt.date.fromisoformat(date_str)
    except ValueError as exc:
        raise GradeError(f"{ctx}: malformed ISO date {date_str!r}") from exc
    if not isinstance(cids, list) or not all(isinstance(c, str) and c for c in cids):
        raise GradeError(f"{ctx}: invalid company_ids")

    value_dec: Decimal | None = None
    if raw_val is not None:
        if not isinstance(raw_val, str):
            raise GradeError(f"{ctx}: expected string value")
        value_dec = _parse_decimal(raw_val, ctx)
    if raw_company is not None and not isinstance(raw_company, str):
        raise GradeError(f"{ctx}: expected string company")
    if status == "answered" and qtype == "comparison" and raw_company is None:
        raise GradeError(f"{ctx}: comparison answer missing company")
    if status == "answered" and qtype in ("direct", "calculation") and value_dec is None:
        raise GradeError(f"{ctx}: {qtype} answer missing value")

    return AnswerRecord(
        qid=qid, status=status, value=value_dec, company=raw_company,
        source=source, qtype=qtype, metric=metric, date=date_str, company_ids=tuple(cids),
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


def _load_answers(answers_path: Path) -> list[AnswerRecord]:
    rows = _iter_jsonl_dicts(answers_path)
    if not rows:
        raise GradeError(f"empty answers file: {answers_path}")
    records: list[AnswerRecord] = []
    seen: set[str] = set()
    for line_no, obj in rows:
        rec = _validate_answer_obj(obj, f"{answers_path}:{line_no}")
        if rec.qid in seen:
            raise GradeError(f"{answers_path}:{line_no}: duplicate answer id {rec.qid!r}")
        seen.add(rec.qid)
        records.append(rec)
    return records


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
    if qtype == "direct":
        return candidate == expected
    if qtype == "calculation":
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


def _classify_wrong_detail(
    ans: AnswerRecord, parsed: ParsedResponse, facts: FactsMap
) -> str:
    if ans.qtype == "comparison":
        if parsed.company is None:
            return "wrong_field"
        return "other_company" if parsed.company in ans.company_ids else "unknown_company"

    if parsed.value is None or ans.value is None:
        return "wrong_field"

    candidate = _parse_decimal(parsed.value, ans.qid)
    expected = ans.value
    if _values_match(ans.qtype, candidate.copy_negate(), expected):
        return "sign"
    if ans.qtype == "direct" and _is_scale_match(candidate, expected):
        return "scale"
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


def required_evidence(ans: AnswerRecord) -> frozenset[tuple[str, str, str]]:
    """Return required (source, account, period) tuples for an answered question."""
    dataset = SOURCE_DATASET[ans.source]
    accounts = DIRECT_ACCOUNTS[ans.source]

    if ans.metric == "asset_growth":
        acct = accounts["total_assets"]
        return frozenset({
            (dataset, acct, ans.date),
            (dataset, acct, _prev_year_month_end(ans.date)),
        })

    if ans.metric in RATIO_COMPONENTS:
        comp_a, comp_b = RATIO_COMPONENTS[ans.metric]
        if comp_a not in accounts or comp_b not in accounts:
            raise GradeError(f"{ans.qid}: unsupported metric {ans.metric!r} for {ans.source!r}")
        return frozenset({
            (dataset, accounts[comp_a], ans.date),
            (dataset, accounts[comp_b], ans.date),
        })

    if ans.metric not in accounts:
        raise GradeError(f"{ans.qid}: unsupported metric {ans.metric!r} for {ans.source!r}")
    return frozenset({(dataset, accounts[ans.metric], ans.date)})


def grade_one(ans: AnswerRecord, raw_response: str | None, facts: FactsMap) -> GradedRecord:
    """Grade a single question according to ADR 0007 E5 and ADR 0010 J1-J5."""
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
    if ans.qtype == "comparison":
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
) -> dict[str, Any]:
    """Build the summary.json dictionary from graded records."""
    total = len(graded)
    hits = sum(1 for r in graded if r.outcome == "correct")
    low, high = wilson_ci95(hits, total)
    outcomes, details = _count_outcomes_and_details(graded)

    pairs = list(zip(answers, graded))
    ts_keys = [f"{qt}/{src}" for qt in TYPE_ORDER for src in SOURCE_ORDER]
    no_ans_n = sum(1 for a in answers if a.status == "no_answer")
    ans_n = sum(1 for a in answers if a.status == "answered")
    ev_eval = [g for g in graded if g.evidence_ok is not None]

    return {
        "name": name, "split": split, "hits": hits, "total": total,
        "accuracy": hits / total, "ci95": [low, high],
        "outcomes": outcomes, "details": details,
        "by_type": _group_accuracy(pairs, list(TYPE_ORDER), lambda a: a.qtype),
        "by_source": _group_accuracy(pairs, list(SOURCE_ORDER), lambda a: a.source),
        "by_type_and_source": _group_accuracy(
            pairs, ts_keys, lambda a: f"{a.qtype}/{a.source}"
        ),
        "invented_rate": outcomes["invented"] / no_ans_n if no_ans_n > 0 else None,
        "gave_up_rate": outcomes["gave_up"] / ans_n if ans_n > 0 else None,
        "evidence": {
            "ok": sum(1 for g in ev_eval if g.evidence_ok is True),
            "total": len(ev_eval),
        },
        "responses_sha256": responses_sha256,
        "answers_sha256": answers_sha256,
        "grader_sha256": grader_sha256,
    }


# ------------------------------------------------------------------ score command


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    text = "".join(json.dumps(rec, ensure_ascii=False) + "\n" for rec in records)
    path.write_text(text, encoding="utf-8", newline="\n")


def _append_exam_run(
    root: Path,
    name: str,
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


def _verify_benchmark_files(bench_dir: Path, split: str) -> tuple[Path, str, Path]:
    expected_ans_sha, expected_facts_sha = _load_and_verify_meta(bench_dir, split)
    answers_path = bench_dir / split / "answers.jsonl"
    answers_sha256 = _verify_file_sha256(answers_path, expected_ans_sha)

    facts_path = bench_dir / "inputs" / "facts.csv"
    if expected_facts_sha is not None:
        _verify_file_sha256(facts_path, expected_facts_sha)
    elif not facts_path.is_file():
        raise GradeError(f"missing facts file: {facts_path}")
    return answers_path, answers_sha256, facts_path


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


def score_run(
    root: Path,
    split: str,
    responses_path: Path,
    out_dir: Path,
    name: str,
    confirm_exam: bool,
) -> dict[str, Any]:
    """Validate inputs, grade all questions, log exam runs, and write outputs."""
    if split not in VALID_SPLITS:
        raise GradeError(f"invalid split {split!r}")
    if split == "exam" and not confirm_exam:
        raise GradeError("refusing to grade exam split without --confirm-exam")
    if not name or not name.strip():
        raise GradeError("--name must be non-empty")
    if out_dir.exists():
        raise GradeError(f"output directory already exists: {out_dir}")

    bench_dir = root / "benchmark" / BENCHMARK_VERSION
    answers_path, answers_sha256, facts_path = _verify_benchmark_files(bench_dir, split)

    answers = _load_answers(answers_path)
    facts = _load_facts(facts_path)
    responses = _load_responses(responses_path, frozenset(a.qid for a in answers))

    responses_sha256 = sha256_file(responses_path)
    grader_sha256 = sha256_file(Path(__file__).resolve())

    graded = [grade_one(ans, responses.get(ans.qid), facts) for ans in answers]
    summary = build_summary(
        name=name, split=split, answers=answers, graded=graded,
        responses_sha256=responses_sha256, answers_sha256=answers_sha256,
        grader_sha256=grader_sha256,
    )

    if split == "exam":
        _append_exam_run(
            root=root, name=name, responses_sha256=responses_sha256,
            answers_sha256=answers_sha256, grader_sha256=grader_sha256,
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
    for heading, field in (("By type:", "by_type"), ("By source:", "by_source")):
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
        description="Grade benchmark v1 responses and compare two graded runs.",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    score_p = sub.add_parser(
        "score", help="Grade a JSONL file of responses.", allow_abbrev=False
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
