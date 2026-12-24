"""Build the deterministic evaluation benchmark from calculation CSV outputs.

Usage:
    .venv\\Scripts\\python.exe scripts/build_benchmark.py --calc build/calc_python --out build/benchmark
"""
from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import hashlib
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from data import sha256

ROOT = Path(__file__).resolve().parents[1]

BENCHMARK_VERSION = "v1"
MIN_TOTAL_ASSETS = Decimal("1000000")
AMOUNT_MARGIN_FACTOR = Decimal("0.01")
RATIO_MARGIN_MIN = Decimal("0.001")
COMPARISON_GROUP_SIZE = 5
COMPARISON_CLOSING_DATE = "2025-12-31"

EXCLUDED_COMPANIES: dict[str, frozenset[str]] = {
    "sec": frozenset({"1439725", "945841"}),
    "cvm": frozenset(
        {
            "06.626.253/0001-51",
            "32.021.201/0001-61",
            "42.737.954/0001-21",
            "32.681.371/0001-72",
            "04.423.567/0001-21",
            "92.702.067/0001-96",
        }
    ),
}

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
FLOW_WHEN_METRICS: frozenset[str] = frozenset(
    {
        "net_income",
        "operating_cash_flow",
        "revenue",
        "return_on_assets",
        "asset_growth",
        "net_margin",
    }
)

DIRECT_METRICS: dict[str, tuple[str, ...]] = {
    "sec": (
        "total_assets",
        "total_assets_prev",
        "current_assets",
        "current_liabilities",
        "equity",
        "cash",
        "net_income",
        "operating_cash_flow",
    ),
    "cvm": (
        "total_assets",
        "total_assets_prev",
        "current_assets",
        "current_liabilities",
        "equity",
        "cash",
        "net_income",
        "operating_cash_flow",
        "revenue",
    ),
}
CALCULATION_METRICS: dict[str, tuple[str, ...]] = {
    "sec": ("current_ratio", "return_on_assets", "equity_ratio", "asset_growth"),
    "cvm": (
        "current_ratio",
        "return_on_assets",
        "equity_ratio",
        "asset_growth",
        "net_margin",
    ),
}
COMPARISON_METRICS: tuple[str, ...] = (
    "total_assets",
    "net_income",
    "operating_cash_flow",
    "return_on_assets",
    "equity_ratio",
)

SOURCE_EQUITY_LABEL: dict[str, str] = {
    "sec": "stockholders' equity attributable to the parent (excluding non-controlling interests)",
    "cvm": "consolidated equity (including non-controlling interests)",
}
SOURCE_NET_INCOME_LABEL: dict[str, str] = {
    "sec": "net income attributable to the parent",
    "cvm": "consolidated net income (including non-controlling interests)",
}

AMOUNT_VERB_LABEL: dict[str, tuple[str, str]] = {
    "total_assets": ("were", "total assets"),
    "total_assets_prev": ("were", "total assets"),
    "current_assets": ("were", "total current assets"),
    "current_liabilities": ("were", "total current liabilities"),
    "cash": ("were", "cash and cash equivalents on the balance sheet"),
    "equity": ("was", "{equity}"),
    "net_income": ("was", "{net_income}"),
    "operating_cash_flow": ("was", "net cash from operating activities"),
    "revenue": ("was", "net revenue from sales of goods and services"),
}

RATIO_LABEL_DEF: dict[str, tuple[str, str]] = {
    "current_ratio": (
        "current ratio",
        "total current assets divided by total current liabilities",
    ),
    "return_on_assets": (
        "return on assets",
        "{net_income} divided by total assets at year end",
    ),
    "equity_ratio": (
        "equity ratio",
        "{equity} divided by total assets",
    ),
    "asset_growth": (
        "total asset growth",
        "total assets at year end divided by total assets one year earlier, minus one, "
        "both as reported in that filing",
    ),
    "net_margin": (
        "net margin",
        "{net_income} divided by net revenue from sales of goods and services",
    ),
}

