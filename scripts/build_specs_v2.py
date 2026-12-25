"""Build deterministic v2 benchmark specifications and exact answers (Blocks R and D).

Usage:
    .venv\\Scripts\\python.exe scripts/build_specs_v2.py --calc benchmark/v1/inputs --restated build/restated_py/restated.csv --out build/specs_v2_py
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from build_benchmark import (
    AMOUNT_MARGIN_FACTOR,
    AMOUNT_METRICS,
    RATIO_MARGIN_MIN,
    RATIO_METRICS,
    BenchmarkError,
    Company,
    assign_ids,
    filter_eligible,
    generate_drafts,
    has_nonzero_metric,
    load_calc_data,
    load_seed,
    sha256_text,
)
from calc import CalcError, format_amount, parse_decimal

ROOT = Path(__file__).resolve().parents[1]

BENCHMARK_VERSION = "v2"
BLOCK_D_DATE = "2025-12-31"
RESTATED_DATE = "2024-12-31"
RESTATED_HEADER = ["company_id", "metric", "filed_2024", "filed_2025"]
RESTATED_MIN_FACTOR = Decimal("0.001")
COUNT_ASSET_GROWTH_MIN = Decimal("0.001")

TRAP_FIRST_METRICS: dict[str, tuple[str, str, str]] = {
    "sec": ("total_assets", "net_income", "operating_cash_flow"),
    "cvm": ("total_assets", "total_assets", "asset_growth"),
}
RESTATED_METRICS: tuple[str, ...] = (
    "total_assets",
    "current_assets",
    "current_liabilities",
    "equity",
    "net_income",
    "revenue",
)
TWO_STEP_PAIRS: tuple[tuple[str, str], ...] = (
    ("total_assets", "current_ratio"),
    ("net_income", "current_ratio"),
    ("operating_cash_flow", "current_ratio"),
    ("equity", "current_ratio"),
    ("total_assets", "return_on_assets"),
    ("net_income", "equity_ratio"),
    ("operating_cash_flow", "return_on_assets"),
    ("asset_growth", "current_ratio"),
    ("total_assets", "equity_ratio"),
    ("net_income", "asset_growth"),
)
COUNT_METRICS: tuple[str, str, str] = (
    "net_income",
    "operating_cash_flow",
    "asset_growth",
)
CROSS_METRICS: tuple[str, str] = ("current_ratio", "asset_growth")


class SpecsError(Exception):
    """Raised when v2 spec generation fails validation or runs out of candidates."""


@dataclass(frozen=True)
class V2Item:
    split: str
    block: str
    qtype: str
    source: str
    n: int
    metric: str
    first_metric: str | None
    condition: str | None
    date: str
    companies: tuple[Company, ...]
    status: str
    value: str | None
    company: str | None
    reason: str | None
    v1_id: str | None


def load_restated_data(path: Path) -> dict[tuple[str, str], tuple[Decimal, Decimal]]:
    """Load and validate restated.csv into {(company_id, metric): (filed_2024, filed_2025)}."""
    if not path.is_file():
        raise SpecsError(f"missing restated file: {path}")
    restated: dict[tuple[str, str], tuple[Decimal, Decimal]] = {}
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != RESTATED_HEADER:
            raise SpecsError(f"{path}: unexpected header {reader.fieldnames!r}")
        for line_no, row in enumerate(reader, 2):
            key = (row["company_id"], row["metric"])
            if key in restated:
                raise SpecsError(f"{path}:{line_no}: duplicate restated key {key!r}")
            v24 = parse_decimal(row["filed_2024"], f"{path}:{line_no}:filed_2024")
            v25 = parse_decimal(row["filed_2025"], f"{path}:{line_no}:filed_2025")
            restated[key] = (v24, v25)
    return restated


def has_sufficient_margin(top: Decimal, second: Decimal, metric: str) -> bool:
    """Return True when top beats second by at least 1% of |top| (amount) or 0.001 (ratio)."""
    diff = top - second
    if metric in AMOUNT_METRICS:
        return diff >= abs(top) * AMOUNT_MARGIN_FACTOR
    if metric in RATIO_METRICS:
        return diff >= RATIO_MARGIN_MIN
    raise SpecsError(f"unknown metric for margin check: {metric!r}")


def order_v2_companies(
    companies: list[Company], seed: str, uso: str, source: str
) -> list[Company]:
    """Order eligible companies by SHA-256 of '{seed}:v2:{uso}:{source}:{company_id}'."""
    return sorted(
        companies,
        key=lambda c: sha256_text(f"{seed}:v2:{uso}:{source}:{c.company_id}"),
    )


def order_question_companies(
    companies: list[Company],
    seed: str,
    qtype: str,
    split: str,
    source: str,
    i: int,
) -> tuple[Company, ...]:
    """Order the companies listed in a Block D question deterministically."""
    return tuple(
        sorted(
            companies,
            key=lambda c: sha256_text(
                f"{seed}:v2:list:{qtype}:{split}:{source}:{i}:{c.company_id}"
            ),
        )
    )


def _group_winner_if_margin(
    group: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    metric: str,
) -> Company | None:
    values = [facts[(c.source, c.company_id, metric)][1] for c in group]
    ranked = sorted(range(len(group)), key=lambda idx: values[idx], reverse=True)
    top_idx, second_idx = ranked[0], ranked[1]
    if has_sufficient_margin(values[top_idx], values[second_idx], metric):
        return group[top_idx]
    return None


def trap_first_metric(source: str, i: int) -> str:
    return TRAP_FIRST_METRICS[source][i % 3]


def two_step_pair(split: str, i: int) -> tuple[str, str]:
    pair_idx = i if split == "exam" else i * 5
    return TWO_STEP_PAIRS[pair_idx]


def count_target(source: str, i: int) -> int:
    offset = 0 if source == "sec" else 2
    return 1 + (i + offset) % 4


def _mark_used(used: set[tuple[str, str]], group: list[Company]) -> None:
    for comp in group:
        used.add((comp.source, comp.company_id))


def pick_trap(
    top_ordered: list[Company],
    peer_ordered: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    used: set[tuple[str, str]],
    seed: str,
    split: str,
    source: str,
    i: int,
) -> V2Item:
    first_metric = trap_first_metric(source, i)
    tops = [
        c
        for c in top_ordered
        if (source, c.company_id) not in used
        and c.missing_current_ratio == 1
        and has_nonzero_metric(facts, source, c.company_id, first_metric)
    ]
    peers = [
        c
        for c in peer_ordered
        if (source, c.company_id) not in used
        and c.missing_current_ratio == 0
        and has_nonzero_metric(facts, source, c.company_id, first_metric)
        and has_nonzero_metric(facts, source, c.company_id, "current_ratio")
    ]
    for top_comp in tops:
        top_val = facts[(source, top_comp.company_id, first_metric)][1]
        for start in range(0, len(peers) - 3, 4):
            peer_group = peers[start : start + 4]
            second_val = max(
                facts[(source, p.company_id, first_metric)][1] for p in peer_group
            )
            if has_sufficient_margin(top_val, second_val, first_metric):
                selected = [top_comp, *peer_group]
                _mark_used(used, selected)
                ordered = order_question_companies(selected, seed, "trap", split, source, i)
                return V2Item(
                    split=split,
                    block="D",
                    qtype="trap",
                    source=source,
                    n=i,
                    metric="current_ratio",
                    first_metric=first_metric,
                    condition=None,
                    date=BLOCK_D_DATE,
                    companies=ordered,
                    status="no_answer",
                    value=None,
                    company=None,
                    reason="missing_last_step",
                    v1_id=None,
                )
    raise SpecsError(f"not enough candidates for trap ({source}, {split}, i={i})")


def pick_restated(
    ordered: list[Company],
    restated_data: dict[tuple[str, str], tuple[Decimal, Decimal]],
    used: set[tuple[str, str]],
    seed: str,
    split: str,
    i: int,
) -> V2Item:
    metric = RESTATED_METRICS[i % 6]
    for comp in ordered:
        if ("cvm", comp.company_id) in used:
            continue
        pair = restated_data.get((comp.company_id, metric))
        if pair is None:
            continue
        filed_2024, filed_2025 = pair
        if filed_2024 == 0:
            continue
        diff = filed_2025 - filed_2024
        if abs(diff) > RESTATED_MIN_FACTOR * abs(filed_2024):
            _mark_used(used, [comp])
            return V2Item(
                split=split,
                block="D",
                qtype="restated",
                source="cvm",
                n=i,
                metric=metric,
                first_metric=None,
                condition=None,
                date=RESTATED_DATE,
                companies=(comp,),
                status="answered",
                value=format_amount(diff),
                company=None,
                reason=None,
                v1_id=None,
            )
    raise SpecsError(f"not enough candidates for restated (cvm, {split}, i={i})")


def pick_two_step(
    ordered: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    used: set[tuple[str, str]],
    seed: str,
    split: str,
    source: str,
    i: int,
) -> V2Item:
    first_metric, metric = two_step_pair(split, i)
    available = [
        c
        for c in ordered
        if (source, c.company_id) not in used
        and has_nonzero_metric(facts, source, c.company_id, first_metric)
        and has_nonzero_metric(facts, source, c.company_id, metric)
    ]
    for start in range(0, len(available) - 4, 5):
        group = available[start : start + 5]
        winner = _group_winner_if_margin(group, facts, first_metric)
        if winner is not None:
            _mark_used(used, group)
            companies = order_question_companies(group, seed, "two_step", split, source, i)
            return V2Item(
                split=split,
                block="D",
                qtype="two_step",
                source=source,
                n=i,
                metric=metric,
                first_metric=first_metric,
                condition=None,
                date=BLOCK_D_DATE,
                companies=companies,
                status="answered",
                value=facts[(source, winner.company_id, metric)][0],
                company=None,
                reason=None,
                v1_id=None,
            )
    raise SpecsError(f"not enough candidates for two_step ({source}, {split}, i={i})")


def pick_count(
    ordered: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    used: set[tuple[str, str]],
    seed: str,
    split: str,
    source: str,
    i: int,
) -> V2Item:
    metric = COUNT_METRICS[i % 3]
    target = count_target(source, i)
    negatives: list[Company] = []
    positives: list[Company] = []
    for comp in ordered:
        if (source, comp.company_id) in used:
            continue
        if not has_nonzero_metric(facts, source, comp.company_id, metric):
            continue
        val = facts[(source, comp.company_id, metric)][1]
        if metric == "asset_growth" and abs(val) < COUNT_ASSET_GROWTH_MIN:
            continue
        if val < 0:
            negatives.append(comp)
        else:
            positives.append(comp)
    needed_pos = 5 - target
    if len(negatives) < target or len(positives) < needed_pos:
        raise SpecsError(f"not enough candidates for count ({source}, {split}, i={i})")
    selected = [*negatives[:target], *positives[:needed_pos]]
    _mark_used(used, selected)
    companies = order_question_companies(selected, seed, "count", split, source, i)
    return V2Item(
        split=split,
        block="D",
        qtype="count",
        source=source,
        n=i,
        metric=metric,
        first_metric=None,
        condition="negative",
        date=BLOCK_D_DATE,
        companies=companies,
        status="answered",
        value=str(target),
        company=None,
        reason=None,
        v1_id=None,
    )


def pick_cross(
    sec_ordered: list[Company],
    cvm_ordered: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    used: set[tuple[str, str]],
    seed: str,
    split: str,
    i: int,
) -> V2Item:
    metric = CROSS_METRICS[(i // 2) % 2]
    wanted_source = "sec" if i % 2 == 0 else "cvm"
    sec_avail = [
        c
        for c in sec_ordered
        if ("sec", c.company_id) not in used
        and has_nonzero_metric(facts, "sec", c.company_id, metric)
    ]
    cvm_avail = [
        c
        for c in cvm_ordered
        if ("cvm", c.company_id) not in used
        and has_nonzero_metric(facts, "cvm", c.company_id, metric)
    ]
    n_groups = min(len(sec_avail) // 2, len(cvm_avail) // 2)
    for j in range(n_groups):
        group = [
            sec_avail[2 * j],
            sec_avail[2 * j + 1],
            cvm_avail[2 * j],
            cvm_avail[2 * j + 1],
        ]
        winner = _group_winner_if_margin(group, facts, metric)
        if winner is not None and winner.source == wanted_source:
            _mark_used(used, group)
            companies = order_question_companies(group, seed, "cross", split, "both", i)
            return V2Item(
                split=split,
                block="D",
                qtype="cross",
                source="both",
                n=i,
                metric=metric,
                first_metric=None,
                condition=None,
                date=BLOCK_D_DATE,
                companies=companies,
                status="answered",
                value=None,
                company=winner.company_id,
                reason=None,
                v1_id=None,
            )
    raise SpecsError(f"not enough candidates for cross (both, {split}, i={i})")


def generate_block_r(
    companies: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    seed: str,
) -> dict[str, list[V2Item]]:
    """Regenerate the 240 v1 items in memory as Block R."""
    comp_lookup = {(c.source, c.company_id): c for c in companies}
    v1_drafts = generate_drafts(companies, facts, seed)
    result: dict[str, list[V2Item]] = {"exam": [], "dev": []}
    for split in ("exam", "dev"):
        for v1_id, item in assign_ids(v1_drafts[split], seed, split):
            item_companies = tuple(
                comp_lookup[(item.source, cid)] for cid in item.company_ids
            )
            result[split].append(
                V2Item(
                    split=split,
                    block="R",
                    qtype=item.qtype,
                    source=item.source,
                    n=item.index,
                    metric=item.metric,
                    first_metric=None,
                    condition=None,
                    date=item.date,
                    companies=item_companies,
                    status=item.status,
                    value=item.value,
                    company=item.company,
                    reason=item.reason,
                    v1_id=v1_id,
                )
            )
    return result


def generate_block_d(
    companies: list[Company],
    facts: dict[tuple[str, str, str], tuple[str, Decimal]],
    restated_data: dict[tuple[str, str], tuple[Decimal, Decimal]],
    seed: str,
) -> dict[str, list[V2Item]]:
    """Generate the 120 Block D items in strict order: trap, restated, two_step, count, cross."""
    eligible = {
        src: [
            c
            for c in filter_eligible(companies, facts, src)
            if c.closing_date == BLOCK_D_DATE
        ]
        for src in ("sec", "cvm")
    }
    used: set[tuple[str, str]] = set()
    result: dict[str, list[V2Item]] = {"exam": [], "dev": []}

    # 1. trap (sec 10+2, cvm 10+2)
    for src in ("sec", "cvm"):
        top_ord = order_v2_companies(eligible[src], seed, "trap_top", src)
        peer_ord = order_v2_companies(eligible[src], seed, "trap_peer", src)
        for split, count in (("exam", 10), ("dev", 2)):
            for i in range(count):
                result[split].append(
                    pick_trap(top_ord, peer_ord, facts, used, seed, split, src, i)
                )

    # 2. restated (cvm 20+4)
    restated_ord = order_v2_companies(eligible["cvm"], seed, "restated", "cvm")
    for split, count in (("exam", 20), ("dev", 4)):
        for i in range(count):
            result[split].append(
                pick_restated(restated_ord, restated_data, used, seed, split, i)
            )

    # 3. two_step (sec 10+2, cvm 10+2)
    for src in ("sec", "cvm"):
        ts_ord = order_v2_companies(eligible[src], seed, "two_step", src)
        for split, count in (("exam", 10), ("dev", 2)):
            for i in range(count):
                result[split].append(
                    pick_two_step(ts_ord, facts, used, seed, split, src, i)
                )

    # 4. count (sec 10+2, cvm 10+2)
    for src in ("sec", "cvm"):
        cnt_ord = order_v2_companies(eligible[src], seed, "count", src)
        for split, count in (("exam", 10), ("dev", 2)):
            for i in range(count):
                result[split].append(
                    pick_count(cnt_ord, facts, used, seed, split, src, i)
                )

    # 5. cross (both 20+4)
    sec_cross = order_v2_companies(eligible["sec"], seed, "cross", "sec")
    cvm_cross = order_v2_companies(eligible["cvm"], seed, "cross", "cvm")
    for split, count in (("exam", 20), ("dev", 4)):
        for i in range(count):
            result[split].append(
                pick_cross(sec_cross, cvm_cross, facts, used, seed, split, i)
            )

    return result


def assign_v2_ids(
    items: list[V2Item], seed: str, split: str
) -> list[tuple[str, V2Item]]:
    """Order split items by SHA-256 of '{seed}:v2:id:{split}:{block}:{type}:{source}:{n}'."""
    ordered = sorted(
        items,
        key=lambda it: sha256_text(
            f"{seed}:v2:id:{split}:{it.block}:{it.qtype}:{it.source}:{it.n}"
        ),
    )
    return [
        (f"{BENCHMARK_VERSION}-{split}-{idx:03d}", item)
        for idx, item in enumerate(ordered, 1)
    ]


def _format_spec_record(qid: str, item: V2Item) -> dict[str, Any]:
    return {
        "id": qid,
        "block": item.block,
        "type": item.qtype,
        "source": item.source,
        "metric": item.metric,
        "first_metric": item.first_metric,
        "condition": item.condition,
        "date": item.date,
        "companies": [
            {"source": c.source, "company_id": c.company_id, "name": c.name}
            for c in item.companies
        ],
    }


def _format_answer_record(qid: str, item: V2Item) -> dict[str, Any]:
    return {
        "id": qid,
        "status": item.status,
        "value": item.value,
        "company": item.company,
        "block": item.block,
        "source": item.source,
        "type": item.qtype,
        "reason": item.reason,
        "metric": item.metric,
        "date": item.date,
        "company_ids": [c.company_id for c in item.companies],
        "v1_id": item.v1_id,
    }


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    lines = [json.dumps(rec, ensure_ascii=False) for rec in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def build_specs(
    root: Path, calc_dir: Path, restated_path: Path, out_dir: Path
) -> tuple[int, int]:
    """Validate inputs, generate Blocks R and D in memory, and write exam/dev JSONL files."""
    if out_dir.exists():
        raise SpecsError(f"output directory already exists: {out_dir}")
    seed = load_seed(root / "data" / "manifest.json")
    companies, facts = load_calc_data(calc_dir)
    restated_data = load_restated_data(restated_path)

    block_r = generate_block_r(companies, facts, seed)
    block_d = generate_block_d(companies, facts, restated_data, seed)

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=".specs_v2_tmp_", dir=out_dir.parent))
    counts: dict[str, int] = {}
    try:
        for split in ("exam", "dev"):
            split_dir = tmp_dir / split
            split_dir.mkdir()
            assigned = assign_v2_ids([*block_r[split], *block_d[split]], seed, split)
            specs = [_format_spec_record(qid, item) for qid, item in assigned]
            answers = [_format_answer_record(qid, item) for qid, item in assigned]
            _write_jsonl(split_dir / "specs.jsonl", specs)
            _write_jsonl(split_dir / "answers.jsonl", answers)
            counts[split] = len(assigned)
        tmp_dir.rename(out_dir)
    except BaseException as exc:
        try:
            shutil.rmtree(tmp_dir)
        except OSError as cleanup_exc:
            exc.add_note(f"cleanup failed for {tmp_dir}: {cleanup_exc}")
        raise

    return counts["exam"], counts["dev"]


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(
        description="Build deterministic v2 benchmark specs and answers."
    )
    parser.add_argument(
        "--calc", required=True, help="Directory with companies.csv and facts.csv"
    )
    parser.add_argument("--restated", required=True, help="Path to restated.csv")
    parser.add_argument(
        "--out", required=True, help="Output directory (must not exist)"
    )
    args = parser.parse_args(argv)
    try:
        exam_n, dev_n = build_specs(
            root, Path(args.calc), Path(args.restated), Path(args.out)
        )
    except (SpecsError, BenchmarkError, CalcError, OSError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    print(f"OK  wrote {exam_n} exam and {dev_n} dev specs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
