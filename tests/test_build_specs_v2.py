"""Unit and integration tests for scripts/build_specs_v2.py (never reads data/raw/ or exam/)."""
from __future__ import annotations

import csv
import errno
import json
import shutil
import subprocess
import sys
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import build_benchmark  # noqa: E402
import build_specs_v2  # noqa: E402

COMPANIES_HEADER = build_benchmark.COMPANIES_HEADER
FACTS_HEADER = build_benchmark.FACTS_HEADER
RESTATED_HEADER = ["company_id", "metric", "filed_2024", "filed_2025"]

SPEC_KEYS = [
    "id",
    "block",
    "type",
    "source",
    "metric",
    "first_metric",
    "condition",
    "date",
    "companies",
]
ANSWER_KEYS = [
    "id",
    "status",
    "value",
    "company",
    "block",
    "source",
    "type",
    "reason",
    "metric",
    "date",
    "company_ids",
    "v1_id",
]


def _make_company(
    source: str,
    cid: str,
    name: str,
    *,
    closing: str = "2025-12-31",
    mcr: int = 0,
    m2022: int = 1,
) -> build_benchmark.Company:
    return build_benchmark.Company(
        source=source,
        company_id=cid,
        name=name,
        closing_date=closing,
        missing_current_ratio=mcr,
        missing_2022=m2022,
    )


def _fact_map(
    rows: list[tuple[str, str, str, str]],
) -> dict[tuple[str, str, str], tuple[str, Decimal]]:
    return {(s, c, m): (v, Decimal(v)) for s, c, m, v in rows}