PURPOSE_SPECS: dict[str, list[tuple[str, str, int, int]]] = {
    "sec": [
        ("missing_account", "no_answer", 15, 3),
        ("comparison", "comparison", 25, 5),
        ("direct", "direct", 25, 5),
        ("calculation", "calculation", 25, 5),
        ("missing_year", "no_answer", 10, 2),
    ],
    "cvm": [
        ("missing_account", "no_answer", 10, 2),
        ("comparison", "comparison", 25, 5),
        ("direct", "direct", 25, 5),
        ("calculation", "calculation", 25, 5),
        ("missing_year", "no_answer", 15, 3),
    ],
}


class BenchmarkError(Exception):
    """Raised when benchmark generation cannot proceed."""


@dataclass(frozen=True)
class Company:
    source: str
    company_id: str
    name: str
    closing_date: str
    missing_current_ratio: int
    missing_2022: int


@dataclass(frozen=True)
class DraftItem:
    split: str
    source: str
    qtype: str
    index: int
    question: str
    status: str
    value: str | None
    company: str | None
    reason: str | None
    metric: str
    date: str
    company_ids: tuple[str, ...]


def sha256_text(text: str) -> str:
    """Return lowercase hex SHA-256 of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_seed(manifest_path: Path) -> str:
    """Compute seed from data/manifest.json raw bytes; reject any CR byte."""
    if not manifest_path.is_file():
        raise BenchmarkError(f"missing manifest: {manifest_path}")
    raw = manifest_path.read_bytes()
    if b"\r" in raw:
        raise BenchmarkError(f"{manifest_path} contains CR (\\r) bytes")
    return hashlib.sha256(raw).hexdigest()


COMPANIES_HEADER = [
    "source",
    "company_id",
    "name",
    "closing_date",
    "missing_current_ratio",
    "missing_2022",
]
FACTS_HEADER = ["source", "company_id", "metric", "value"]


def load_calc_data(
    calc_dir: Path,
) -> tuple[list[Company], dict[tuple[str, str, str], tuple[str, Decimal]]]:
    """Load and validate companies.csv and facts.csv from calc_dir."""
    comp_path = calc_dir / "companies.csv"
    facts_path = calc_dir / "facts.csv"
    if not comp_path.is_file() or not facts_path.is_file():
        raise BenchmarkError(f"{calc_dir} must contain companies.csv and facts.csv")

    companies: list[Company] = []
    with open(comp_path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COMPANIES_HEADER:
            raise BenchmarkError(f"{comp_path}: unexpected header {reader.fieldnames!r}")
        for line_no, row in enumerate(reader, 2):
            if row["missing_current_ratio"] not in ("0", "1") or row["missing_2022"] not in ("0", "1"):
                raise BenchmarkError(f"{comp_path}:{line_no}: invalid missing flag value")
            companies.append(
                Company(
                    source=row["source"],
                    company_id=row["company_id"],
                    name=row["name"],
                    closing_date=row["closing_date"],
                    missing_current_ratio=int(row["missing_current_ratio"]),
                    missing_2022=int(row["missing_2022"]),
                )
            )

    facts: dict[tuple[str, str, str], tuple[str, Decimal]] = {}
    with open(facts_path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FACTS_HEADER:
            raise BenchmarkError(f"{facts_path}: unexpected header {reader.fieldnames!r}")
        for line_no, row in enumerate(reader, 2):
            raw_val = row["value"]
            try:
                dec_val = Decimal(raw_val)
            except InvalidOperation as exc:
                raise BenchmarkError(
                    f"{facts_path}:{line_no}: invalid decimal {raw_val!r}"
                ) from exc
            facts[(row["source"], row["company_id"], row["metric"])] = (raw_val, dec_val)

    return companies, facts


def has_nonzero_metric(
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    source: str,
    company_id: str,
    metric: str,
) -> bool:
    """Return True if (source, company_id, metric) exists and is not zero."""
    entry = facts.get((source, company_id, metric))
    return entry is not None and entry[1] != 0


def filter_eligible(
    companies: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    source: str,
) -> list[Company]:
    """Keep companies for source with total_assets >= 1,000,000 and not excluded."""
    excluded = EXCLUDED_COMPANIES[source]
    eligible: list[Company] = []
    for comp in companies:
        if comp.source != source or comp.company_id in excluded:
            continue
        ta = facts.get((source, comp.company_id, "total_assets"))
        if ta is not None and ta[1] >= MIN_TOTAL_ASSETS:
            eligible.append(comp)
    return eligible


def order_companies(companies: list[Company], seed: str, purpose: str) -> list[Company]:
    """Sort companies ascending by SHA-256 of '{seed}:{purpose}:{source}:{company_id}'."""
    return sorted(
        companies,
        key=lambda c: sha256_text(f"{seed}:{purpose}:{c.source}:{c.company_id}"),
    )


def question_date(closing_iso: str, purpose: str, metric: str) -> str:
    """Compute the question date from closing_date, purpose and metric."""
    closing = dt.date.fromisoformat(closing_iso)
    if metric == "total_assets_prev":
        year = closing.year - 1
        day = calendar.monthrange(year, closing.month)[1]
        return dt.date(year, closing.month, day).isoformat()
    if purpose == "missing_year":
        day = calendar.monthrange(2022, closing.month)[1]
        return dt.date(2022, closing.month, day).isoformat()
    return closing_iso


def _expand_source_terms(template: str, source: str) -> str:
    return template.format(
        equity=SOURCE_EQUITY_LABEL[source],
        net_income=SOURCE_NET_INCOME_LABEL[source],
    )


def _when_clause(metric: str, date_iso: str) -> str:
    if metric in FLOW_WHEN_METRICS:
        return f"for the fiscal year ended {date_iso}"
    return f"at {date_iso}"


def render_single_question(
    company: Company, purpose: str, metric: str, date_iso: str
) -> str:
    """Render question text for direct, calculation, missing_account or missing_year."""
    source = company.source
    if source == "sec":
        prefix = f"According to the 10-K filing of {company.name} (CIK {company.company_id}), "
        currency = "USD"
    else:
        prefix = (
            f"According to the consolidated 2025 annual statements (DFP) of "
            f"{company.name} (CNPJ {company.company_id}), "
        )
        currency = "BRL"

    when = _when_clause(metric, date_iso)
    if purpose in ("direct", "missing_year"):
        verb, raw_label = AMOUNT_VERB_LABEL[metric]
        label = _expand_source_terms(raw_label, source)
        return (
            f"{prefix}what {verb} its {label} {when}? "
            f"Give the exact amount in {currency}, in units, not thousands."
        )

    raw_label, raw_def = RATIO_LABEL_DEF[metric]
    label = _expand_source_terms(raw_label, source)
    definition = _expand_source_terms(raw_def, source)
    return (
        f"{prefix}what was its {label} {when}, defined as {definition}? "
        "Give a decimal rounded to 4 places."
    )


def render_comparison_question(
    group: list[Company], metric: str, date_iso: str
) -> str:
    """Render question text for a 5-company comparison question."""
    source = group[0].source
    when = _when_clause(metric, date_iso)

    if metric in AMOUNT_METRICS:
        _, raw_label = AMOUNT_VERB_LABEL[metric]
        label = _expand_source_terms(raw_label, source)
        def_clause = ""
    else:
        raw_label, raw_def = RATIO_LABEL_DEF[metric]
        label = _expand_source_terms(raw_label, source)
        definition = _expand_source_terms(raw_def, source)
        def_clause = f", defined as {definition}"

    id_tag = "CIK" if source == "sec" else "CNPJ"
    company_list = "; ".join(f"{c.name} ({id_tag} {c.company_id})" for c in group)
    if source == "sec":
        return (
            f"According to their 10-K filings, which of these five companies had the highest "
            f"{label} {when}{def_clause}? {company_list}. Answer with the CIK."
        )
    return (
        f"According to their consolidated 2025 annual statements (DFP), which of these five "
        f"companies had the highest {label} {when}{def_clause}? "
        f"{company_list}. Answer with the CNPJ."
    )


def _passes_comparison_margin(values: list[Decimal], metric: str) -> bool:
    ranked = sorted(values, reverse=True)
    top, second = ranked[0], ranked[1]
    diff = top - second
    if metric in AMOUNT_METRICS:
        return diff >= abs(top) * AMOUNT_MARGIN_FACTOR
    return diff >= RATIO_MARGIN_MIN


def pick_comparison_group(
    ordered_candidates: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    metric: str,
    used: set[tuple[str, str]],
) -> tuple[list[Company], str]:
    """Pick the first qualifying 5-company group; discarded groups remain unused."""
    available = [
        c
        for c in ordered_candidates
        if (c.source, c.company_id) not in used
        and c.closing_date == COMPARISON_CLOSING_DATE
        and has_nonzero_metric(facts, c.source, c.company_id, metric)
    ]
    for start in range(0, len(available) - COMPARISON_GROUP_SIZE + 1, COMPARISON_GROUP_SIZE):
        group = available[start : start + COMPARISON_GROUP_SIZE]
        values = [facts[(c.source, c.company_id, metric)][1] for c in group]
        if _passes_comparison_margin(values, metric):
            for comp in group:
                used.add((comp.source, comp.company_id))
            winner_idx = max(range(COMPARISON_GROUP_SIZE), key=lambda idx: values[idx])
            return group, group[winner_idx].company_id

    raise BenchmarkError(
        f"not enough eligible companies for comparison on metric {metric!r}"
    )


def _pick_single_company(
    ordered: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    purpose: str,
    metric: str,
    used: set[tuple[str, str]],
) -> Company:
    for comp in ordered:
        key = (comp.source, comp.company_id)
        if key in used:
            continue
        if purpose == "missing_account" and comp.missing_current_ratio == 1:
            used.add(key)
            return comp
        if purpose == "missing_year" and comp.missing_2022 == 1:
            used.add(key)
            return comp
        if purpose in ("direct", "calculation") and has_nonzero_metric(
            facts, comp.source, comp.company_id, metric
        ):
            used.add(key)
            return comp
    raise BenchmarkError(
        f"not enough eligible companies for {purpose!r} on metric {metric!r}"
    )


def _metric_for_question(source: str, purpose: str, question_idx: int) -> str:
    if purpose == "missing_account":
        return "current_ratio"
    if purpose == "missing_year":
        return "total_assets"
    if purpose == "direct":
        pool = DIRECT_METRICS[source]
        return pool[question_idx % len(pool)]
    if purpose == "calculation":
        pool = CALCULATION_METRICS[source]
        return pool[question_idx % len(pool)]
    return COMPARISON_METRICS[question_idx % len(COMPARISON_METRICS)]


def _build_draft_item(
    ordered: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    used: set[tuple[str, str]],
    split: str,
    source: str,
    purpose: str,
    qtype: str,
    metric: str,
    seq_idx: int,
) -> DraftItem:
    if purpose == "comparison":
        group, winner = pick_comparison_group(ordered, facts, metric, used)
        date_iso = COMPARISON_CLOSING_DATE
        return DraftItem(
            split=split,
            source=source,
            qtype=qtype,
            index=seq_idx,
            question=render_comparison_question(group, metric, date_iso),
            status="answered",
            value=None,
            company=winner,
            reason=None,
            metric=metric,
            date=date_iso,
            company_ids=tuple(c.company_id for c in group),
        )

    comp = _pick_single_company(ordered, facts, purpose, metric, used)
    date_iso = question_date(comp.closing_date, purpose, metric)
    is_no_answer = qtype == "no_answer"
    raw_val = None if is_no_answer else facts[(source, comp.company_id, metric)][0]
    return DraftItem(
        split=split,
        source=source,
        qtype=qtype,
        index=seq_idx,
        question=render_single_question(comp, purpose, metric, date_iso),
        status="no_answer" if is_no_answer else "answered",
        value=raw_val,
        company=None,
        reason=purpose if is_no_answer else None,
        metric=metric,
        date=date_iso,
        company_ids=(comp.company_id,),
    )


def generate_drafts(
    companies: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    seed: str,
) -> dict[str, list[DraftItem]]:
    """Select all exam and dev questions across sec and cvm deterministically."""
    drafts: dict[str, list[DraftItem]] = {"exam": [], "dev": []}
    used: set[tuple[str, str]] = set()
    type_counters: dict[tuple[str, str, str], int] = defaultdict(int)

    for source in ("sec", "cvm"):
        eligible = filter_eligible(companies, facts, source)
        for purpose, qtype, exam_count, dev_count in PURPOSE_SPECS[source]:
            ordered = order_companies(eligible, seed, purpose)
            for split, count in (("exam", exam_count), ("dev", dev_count)):
                for i in range(count):
                    metric = _metric_for_question(source, purpose, i)
                    seq_idx = type_counters[(split, source, qtype)]
                    type_counters[(split, source, qtype)] = seq_idx + 1
                    drafts[split].append(
                        _build_draft_item(
                            ordered, facts, used, split, source, purpose, qtype, metric, seq_idx
                        )
                    )

    return drafts


def assign_ids(items: list[DraftItem], seed: str, split: str) -> list[tuple[str, DraftItem]]:
    """Order split items by SHA-256 of '{seed}:id:{split}:{source}:{type}:{n}' and assign IDs."""
    ordered = sorted(
        items,
        key=lambda d: sha256_text(
            f"{seed}:id:{split}:{d.source}:{d.qtype}:{d.index}"
        ),
    )
    return [
        (f"{BENCHMARK_VERSION}-{split}-{idx:03d}", item)
        for idx, item in enumerate(ordered, 1)
    ]


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(rec, ensure_ascii=False) for rec in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _format_answer_record(qid: str, item: DraftItem) -> dict[str, Any]:
    return {
        "id": qid,
        "status": item.status,
        "value": item.value,
        "company": item.company,
        "source": item.source,
        "type": item.qtype,
        "reason": item.reason,
        "metric": item.metric,
        "date": item.date,
        "company_ids": list(item.company_ids),
    }


def write_benchmark(
    out_dir: Path,
    calc_dir: Path,
    seed: str,
    drafts: dict[str, list[DraftItem]],
) -> None:
    """Write exam/dev jsonl files and meta.json in UTF-8 with LF endings."""
    out_dir.mkdir(parents=True, exist_ok=False)

    written_files: dict[str, str] = {}
    for split in ("exam", "dev"):
        assigned = assign_ids(drafts[split], seed, split)
        q_records = [{"id": qid, "question": item.question} for qid, item in assigned]
        a_records = [_format_answer_record(qid, item) for qid, item in assigned]
        q_rel = f"{split}/questions.jsonl"
        a_rel = f"{split}/answers.jsonl"
        _write_jsonl(out_dir / q_rel, q_records)
        _write_jsonl(out_dir / a_rel, a_records)
        written_files[q_rel] = sha256(out_dir / q_rel)
        written_files[a_rel] = sha256(out_dir / a_rel)

    meta = {
        "version": BENCHMARK_VERSION,
        "seed": seed,
        "inputs": {
            "companies.csv": sha256(calc_dir / "companies.csv"),
            "facts.csv": sha256(calc_dir / "facts.csv"),
        },
        "files": written_files,
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def build(root: Path, calc_dir: Path, out_dir: Path) -> tuple[int, int]:
    """Validate inputs, generate benchmark items in memory, and write output."""
    if out_dir.exists():
        raise BenchmarkError(f"output directory already exists: {out_dir}")
    seed = load_seed(root / "data" / "manifest.json")
    companies, facts = load_calc_data(calc_dir)
    drafts = generate_drafts(companies, facts, seed)
    write_benchmark(out_dir, calc_dir, seed, drafts)
    return len(drafts["exam"]), len(drafts["dev"])


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Build the deterministic evaluation benchmark from calculation CSVs."
    )
    parser.add_argument("--calc", required=True, help="Directory with companies.csv and facts.csv")
    parser.add_argument("--out", required=True, help="Output directory (must not exist)")
    args = parser.parse_args(argv)

    try:
        exam_n, dev_n = build(root, Path(args.calc), Path(args.out))
    except (BenchmarkError, OSError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    print(f"OK  wrote {exam_n} exam and {dev_n} dev questions to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
