"""Unit and integration tests for scripts/build_benchmark.py (never reads data/raw/)."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import build_benchmark  # noqa: E402

COMPANIES_HEADER = [
    "source",
    "company_id",
    "name",
    "closing_date",
    "missing_current_ratio",
    "missing_2022",
]
FACTS_HEADER = ["source", "company_id", "metric", "value"]


def _write_synthetic_calc(
    root: Path,
    calc_dir: Path,
    *,
    n_sec: int = 260,
    n_cvm: int = 260,
    manifest_text: str = '{"dummy": true}\n',
    extra_companies: list[list[str]] | None = None,
    extra_facts: list[list[str]] | None = None,
) -> tuple[Path, Path]:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "manifest.json").write_bytes(manifest_text.encode("utf-8"))

    companies: list[list[str]] = []
    facts: list[list[str]] = []

    for i in range(n_sec):
        cid = str(100000 + i)
        name = f"SEC CO {i}"
        closing = "2025-12-31" if i < 220 else "2025-02-28"
        mcr = "1" if i < 25 else "0"
        companies.append(["sec", cid, name, closing, mcr, "1"])
        base = (i + 2) * 1_000_000
        facts.extend(
            [
                ["sec", cid, "total_assets", str(base)],
                ["sec", cid, "total_assets_prev", str(base - 100_000)],
                ["sec", cid, "current_assets", str(base // 2)],
                ["sec", cid, "current_liabilities", str(base // 4)],
                ["sec", cid, "equity", str(base // 3)],
                ["sec", cid, "cash", str(base // 5)],
                ["sec", cid, "net_income", str(base // 10)],
                ["sec", cid, "operating_cash_flow", str(base // 8)],
                ["sec", cid, "current_ratio", f"{2 + i * Decimal('0.01'):.10f}"],
                ["sec", cid, "return_on_assets", f"{Decimal('0.05') + i * Decimal('0.005'):.10f}"],
                ["sec", cid, "equity_ratio", f"{Decimal('0.10') + i * Decimal('0.005'):.10f}"],
                ["sec", cid, "asset_growth", f"{Decimal('0.02') + i * Decimal('0.002'):.10f}"],
            ]
        )

    for i in range(n_cvm):
        cid = f"{i:02d}.000.000/0001-{(i % 90) + 10:02d}"
        name = f"CVM SA {i}"
        closing = "2025-12-31" if i < 220 else "2025-03-31"
        mcr = "1" if i < 20 else "0"
        companies.append(["cvm", cid, name, closing, mcr, "1"])
        base = (i + 2) * 1_000_000
        facts.extend(
            [
                ["cvm", cid, "total_assets", str(base)],
                ["cvm", cid, "total_assets_prev", str(base - 100_000)],
                ["cvm", cid, "current_assets", str(base // 2)],
                ["cvm", cid, "current_liabilities", str(base // 4)],
                ["cvm", cid, "equity", str(base // 3)],
                ["cvm", cid, "cash", str(base // 5)],
                ["cvm", cid, "net_income", str(base // 10)],
                ["cvm", cid, "operating_cash_flow", str(base // 8)],
                ["cvm", cid, "revenue", str(base // 2)],
                ["cvm", cid, "current_ratio", f"{2 + i * Decimal('0.01'):.10f}"],
                ["cvm", cid, "return_on_assets", f"{Decimal('0.05') + i * Decimal('0.005'):.10f}"],
                ["cvm", cid, "equity_ratio", f"{Decimal('0.10') + i * Decimal('0.005'):.10f}"],
                ["cvm", cid, "asset_growth", f"{Decimal('0.02') + i * Decimal('0.002'):.10f}"],
                ["cvm", cid, "net_margin", f"{Decimal('0.08') + i * Decimal('0.004'):.10f}"],
            ]
        )

    if extra_companies:
        companies.extend(extra_companies)
    if extra_facts:
        facts.extend(extra_facts)

    calc_dir.mkdir(parents=True, exist_ok=True)
    with open(calc_dir / "companies.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COMPANIES_HEADER)
        w.writerows(sorted(companies))
    with open(calc_dir / "facts.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(FACTS_HEADER)
        w.writerows(sorted(facts))
    return root, calc_dir


def test_determinism_no_duplicates_and_schema(tmp_path: Path) -> None:
    root, calc_dir = _write_synthetic_calc(tmp_path / "repo", tmp_path / "calc")
    out1 = tmp_path / "bench1"
    out2 = tmp_path / "bench2"

    assert build_benchmark.main(["--calc", str(calc_dir), "--out", str(out1)], root=root) == 0
    assert build_benchmark.main(["--calc", str(calc_dir), "--out", str(out2)], root=root) == 0

    rel_files = [
        "exam/questions.jsonl",
        "exam/answers.jsonl",
        "dev/questions.jsonl",
        "dev/answers.jsonl",
        "meta.json",
    ]
    for rel in rel_files:
        b1 = (out1 / rel).read_bytes()
        b2 = (out2 / rel).read_bytes()
        assert b1 == b2
        assert b"\r" not in b1

    exam_q = [json.loads(line) for line in (out1 / "exam/questions.jsonl").read_text(encoding="utf-8").splitlines()]
    exam_a = [json.loads(line) for line in (out1 / "exam/answers.jsonl").read_text(encoding="utf-8").splitlines()]
    dev_q = [json.loads(line) for line in (out1 / "dev/questions.jsonl").read_text(encoding="utf-8").splitlines()]
    dev_a = [json.loads(line) for line in (out1 / "dev/answers.jsonl").read_text(encoding="utf-8").splitlines()]

    assert len(exam_q) == 200
    assert len(exam_a) == 200
    assert len(dev_q) == 40
    assert len(dev_a) == 40

    assert [row["id"] for row in exam_q] == [f"v1-exam-{i:03d}" for i in range(1, 201)]
    assert [row["id"] for row in dev_q] == [f"v1-dev-{i:03d}" for i in range(1, 41)]

    for q in [*exam_q, *dev_q]:
        assert list(q.keys()) == ["id", "question"]

    expected_answer_keys = [
        "id",
        "status",
        "value",
        "company",
        "source",
        "type",
        "reason",
        "metric",
        "date",
        "company_ids",
    ]
    used_companies: list[tuple[str, str]] = []
    for a in [*exam_a, *dev_a]:
        assert list(a.keys()) == expected_answer_keys
        for cid in a["company_ids"]:
            used_companies.append((a["source"], cid))

    assert len(used_companies) == len(set(used_companies))

    meta = json.loads((out1 / "meta.json").read_text(encoding="utf-8"))
    assert list(meta.keys()) == ["version", "seed", "inputs", "files"]
    assert meta["version"] == "v1"
    assert meta["seed"] == hashlib.sha256((root / "data/manifest.json").read_bytes()).hexdigest()
    assert list(meta["inputs"].keys()) == ["companies.csv", "facts.csv"]
    assert list(meta["files"].keys()) == [
        "exam/questions.jsonl",
        "exam/answers.jsonl",
        "dev/questions.jsonl",
        "dev/answers.jsonl",
    ]
    for rel, digest in meta["files"].items():
        assert digest == hashlib.sha256((out1 / rel).read_bytes()).hexdigest()


def test_filter_below_million_zeros_and_excluded_design_companies(tmp_path: Path) -> None:
    extra_companies = [
        ["sec", "9999991", "SMALL CO", "2025-12-31", "1", "1"],
        ["sec", "1439725", "BIODESIX INC", "2025-12-31", "1", "1"],
        ["cvm", "06.626.253/0001-51", "PAGUE MENOS", "2025-12-31", "1", "1"],
        ["sec", "9999992", "ZERO CASH CO", "2025-12-31", "0", "0"],
    ]
    extra_facts = [
        ["sec", "9999991", "total_assets", "999999"],
        ["sec", "1439725", "total_assets", "50000000"],
        ["cvm", "06.626.253/0001-51", "total_assets", "50000000"],
        ["sec", "9999992", "total_assets", "50000000"],
        ["sec", "9999992", "cash", "0"],
    ]
    root, calc_dir = _write_synthetic_calc(
        tmp_path / "repo",
        tmp_path / "calc",
        extra_companies=extra_companies,
        extra_facts=extra_facts,
    )
    companies, facts = build_benchmark.load_calc_data(calc_dir)
    eligible_sec = build_benchmark.filter_eligible(companies, facts, "sec")
    eligible_cvm = build_benchmark.filter_eligible(companies, facts, "cvm")

    sec_ids = {c.company_id for c in eligible_sec}
    cvm_ids = {c.company_id for c in eligible_cvm}
    assert "9999991" not in sec_ids
    assert "1439725" not in sec_ids
    assert "06.626.253/0001-51" not in cvm_ids
    assert "9999992" in sec_ids
    assert not build_benchmark.has_nonzero_metric(facts, "sec", "9999992", "cash")


def test_comparison_skips_tie_group_without_consuming_its_companies() -> None:
    # First 5 companies tie on total_assets (within 1%); next 5 have a clear winner (>1%).
    candidates = [
        build_benchmark.Company("sec", str(i), f"CO {i}", "2025-12-31", 0, 0)
        for i in range(10)
    ]
    facts: dict[tuple[str, str, str], tuple[str, Decimal]] = {
        ("sec", "0", "total_assets"): ("1000000", Decimal("1000000")),
        ("sec", "1", "total_assets"): ("995000", Decimal("995000")),  # diff 5000 < 10000 (1%)
        ("sec", "2", "total_assets"): ("900000", Decimal("900000")),
        ("sec", "3", "total_assets"): ("800000", Decimal("800000")),
        ("sec", "4", "total_assets"): ("700000", Decimal("700000")),
        ("sec", "5", "total_assets"): ("1000000", Decimal("1000000")),
        ("sec", "6", "total_assets"): ("990000", Decimal("990000")),  # diff 10000 == 1% -> valid
        ("sec", "7", "total_assets"): ("800000", Decimal("800000")),
        ("sec", "8", "total_assets"): ("700000", Decimal("700000")),
        ("sec", "9", "total_assets"): ("600000", Decimal("600000")),
    }
    used: set[tuple[str, str]] = set()
    group, winner = build_benchmark.pick_comparison_group(
        candidates, facts, "total_assets", used
    )

    assert [c.company_id for c in group] == ["5", "6", "7", "8", "9"]
    assert winner == "5"
    # Discarded companies 0..4 must remain unused.
    for i in range(5):
        assert ("sec", str(i)) not in used
    for i in range(5, 10):
        assert ("sec", str(i)) in used


def test_comparison_ratio_threshold_0_001() -> None:
    candidates = [
        build_benchmark.Company("sec", str(i), f"CO {i}", "2025-12-31", 0, 0)
        for i in range(10)
    ]
    facts: dict[tuple[str, str, str], tuple[str, Decimal]] = {
        ("sec", "0", "equity_ratio"): ("0.5009000000", Decimal("0.5009")),
        ("sec", "1", "equity_ratio"): ("0.5000000000", Decimal("0.5000")),  # diff 0.0009 < 0.001
        ("sec", "2", "equity_ratio"): ("0.4000000000", Decimal("0.4000")),
        ("sec", "3", "equity_ratio"): ("0.3000000000", Decimal("0.3000")),
        ("sec", "4", "equity_ratio"): ("0.2000000000", Decimal("0.2000")),
        ("sec", "5", "equity_ratio"): ("0.5010000000", Decimal("0.5010")),
        ("sec", "6", "equity_ratio"): ("0.5000000000", Decimal("0.5000")),  # diff 0.001 -> valid
        ("sec", "7", "equity_ratio"): ("0.4000000000", Decimal("0.4000")),
        ("sec", "8", "equity_ratio"): ("0.3000000000", Decimal("0.3000")),
        ("sec", "9", "equity_ratio"): ("0.2000000000", Decimal("0.2000")),
    }
    used: set[tuple[str, str]] = set()
    group, winner = build_benchmark.pick_comparison_group(
        candidates, facts, "equity_ratio", used
    )
    assert [c.company_id for c in group] == ["5", "6", "7", "8", "9"]
    assert winner == "5"


def test_question_dates_including_leap_year_and_2022() -> None:
    assert build_benchmark.question_date("2025-12-31", "direct", "total_assets") == "2025-12-31"
    assert build_benchmark.question_date("2025-02-28", "direct", "total_assets_prev") == "2024-02-29"
    assert build_benchmark.question_date("2025-02-28", "missing_year", "total_assets") == "2022-02-28"
    assert build_benchmark.question_date("2025-09-27", "direct", "total_assets_prev") == "2024-09-30"
    assert build_benchmark.question_date("2025-09-27", "missing_year", "total_assets") == "2022-09-30"


def test_question_templates_for_every_type_and_source() -> None:
    sec_co = build_benchmark.Company("sec", "100", "ALPHA INC", "2025-12-31", 1, 1)
    cvm_co = build_benchmark.Company("cvm", "11.111.111/0001-11", "BETA SA", "2025-12-31", 1, 1)

    assert build_benchmark.render_single_question(sec_co, "direct", "total_assets", "2025-12-31") == (
        "According to the 10-K filing of ALPHA INC (CIK 100), "
        "what were its total assets at 2025-12-31? "
        "Give the exact amount in USD, in units, not thousands."
    )
    assert build_benchmark.render_single_question(cvm_co, "direct", "revenue", "2025-12-31") == (
        "According to the consolidated 2025 annual statements (DFP) of BETA SA (CNPJ 11.111.111/0001-11), "
        "what was its net revenue from sales of goods and services for the fiscal year ended 2025-12-31? "
        "Give the exact amount in BRL, in units, not thousands."
    )
    assert build_benchmark.render_single_question(sec_co, "calculation", "return_on_assets", "2025-12-31") == (
        "According to the 10-K filing of ALPHA INC (CIK 100), "
        "what was its return on assets for the fiscal year ended 2025-12-31, "
        "defined as net income attributable to the parent divided by total assets at year end? "
        "Give a decimal rounded to 4 places."
    )
    assert build_benchmark.render_single_question(cvm_co, "calculation", "equity_ratio", "2025-12-31") == (
        "According to the consolidated 2025 annual statements (DFP) of BETA SA (CNPJ 11.111.111/0001-11), "
        "what was its equity ratio at 2025-12-31, "
        "defined as consolidated equity (including non-controlling interests) divided by total assets? "
        "Give a decimal rounded to 4 places."
    )
    assert build_benchmark.render_single_question(sec_co, "missing_account", "current_ratio", "2025-12-31") == (
        "According to the 10-K filing of ALPHA INC (CIK 100), "
        "what was its current ratio at 2025-12-31, "
        "defined as total current assets divided by total current liabilities? "
        "Give a decimal rounded to 4 places."
    )
    assert build_benchmark.render_single_question(cvm_co, "missing_year", "total_assets", "2022-12-31") == (
        "According to the consolidated 2025 annual statements (DFP) of BETA SA (CNPJ 11.111.111/0001-11), "
        "what were its total assets at 2022-12-31? "
        "Give the exact amount in BRL, in units, not thousands."
    )

    sec_group = [build_benchmark.Company("sec", str(i), f"S{i}", "2025-12-31", 0, 0) for i in range(1, 6)]
    assert build_benchmark.render_comparison_question(sec_group, "net_income", "2025-12-31") == (
        "According to their 10-K filings, which of these five companies had the highest "
        "net income attributable to the parent for the fiscal year ended 2025-12-31? "
        "S1 (CIK 1); S2 (CIK 2); S3 (CIK 3); S4 (CIK 4); S5 (CIK 5). Answer with the CIK."
    )

    cvm_group = [build_benchmark.Company("cvm", f"0{i}", f"C{i}", "2025-12-31", 0, 0) for i in range(1, 6)]
    assert build_benchmark.render_comparison_question(cvm_group, "equity_ratio", "2025-12-31") == (
        "According to their consolidated 2025 annual statements (DFP), which of these five companies had the highest "
        "equity ratio at 2025-12-31, defined as consolidated equity (including non-controlling interests) "
        "divided by total assets? "
        "C1 (CNPJ 01); C2 (CNPJ 02); C3 (CNPJ 03); C4 (CNPJ 04); C5 (CNPJ 05). Answer with the CNPJ."
    )


def test_existing_output_dir_stops_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, calc_dir = _write_synthetic_calc(tmp_path / "repo", tmp_path / "calc")
    out = tmp_path / "already_there"
    out.mkdir()

    code = build_benchmark.main(["--calc", str(calc_dir), "--out", str(out)], root=root)
    assert code == 1
    assert "exists" in capsys.readouterr().err.lower()


def test_manifest_with_cr_stops_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, calc_dir = _write_synthetic_calc(
        tmp_path / "repo", tmp_path / "calc", manifest_text='{"dummy": true}\r\n'
    )
    out = tmp_path / "bench"

    code = build_benchmark.main(["--calc", str(calc_dir), "--out", str(out)], root=root)
    assert code == 1
    assert "\\r" in capsys.readouterr().err or "cr" in capsys.readouterr().err.lower()
    assert not out.exists()


def test_not_enough_companies_stops_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, calc_dir = _write_synthetic_calc(
        tmp_path / "repo", tmp_path / "calc", n_sec=10, n_cvm=10
    )
    out = tmp_path / "bench"

    code = build_benchmark.main(["--calc", str(calc_dir), "--out", str(out)], root=root)
    assert code == 1
    assert "enough" in capsys.readouterr().err.lower()
    assert not out.exists()
