"""Rule-based non-AI lexical reader for benchmark v2 (ADR 0012, ADR 0017).

Usage:
    .venv\\Scripts\\python.exe scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/n1.jsonl [--no-glossary] [--confirm-exam]
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import baseline  # noqa: E402
import tools  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VOCAB_RELPATH = Path("config") / "lexical_v2.toml"
DEFAULT_FILING_YEAR = "2025"
PRIOR_FILING_YEAR = "2024"
RESTATED_DATE = "2024-12-31"
RATIO_QUANT = Decimal("0.0001")
_OTHER_METRIC_SENTINEL = "__other__"
_CO_SENTINEL = "__CO__"

METRIC_NAMES: tuple[str, ...] = (
    "total_assets",
    "current_assets",
    "current_liabilities",
    "equity",
    "net_income",
    "operating_cash_flow",
    "cash",
    "revenue",
    "current_ratio",
    "return_on_assets",
    "equity_ratio",
    "net_margin",
    "asset_growth",
)
OPERATION_NAMES: tuple[str, ...] = (
    "highest",
    "count",
    "negative",
    "decline",
    "restated",
    "filing_ref",
    "two_step",
    "step_split",
    "other_metric",
    "non_year_end",
    "unsupported",
    "non_restated_reject",
    "restated_reject",
    "list_intro",
    "list_conj",
)
EXPECTED_TABLES: frozenset[str] = frozenset({"metrics", "operations"})

# Phrases used by baseline._evaluate_company (spec section 4): (sec_phrase, cvm_phrase, duration).
BASE_METRIC_SPECS: Mapping[str, tuple[str, str, str]] = MappingProxyType({
    "total_assets": ("total assets", "total assets", "instant"),
    "current_assets": ("total current assets", "total current assets", "instant"),
    "current_liabilities": ("total current liabilities", "total current liabilities", "instant"),
    "equity": ("stockholders' equity attributable to the parent", "consolidated equity", "instant"),
    "net_income": ("net income attributable to the parent", "consolidated net income", "annual"),
    "operating_cash_flow": ("net cash from operating activities", "net cash from operating activities", "annual"),
    "revenue": ("net revenue from sales of goods and services", "net revenue from sales of goods and services", "annual"),
    "cash": ("cash and cash equivalents", "cash and cash equivalents", "instant"),
})
RATIO_COMPONENTS: Mapping[str, tuple[str, str]] = MappingProxyType({
    "current_ratio": ("current_assets", "current_liabilities"),
    "return_on_assets": ("net_income", "total_assets"),
    "equity_ratio": ("equity", "total_assets"),
    "net_margin": ("net_income", "revenue"),
})
ROUNDED_METRICS: frozenset[str] = frozenset((*RATIO_COMPONENTS, "asset_growth"))

_SPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[^\W_]+")
_CIK_FLEX_RE = re.compile(r"(?:\(\s*)?\bCIK\s*[:#-]?\s*(\d+)\b(?:\s*\))?", re.IGNORECASE)
_CNPJ_FLEX_RE = re.compile(
    r"(?:\(\s*)?\bCNPJ\s*[:#-]?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{14})\b(?:\s*\))?",
    re.IGNORECASE,
)
_ID_MARKER_RE = re.compile(r"\b(?:CIK|CNPJ)\b", re.IGNORECASE)
_CLAUSE_BREAK_RE = re.compile(r"[;?—:]|\.\s+")

_MONTH_MAP: dict[str, int] = {
    **{calendar.month_name[i].lower(): i for i in range(1, 13)},
    **{calendar.month_abbr[i].lower(): i for i in range(1, 13)},
    calendar.month_name[9][:4].lower(): 9,
}
_MONTH_ALT = "|".join(sorted(_MONTH_MAP, key=len, reverse=True))
_ISO_DATE_RE = re.compile(r"(?<![0-9])((?:19|20)\d{2})-(\d{1,2})-(\d{1,2})(?![0-9])")
_SLASH_DOT_DATE_RE = re.compile(
    r"(?<![0-9])(\d{1,2})[/.](\d{1,2})[/.]((?:19|20)\d{2})(?![0-9])"
)
_DMY_DATE_RE = re.compile(
    rf"(?<![0-9])(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_ALT})\.?\s*,?\s*((?:19|20)\d{{2}})(?![0-9])",
    re.IGNORECASE,
)
_MDY_DATE_RE = re.compile(
    rf"\b({_MONTH_ALT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s+of|\s*,)?\s*((?:19|20)\d{{2}})(?![0-9])",
    re.IGNORECASE,
)
_MONTH_WORD_RE = re.compile(rf"\b({_MONTH_ALT})\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"(?<![0-9])(?:19|20)\d{2}(?![0-9])")


class LexicalV2Error(Exception):
    """Raised when lexical_v2 CLI arguments, vocabulary, or inputs fail validation."""


@dataclass(frozen=True)
class Vocabulary:
    metrics: Mapping[str, tuple[re.Pattern[str], ...]]
    operations: Mapping[str, tuple[re.Pattern[str], ...]]


@dataclass(frozen=True)
class CompanyRef:
    source: str
    company_id: str
    name: str


@dataclass(frozen=True)
class TextSpan:
    start: int
    end: int
    name: str


# ------------------------------------------------------------------ Vocabulary loading


def _compile_table(
    raw_table: Any,
    table_name: str,
    expected_keys: tuple[str, ...],
    path: Path,
) -> Mapping[str, tuple[re.Pattern[str], ...]]:
    if not isinstance(raw_table, dict):
        raise LexicalV2Error(f"{path}: table {table_name!r} must be a TOML table")
    expected_set = set(expected_keys)
    actual_set = set(raw_table.keys())
    if actual_set != expected_set:
        missing = sorted(expected_set - actual_set)
        extra = sorted(actual_set - expected_set)
        raise LexicalV2Error(
            f"{path}: table {table_name!r} keys mismatch (missing={missing}, extra={extra})"
        )

    compiled: dict[str, tuple[re.Pattern[str], ...]] = {}
    for key in expected_keys:
        raw_list = raw_table[key]
        if not isinstance(raw_list, list) or not raw_list:
            raise LexicalV2Error(f"{path}: {table_name}.{key} must be a non-empty list")
        patterns: list[re.Pattern[str]] = []
        for idx, entry in enumerate(raw_list):
            if not isinstance(entry, str) or not entry.strip():
                raise LexicalV2Error(
                    f"{path}: {table_name}.{key}[{idx}] must be a non-empty string"
                )
            try:
                patterns.append(re.compile(entry, re.IGNORECASE))
            except (re.error, OverflowError) as exc:
                raise LexicalV2Error(
                    f"{path}: invalid regex at {table_name}.{key}[{idx}]: {exc}"
                ) from exc
        compiled[key] = tuple(patterns)
    return MappingProxyType(compiled)


def load_vocabulary(path: Path | str) -> Vocabulary:
    """Load and strictly validate config/lexical_v2.toml."""
    vocab_path = Path(path)
    if not vocab_path.is_file():
        raise LexicalV2Error(f"missing vocabulary file: {vocab_path}")
    try:
        raw_text = vocab_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise LexicalV2Error(f"cannot read vocabulary file {vocab_path}: {exc}") from exc
    try:
        data = tomllib.loads(raw_text)
    except tomllib.TOMLDecodeError as exc:
        raise LexicalV2Error(f"invalid TOML in {vocab_path}: {exc}") from exc

    if set(data.keys()) != EXPECTED_TABLES:
        raise LexicalV2Error(
            f"{vocab_path}: expected tables {sorted(EXPECTED_TABLES)}, got {sorted(data.keys())}"
        )

    metrics = _compile_table(data["metrics"], "metrics", METRIC_NAMES, vocab_path)
    operations = _compile_table(data["operations"], "operations", OPERATION_NAMES, vocab_path)
    return Vocabulary(metrics=metrics, operations=operations)


# ------------------------------------------------------------------ Text & company resolution


def _normalize_spaces(text: str) -> str:
    return _SPACE_RE.sub(" ", tools.normalize_text(text)).strip()


def _has_surrogates(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def _has_house_rules_filing(company: dict[str, Any]) -> bool:
    source = company["source"]
    for filing in company["filings"]:
        if source == "sec":
            if filing["form"] == "10-K" and filing["fiscal_year"] == DEFAULT_FILING_YEAR:
                return True
        else:
            if filing["form"] == "DFP" and (
                filing["filing_id"].endswith(f"-{DEFAULT_FILING_YEAR}")
                or filing["period"].startswith(DEFAULT_FILING_YEAR)
            ):
                return True
    return False


def _find_bounded_occurrences(text: str, needle: str) -> list[tuple[int, int]]:
    if not needle:
        return []
    nlen = len(needle)
    return [
        (idx, idx + nlen)
        for idx in range(len(text) - nlen + 1)
        if text.startswith(needle, idx)
        and (idx == 0 or not text[idx - 1].isalnum())
        and (idx + nlen == len(text) or not text[idx + nlen].isalnum())
    ]


def _blank_spans(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        chars[start:end] = [" "] * (end - start)
    return "".join(chars)


def _mask_spans(text: str, spans: list[tuple[int, int]]) -> str:
    return _SPACE_RE.sub(" ", _blank_spans(text, spans)).strip()


def _lookup_company_by_id(
    toolbox: Any, source: str, raw_cid: str
) -> dict[str, Any] | None:
    cid = raw_cid
    if source == "cvm" and len(raw_cid) == 14:
        cid = f"{raw_cid[:2]}.{raw_cid[2:5]}.{raw_cid[5:8]}/{raw_cid[8:12]}-{raw_cid[12:]}"

    candidates = [cid]
    if source == "sec":
        stripped = cid.lstrip("0") or "0"
        if stripped != cid:
            candidates.append(stripped)

    for probe in candidates:
        resp = toolbox.call("find_company", {"query": probe})
        found = next(
            (c for c in resp["companies"] if c["source"] == source and c["company_id"] == probe),
            None,
        )
        if found is not None:
            return found
    return None


def _resolve_by_identifiers(
    toolbox: Any, norm_q: str
) -> tuple[list[tuple[int, int, CompanyRef]], list[tuple[int, int]]] | None:
    id_hits: list[tuple[int, int, str, str]] = []
    for match in _CIK_FLEX_RE.finditer(norm_q):
        id_hits.append((match.start(), match.end(), "sec", match.group(1)))
    for match in _CNPJ_FLEX_RE.finditer(norm_q):
        id_hits.append((match.start(), match.end(), "cvm", match.group(1)))

    without_ids = _blank_spans(norm_q, [(s, e) for s, e, _, _ in id_hits])
    if _ID_MARKER_RE.search(without_ids) is not None:
        return None
    if not id_hits:
        return [], []

    id_hits.sort(key=lambda item: item[0])
    resolved_spans: list[tuple[int, int, CompanyRef]] = []
    mask_intervals: list[tuple[int, int]] = []
    cache: dict[tuple[str, str], CompanyRef] = {}

    for start, end, source, raw_cid in id_hits:
        key = (source, raw_cid)
        if key not in cache:
            found = _lookup_company_by_id(toolbox, source, raw_cid)
            if found is None:
                return None
            cache[key] = CompanyRef(
                source=source, company_id=found["company_id"], name=found["name"]
            )
        comp = cache[key]
        mask_intervals.append((start, end))
        name_spans = _find_bounded_occurrences(norm_q, _normalize_spaces(comp.name))
        merged = (start, end)
        for ns, ne in name_spans:
            mask_intervals.append((ns, ne))
            if ne <= start and not norm_q[ne:start].strip():
                merged = (ns, end)
        resolved_spans.append((merged[0], merged[1], comp))

    return resolved_spans, mask_intervals


def _collect_name_candidates(
    toolbox: Any, norm_q: str
) -> dict[tuple[str, str], dict[str, Any]]:
    tokens = list(_TOKEN_RE.finditer(norm_q))
    cache: dict[str, dict[str, Any]] = {}
    candidates: dict[tuple[str, str], dict[str, Any]] = {}

    for i in range(len(tokens)):
        for j in range(i, len(tokens)):
            chunk = norm_q[tokens[i].start() : tokens[j].end()]
            if chunk not in cache:
                cache[chunk] = toolbox.call("find_company", {"query": chunk})
            resp = cache[chunk]
            for entry in resp["companies"]:
                candidates[(entry["source"], entry["company_id"])] = entry
            if resp["total"] == 0 or not resp["truncated"]:
                break
    return candidates


def _resolve_by_names(
    toolbox: Any, norm_q: str
) -> list[tuple[int, int, CompanyRef]] | None:
    candidates = _collect_name_candidates(toolbox, norm_q)
    raw_spans: list[tuple[int, int, dict[str, Any]]] = []
    for entry in candidates.values():
        cname = _normalize_spaces(entry["name"])
        for start, end in _find_bounded_occurrences(norm_q, cname):
            raw_spans.append((start, end, entry))

    if not raw_spans:
        return []

    kept_spans = [
        (s1, e1, entry)
        for s1, e1, entry in raw_spans
        if not any(
            s2 <= s1 and e1 <= e2 and (s2 < s1 or e1 < e2)
            for s2, e2, _ in raw_spans
        )
    ]

    by_span: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for start, end, entry in kept_spans:
        by_span.setdefault((start, end), []).append(entry)

    resolved: list[tuple[int, int, CompanyRef]] = []
    for span in sorted(by_span):
        group = [c for c in by_span[span] if _has_house_rules_filing(c)]
        if len(group) != 1:
            return None
        chosen = group[0]
        comp = CompanyRef(
            source=chosen["source"], company_id=chosen["company_id"], name=chosen["name"]
        )
        resolved.append((span[0], span[1], comp))
    return resolved


def _matches_any(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(p.search(text) is not None for p in patterns)


def _strip_patterns(text: str, patterns: tuple[re.Pattern[str], ...]) -> str:
    out = text
    for pattern in patterns:
        out = pattern.sub(" ", out)
    return out


def _list_has_unrecognized_item(
    norm_q: str,
    co_spans: list[tuple[int, int]],
    vocabulary: Vocabulary,
) -> bool:
    chunks: list[str] = []
    cursor = 0
    for start, end in co_spans:
        chunks.append(norm_q[cursor:start])
        chunks.append(f" {_CO_SENTINEL} ")
        cursor = end
    chunks.append(norm_q[cursor:])
    marked = _SPACE_RE.sub(" ", "".join(chunks))

    parts = marked.split(_CO_SENTINEL)
    before, gaps, after = parts[0], parts[1:-1], parts[-1]
    conj_pats = vocabulary.operations["list_conj"]

    for gap in gaps:
        if _strip_patterns(gap, conj_pats).strip(" ,;&"):
            return True

    clause = _CLAUSE_BREAK_RE.split(before)[-1]
    intro_ends = [m.end() for p in vocabulary.operations["list_intro"] for m in p.finditer(clause)]
    if intro_ends:
        tail = clause[max(intro_ends) :]
        if "," in tail or _matches_any(tail, conj_pats):
            return True

    if not _matches_any(gaps[-1], conj_pats):
        after_trimmed = after.lstrip(" ,")
        if any(p.match(after_trimmed) is not None for p in conj_pats):
            return True
    return False


def _extract_companies(
    toolbox: Any, norm_q: str, vocabulary: Vocabulary
) -> tuple[tuple[CompanyRef, ...], str] | None:
    by_ids = _resolve_by_identifiers(toolbox, norm_q)
    if by_ids is None:
        return None
    id_spans, id_masks = by_ids

    remaining = _blank_spans(norm_q, id_masks)
    by_names = _resolve_by_names(toolbox, remaining)
    if by_names is None:
        return None

    all_resolved = sorted(id_spans + by_names, key=lambda item: item[0])
    if not all_resolved:
        return None

    companies: list[CompanyRef] = []
    seen: set[tuple[str, str]] = set()
    for _, _, comp in all_resolved:
        key = (comp.source, comp.company_id)
        if key not in seen:
            seen.add(key)
            companies.append(comp)

    co_spans = [(s, e) for s, e, _ in all_resolved]
    if len(companies) >= 2 and _list_has_unrecognized_item(norm_q, co_spans, vocabulary):
        return None

    all_masks = id_masks + [(s, e) for s, e, _ in by_names]
    return tuple(companies), _mask_spans(norm_q, all_masks)


# ------------------------------------------------------------------ Parsing metrics, ops, dates


def _match_metrics(
    masked: str, vocabulary: Vocabulary
) -> tuple[TextSpan, ...] | None:
    raw_hits: list[TextSpan] = []
    for metric_name, patterns in vocabulary.metrics.items():
        for pattern in patterns:
            for match in pattern.finditer(masked):
                raw_hits.append(TextSpan(match.start(), match.end(), metric_name))
    for pattern in vocabulary.operations["other_metric"]:
        for match in pattern.finditer(masked):
            raw_hits.append(TextSpan(match.start(), match.end(), _OTHER_METRIC_SENTINEL))

    if not raw_hits:
        return ()

    raw_hits.sort(key=lambda s: -(s.end - s.start))
    selected: list[TextSpan] = []
    for hit in raw_hits:
        hit_len = hit.end - hit.start
        overlapping = [k for k in selected if hit.start < k.end and k.start < hit.end]
        if any((k.end - k.start) == hit_len and k.name != hit.name for k in overlapping):
            return None
        if not overlapping:
            selected.append(hit)

    if any(s.name == _OTHER_METRIC_SENTINEL for s in selected):
        return None
    selected.sort(key=lambda s: s.start)
    return tuple(selected)


def _match_operations(
    masked: str, vocabulary: Vocabulary
) -> dict[str, tuple[TextSpan, ...]]:
    out: dict[str, tuple[TextSpan, ...]] = {}
    for op_name, patterns in vocabulary.operations.items():
        hits: list[TextSpan] = []
        for pattern in patterns:
            for match in pattern.finditer(masked):
                hits.append(TextSpan(match.start(), match.end(), op_name))
        out[op_name] = tuple(hits)
    return out


def _resolve_highest_steps(
    metric_spans: tuple[TextSpan, ...],
    highest_spans: tuple[TextSpan, ...],
    step_splits: tuple[TextSpan, ...],
    has_two_step: bool,
) -> tuple[str, str | None] | None:
    cut_ends = [s.end for s in step_splits]

    def seg_of(span: TextSpan) -> int:
        return sum(1 for ce in cut_ends if ce <= span.start)

    by_seg: dict[int, list[TextSpan]] = {}
    for ms in metric_spans:
        by_seg.setdefault(seg_of(ms), []).append(ms)

    seg_metrics: list[tuple[int, str]] = []
    for seg_idx in sorted(by_seg):
        distinct = baseline._unique_ordered([s.name for s in by_seg[seg_idx]])
        if len(distinct) > 1:
            return None
        seg_metrics.append((seg_idx, distinct[0]))

    if len(seg_metrics) == 1:
        return None if has_two_step else (seg_metrics[0][1], None)
    if len(seg_metrics) != 2:
        return None

    (seg_a, m_a), (seg_b, m_b) = seg_metrics
    h_segs = {seg_of(hs) for hs in highest_spans}
    a_has_h = seg_a in h_segs
    b_has_h = seg_b in h_segs

    if a_has_h and not b_has_h:
        return m_a, m_b
    if b_has_h and not a_has_h:
        return m_b, m_a
    if not a_has_h and any(seg_a < hs < seg_b for hs in h_segs):
        return m_a, m_b
    return None


def _parse_slash_dot_date(a_s: str, b_s: str, y_s: str) -> str | None:
    a, b, year = int(a_s), int(b_s), int(y_s)
    if a > 12:
        month, day = b, a
    elif b > 12 or a == b:
        month, day = a, b
    else:
        return None
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None


def _extract_dates_and_years(
    masked: str, vocabulary: Vocabulary
) -> tuple[list[str], list[str]] | None:
    ref_masks = [
        (m.start(), m.end())
        for pattern in vocabulary.operations["filing_ref"]
        for m in pattern.finditer(masked)
        if DEFAULT_FILING_YEAR in m.group(0)
    ]
    work = _mask_spans(masked, ref_masks)

    full_dates: list[str] = []
    consumed: list[tuple[int, int]] = []

    def add_ymd(year_s: str, month: int | None, day_s: str, start: int, end: int) -> bool:
        if month is None:
            return False
        try:
            iso = dt.date(int(year_s), month, int(day_s)).isoformat()
        except ValueError:
            return False
        full_dates.append(iso)
        consumed.append((start, end))
        return True

    for m in _ISO_DATE_RE.finditer(work):
        if not add_ymd(m.group(1), int(m.group(2)), m.group(3), m.start(), m.end()):
            return None
    for m in _SLASH_DOT_DATE_RE.finditer(work):
        iso = _parse_slash_dot_date(m.group(1), m.group(2), m.group(3))
        if iso is None:
            return None
        full_dates.append(iso)
        consumed.append((m.start(), m.end()))
    for m in _DMY_DATE_RE.finditer(work):
        if not add_ymd(m.group(3), _MONTH_MAP.get(m.group(2)), m.group(1), m.start(), m.end()):
            return None
    for m in _MDY_DATE_RE.finditer(work):
        if not add_ymd(m.group(3), _MONTH_MAP.get(m.group(1)), m.group(2), m.start(), m.end()):
            return None

    rem = _mask_spans(work, consumed)
    if _MONTH_WORD_RE.search(rem) is not None:
        return None
    if _matches_any(rem, vocabulary.operations["non_year_end"]):
        return None

    years = [m.group(0) for m in _YEAR_RE.finditer(rem)]
    if any(not year.isascii() for year in years):
        return None
    return full_dates, years


def _resolve_date(
    masked: str,
    metric_names: tuple[str, ...],
    is_restated: bool,
    vocabulary: Vocabulary,
) -> str | None:
    extracted = _extract_dates_and_years(masked, vocabulary)
    if extracted is None:
        return None
    full_dates, years = extracted

    if is_restated:
        if any(d != RESTATED_DATE for d in full_dates):
            return None
        if any(y != PRIOR_FILING_YEAR for y in years):
            return None
        return RESTATED_DATE

    unique_full = sorted(set(full_dates))
    if len(unique_full) == 1:
        only_date = unique_full[0]
        return only_date if all(y == only_date[:4] for y in years) else None
    if len(unique_full) == 2:
        if (
            "asset_growth" in metric_names
            and unique_full[0] == baseline._prev_year_month_end(unique_full[1])
            and all(y in (unique_full[0][:4], unique_full[1][:4]) for y in years)
        ):
            return unique_full[1]
        return None
    if unique_full:
        return None

    unique_years = sorted(set(years))
    if len(unique_years) == 1:
        return f"{unique_years[0]}-12-31"
    if (
        len(unique_years) == 2
        and "asset_growth" in metric_names
        and int(unique_years[1]) - int(unique_years[0]) == 1
    ):
        return f"{unique_years[1]}-12-31"
    return None


# ------------------------------------------------------------------ Evaluation & formatting


def _round_ratio(value_str: str) -> str:
    quantized = baseline._parse_decimal(value_str).quantize(
        RATIO_QUANT, rounding=ROUND_HALF_EVEN
    )
    if quantized == 0:
        return "0.0000"
    return format(quantized, "f")


def _format_metric_value(metric: str, value_str: str) -> str:
    if metric in ROUNDED_METRICS:
        return _round_ratio(value_str)
    return value_str


def _evaluate_metric(
    toolbox: Any,
    company: CompanyRef,
    metric: str,
    date_iso: str,
    use_glossary: bool,
    filing_year: str = DEFAULT_FILING_YEAR,
) -> baseline.ValueResult | None:
    src_idx = 0 if company.source == "sec" else 1
    subtract_one = False
    if metric == "asset_growth":
        phrase = BASE_METRIC_SPECS["total_assets"][src_idx]
        quantities = (
            baseline.QuantitySpec(phrase, date_iso, "instant"),
            baseline.QuantitySpec(phrase, baseline._prev_year_month_end(date_iso), "instant"),
        )
        subtract_one = True
    elif metric in RATIO_COMPONENTS:
        num_key, den_key = RATIO_COMPONENTS[metric]
        num_spec = BASE_METRIC_SPECS[num_key]
        den_spec = BASE_METRIC_SPECS[den_key]
        quantities = (
            baseline.QuantitySpec(num_spec[src_idx], date_iso, num_spec[2]),
            baseline.QuantitySpec(den_spec[src_idx], date_iso, den_spec[2]),
        )
    else:
        spec = BASE_METRIC_SPECS[metric]
        quantities = (baseline.QuantitySpec(spec[src_idx], date_iso, spec[2]),)

    parsed = baseline.ParsedQuestion(
        source=company.source,
        company_ids=(company.company_id,),
        filing_year=filing_year,
        consolidated=(company.source == "cvm"),
        is_comparison=False,
        quantities=quantities,
        subtract_one=subtract_one,
    )
    return baseline._evaluate_company(
        toolbox,
        parsed,
        company.company_id,
        use_glossary,
        baseline.SIMILARITY_THRESHOLD,
    )


def _answered_value(
    value: str, evidence: tuple[tuple[str, str, str], ...]
) -> dict[str, Any]:
    return {
        "status": "answered",
        "value": value,
        "company": None,
        "evidence": baseline._format_evidence(evidence),
    }


def _evaluate_restated(
    toolbox: Any,
    company: CompanyRef,
    metric: str,
    date_iso: str,
    use_glossary: bool,
) -> dict[str, Any]:
    if company.source != "cvm":
        return baseline.answer_floor()
    new_res = _evaluate_metric(toolbox, company, metric, date_iso, use_glossary, DEFAULT_FILING_YEAR)
    if new_res is None:
        return baseline.answer_floor()
    old_res = _evaluate_metric(toolbox, company, metric, date_iso, use_glossary, PRIOR_FILING_YEAR)
    if old_res is None:
        return baseline.answer_floor()
    diff = str(
        toolbox.call("calculate", {"expression": f"({new_res.value}) - ({old_res.value})"})["result"]
    )
    return _answered_value(_format_metric_value(metric, diff), new_res.evidence + old_res.evidence)


def _evaluate_count_negative(
    toolbox: Any,
    companies: tuple[CompanyRef, ...],
    metric: str,
    date_iso: str,
    use_glossary: bool,
) -> dict[str, Any]:
    count = 0
    all_ev: list[tuple[str, str, str]] = []
    for comp in companies:
        res = _evaluate_metric(toolbox, comp, metric, date_iso, use_glossary)
        if res is None:
            return baseline.answer_floor()
        if baseline._parse_decimal(res.value) < 0:
            count += 1
        all_ev.extend(res.evidence)
    return _answered_value(str(count), tuple(all_ev))


def _find_highest_winner(
    toolbox: Any,
    companies: tuple[CompanyRef, ...],
    metric: str,
    date_iso: str,
    use_glossary: bool,
) -> tuple[CompanyRef, tuple[tuple[str, str, str], ...]] | None:
    evaluated: list[tuple[Decimal, CompanyRef]] = []
    all_ev: list[tuple[str, str, str]] = []
    for comp in companies:
        res = _evaluate_metric(toolbox, comp, metric, date_iso, use_glossary)
        if res is None:
            return None
        evaluated.append((baseline._parse_decimal(res.value), comp))
        all_ev.extend(res.evidence)

    max_val = max(val for val, _ in evaluated)
    winners = [comp for val, comp in evaluated if val == max_val]
    if len(winners) != 1:
        return None
    return winners[0], tuple(all_ev)


def _evaluate_highest(
    toolbox: Any,
    companies: tuple[CompanyRef, ...],
    first_metric: str,
    second_metric: str | None,
    date_iso: str,
    use_glossary: bool,
) -> dict[str, Any]:
    found = _find_highest_winner(toolbox, companies, first_metric, date_iso, use_glossary)
    if found is None:
        return baseline.answer_floor()
    winner, ev1 = found
    if second_metric is None:
        return {
            "status": "answered",
            "value": None,
            "company": winner.company_id,
            "evidence": baseline._format_evidence(ev1),
        }
    res2 = _evaluate_metric(toolbox, winner, second_metric, date_iso, use_glossary)
    if res2 is None:
        return baseline.answer_floor()
    return _answered_value(_format_metric_value(second_metric, res2.value), ev1 + res2.evidence)


def _dispatch_operation(
    toolbox: Any,
    companies: tuple[CompanyRef, ...],
    metric_spans: tuple[TextSpan, ...],
    ops: dict[str, tuple[TextSpan, ...]],
    date_iso: str,
    use_glossary: bool,
) -> dict[str, Any]:
    distinct_metrics = baseline._unique_ordered([s.name for s in metric_spans])
    has_highest = bool(ops["highest"])
    has_count = bool(ops["count"])
    has_negative = bool(ops["negative"])
    has_decline = bool(ops["decline"])
    has_restated = bool(ops["restated"])

    if has_restated:
        if len(companies) != 1 or len(distinct_metrics) != 1 or ops["restated_reject"]:
            return baseline.answer_floor()
        return _evaluate_restated(toolbox, companies[0], distinct_metrics[0], date_iso, use_glossary)

    if ops["non_restated_reject"]:
        return baseline.answer_floor()

    if has_count:
        valid_neg = has_negative or (has_decline and distinct_metrics == ("asset_growth",))
        if len(companies) < 2 or not valid_neg or len(distinct_metrics) != 1:
            return baseline.answer_floor()
        return _evaluate_count_negative(toolbox, companies, distinct_metrics[0], date_iso, use_glossary)

    if has_highest:
        if len(companies) < 2 or has_negative or has_decline:
            return baseline.answer_floor()
        steps = _resolve_highest_steps(
            metric_spans, ops["highest"], ops["step_split"], bool(ops["two_step"])
        )
        if steps is None:
            return baseline.answer_floor()
        return _evaluate_highest(toolbox, companies, steps[0], steps[1], date_iso, use_glossary)

    if len(companies) != 1 or len(distinct_metrics) != 1 or has_negative or has_decline:
        return baseline.answer_floor()
    res = _evaluate_metric(toolbox, companies[0], distinct_metrics[0], date_iso, use_glossary)
    if res is None:
        return baseline.answer_floor()
    return _answered_value(_format_metric_value(distinct_metrics[0], res.value), res.evidence)


def answer(
    toolbox: Any,
    question: str,
    vocabulary: Vocabulary,
    use_glossary: bool = True,
) -> dict[str, Any]:
    """Answer a natural-language financial question using toolbox and vocabulary."""
    if not isinstance(question, str) or _has_surrogates(question):
        return baseline.answer_floor()
    norm_q = _normalize_spaces(question)

    extracted = _extract_companies(toolbox, norm_q, vocabulary)
    if extracted is None:
        return baseline.answer_floor()
    companies, masked = extracted

    metric_spans = _match_metrics(masked, vocabulary)
    if not metric_spans:
        return baseline.answer_floor()

    ops = _match_operations(masked, vocabulary)
    if ops["unsupported"]:
        return baseline.answer_floor()
    if sum((bool(ops["highest"]), bool(ops["count"]), bool(ops["restated"]))) > 1:
        return baseline.answer_floor()

    distinct_metrics = baseline._unique_ordered([s.name for s in metric_spans])
    date_iso = _resolve_date(masked, distinct_metrics, bool(ops["restated"]), vocabulary)
    if date_iso is None:
        return baseline.answer_floor()

    return _dispatch_operation(toolbox, companies, metric_spans, ops, date_iso, use_glossary)


# ------------------------------------------------------------------ CLI


def run_lexical_v2(
    root: Path,
    split: str,
    store_path: Path,
    out_path: Path,
    confirm_exam: bool,
    no_glossary: bool,
) -> int:
    """Run lexical_v2 on benchmark/v2/<split>/questions.jsonl and write JSONL responses."""
    if split not in baseline.VALID_SPLITS:
        raise LexicalV2Error(f"invalid split {split!r}; expected 'dev' or 'exam'")
    if split == "exam" and not confirm_exam:
        raise LexicalV2Error("refusing to run on exam split without --confirm-exam")
    if out_path.exists():
        raise LexicalV2Error(f"output file already exists: {out_path}")

    vocabulary = load_vocabulary(root / DEFAULT_VOCAB_RELPATH)
    questions_path = root / "benchmark" / "v2" / split / "questions.jsonl"
    questions = baseline.load_questions(questions_path)

    if not store_path.is_file():
        raise LexicalV2Error(f"missing store database: {store_path}")

    rows: list[dict[str, str]] = []
    with tools.Toolbox(store_path) as toolbox:
        for qid, text in questions:
            resp = answer(toolbox, text, vocabulary, use_glossary=not no_glossary)
            rows.append({"id": qid, "response": json.dumps(resp, ensure_ascii=False)})

    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    baseline._write_output_safely(out_path, payload)
    return len(rows)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """CLI entry point for lexical_v2."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Run non-AI lexical_v2 baseline on benchmark v2 questions."
    )
    parser.add_argument("--split", required=True, choices=["dev", "exam"])
    parser.add_argument("--store", required=True, help="Path to DuckDB store.")
    parser.add_argument("--out", required=True, help="Output JSONL file path.")
    parser.add_argument(
        "--no-glossary",
        action="store_true",
        help="Disable the EN-PT glossary.",
    )
    parser.add_argument(
        "--confirm-exam",
        action="store_true",
        help="Confirm running on the exam split.",
    )
    args = parser.parse_args(argv)
    try:
        count = run_lexical_v2(
            root=root,
            split=args.split,
            store_path=Path(args.store),
            out_path=Path(args.out),
            confirm_exam=args.confirm_exam,
            no_glossary=args.no_glossary,
        )
    except (
        LexicalV2Error,
        baseline.BaselineError,
        tools.ToolError,
        tools.duckdb.Error,
        UnicodeError,
        OSError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {count} responses to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