def _write_synthetic_inputs(
    root: Path,
    calc_dir: Path,
    restated_path: Path,
    *,
    n_sec: int = 380,
    n_cvm: int = 380,
    manifest_text: str = '{"seed_test": "v2"}\n',
) -> tuple[Path, Path, Path]:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "manifest.json").write_bytes(manifest_text.encode("utf-8"))

    companies: list[list[str]] = []
    facts: list[list[str]] = []
    restated_rows: list[list[str]] = []

    for i in range(n_sec):
        cid = str(200000 + i)
        name = f"SEC CORP {i}"
        closing = "2025-12-31" if i < n_sec - 20 else "2025-03-31"
        mcr = "1" if i < 35 else "0"
        companies.append(["sec", cid, name, closing, mcr, "1"])

        # Spread values widely so consecutive groups have clear winners
        base = (i + 2) * 2_000_000
        if mcr == "1":
            # Give trap_top candidates very large first_metric values
            ta = 10_000_000_000 + i * 500_000_000
            ni = 2_000_000_000 + i * 100_000_000
            ocf = 3_000_000_000 + i * 150_000_000
        else:
            ta = base
            sign = -1 if i % 2 == 0 else 1
            ni = sign * (base // 10 + i * 17_000)
            ocf = (-sign) * (base // 8 + i * 13_000)

        ag = (
            Decimal("-0.05") - i * Decimal("0.002")
            if i % 2 == 0
            else Decimal("0.05") + i * Decimal("0.003")
        )
        cr = Decimal("1.50") + i * Decimal("0.025")
        roa = Decimal("0.04") + i * Decimal("0.003")
        eqr = Decimal("0.20") + i * Decimal("0.004")

        facts.extend(
            [
                ["sec", cid, "total_assets", str(ta)],
                ["sec", cid, "total_assets_prev", str(max(1, ta - 500_000))],
                ["sec", cid, "current_assets", str(base // 2)],
                ["sec", cid, "current_liabilities", str(base // 4)],
                ["sec", cid, "equity", str(base // 3 + i * 50_000)],
                ["sec", cid, "cash", str(base // 5)],
                ["sec", cid, "net_income", str(ni)],
                ["sec", cid, "operating_cash_flow", str(ocf)],
                ["sec", cid, "return_on_assets", f"{roa:.10f}"],
                ["sec", cid, "equity_ratio", f"{eqr:.10f}"],
                ["sec", cid, "asset_growth", f"{ag:.10f}"],
            ]
        )
        if mcr == "0":
            facts.append(["sec", cid, "current_ratio", f"{cr:.10f}"])

    # Include an excluded company and a low-asset company to verify filtering in D
    companies.append(["sec", "1439725", "EXCLUDED SEC", "2025-12-31", "0", "1"])
    facts.append(["sec", "1439725", "total_assets", "999999999999"])
    companies.append(["sec", "999999", "TINY SEC", "2025-12-31", "0", "1"])
    facts.append(["sec", "999999", "total_assets", "500000"])

    restated_metrics = (
        "total_assets",
        "current_assets",
        "current_liabilities",
        "equity",
        "net_income",
        "revenue",
    )
    for i in range(n_cvm):
        cid = f"{i // 10:02d}.{i % 10:03d}.000/0001-{(i % 89) + 10:02d}"
        name = f"AÇÚCAR CVM {i} S.A."
        closing = "2025-12-31" if i < n_cvm - 20 else "2025-06-30"
        mcr = "1" if i < 30 else "0"
        companies.append(["cvm", cid, name, closing, mcr, "1"])

        base = (i + 2) * 2_000_000
        if mcr == "1":
            ta = 10_000_000_000 + i * 500_000_000
            ni = 1_000_000_000 + i * 50_000_000
            ocf = 1_500_000_000 + i * 60_000_000
            ag = Decimal("5.00") + i * Decimal("0.20")
        else:
            ta = base
            sign = -1 if i % 2 == 0 else 1
            ni = sign * (base // 10 + i * 19_000)
            ocf = (-sign) * (base // 8 + i * 11_000)
            ag = (
                Decimal("-0.04") - i * Decimal("0.002")
                if i % 2 == 0
                else Decimal("0.06") + i * Decimal("0.004")
            )

        cr = Decimal("1.40") + i * Decimal("0.03")
        roa = Decimal("0.03") + i * Decimal("0.002")
        eqr = Decimal("0.15") + i * Decimal("0.003")
        nm = Decimal("0.07") + i * Decimal("0.002")

        facts.extend(
            [
                ["cvm", cid, "total_assets", str(ta)],
                ["cvm", cid, "total_assets_prev", str(max(1, ta - 400_000))],
                ["cvm", cid, "current_assets", str(base // 2)],
                ["cvm", cid, "current_liabilities", str(base // 4)],
                ["cvm", cid, "equity", str(base // 3 + i * 40_000)],
                ["cvm", cid, "cash", str(base // 5)],
                ["cvm", cid, "net_income", str(ni)],
                ["cvm", cid, "operating_cash_flow", str(ocf)],
                ["cvm", cid, "revenue", str(base // 2 + 100_000)],
                ["cvm", cid, "return_on_assets", f"{roa:.10f}"],
                ["cvm", cid, "equity_ratio", f"{eqr:.10f}"],
                ["cvm", cid, "asset_growth", f"{ag:.10f}"],
                ["cvm", cid, "net_margin", f"{nm:.10f}"],
            ]
        )
        if mcr == "0":
            facts.append(["cvm", cid, "current_ratio", f"{cr:.10f}"])

        for m in restated_metrics:
            f24 = 1_000_000 + i * 1000
            f25 = f24 + (50_000 if i % 2 == 0 else -50_000)
            restated_rows.append([cid, m, str(f24), str(f25)])

    calc_dir.mkdir(parents=True, exist_ok=True)
    with open(calc_dir / "companies.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COMPANIES_HEADER)
        w.writerows(sorted(companies))
    with open(calc_dir / "facts.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(FACTS_HEADER)
        w.writerows(sorted(facts))

    restated_path.parent.mkdir(parents=True, exist_ok=True)
    with open(restated_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(RESTATED_HEADER)
        w.writerows(sorted(restated_rows))

    return root, calc_dir, restated_path


# ------------------------------------------------------------------ margin rules


def test_margin_amount_and_ratio_boundaries_and_ties() -> None:
    # Amount: 1% of |top| inclusive
    assert build_specs_v2.has_sufficient_margin(Decimal("1000"), Decimal("990"), "total_assets")
    assert not build_specs_v2.has_sufficient_margin(Decimal("1000"), Decimal("990.01"), "total_assets")
    assert not build_specs_v2.has_sufficient_margin(Decimal("1000"), Decimal("1000"), "total_assets")
    assert not build_specs_v2.has_sufficient_margin(Decimal("990"), Decimal("1000"), "total_assets")
    # Negative amounts: |top| = 100, 1% = 1
    assert build_specs_v2.has_sufficient_margin(Decimal("-100"), Decimal("-101"), "net_income")
    assert not build_specs_v2.has_sufficient_margin(Decimal("-100"), Decimal("-100.99"), "net_income")

    # Ratio: 0.001 inclusive
    assert build_specs_v2.has_sufficient_margin(Decimal("1.500"), Decimal("1.499"), "current_ratio")
    assert not build_specs_v2.has_sufficient_margin(Decimal("1.500"), Decimal("1.4991"), "current_ratio")
    assert not build_specs_v2.has_sufficient_margin(Decimal("1.500"), Decimal("1.500"), "asset_growth")
    assert not build_specs_v2.has_sufficient_margin(Decimal("1.499"), Decimal("1.500"), "asset_growth")

    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.has_sufficient_margin(Decimal("10"), Decimal("1"), "unknown_metric")


# ------------------------------------------------------------------ trap


def test_trap_selection_reuses_discarded_peers_and_checks_rules() -> None:
    seed = "seed-trap"
    # T_NOT_MCR has mcr=0 and huge assets -> must be skipped from tops
    t_not_mcr = _make_company("sec", "TN", "NOT MCR", mcr=0)
    t0 = _make_company("sec", "T0", "TOP ZERO", mcr=1)
    t1 = _make_company("sec", "T1", "TOP ONE", mcr=1)
    t2 = _make_company("sec", "T2", "TOP TWO", mcr=1)
    t_zero = _make_company("sec", "TZ", "TOP ZERO VAL", mcr=1)

    # Leading peers that must be skipped:
    # - P_MCR1 has mcr=1 (even with current_ratio)
    # - P_NO_FM has zero first_metric (total_assets)
    # - P_NO_CR has zero current_ratio
    p_mcr1 = _make_company("sec", "PM", "PEER MCR1", mcr=1)
    p_no_fm = _make_company("sec", "PF", "PEER NO FM", mcr=0)
    p_no_cr = _make_company("sec", "PC", "PEER NO CR", mcr=0)
    valid_peers = [_make_company("sec", f"P{k}", f"PEER {k}", mcr=0) for k in range(9)]
    peers = [p_mcr1, p_no_fm, p_no_cr, *valid_peers]

    facts = _fact_map(
        [
            ("sec", "TN", "total_assets", "999999"),
            ("sec", "T0", "total_assets", "100"),
            ("sec", "T1", "total_assets", "500"),
            ("sec", "TZ", "total_assets", "0"),
            # Invalid peer entries
            ("sec", "PM", "total_assets", "10"),
            ("sec", "PM", "current_ratio", "1.5"),
            ("sec", "PF", "total_assets", "0"),
            ("sec", "PF", "current_ratio", "1.5"),
            ("sec", "PC", "total_assets", "10"),
            ("sec", "PC", "current_ratio", "0"),
            # Group 0 (P0..P3): P0 ties T1 (500), so rejected for T1
            ("sec", "P0", "total_assets", "500"),
            ("sec", "P0", "current_ratio", "1.5"),
            ("sec", "P1", "total_assets", "200"),
            ("sec", "P1", "current_ratio", "1.5"),
            ("sec", "P2", "total_assets", "200"),
            ("sec", "P2", "current_ratio", "1.5"),
            ("sec", "P3", "total_assets", "200"),
            ("sec", "P3", "current_ratio", "1.5"),
            # Group 1 (P4..P7): max is 495 => 500 - 495 = 5 >= 500*0.01 = 5 (passes!)
            ("sec", "P4", "total_assets", "495"),
            ("sec", "P4", "current_ratio", "1.5"),
            ("sec", "P5", "total_assets", "100"),
            ("sec", "P5", "current_ratio", "1.5"),
            ("sec", "P6", "total_assets", "100"),
            ("sec", "P6", "current_ratio", "1.5"),
            ("sec", "P7", "total_assets", "100"),
            ("sec", "P7", "current_ratio", "1.5"),
            # P8 leftover (9th valid peer)
            ("sec", "P8", "total_assets", "50"),
            ("sec", "P8", "current_ratio", "1.5"),
            # Second question (i=1, net_income): T2 beats discarded Group 0!
            ("sec", "T2", "net_income", "1000"),
            ("sec", "P0", "net_income", "100"),
            ("sec", "P1", "net_income", "100"),
            ("sec", "P2", "net_income", "100"),
            ("sec", "P3", "net_income", "100"),
        ]
    )

    used: set[tuple[str, str]] = set()
    item0 = build_specs_v2.pick_trap(
        top_ordered=[t_not_mcr, t_zero, t0, t1, t2],
        peer_ordered=peers,
        facts=facts,
        used=used,
        seed=seed,
        split="exam",
        source="sec",
        i=0,
    )
    assert item0.first_metric == "total_assets"
    assert item0.metric == "current_ratio"
    assert item0.status == "no_answer"
    assert item0.reason == "missing_last_step"
    assert item0.value is None
    assert item0.company is None
    assert item0.date == "2025-12-31"
    assert len(item0.companies) == 5
    assert set(c.company_id for c in item0.companies) == {"T1", "P4", "P5", "P6", "P7"}
    expected_list_0 = sorted(
        item0.companies,
        key=lambda c: build_benchmark.sha256_text(
            f"{seed}:v2:list:trap:exam:sec:0:{c.company_id}"
        ),
    )
    assert list(item0.companies) == expected_list_0
    # V2Item must be immutable (frozen dataclass)
    with pytest.raises(FrozenInstanceError):
        item0.status = "answered"  # type: ignore[misc]
    # Discarded Group 0 (P0..P3) must NOT be in used, so i=1 (net_income) can reuse it!
    for k in range(4):
        assert ("sec", f"P{k}") not in used

    item1 = build_specs_v2.pick_trap(
        top_ordered=[t_not_mcr, t_zero, t0, t1, t2],
        peer_ordered=peers,
        facts=facts,
        used=used,
        seed=seed,
        split="exam",
        source="sec",
        i=1,
    )
    assert item1.first_metric == "net_income"
    assert len(item1.companies) == 5
    assert set(c.company_id for c in item1.companies) == {"T2", "P0", "P1", "P2", "P3"}

    # Verify first_metric sequences for sec and cvm
    assert [build_specs_v2.trap_first_metric("sec", idx) for idx in range(4)] == [
        "total_assets",
        "net_income",
        "operating_cash_flow",
        "total_assets",
    ]
    assert [build_specs_v2.trap_first_metric("cvm", idx) for idx in range(4)] == [
        "total_assets",
        "total_assets",
        "asset_growth",
        "total_assets",
    ]

    # Leftover of 3 valid peers (7 peers where group 0 fails) must NOT form a 3-peer group
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_trap(
            top_ordered=[t1],
            peer_ordered=valid_peers[:7],
            facts=facts,
            used=set(),
            seed=seed,
            split="exam",
            source="sec",
            i=0,
        )


# ------------------------------------------------------------------ restated


def test_restated_threshold_strict_zero_and_sign() -> None:
    seed = "seed-restated"
    c_missing = _make_company("cvm", "C0", "NO DATA")
    c_zero24 = _make_company("cvm", "C1", "ZERO 24")
    c_boundary_up = _make_company("cvm", "C2", "EXACT BOUNDARY UP")
    c_boundary_down = _make_company("cvm", "C2B", "EXACT BOUNDARY DOWN")
    c_small = _make_company("cvm", "C3", "TOO SMALL")
    c_tight_up = _make_company("cvm", "C3B", "TIGHT UP OVER 2024")
    c_neg_diff = _make_company("cvm", "C4", "NEG DIFF")
    c_pos_diff = _make_company("cvm", "C5", "POS DIFF")
    c_rev = _make_company("cvm", "C6", "REV CO")

    restated_data = {
        ("C1", "total_assets"): (Decimal("0"), Decimal("500")),
        # |1001 - 1000| = 1 == 0.001 * |1000| -> must NOT pass (strict >)
        ("C2", "total_assets"): (Decimal("1000"), Decimal("1001")),
        # |999 - 1000| = 1 == 0.001 * |1000| (FAILS on filed_2024),
        # whereas 0.001 * |999| = 0.999 (would wrongly PASS if using filed_2025!)
        ("C2B", "total_assets"): (Decimal("1000"), Decimal("999")),
        ("C3", "total_assets"): (Decimal("-1000"), Decimal("-1000.5")),
        # |1001.0005 - 1000| = 1.0005 > 0.001 * |1000| = 1.000 (PASSES on filed_2024),
        # whereas 0.001 * |1001.0005| = 1.0010005 (would wrongly FAIL if using filed_2025!)
        ("C3B", "total_assets"): (Decimal("1000"), Decimal("1001.0005")),
        # |-1002.50 - (-1000)| = 2.5 > 0.001 * 1000 -> passes, diff = -2.5
        ("C4", "total_assets"): (Decimal("-1000"), Decimal("-1002.50")),
        # Next metric i=1 is current_assets
        ("C5", "current_assets"): (Decimal("10000"), Decimal("10250.00")),
        # Metric i=5 is revenue (tests % 6 rather than % 5)
        ("C6", "revenue"): (Decimal("5000"), Decimal("5200")),
    }
    used: set[tuple[str, str]] = set()
    ordered = [
        c_missing,
        c_zero24,
        c_boundary_up,
        c_boundary_down,
        c_small,
        c_tight_up,
        c_neg_diff,
        c_pos_diff,
        c_rev,
    ]

    item_tight = build_specs_v2.pick_restated(ordered, restated_data, used, seed, "exam", 0)
    assert item_tight.metric == "total_assets"
    assert item_tight.value == "1.0005"
    assert [c.company_id for c in item_tight.companies] == ["C3B"]
    assert ("cvm", "C3B") in used

    item0 = build_specs_v2.pick_restated(ordered, restated_data, used, seed, "exam", 0)
    assert item0.metric == "total_assets"
    assert item0.date == "2024-12-31"
    assert item0.source == "cvm"
    assert item0.status == "answered"
    assert item0.value == "-2.5"
    assert item0.company is None
    assert item0.reason is None
    assert [c.company_id for c in item0.companies] == ["C4"]
    assert ("cvm", "C4") in used

    item1 = build_specs_v2.pick_restated(ordered, restated_data, used, seed, "exam", 1)
    assert item1.metric == "current_assets"
    assert item1.value == "250"
    assert [c.company_id for c in item1.companies] == ["C5"]

    item5 = build_specs_v2.pick_restated(ordered, restated_data, used, seed, "exam", 5)
    assert item5.metric == "revenue"
    assert item5.value == "200"
    assert [c.company_id for c in item5.companies] == ["C6"]

    # Metric cycle
    assert [build_specs_v2.RESTATED_METRICS[i % 6] for i in range(7)] == [
        "total_assets",
        "current_assets",
        "current_liabilities",
        "equity",
        "net_income",
        "revenue",
        "total_assets",
    ]

    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_restated(ordered, restated_data, used, seed, "exam", 2)


# ------------------------------------------------------------------ two_step


def test_two_step_pairs_discarded_group_reused_and_raw_value_text() -> None:
    seed = "seed-twostep"
    c_zero_fm = _make_company("sec", "SZ", "ZERO FM")
    comps = [c_zero_fm, *[_make_company("sec", f"S{k}", f"CO {k}") for k in range(11)]]
    facts_rows: list[tuple[str, str, str, str]] = [
        # SZ has zero first_metric (total_assets) -> must be skipped
        ("sec", "SZ", "total_assets", "0"),
        ("sec", "SZ", "current_ratio", "1.9000000000"),
        # S0..S4: tie on total_assets (1000 vs 1000) -> discarded on i=0
        # but clear winner on net_income (S2 has 500 vs 100) -> reused on i=1!
        ("sec", "S0", "total_assets", "1000"),
        ("sec", "S0", "net_income", "100"),
        ("sec", "S0", "current_ratio", "1.1000000000"),
        ("sec", "S1", "total_assets", "1000"),
        ("sec", "S1", "net_income", "100"),
        ("sec", "S1", "current_ratio", "1.2000000000"),
        ("sec", "S2", "total_assets", "500"),
        ("sec", "S2", "net_income", "500"),
        ("sec", "S2", "current_ratio", "3.4500000000"),
        ("sec", "S3", "total_assets", "400"),
        ("sec", "S3", "net_income", "100"),
        ("sec", "S3", "current_ratio", "1.4000000000"),
        ("sec", "S4", "total_assets", "300"),
        ("sec", "S4", "net_income", "100"),
        ("sec", "S4", "current_ratio", "1.5000000000"),
        # S5..S9: S7 wins total_assets clearly (2000 vs 1000)
        ("sec", "S5", "total_assets", "1000"),
        ("sec", "S5", "current_ratio", "2.1000000000"),
        ("sec", "S6", "total_assets", "900"),
        ("sec", "S6", "current_ratio", "2.2000000000"),
        ("sec", "S7", "total_assets", "2000"),
        ("sec", "S7", "current_ratio", "4.2500000000"),
        ("sec", "S8", "total_assets", "800"),
        ("sec", "S8", "current_ratio", "2.4000000000"),
        ("sec", "S9", "total_assets", "700"),
        ("sec", "S9", "current_ratio", "2.5000000000"),
        # S10 is extra valid company (11th) so slice +5 vs +6 is caught
        ("sec", "S10", "total_assets", "100"),
        ("sec", "S10", "current_ratio", "2.6000000000"),
    ]
    facts = _fact_map(facts_rows)
    used: set[tuple[str, str]] = set()

    item0 = build_specs_v2.pick_two_step(comps, facts, used, seed, "exam", "sec", 0)
    assert item0.first_metric == "total_assets"
    assert item0.metric == "current_ratio"
    assert item0.status == "answered"
    assert item0.value == "4.2500000000"
    assert item0.company is None
    assert len(item0.companies) == 5
    assert set(c.company_id for c in item0.companies) == {"S5", "S6", "S7", "S8", "S9"}
    expected_list_0 = sorted(
        item0.companies,
        key=lambda c: build_benchmark.sha256_text(
            f"{seed}:v2:list:two_step:exam:sec:0:{c.company_id}"
        ),
    )
    assert list(item0.companies) == expected_list_0

    # Reuses discarded group S0..S4 on i=1 (net_income, current_ratio)
    item1 = build_specs_v2.pick_two_step(comps, facts, used, seed, "exam", "sec", 1)
    assert item1.first_metric == "net_income"
    assert item1.metric == "current_ratio"
    assert item1.value == "3.4500000000"
    assert len(item1.companies) == 5
    assert set(c.company_id for c in item1.companies) == {"S0", "S1", "S2", "S3", "S4"}

    # Verify all 10 exam pairs and both dev pairs (i * 5)
    expected_exam_pairs = [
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
    ]
    assert [build_specs_v2.two_step_pair("exam", idx) for idx in range(10)] == expected_exam_pairs
    assert build_specs_v2.two_step_pair("dev", 0) == expected_exam_pairs[0]
    assert build_specs_v2.two_step_pair("dev", 1) == expected_exam_pairs[5]

    # 9 valid companies where group 0 fails -> 4 leftover must fail loudly
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_two_step(comps[1:10], facts, set(), seed, "exam", "sec", 0)


# ------------------------------------------------------------------ count


def test_count_targets_asset_growth_threshold_and_order() -> None:
    seed = "seed-count"
    comps = [_make_company("sec", f"N{k}", f"CO {k}") for k in range(10)]
    facts = _fact_map(
        [
            # For i=2 -> asset_growth, sec d=0 -> t = 1 + (2+0)%4 = 3 negatives, 2 positives
            ("sec", "N0", "asset_growth", "-0.0009"),  # skipped (|val| < 0.001)
            ("sec", "N1", "asset_growth", "0.0009"),   # skipped
            ("sec", "N2", "asset_growth", "0"),        # skipped
            ("sec", "N3", "asset_growth", "-0.0010"),  # neg 1 (exact 0.001 passes!)
            ("sec", "N4", "asset_growth", "0.0010"),   # pos 1 (exact 0.001 passes!)
            ("sec", "N5", "asset_growth", "-0.0500"),  # neg 2
            ("sec", "N6", "asset_growth", "-0.1000"),  # neg 3
            ("sec", "N7", "asset_growth", "0.2000"),   # pos 2
            ("sec", "N8", "asset_growth", "-0.3000"),  # extra neg (not picked)
            ("sec", "N9", "asset_growth", "0.4000"),   # extra pos (not picked)
        ]
    )
    used: set[tuple[str, str]] = set()
    item = build_specs_v2.pick_count(comps, facts, used, seed, "exam", "sec", 2)
    assert item.metric == "asset_growth"
    assert item.condition == "negative"
    assert item.value == "3"
    assert item.first_metric is None
    assert item.status == "answered"
    assert item.company is None
    assert set(c.company_id for c in item.companies) == {"N3", "N5", "N6", "N4", "N7"}
    expected_list = sorted(
        item.companies,
        key=lambda c: build_benchmark.sha256_text(
            f"{seed}:v2:list:count:exam:sec:2:{c.company_id}"
        ),
    )
    assert list(item.companies) == expected_list

    # Verify t formula for sec (d=0) and cvm (d=2)
    assert [build_specs_v2.count_target("sec", i) for i in range(4)] == [1, 2, 3, 4]
    assert [build_specs_v2.count_target("cvm", i) for i in range(4)] == [3, 4, 1, 2]

    # Small nonzero net_income IS allowed; zero and missing net_income are skipped
    ni_comps = [_make_company("cvm", f"M{k}", f"M {k}") for k in range(7)]
    ni_facts = _fact_map(
        [
            ("cvm", "M0", "net_income", "0"),
            # M1 missing net_income entirely
            ("cvm", "M2", "net_income", "-0.0001"),
            ("cvm", "M3", "net_income", "-0.0002"),
            ("cvm", "M4", "net_income", "-0.0003"),
            ("cvm", "M5", "net_income", "0.0001"),
            ("cvm", "M6", "net_income", "0.0002"),
        ]
    )
    ni_item = build_specs_v2.pick_count(ni_comps, ni_facts, set(), seed, "exam", "cvm", 0)
    assert ni_item.metric == "net_income"
    assert ni_item.value == "3"
    assert set(c.company_id for c in ni_item.companies) == {"M2", "M3", "M4", "M5", "M6"}

    # Fails when not enough negatives (enough positives)
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_count(ni_comps[4:], ni_facts, set(), seed, "exam", "cvm", 0)

    # Fails when not enough positives (enough negatives)
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_count(ni_comps[:6], ni_facts, set(), seed, "exam", "cvm", 0)


# ------------------------------------------------------------------ cross


def test_cross_alternating_winner_reuses_discarded_group_and_list_order() -> None:
    seed = "seed-cross"
    secs = [_make_company("sec", f"S{k}", f"SEC {k}") for k in range(6)]
    cvms = [_make_company("cvm", f"C{k}", f"CVM {k}") for k in range(6)]
    facts = _fact_map(
        [
            # Group j=0: CVM wins current_ratio (3.0 vs 2.0) -> skipped by i=0 (wants sec), reused by i=1 (wants cvm)!
            ("sec", "S0", "current_ratio", "2.000"),
            ("sec", "S1", "current_ratio", "1.500"),
            ("cvm", "C0", "current_ratio", "3.000"),
            ("cvm", "C1", "current_ratio", "1.200"),
            # Group j=1: tie (2.500 vs 2.500) -> skipped!
            ("sec", "S2", "current_ratio", "2.500"),
            ("sec", "S3", "current_ratio", "1.100"),
            ("cvm", "C2", "current_ratio", "2.500"),
            ("cvm", "C3", "current_ratio", "1.100"),
            # Group j=2: SEC wins current_ratio with exact 0.001 margin (2.001 vs 2.000) -> picked by i=0!
            ("sec", "S4", "current_ratio", "2.001"),
            ("sec", "S5", "current_ratio", "1.000"),
            ("cvm", "C4", "current_ratio", "2.000"),
            ("cvm", "C5", "current_ratio", "1.000"),
        ]
    )
    used: set[tuple[str, str]] = set()

    item0 = build_specs_v2.pick_cross(secs, cvms, facts, used, seed, "exam", 0)
    assert item0.source == "both"
    assert item0.status == "answered"
    assert item0.metric == "current_ratio"
    assert item0.company == "S4"
    assert item0.value is None
    assert set(c.company_id for c in item0.companies) == {"S4", "S5", "C4", "C5"}
    expected_order_0 = sorted(
        item0.companies,
        key=lambda c: build_benchmark.sha256_text(
            f"{seed}:v2:list:cross:exam:both:0:{c.company_id}"
        ),
    )
    assert list(item0.companies) == expected_order_0

    # i=1 wants cvm on current_ratio -> reuses group j=0 (S0, S1, C0, C1)!
    item1 = build_specs_v2.pick_cross(secs, cvms, facts, used, seed, "exam", 1)
    assert item1.metric == "current_ratio"
    assert item1.company == "C0"
    assert set(c.company_id for c in item1.companies) == {"S0", "S1", "C0", "C1"}
    expected_order_1 = sorted(
        item1.companies,
        key=lambda c: build_benchmark.sha256_text(
            f"{seed}:v2:list:cross:exam:both:1:{c.company_id}"
        ),
    )
    assert list(item1.companies) == expected_order_1

    # Verify i=2 uses asset_growth and i=4 wraps back to current_ratio
    ag_facts = _fact_map(
        [
            ("sec", "S0", "asset_growth", "0.500"),
            ("sec", "S1", "asset_growth", "0.100"),
            ("cvm", "C0", "asset_growth", "0.200"),
            ("cvm", "C1", "asset_growth", "0.100"),
            ("sec", "S0", "current_ratio", "4.000"),
            ("sec", "S1", "current_ratio", "1.000"),
            ("cvm", "C0", "current_ratio", "2.000"),
            ("cvm", "C1", "current_ratio", "1.000"),
        ]
    )
    item2 = build_specs_v2.pick_cross(secs[:2], cvms[:2], ag_facts, set(), seed, "exam", 2)
    assert item2.metric == "asset_growth"
    assert item2.company == "S0"
    item4 = build_specs_v2.pick_cross(secs[:2], cvms[:2], ag_facts, set(), seed, "exam", 4)
    assert item4.metric == "current_ratio"
    assert item4.company == "S0"

    # Leftover odd company (3 secs where group 0 fails -> 1 sec leftover) fails with SpecsError
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_cross(secs[:3], cvms[:4], facts, set(), seed, "exam", 0)
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.pick_cross(secs[:2], cvms[:1], facts, set(), seed, "exam", 0)


# ------------------------------------------------------------------ end-to-end integration


def test_full_build_schema_ids_no_repeats_determinism_and_silent_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, calc_dir, restated_path = _write_synthetic_inputs(
        tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv"
    )
    out1 = tmp_path / "a" / "b" / "out1"
    out2 = tmp_path / "out2"

    rc1 = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out1)],
        root=root,
    )
    assert rc1 == 0
    captured = capsys.readouterr()
    # Clean run must print ONLY the exact summary line on stdout and empty stderr
    assert captured.out == "OK  wrote 300 exam and 60 dev specs\n"
    assert captured.err == ""

    rc2 = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out2)],
        root=root,
    )
    assert rc2 == 0

    # Existing output directory raises SpecsError explicitly and returns 1 via CLI
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.build_specs(root, calc_dir, restated_path, out1)
    assert (
        build_specs_v2.main(
            ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out1)],
            root=root,
        )
        == 1
    )
    assert "FAIL" in capsys.readouterr().err

    rel_files = [
        "exam/specs.jsonl",
        "exam/answers.jsonl",
        "dev/specs.jsonl",
        "dev/answers.jsonl",
    ]
    for rel in rel_files:
        b1 = (out1 / rel).read_bytes()
        b2 = (out2 / rel).read_bytes()
        assert b1 == b2
        assert b"\r" not in b1
        assert b1.endswith(b"\n")

    # Verify ensure_ascii=False preserved UTF-8 Portuguese characters
    dev_specs_text = (out1 / "dev/specs.jsonl").read_text(encoding="utf-8")
    assert "AÇÚCAR" in dev_specs_text
    assert "\\u00c7" not in dev_specs_text

    seed = build_benchmark.load_seed(root / "data" / "manifest.json")
    companies, facts = build_benchmark.load_calc_data(calc_dir)
    v1_drafts = build_benchmark.generate_drafts(companies, facts, seed)
    comp_by_key = {(c.source, c.company_id): c for c in companies}

    d_used_all: set[tuple[str, str]] = set()
    for split, expected_total in (("exam", 300), ("dev", 60)):
        specs = [
            json.loads(line)
            for line in (out1 / f"{split}/specs.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        answers = [
            json.loads(line)
            for line in (out1 / f"{split}/answers.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert len(specs) == expected_total
        assert len(answers) == expected_total

        expected_ids = [f"v2-{split}-{k:03d}" for k in range(1, expected_total + 1)]
        assert [s["id"] for s in specs] == expected_ids
        assert [a["id"] for a in answers] == expected_ids

        r_items = [a for a in answers if a["block"] == "R"]
        d_items = [a for a in answers if a["block"] == "D"]
        assert len(r_items) == (200 if split == "exam" else 40)
        assert len(d_items) == (100 if split == "exam" else 20)

        # Verify Block R matches v1 drafts exactly
        v1_expected = {
            v1_id: item for v1_id, item in build_benchmark.assign_ids(v1_drafts[split], seed, split)
        }
        assert {a["v1_id"] for a in r_items} == set(v1_expected.keys())

        # Verify every record's exact key order and invariants
        for spec, ans in zip(specs, answers):
            assert list(spec.keys()) == SPEC_KEYS
            assert list(ans.keys()) == ANSWER_KEYS
            for cobj in spec["companies"]:
                assert list(cobj.keys()) == ["source", "company_id", "name"]
            assert [c["company_id"] for c in spec["companies"]] == ans["company_ids"]
            assert spec["block"] == ans["block"]
            assert spec["type"] == ans["type"]
            assert spec["source"] == ans["source"]
            assert spec["metric"] == ans["metric"]
            assert spec["date"] == ans["date"]

            if spec["type"] in ("trap", "two_step"):
                assert spec["first_metric"] is not None
            else:
                assert spec["first_metric"] is None

            if spec["type"] == "count":
                assert spec["condition"] == "negative"
            else:
                assert spec["condition"] is None

            if spec["block"] == "R":
                v1 = v1_expected[ans["v1_id"]]
                assert ans["type"] == v1.qtype
                assert ans["source"] == v1.source
                assert ans["metric"] == v1.metric
                assert ans["date"] == v1.date
                assert ans["company_ids"] == list(v1.company_ids)
                assert ans["status"] == v1.status
                assert ans["value"] == v1.value
                assert ans["company"] == v1.company
                assert ans["reason"] == v1.reason
            else:
                assert ans["v1_id"] is None
                for cobj in spec["companies"]:
                    key = (cobj["source"], cobj["company_id"])
                    assert key not in d_used_all
                    d_used_all.add(key)
                    comp = comp_by_key[key]
                    assert comp.closing_date == "2025-12-31"
                    assert key[1] != "1439725"
                    assert key[1] != "999999"

        # Verify ID sorting hash order
        d_type_counts = {
            t: sum(1 for a in d_items if a["type"] == t)
            for t in ("trap", "restated", "two_step", "count", "cross")
        }
        expected_per_type = 20 if split == "exam" else 4
        assert all(v == expected_per_type for v in d_type_counts.values())

    # Verify exact Block D hash-ordering (uso/source strings) and exam-before-dev selection
    restated_map = build_specs_v2.load_restated_data(restated_path)
    block_d = build_specs_v2.generate_block_d(companies, facts, restated_map, seed)
    elig_sec = [
        c for c in build_benchmark.filter_eligible(companies, facts, "sec")
        if c.closing_date == "2025-12-31"
    ]
    elig_cvm = [
        c for c in build_benchmark.filter_eligible(companies, facts, "cvm")
        if c.closing_date == "2025-12-31"
    ]

    def _ordered(pool: list[build_benchmark.Company], uso: str, src: str) -> list[build_benchmark.Company]:
        return sorted(
            pool,
            key=lambda c: build_benchmark.sha256_text(f"{seed}:v2:{uso}:{src}:{c.company_id}"),
        )

    # 1. Exact first trap_top and trap_peer group for sec exam i=0
    sec_trap_top = [c for c in _ordered(elig_sec, "trap_top", "sec") if c.missing_current_ratio == 1]
    sec_trap_peer = [c for c in _ordered(elig_sec, "trap_peer", "sec") if c.missing_current_ratio == 0]
    exam_sec_traps = [it for it in block_d["exam"] if it.qtype == "trap" and it.source == "sec"]
    assert set(c.company_id for c in exam_sec_traps[0].companies) == {
        sec_trap_top[0].company_id,
        *(c.company_id for c in sec_trap_peer[:4]),
    }

    # Collect companies consumed by trap before restated
    used_after_trap = {
        (c.source, c.company_id)
        for sp in ("exam", "dev")
        for it in block_d[sp]
        if it.qtype == "trap"
        for c in it.companies
    }

    # 2. Exact first restated company for cvm exam i=0 (not used in trap)
    cvm_rest_avail = [
        c for c in _ordered(elig_cvm, "restated", "cvm")
        if ("cvm", c.company_id) not in used_after_trap
    ]
    exam_rest = [it for it in block_d["exam"] if it.qtype == "restated"]
    assert exam_rest[0].companies[0].company_id == cvm_rest_avail[0].company_id

    used_after_rest = used_after_trap | {
        (c.source, c.company_id)
        for sp in ("exam", "dev")
        for it in block_d[sp]
        if it.qtype == "restated"
        for c in it.companies
    }

    # 3. Exact first two_step group for sec exam i=0 (skipping any group without margin)
    sec_ts_avail = [
        c for c in _ordered(elig_sec, "two_step", "sec")
        if ("sec", c.company_id) not in used_after_rest
        and build_benchmark.has_nonzero_metric(facts, "sec", c.company_id, "total_assets")
        and build_benchmark.has_nonzero_metric(facts, "sec", c.company_id, "current_ratio")
    ]
    expected_ts_group = next(
        sec_ts_avail[s : s + 5]
        for s in range(0, len(sec_ts_avail) - 4, 5)
        if build_specs_v2._group_winner_if_margin(sec_ts_avail[s : s + 5], facts, "total_assets")
        is not None
    )
    exam_ts = [it for it in block_d["exam"] if it.qtype == "two_step" and it.source == "sec"]
    assert set(c.company_id for c in exam_ts[0].companies) == {
        c.company_id for c in expected_ts_group
    }

    used_after_ts = used_after_rest | {
        (c.source, c.company_id)
        for sp in ("exam", "dev")
        for it in block_d[sp]
        if it.qtype == "two_step"
        for c in it.companies
    }

    # 4. Exact first count group for sec exam i=0 (1 negative, 4 positives)
    sec_cnt_avail = [
        c for c in _ordered(elig_sec, "count", "sec")
        if ("sec", c.company_id) not in used_after_ts
        and build_benchmark.has_nonzero_metric(facts, "sec", c.company_id, "net_income")
    ]
    exp_cnt_neg = [c for c in sec_cnt_avail if facts[("sec", c.company_id, "net_income")][1] < 0][:1]
    exp_cnt_pos = [c for c in sec_cnt_avail if facts[("sec", c.company_id, "net_income")][1] > 0][:4]
    exam_cnt = [it for it in block_d["exam"] if it.qtype == "count" and it.source == "sec"]
    assert set(c.company_id for c in exam_cnt[0].companies) == {
        c.company_id for c in (*exp_cnt_neg, *exp_cnt_pos)
    }

    used_after_cnt = used_after_ts | {
        (c.source, c.company_id)
        for sp in ("exam", "dev")
        for it in block_d[sp]
        if it.qtype == "count"
        for c in it.companies
    }

    # 5. Exact first cross group for exam i=0 (both sec and cvm cross orders + exam before dev)
    sec_cross_avail = [
        c for c in _ordered(elig_sec, "cross", "sec")
        if ("sec", c.company_id) not in used_after_cnt
        and build_benchmark.has_nonzero_metric(facts, "sec", c.company_id, "current_ratio")
    ]
    cvm_cross_avail = [
        c for c in _ordered(elig_cvm, "cross", "cvm")
        if ("cvm", c.company_id) not in used_after_cnt
        and build_benchmark.has_nonzero_metric(facts, "cvm", c.company_id, "current_ratio")
    ]
    n_cross_groups = min(len(sec_cross_avail) // 2, len(cvm_cross_avail) // 2)
    expected_cross_group = next(
        [
            sec_cross_avail[2 * j],
            sec_cross_avail[2 * j + 1],
            cvm_cross_avail[2 * j],
            cvm_cross_avail[2 * j + 1],
        ]
        for j in range(n_cross_groups)
        if (
            w := build_specs_v2._group_winner_if_margin(
                [
                    sec_cross_avail[2 * j],
                    sec_cross_avail[2 * j + 1],
                    cvm_cross_avail[2 * j],
                    cvm_cross_avail[2 * j + 1],
                ],
                facts,
                "current_ratio",
            )
        )
        is not None
        and w.source == "sec"
    )
    exam_cross = [it for it in block_d["exam"] if it.qtype == "cross"]
    assert set(c.company_id for c in exam_cross[0].companies) == {
        c.company_id for c in expected_cross_group
    }


def test_id_sorting_order_exact() -> None:
    seed = "exact-id-seed"
    items = [
        build_specs_v2.V2Item(
            split="dev",
            block="R" if idx % 2 == 0 else "D",
            qtype="direct" if idx % 2 == 0 else "cross",
            source="sec" if idx % 2 == 0 else "both",
            n=idx,
            metric="total_assets",
            first_metric=None,
            condition=None,
            date="2025-12-31",
            companies=(_make_company("sec", str(idx), f"CO {idx}"),),
            status="answered",
            value="10",
            company=None,
            reason=None,
            v1_id=f"v1-dev-{idx + 1:03d}" if idx % 2 == 0 else None,
        )
        for idx in range(5)
    ]
    assigned = build_specs_v2.assign_v2_ids(items, seed, "dev")
    expected = sorted(
        items,
        key=lambda it: build_benchmark.sha256_text(
            f"{seed}:v2:id:dev:{it.block}:{it.qtype}:{it.source}:{it.n}"
        ),
    )
    assert expected != items
    assert [it for _, it in assigned] == expected
    assert [qid for qid, _ in assigned] == [f"v2-dev-{k:03d}" for k in range(1, 6)]


def test_load_restated_data_validation_and_cli_entry(tmp_path: Path) -> None:
    assert build_specs_v2.ROOT == REPO

    # Valid load preserves (filed_2024, filed_2025) order
    valid = tmp_path / "valid.csv"
    valid.write_text(
        "company_id,metric,filed_2024,filed_2025\n10,total_assets,100,250\n",
        encoding="utf-8",
        newline="\n",
    )
    assert build_specs_v2.load_restated_data(valid) == {
        ("10", "total_assets"): (Decimal("100"), Decimal("250"))
    }

    # Missing file raises SpecsError explicitly
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.load_restated_data(tmp_path / "nope.csv")

    # Wrong header raises SpecsError explicitly
    bad_hdr = tmp_path / "bad_hdr.csv"
    bad_hdr.write_text("a,b,c,d\n", encoding="utf-8", newline="\n")
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.load_restated_data(bad_hdr)

    # Invalid decimal raises CalcError explicitly
    bad_num = tmp_path / "bad_num.csv"
    bad_num.write_text(
        "company_id,metric,filed_2024,filed_2025\n10,total_assets,NaN,100\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(build_specs_v2.CalcError):
        build_specs_v2.load_restated_data(bad_num)

    # Duplicate key raises SpecsError explicitly
    dup = tmp_path / "dup.csv"
    dup.write_text(
        "company_id,metric,filed_2024,filed_2025\n"
        "10,total_assets,100,110\n"
        "10,total_assets,100,120\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.load_restated_data(dup)

    # Required CLI flags rejected when omitted
    for argv in (
        ["--restated", "r", "--out", "o"],
        ["--calc", "c", "--out", "o"],
        ["--calc", "c", "--restated", "r"],
    ):
        with pytest.raises(SystemExit) as exc_info:
            build_specs_v2.main(argv, root=tmp_path)
        assert exc_info.value.code != 0

    # Running script as __main__ with --help prints usage and exits 0
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "build_specs_v2.py"), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--restated" in proc.stdout


def test_missing_candidates_error_never_leaks_company_ids_or_names() -> None:
    seed = "seed-no-leak"
    sec_cand = _make_company("sec", "SEC_CAND_777", "SECRET SEC ALPHA", mcr=1)
    cvm_cand = _make_company("cvm", "CVM_CAND_888", "SECRET CVM BETA", mcr=0)
    used_entries = {("sec", "USED_SEC_999"), ("cvm", "USED_CVM_666")}
    forbidden_tokens = (
        "SEC_CAND_777",
        "SECRET SEC ALPHA",
        "CVM_CAND_888",
        "SECRET CVM BETA",
        "USED_SEC_999",
        "USED_CVM_666",
    )

    calls = [
        lambda: build_specs_v2.pick_trap(
            [sec_cand], [], {}, set(used_entries), seed, "exam", "sec", 0
        ),
        lambda: build_specs_v2.pick_restated(
            [cvm_cand], {}, set(used_entries), seed, "exam", 0
        ),
        lambda: build_specs_v2.pick_two_step(
            [sec_cand], {}, set(used_entries), seed, "exam", "sec", 0
        ),
        lambda: build_specs_v2.pick_count(
            [sec_cand], {}, set(used_entries), seed, "exam", "sec", 0
        ),
        lambda: build_specs_v2.pick_cross(
            [sec_cand], [cvm_cand], {}, set(used_entries), seed, "exam", 0
        ),
    ]
    for call in calls:
        with pytest.raises(build_specs_v2.SpecsError) as exc_info:
            call()
        msg = str(exc_info.value)
        for token in forbidden_tokens:
            assert token not in msg


def test_block_d_enforces_filter_eligible_excluded_and_min_assets(tmp_path: Path) -> None:
    """Block D must reject excluded companies and companies with total_assets < 1,000,000."""
    root, calc_dir, restated_path = _write_synthetic_inputs(
        tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv"
    )
    seed = build_benchmark.load_seed(root / "data" / "manifest.json")
    base_companies, base_facts = build_benchmark.load_calc_data(calc_dir)
    base_restated = build_specs_v2.load_restated_data(restated_path)

    # Case 1: Only 11 eligible SEC mcr=1 companies + 1 excluded SEC company with mcr=1 and huge values.
    # If filter_eligible is bypassed (only c.source == src), the excluded company supplies the 12th trap
    # and generate_block_d succeeds instead of raising SpecsError.
    sec_mcr1_ids = [
        c.company_id
        for c in base_companies
        if c.source == "sec"
        and c.closing_date == "2025-12-31"
        and c.missing_current_ratio == 1
    ]
    keep_11_sec_mcr1 = set(sec_mcr1_ids[:11])
    comps_excl_sec = [
        c
        for c in base_companies
        if not (
            c.source == "sec"
            and c.missing_current_ratio == 1
            and c.company_id not in keep_11_sec_mcr1
        )
        and c.company_id != "1439725"
    ]
    comps_excl_sec.append(_make_company("sec", "1439725", "EXCLUDED SEC", mcr=1))
    facts_excl_sec = dict(base_facts)
    facts_excl_sec[("sec", "1439725", "total_assets")] = ("900000000000", Decimal("900000000000"))
    facts_excl_sec[("sec", "1439725", "net_income")] = ("90000000000", Decimal("90000000000"))
    facts_excl_sec[("sec", "1439725", "operating_cash_flow")] = ("90000000000", Decimal("90000000000"))

    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.generate_block_d(comps_excl_sec, facts_excl_sec, base_restated, seed)

    # Case 2: Only 23 eligible CVM restated companies + 1 CVM company with total_assets = 999,999
    # that has a qualifying restatement for all 6 metrics.
    # If filter_eligible is bypassed, the <1,000,000 company supplies the 24th restated question.
    # Keep only 23 non-trap CVM companies in restated_data so trap doesn't consume them.
    non_trap_cvm_ids = [
        c.company_id
        for c in base_companies
        if c.source == "cvm"
        and c.closing_date == "2025-12-31"
        and c.missing_current_ratio == 0
    ]
    # Reserve the last 23 non-trap CVM companies (high index, unlikely to be picked in trap_peer?
    # Better: pass only 23 eligible restated companies AFTER finding which CVM companies trap uses).
    block_d_full = build_specs_v2.generate_block_d(base_companies, base_facts, base_restated, seed)
    used_by_cvm_trap = {
        c.company_id
        for sp in ("exam", "dev")
        for it in block_d_full[sp]
        if it.qtype == "trap" and it.source == "cvm"
        for c in it.companies
    }
    eligible_for_restated = [
        cid for cid in non_trap_cvm_ids if cid not in used_by_cvm_trap
    ][:23]
    tiny_cvm_id = "99.999.999/0001-99"
    restated_23_plus_tiny = {
        (cid, m): pair
        for (cid, m), pair in base_restated.items()
        if cid in eligible_for_restated
    }
    for m in build_specs_v2.RESTATED_METRICS:
        restated_23_plus_tiny[(tiny_cvm_id, m)] = (Decimal("100000"), Decimal("200000"))

    comps_tiny = [*base_companies, _make_company("cvm", tiny_cvm_id, "TINY CVM SA", mcr=0)]
    facts_tiny = dict(base_facts)
    facts_tiny[("cvm", tiny_cvm_id, "total_assets")] = ("999999", Decimal("999999"))

    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.generate_block_d(comps_tiny, facts_tiny, restated_23_plus_tiny, seed)

    # Case 3: Same 23 restated CVM companies + 1 excluded CVM company with total_assets >= 1,000,000.
    excl_cvm_id = "06.626.253/0001-51"
    restated_23_plus_excl = {
        (cid, m): pair
        for (cid, m), pair in base_restated.items()
        if cid in eligible_for_restated
    }
    for m in build_specs_v2.RESTATED_METRICS:
        restated_23_plus_excl[(excl_cvm_id, m)] = (Decimal("100000"), Decimal("200000"))
    comps_excl_cvm = [*base_companies, _make_company("cvm", excl_cvm_id, "EXCL CVM SA", mcr=0)]
    facts_excl_cvm = dict(base_facts)
    facts_excl_cvm[("cvm", excl_cvm_id, "total_assets")] = ("50000000", Decimal("50000000"))

    with pytest.raises(build_specs_v2.SpecsError):
        build_specs_v2.generate_block_d(comps_excl_cvm, facts_excl_cvm, restated_23_plus_excl, seed)


@pytest.mark.parametrize("fail_on_write", [1, 2, 3, 4])
def test_atomic_build_mid_write_failure_leaves_no_output_or_temp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fail_on_write: int,
) -> None:
    root, calc_dir, restated_path = _write_synthetic_inputs(
        tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv"
    )
    parent_dir = tmp_path / "target_parent"
    out_dir = parent_dir / "specs_out"

    real_write_text = Path.write_text
    calls = 0

    def failing_write_text(self: Path, data: str, *args: object, **kwargs: object) -> int:
        nonlocal calls
        calls += 1
        if calls == fail_on_write:
            real_write_text(self, data[:15], *args, **kwargs)
            raise OSError(errno.ENOSPC, f"disk full on write {fail_on_write}")
        return real_write_text(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", failing_write_text)

    rc = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out_dir)],
        root=root,
    )
    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert f"disk full on write {fail_on_write}" in captured.err
    assert not out_dir.exists()
    # No temporary directory left alongside --out
    assert list(parent_dir.iterdir()) == []

    # Retrying after the failure succeeds cleanly
    monkeypatch.setattr(Path, "write_text", real_write_text)
    rc_retry = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out_dir)],
        root=root,
    )
    assert rc_retry == 0
    assert [p.name for p in parent_dir.iterdir()] == ["specs_out"]
    assert (out_dir / "exam" / "specs.jsonl").is_file()
    assert (out_dir / "exam" / "answers.jsonl").is_file()
    assert (out_dir / "dev" / "specs.jsonl").is_file()
    assert (out_dir / "dev" / "answers.jsonl").is_file()


def test_atomic_build_rename_failure_and_concurrent_out_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root, calc_dir, restated_path = _write_synthetic_inputs(
        tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv"
    )
    parent_dir = tmp_path / "target_parent"
    out_dir = parent_dir / "specs_out"

    # Case 1: rename itself raises OSError
    real_rename = Path.rename

    def failing_rename(self: Path, target: Path) -> Path:
        raise OSError(errno.EACCES, "rename denied")

    monkeypatch.setattr(Path, "rename", failing_rename)
    rc = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out_dir)],
        root=root,
    )
    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "rename denied" in captured.err
    assert not out_dir.exists()
    assert list(parent_dir.iterdir()) == []

    # Case 2: a folder appears at --out while build_specs is running -> must NOT overwrite it
    sentinel_bytes = b"pre-existing concurrent file\n"

    def racing_rename(self: Path, target: Path) -> Path:
        target.mkdir(parents=True, exist_ok=True)
        (target / "keep.txt").write_bytes(sentinel_bytes)
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", racing_rename)
    rc_race = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out_dir)],
        root=root,
    )
    assert rc_race == 1
    captured_race = capsys.readouterr()
    assert captured_race.out == ""
    assert "FAIL" in captured_race.err
    assert (out_dir / "keep.txt").read_bytes() == sentinel_bytes
    assert [p.name for p in parent_dir.iterdir()] == ["specs_out"]

    # Clean up concurrent dir and confirm retry works
    monkeypatch.setattr(Path, "rename", real_rename)
    shutil.rmtree(out_dir)
    assert (
        build_specs_v2.main(
            ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out_dir)],
            root=root,
        )
        == 0
    )


def test_atomic_build_cleanup_failure_preserves_original_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root, calc_dir, restated_path = _write_synthetic_inputs(
        tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv"
    )
    out_dir = tmp_path / "target_parent" / "specs_out"

    def failing_write(self: Path, data: str, *args: object, **kwargs: object) -> int:
        raise OSError(errno.ENOSPC, "original write failure")

    def failing_rmtree(path: object, *args: object, **kwargs: object) -> None:
        raise OSError(errno.EACCES, "rmtree blocked")

    monkeypatch.setattr(Path, "write_text", failing_write)
    monkeypatch.setattr(shutil, "rmtree", failing_rmtree)

    with pytest.raises(OSError, match="original write failure") as exc_info:
        build_specs_v2.build_specs(root, calc_dir, restated_path, out_dir)
    assert any("rmtree blocked" in note for note in getattr(exc_info.value, "__notes__", []))

    rc = build_specs_v2.main(
        ["--calc", str(calc_dir), "--restated", str(restated_path), "--out", str(out_dir)],
        root=root,
    )
    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "original write failure" in captured.err
