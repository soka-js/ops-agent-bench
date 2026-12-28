"""Rule-based non-AI baselines (floor and lexical) for ops-agent-bench (ADR 0012).

Usage:
    .venv\\Scripts\\python.exe scripts/baseline.py [--benchmark v1|v2] --system floor --split dev --store build/store.duckdb --out build/baseline/floor-dev.jsonl
    .venv\\Scripts\\python.exe scripts/baseline.py [--benchmark v1|v2] --system lexical --split dev --store build/store.duckdb --out build/baseline/lexical-dev.jsonl
    .venv\\Scripts\\python.exe scripts/baseline.py [--benchmark v1|v2] --system lexical --no-glossary --split dev --store build/store.duckdb --out build/baseline/lexical-no-glossary-dev.jsonl
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import tools  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = "v1"
VALID_BENCHMARKS: frozenset[str] = frozenset({"v1", "v2"})
VALID_SYSTEMS: frozenset[str] = frozenset({"floor", "lexical"})
VALID_SPLITS: frozenset[str] = frozenset({"dev", "exam"})
SEC_DATASET = "sec-fsds-2026q1"

CVM_INSTANT_STATEMENTS: frozenset[str] = frozenset({"BPA", "BPP"})
CVM_ANNUAL_STATEMENTS: frozenset[str] = frozenset({"DRE", "DFC_MD", "DFC_MI"})

SIMILARITY_THRESHOLD = 0.62
SCORE_BETA = 2.0

# Single-word English -> single-word Portuguese financial glossary (<= 60 entries).
EN_PT_GLOSSARY: dict[str, str] = {
    "activities": "atividades",
    "activity": "atividade",
    "amortization": "amortizacao",
    "asset": "ativo",
    "assets": "ativo",
    "capital": "capital",
    "cash": "caixa",
    "consolidated": "consolidado",
    "controlling": "controladores",
    "cost": "custo",
    "costs": "custos",
    "current": "circulante",
    "debt": "divida",
    "depreciation": "depreciacao",
    "dividend": "dividendo",
    "dividends": "dividendos",
    "equity": "patrimonio",
    "equivalent": "equivalente",
    "equivalents": "equivalentes",
    "expense": "despesa",
    "expenses": "despesas",
    "financial": "financeiro",
    "financing": "financiamento",
    "flow": "fluxo",
    "good": "bem",
    "goods": "bens",
    "gross": "bruto",
    "income": "lucro",
    "intangible": "intangivel",
    "interest": "juros",
    "inventories": "estoques",
    "inventory": "estoque",
    "investing": "investimento",
    "liabilities": "passivo",
    "liability": "passivo",
    "loan": "emprestimo",
    "loans": "emprestimos",
    "loss": "prejuizo",
    "minority": "minoritarios",
    "net": "liquido",
    "operating": "operacionais",
    "operation": "operacao",
    "operations": "operacoes",
    "parent": "controladora",
    "payable": "pagar",
    "period": "periodo",
    "profit": "lucro",
    "receivable": "receber",
    "reserve": "reserva",
    "reserves": "reservas",
    "revenue": "receita",
    "revenues": "receita",
    "sale": "venda",
    "sales": "venda",
    "service": "servico",
    "services": "servicos",
    "share": "acao",
    "shares": "acoes",
    "tax": "imposto",
    "taxes": "impostos",
}

STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "ao", "aos", "are", "as", "at", "both", "by", "com",
    "da", "das", "de", "do", "dos", "e", "em", "for", "from", "in", "is",
    "its", "na", "no", "of", "on", "or", "os", "ou", "para", "por", "that",
    "the", "their", "this", "to", "total", "was", "were", "what", "which",
    "with",
})

_CIK_RE = re.compile(r"\bCIK\s+(\d+)\b", re.IGNORECASE)
_CNPJ_RE = re.compile(r"\bCNPJ\s+(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_FILING_YEAR_RE = re.compile(r"\b(20\d{2})\s+annual\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[a-z]+")
_PAREN_RE = re.compile(r"\([^)]*\)")
_TRAILING_QUALIFIER_RE = re.compile(r",\s*both\b.*$", re.IGNORECASE)
_TRAILING_DATE_CLAUSE_RE = re.compile(
    r"\s+(?:for\s+the\s+fiscal\s+year\s+ended\s+\d{4}-\d{2}-\d{2}"
    r"|at\s+\d{4}-\d{2}-\d{2}|at\s+year\s+end|one\s+year\s+earlier)\s*$",
    re.IGNORECASE,
)
_WHAT_STARTER_RE = re.compile(r"\bwhat\s+(?:was|were|is|are)\s+(?:its|the)\s+", re.IGNORECASE)
_HIGHEST_STARTER_RE = re.compile(r"\bhighest\s+", re.IGNORECASE)


class BaselineError(Exception):
    """Raised when baseline CLI arguments, inputs, or outputs fail validation."""


@dataclass(frozen=True)
class QuantitySpec:
    phrase: str
    target_date: str
    duration: str  # "instant" or "annual"


@dataclass(frozen=True)
class ParsedQuestion:
    source: str
    company_ids: tuple[str, ...]
    filing_year: str | None
    consolidated: bool
    is_comparison: bool
    quantities: tuple[QuantitySpec, ...]
    subtract_one: bool


@dataclass(frozen=True)
class AccountMatch:
    account: str
    label: str
    score: float
    statement: str
    scope: str
    version: str


@dataclass(frozen=True)
class ValueResult:
    value: str
    evidence: tuple[tuple[str, str, str], ...]


# ------------------------------------------------------------------ Step 1 & 2: parsing


def _unique_ordered(items: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return tuple(out)


def extract_identifiers(question: str) -> tuple[str | None, tuple[str, ...]]:
    """Extract (source, company_ids) from CIK or CNPJ markers in the question."""
    ciks = _unique_ordered(_CIK_RE.findall(question))
    cnpjs = _unique_ordered(_CNPJ_RE.findall(question))
    if ciks and cnpjs:
        return None, ()
    if ciks:
        return "sec", ciks
    if cnpjs:
        return "cvm", cnpjs
    return None, ()


def extract_dates(question: str) -> tuple[str, ...]:
    """Extract ISO YYYY-MM-DD dates from the question in order of appearance."""
    return _unique_ordered(_ISO_DATE_RE.findall(question))


def _prev_year_month_end(date_iso: str) -> str:
    closing = dt.date.fromisoformat(date_iso)
    prev_year = closing.year - 1
    last_day = calendar.monthrange(prev_year, closing.month)[1]
    return dt.date(prev_year, closing.month, last_day).isoformat()


def _build_quantity_spec(raw_phrase: str, base_date: str, default_duration: str) -> QuantitySpec:
    lower = raw_phrase.lower()
    if "one year earlier" in lower:
        target_date = _prev_year_month_end(base_date)
        duration = "instant"
    elif "at year end" in lower:
        target_date = base_date
        duration = "instant"
    else:
        target_date = base_date
        duration = default_duration

    cleaned = _PAREN_RE.sub(" ", raw_phrase)
    cleaned = _TRAILING_DATE_CLAUSE_RE.sub("", cleaned).strip(" ,;?.")
    return QuantitySpec(phrase=cleaned, target_date=target_date, duration=duration)


def _extract_target_clause(question: str) -> str:
    main_clause = question.split("?", 1)[0]
    lower = main_clause.lower()
    defined_idx = lower.find("defined as ")
    if defined_idx != -1:
        body = main_clause[defined_idx + len("defined as ") :]
        return _TRAILING_QUALIFIER_RE.sub("", body).strip(" ,;?.")

    highest_match = _HIGHEST_STARTER_RE.search(main_clause)
    if highest_match is not None:
        return main_clause[highest_match.end() :].strip(" ,;?.")

    what_match = _WHAT_STARTER_RE.search(main_clause)
    if what_match is not None:
        return main_clause[what_match.end() :].strip(" ,;?.")

    return main_clause.strip(" ,;?.")


def parse_question(question: str) -> ParsedQuestion | None:
    """Parse identifiers, dates, operation, and requested quantity phrases."""
    source, company_ids = extract_identifiers(question)
    dates = extract_dates(question)
    if source is None or not company_ids or not dates:
        return None

    base_date = dates[0]
    main_clause = question.split("?", 1)[0]
    lower_main = main_clause.lower()
    is_comparison = "highest" in lower_main
    consolidated = "consolidated" in lower_main
    default_duration = "annual" if "fiscal year" in lower_main else "instant"

    filing_year_match = _FILING_YEAR_RE.search(main_clause)
    filing_year = filing_year_match.group(1) if filing_year_match is not None else None

    target_clause = _extract_target_clause(question)
    lower_target = target_clause.lower()

    subtract_one = False
    if "divided by" in lower_target:
        split_idx = lower_target.find("divided by")
        num_raw = target_clause[:split_idx].strip(" ,")
        den_raw = target_clause[split_idx + len("divided by") :].strip(" ,")
        minus_match = re.search(r",?\s*minus\s+(?:one|1)\b", den_raw, re.IGNORECASE)
        if minus_match is not None:
            subtract_one = True
            den_raw = den_raw[: minus_match.start()].strip(" ,")
        quantities = (
            _build_quantity_spec(num_raw, base_date, default_duration),
            _build_quantity_spec(den_raw, base_date, default_duration),
        )
    else:
        quantities = (_build_quantity_spec(target_clause, base_date, default_duration),)

    if any(not q.phrase for q in quantities):
        return None

    return ParsedQuestion(
        source=source,
        company_ids=company_ids,
        filing_year=filing_year,
        consolidated=consolidated,
        is_comparison=is_comparison,
        quantities=quantities,
        subtract_one=subtract_one,
    )


# ------------------------------------------------------------------ Step 3: lexical matching


def tokenize_words(text: str) -> tuple[str, ...]:
    """Split CamelCase, fold case/accents, extract alphabetic words, and drop stopwords."""
    folded = tools.normalize_text(tools.split_camel_case(text))
    words = [w for w in _WORD_RE.findall(folded) if w not in STOPWORDS]
    return _unique_ordered(words)


def prepare_query_words(phrase: str, source: str, use_glossary: bool) -> tuple[str, ...]:
    """Build normalized query word set, applying EN->PT glossary for CVM when enabled."""
    words = tokenize_words(phrase)
    if source == "cvm" and use_glossary:
        translated = [EN_PT_GLOSSARY.get(w, w) for w in words]
        return _unique_ordered(translated)
    return words


def score_account(
    query_words: tuple[str, ...],
    account_words: tuple[str, ...],
    word_idf: dict[str, float],
    default_idf: float,
) -> float:
    """Compute IDF-weighted F-beta similarity between query and account word sets."""
    if not query_words or not account_words:
        return 0.0
    q_set = frozenset(query_words)
    a_set = frozenset(account_words)
    overlap = q_set & a_set
    if not overlap:
        return 0.0

    def weight(word: str) -> float:
        return word_idf.get(word, default_idf)

    matched = sum(weight(w) for w in overlap)
    recall = matched / sum(weight(w) for w in q_set)
    precision = matched / sum(weight(w) for w in a_set)
    beta_sq = SCORE_BETA * SCORE_BETA
    return (1.0 + beta_sq) * precision * recall / (beta_sq * precision + recall)


def _account_key(source: str, acct: dict[str, str]) -> tuple[str, ...]:
    if source == "sec":
        return (acct["account"], acct["label"], acct["version"])
    return (acct["account"], acct["label"], acct["statement"], acct["scope"])


def _account_words(source: str, acct: dict[str, str]) -> tuple[str, ...]:
    if source == "sec":
        return tokenize_words(f"{acct['account']} {acct['label']}")
    return tokenize_words(acct["label"])


def _candidate_allowed(
    source: str, acct: dict[str, str], consolidated: bool, duration: str | None = None
) -> bool:
    if source == "sec":
        return acct["version"].startswith("us-gaap/")
    if consolidated and acct["scope"] != "con":
        return False
    if duration == "instant":
        return acct["statement"] in CVM_INSTANT_STATEMENTS
    if duration == "annual":
        return acct["statement"] in CVM_ANNUAL_STATEMENTS
    return True


def _collect_candidates_and_idf(
    toolbox: Any,
    source: str,
    company_id: str,
    query_words: tuple[str, ...],
) -> tuple[list[dict[str, str]], dict[str, float], float]:
    total_resp = toolbox.call(
        "search_accounts",
        {"source": source, "company_id": company_id, "text": ""},
    )
    total_accounts = int(total_resp["total"])
    if total_accounts == 0:
        return [], {}, 1.0

    seen: set[tuple[str, ...]] = set()
    candidates: list[dict[str, str]] = []
    word_idf: dict[str, float] = {}

    def add_rows(rows: list[dict[str, str]]) -> None:
        for row in rows:
            key = _account_key(source, row)
            if key not in seen:
                seen.add(key)
                candidates.append(row)

    for word in query_words:
        resp = toolbox.call(
            "search_accounts",
            {"source": source, "company_id": company_id, "text": word},
        )
        df = int(resp["total"])
        word_idf[word] = math.log((total_accounts + 1) / (df + 1)) + 1.0
        add_rows(resp["accounts"])

    for i, first in enumerate(query_words):
        for second in query_words[i + 1 :]:
            resp = toolbox.call(
                "search_accounts",
                {"source": source, "company_id": company_id, "text": f"{first} {second}"},
            )
            add_rows(resp["accounts"])

    if len(query_words) >= 3:
        resp = toolbox.call(
            "search_accounts",
            {"source": source, "company_id": company_id, "text": " ".join(query_words)},
        )
        add_rows(resp["accounts"])

    cand_df: Counter[str] = Counter()
    for acct in candidates:
        for token in _account_words(source, acct):
            cand_df[token] += 1
    for token, count in cand_df.items():
        if token not in word_idf:
            word_idf[token] = math.log((total_accounts + 1) / (count + 1)) + 1.0

    default_idf = math.log(total_accounts + 1) + 1.0
    return candidates, word_idf, default_idf


def match_account(
    toolbox: Any,
    source: str,
    company_id: str,
    phrase: str,
    consolidated: bool,
    use_glossary: bool,
    threshold: float = SIMILARITY_THRESHOLD,
    duration: str | None = None,
) -> AccountMatch | None:
    """Choose the best-matching reported account for a quantity phrase above threshold."""
    query_words = prepare_query_words(phrase, source, use_glossary)
    if not query_words:
        return None

    candidates, word_idf, default_idf = _collect_candidates_and_idf(
        toolbox, source, company_id, query_words
    )
    best: AccountMatch | None = None
    best_rank: tuple[Any, ...] | None = None

    for acct in candidates:
        if not _candidate_allowed(source, acct, consolidated, duration):
            continue
        acct_words = _account_words(source, acct)
        sim = score_account(query_words, acct_words, word_idf, default_idf)
        if sim < threshold:
            continue
        match = AccountMatch(
            account=acct["account"],
            label=acct["label"],
            score=sim,
            statement=acct.get("statement", ""),
            scope=acct.get("scope", ""),
            version=acct.get("version", ""),
        )
        rank = (
            -match.score,
            match.account,
            match.label,
            match.statement,
            match.scope,
            match.version,
        )
        if best_rank is None or rank < best_rank:
            best = match
            best_rank = rank

    return best


# ------------------------------------------------------------------ Step 4: row selection & scale


def _parse_iso_date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise BaselineError(f"invalid ISO date: {text!r}") from exc


def _months_inclusive(start_iso: str, end_iso: str) -> int | None:
    if not start_iso or not end_iso:
        return None
    start = _parse_iso_date(start_iso)
    end = _parse_iso_date(end_iso)
    return (end.year - start.year) * 12 + (end.month - start.month) + 1


def _require_company(toolbox: Any, source: str, company_id: str) -> dict[str, Any]:
    resp = toolbox.call("find_company", {"query": company_id})
    company = next(
        (c for c in resp["companies"] if c["source"] == source and c["company_id"] == company_id),
        None,
    )
    if company is None:
        raise BaselineError(f"company not found in store: {source} {company_id}")
    return company


def _find_filing_id(
    toolbox: Any,
    source: str,
    company_id: str,
    filing_year: str | None,
) -> str | None:
    company = _require_company(toolbox, source, company_id)
    filings = company["filings"]
    if source == "sec":
        ten_ks = [f for f in filings if f["form"] == "10-K"]
        if not ten_ks:
            return None
        if filing_year is not None:
            by_year = [f for f in ten_ks if f["fiscal_year"] == filing_year]
            if not by_year:
                return None
            ten_ks = by_year
        chosen = max(ten_ks, key=lambda f: (f["period"], f["filed"], f["filing_id"]))
        return str(chosen["filing_id"])

    dfps = [f for f in filings if f["form"] == "DFP"]
    if not dfps:
        return None
    if filing_year is not None:
        by_year = [
            f
            for f in dfps
            if f["filing_id"].endswith(f"-{filing_year}") or f["period"].startswith(filing_year)
        ]
        if not by_year:
            return None
        dfps = by_year
    chosen = max(dfps, key=lambda f: (f["period"], f["filing_id"]))
    return str(chosen["filing_id"])


def _fetch_all_values(
    toolbox: Any, source: str, company_id: str, account: str
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    offset = 0
    while True:
        args: dict[str, Any] = {
            "source": source,
            "company_id": company_id,
            "account": account,
        }
        if offset > 0:
            args["offset"] = offset
        resp = toolbox.call("get_values", args)
        batch = resp["values"]
        rows.extend(batch)
        if not resp["truncated"] or not batch:
            break
        offset += len(batch)
    return rows


def _filter_sec_rows(
    rows: list[dict[str, str]],
    filing_id: str,
    target_date: str,
    duration: str,
) -> list[dict[str, str]]:
    expected_qtrs = "0" if duration == "instant" else "4"
    return [
        row
        for row in rows
        if row["filing_id"] == filing_id
        and row["version"].startswith("us-gaap/")
        and row["segments"] == ""
        and row["coreg"] == ""
        and row["unit"] == "USD"
        and row["period"] == target_date
        and row["quarters"] == expected_qtrs
        and row["value"].strip() != ""
    ]


def _filter_cvm_rows(
    rows: list[dict[str, str]],
    filing_id: str,
    match: AccountMatch,
    target_date: str,
    duration: str,
) -> list[dict[str, str]]:
    matched: list[dict[str, str]] = []
    for row in rows:
        if (
            row["source_id"] != filing_id
            or row["statement"] != match.statement
            or row["scope"] != match.scope
            or row["label"] != match.label
            or row["period_end"] != target_date
            or row["value"].strip() == ""
        ):
            continue
        if duration == "instant":
            if row["period_start"] != "":
                continue
        else:
            if _months_inclusive(row["period_start"], row["period_end"]) != 12:
                continue
        matched.append(row)
    return matched


def _scale_row_value(toolbox: Any, source: str, row: dict[str, str]) -> str:
    raw = row["value"].strip()
    if source == "sec":
        return str(toolbox.call("calculate", {"expression": raw})["result"])
    scale = row["scale"]
    if scale == "MIL":
        return str(toolbox.call("calculate", {"expression": f"({raw}) * 1000"})["result"])
    if scale == "UNIDADE":
        return str(toolbox.call("calculate", {"expression": raw})["result"])
    raise BaselineError(f"unsupported CVM scale: {scale!r}")


def select_and_scale_value(
    toolbox: Any,
    source: str,
    company_id: str,
    match: AccountMatch,
    target_date: str,
    duration: str,
    filing_year: str | None,
) -> ValueResult | None:
    """Select the matching value row by date and duration, and apply scale."""
    filing_id = _find_filing_id(toolbox, source, company_id, filing_year)
    if filing_id is None:
        return None

    all_rows = _fetch_all_values(toolbox, source, company_id, match.account)
    if source == "sec":
        filtered = _filter_sec_rows(all_rows, filing_id, target_date, duration)
    else:
        filtered = _filter_cvm_rows(all_rows, filing_id, match, target_date, duration)

    if not filtered:
        return None

    scaled_values = [_scale_row_value(toolbox, source, row) for row in filtered]
    unique_vals = set(scaled_values)
    if len(unique_vals) != 1:
        return None

    dataset = SEC_DATASET if source == "sec" else filtered[0]["source_id"]
    period = filtered[0]["period"] if source == "sec" else filtered[0]["period_end"]
    return ValueResult(
        value=scaled_values[0],
        evidence=((dataset, match.account, period),),
    )


# ------------------------------------------------------------------ Step 5: compute & answer


def _parse_decimal(text: str) -> Decimal:
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise BaselineError(f"invalid decimal value: {text!r}") from exc


def _evaluate_company(
    toolbox: Any,
    parsed: ParsedQuestion,
    company_id: str,
    use_glossary: bool,
    threshold: float,
) -> ValueResult | None:
    results: list[ValueResult] = []
    for qty in parsed.quantities:
        match = match_account(
            toolbox=toolbox,
            source=parsed.source,
            company_id=company_id,
            phrase=qty.phrase,
            consolidated=parsed.consolidated,
            use_glossary=use_glossary,
            threshold=threshold,
            duration=qty.duration,
        )
        if match is None:
            return None
        val_res = select_and_scale_value(
            toolbox=toolbox,
            source=parsed.source,
            company_id=company_id,
            match=match,
            target_date=qty.target_date,
            duration=qty.duration,
            filing_year=parsed.filing_year,
        )
        if val_res is None:
            return None
        results.append(val_res)

    if len(results) == 1:
        return results[0]

    num_res, den_res = results
    if _parse_decimal(den_res.value) <= 0:
        return None

    expr = f"({num_res.value}) / ({den_res.value})"
    if parsed.subtract_one:
        expr = f"({expr}) - 1"
    computed = str(toolbox.call("calculate", {"expression": expr})["result"])
    combined_ev = num_res.evidence + den_res.evidence
    return ValueResult(value=computed, evidence=combined_ev)


def _format_evidence(items: tuple[tuple[str, str, str], ...]) -> list[dict[str, str]]:
    return [
        {"source": src, "account": acct, "period": period}
        for src, acct, period in sorted(set(items))
    ]


def answer_floor() -> dict[str, Any]:
    """Always answer no_answer without consulting any data."""
    return {"status": "no_answer", "value": None, "company": None, "evidence": []}


def answer_lexical(
    toolbox: Any,
    question: str,
    use_glossary: bool = True,
    threshold: float = SIMILARITY_THRESHOLD,
) -> dict[str, Any]:
    """Answer a question using lexical word matching over company accounts."""
    parsed = parse_question(question)
    if parsed is None:
        return answer_floor()

    if not parsed.is_comparison:
        if len(parsed.company_ids) != 1:
            return answer_floor()
        _require_company(toolbox, parsed.source, parsed.company_ids[0])
        result = _evaluate_company(
            toolbox, parsed, parsed.company_ids[0], use_glossary, threshold
        )
        if result is None:
            return answer_floor()
        return {
            "status": "answered",
            "value": result.value,
            "company": None,
            "evidence": _format_evidence(result.evidence),
        }

    if len(parsed.company_ids) < 2:
        return answer_floor()

    for cid in parsed.company_ids:
        _require_company(toolbox, parsed.source, cid)

    evaluated: list[tuple[Decimal, str, ValueResult]] = []
    all_evidence: list[tuple[str, str, str]] = []
    for cid in parsed.company_ids:
        result = _evaluate_company(toolbox, parsed, cid, use_glossary, threshold)
        if result is None:
            return answer_floor()
        evaluated.append((_parse_decimal(result.value), cid, result))
        all_evidence.extend(result.evidence)

    max_val = max(val for val, _, _ in evaluated)
    winners = [cid for val, cid, _ in evaluated if val == max_val]
    if len(winners) != 1:
        return answer_floor()

    return {
        "status": "answered",
        "value": None,
        "company": winners[0],
        "evidence": _format_evidence(tuple(all_evidence)),
    }


# ------------------------------------------------------------------ CLI & runner


def _strict_json_loads(text: str) -> Any:
    def reject_constant(token: str) -> Any:
        raise ValueError(f"non-standard JSON constant: {token!r}")

    def no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, val in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key!r}")
            result[key] = val
        return result

    return json.loads(text, object_pairs_hook=no_dups, parse_constant=reject_constant)


def load_questions(questions_path: Path) -> list[tuple[str, str]]:
    """Read and validate benchmark/<benchmark>/<split>/questions.jsonl."""
    if not questions_path.is_file():
        raise BaselineError(f"missing questions file: {questions_path}")

    items: list[tuple[str, str]] = []
    seen_ids: set[str] = set()
    with open(questions_path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            try:
                obj = _strict_json_loads(line)
            except (json.JSONDecodeError, ValueError) as exc:
                raise BaselineError(f"{questions_path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(obj, dict) or set(obj.keys()) != {"id", "question"}:
                raise BaselineError(
                    f"{questions_path}:{line_no}: expected JSON object with 'id' and 'question'"
                )
            qid, text = obj["id"], obj["question"]
            if not isinstance(qid, str) or not qid.strip():
                raise BaselineError(f"{questions_path}:{line_no}: invalid id")
            if not isinstance(text, str) or not text.strip():
                raise BaselineError(f"{questions_path}:{line_no}: invalid question")
            if qid in seen_ids:
                raise BaselineError(f"{questions_path}:{line_no}: duplicate id {qid!r}")
            seen_ids.add(qid)
            items.append((qid, text))

    if not items:
        raise BaselineError(f"empty questions file: {questions_path}")
    return items


def _write_output_safely(out_path: Path, payload: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_tmp = tempfile.mkstemp(prefix=".baseline_tmp_", dir=out_path.parent)
    os.close(fd)
    tmp_path = Path(raw_tmp)
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
        try:
            os.link(tmp_path, out_path)
        except FileExistsError as exc:
            raise BaselineError(f"output file already exists: {out_path}") from exc
    finally:
        tmp_path.unlink()


def run_baseline(
    root: Path,
    system: str,
    split: str,
    store_path: Path,
    out_path: Path,
    confirm_exam: bool,
    no_glossary: bool,
    benchmark: str = DEFAULT_BENCHMARK,
) -> int:
    """Run floor or lexical baseline on a benchmark split and write JSONL responses."""
    if benchmark not in VALID_BENCHMARKS:
        raise BaselineError(f"invalid benchmark {benchmark!r}; expected 'v1' or 'v2'")
    if system not in VALID_SYSTEMS:
        raise BaselineError(f"invalid system {system!r}; expected 'floor' or 'lexical'")
    if split not in VALID_SPLITS:
        raise BaselineError(f"invalid split {split!r}; expected 'dev' or 'exam'")
    if split == "exam" and not confirm_exam:
        raise BaselineError("refusing to run on exam split without --confirm-exam")
    if system == "floor" and no_glossary:
        raise BaselineError("--no-glossary cannot be used with --system floor")
    if out_path.exists():
        raise BaselineError(f"output file already exists: {out_path}")

    questions_path = root / "benchmark" / benchmark / split / "questions.jsonl"
    questions = load_questions(questions_path)

    rows: list[dict[str, str]] = []
    if system == "floor":
        for qid, _ in questions:
            resp_text = json.dumps(answer_floor(), ensure_ascii=False)
            rows.append({"id": qid, "response": resp_text})
    else:
        if not store_path.is_file():
            raise BaselineError(f"missing store database: {store_path}")
        with tools.Toolbox(store_path) as toolbox:
            for qid, text in questions:
                resp = answer_lexical(toolbox, text, use_glossary=not no_glossary)
                resp_text = json.dumps(resp, ensure_ascii=False)
                rows.append({"id": qid, "response": resp_text})

    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    _write_output_safely(out_path, payload)
    return len(rows)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """CLI entry point for baseline runs."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Run non-AI floor or lexical baseline on benchmark questions."
    )
    parser.add_argument(
        "--benchmark",
        default=DEFAULT_BENCHMARK,
        choices=["v1", "v2"],
        help="Benchmark version (default: v1).",
    )
    parser.add_argument("--system", required=True, choices=["floor", "lexical"])
    parser.add_argument("--split", required=True, choices=["dev", "exam"])
    parser.add_argument("--store", required=True, help="Path to DuckDB store.")
    parser.add_argument("--out", required=True, help="Output JSONL file path.")
    parser.add_argument(
        "--no-glossary",
        action="store_true",
        help="Disable the EN-PT glossary for lexical baseline.",
    )
    parser.add_argument(
        "--confirm-exam",
        action="store_true",
        help="Confirm running on the exam split.",
    )
    args = parser.parse_args(argv)
    try:
        count = run_baseline(
            root=root,
            system=args.system,
            split=args.split,
            store_path=Path(args.store),
            out_path=Path(args.out),
            confirm_exam=args.confirm_exam,
            no_glossary=args.no_glossary,
            benchmark=args.benchmark,
        )
    except (BaselineError, tools.ToolError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {count} responses to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
