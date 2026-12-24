"""Unit tests for scripts/compare.py."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import compare  # noqa: E402

COMPANIES_HEADER = [
    "source",
    "company_id",
    "name",
    "closing_date",
    "missing_current_ratio",
    "missing_2022",
]
FACTS_HEADER = ["source", "company_id", "metric", "value"]


def _write_calc_dir(
    directory: Path,
    companies: list[list[str]],
    facts: list[list[str]],
    *,
    lineterminator: str = "\n",
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / "companies.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator=lineterminator)
        writer.writerow(COMPANIES_HEADER)
        writer.writerows(companies)
    with open(directory / "facts.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator=lineterminator)
        writer.writerow(FACTS_HEADER)
        writer.writerows(facts)
    return directory


BASE_COMPANIES = [
    ["cvm", "11.111.111/0001-11", "ALPHA SA", "2025-12-31", "0", "1"],
    ["sec", "100", "BETA INC", "2025-12-31", "0", "1"],
]
BASE_FACTS = [
    ["cvm", "11.111.111/0001-11", "current_ratio", "1.5000000000"],
    ["cvm", "11.111.111/0001-11", "total_assets", "2000000"],
    ["sec", "100", "return_on_assets", "0.1234567890"],
    ["sec", "100", "total_assets", "5000000"],
]


def test_identical_directories_match(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dir_a = _write_calc_dir(tmp_path / "a", BASE_COMPANIES, BASE_FACTS)
    dir_b = _write_calc_dir(tmp_path / "b", BASE_COMPANIES, BASE_FACTS)

    code = compare.main([str(dir_a), str(dir_b)])
    out = capsys.readouterr().out

    assert code == 0
    assert "MATCH" in out
    assert "2" in out
    assert "4" in out


def test_ratio_within_1e_minus_9_matches(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    facts_b = [
        ["cvm", "11.111.111/0001-11", "current_ratio", "1.5000000010"],  # diff == 1e-9
        ["cvm", "11.111.111/0001-11", "total_assets", "2000000"],
        ["sec", "100", "return_on_assets", "0.1234567881"],  # diff == 9e-10
        ["sec", "100", "total_assets", "5000000"],
    ]
    dir_a = _write_calc_dir(tmp_path / "a", BASE_COMPANIES, BASE_FACTS)
    dir_b = _write_calc_dir(tmp_path / "b", BASE_COMPANIES, facts_b)

    code = compare.main([str(dir_a), str(dir_b)])
    out = capsys.readouterr().out

    assert code == 0
    assert "MATCH" in out


def test_ratio_above_1e_minus_9_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    facts_b = [
        ["cvm", "11.111.111/0001-11", "current_ratio", "1.5000000011"],  # diff == 1.1e-9
        ["cvm", "11.111.111/0001-11", "total_assets", "2000000"],
        ["sec", "100", "return_on_assets", "0.1234567890"],
        ["sec", "100", "total_assets", "5000000"],
    ]
    dir_a = _write_calc_dir(tmp_path / "a", BASE_COMPANIES, BASE_FACTS)
    dir_b = _write_calc_dir(tmp_path / "b", BASE_COMPANIES, facts_b)

    code = compare.main([str(dir_a), str(dir_b)])
    out = capsys.readouterr().out

    assert code == 1
    assert "MATCH" not in out
    assert "ratios differing by > 1e-9: 1" in out
    assert "current_ratio" in out


def test_all_five_difference_classes_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    companies_a = [
        ["cvm", "11.111.111/0001-11", "ALPHA SA", "2025-12-31", "0", "1"],
        ["sec", "100", "BETA INC", "2025-12-31", "0", "1"],
        ["sec", "200", "ONLY A INC", "2025-12-31", "1", "1"],
    ]
    companies_b = [
        ["cvm", "11.111.111/0001-11", "ALPHA SA RENAMED", "2025-12-31", "0", "1"],
        ["sec", "100", "BETA INC", "2025-12-31", "0", "1"],
        ["sec", "300", "ONLY B INC", "2025-12-31", "1", "1"],
    ]
    facts_a = [
        ["cvm", "11.111.111/0001-11", "current_ratio", "1.5000000000"],
        ["cvm", "11.111.111/0001-11", "total_assets", "2000000"],
        ["sec", "100", "cash", "500"],
    ]
    facts_b = [
        ["cvm", "11.111.111/0001-11", "current_ratio", "1.6000000000"],
        ["cvm", "11.111.111/0001-11", "total_assets", "2000001"],
        ["sec", "100", "equity", "900"],
    ]
    dir_a = _write_calc_dir(tmp_path / "a", companies_a, facts_a)
    dir_b = _write_calc_dir(tmp_path / "b", companies_b, facts_b)

    code = compare.main([str(dir_a), str(dir_b)])
    out = capsys.readouterr().out

    assert code == 1
    assert "different companies: 3" in out
    assert "facts only in A: 1" in out
    assert "facts only in B: 1" in out
    assert "different amounts: 1" in out
    assert "ratios differing by > 1e-9: 1" in out


def test_companies_csv_byte_difference_detected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dir_a = _write_calc_dir(tmp_path / "a", BASE_COMPANIES, BASE_FACTS, lineterminator="\n")
    dir_b = _write_calc_dir(tmp_path / "b", BASE_COMPANIES, BASE_FACTS, lineterminator="\r\n")

    code = compare.main([str(dir_a), str(dir_b)])
    out = capsys.readouterr().out

    assert code == 1
    assert "different companies: 1" in out


def test_examples_capped_at_20(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    facts_a = [["sec", str(i), "total_assets", "100"] for i in range(30)]
    facts_b = [["sec", str(i), "total_assets", "200"] for i in range(30)]
    dir_a = _write_calc_dir(tmp_path / "a", BASE_COMPANIES, facts_a)
    dir_b = _write_calc_dir(tmp_path / "b", BASE_COMPANIES, facts_b)

    code = compare.main([str(dir_a), str(dir_b)])
    out = capsys.readouterr().out

    assert code == 1
    assert "different amounts: 30" in out
    example_lines = [line for line in out.splitlines() if line.startswith("  - ")]
    assert len(example_lines) == 20


def test_missing_file_returns_nonzero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dir_a = _write_calc_dir(tmp_path / "a", BASE_COMPANIES, BASE_FACTS)
    dir_b = tmp_path / "missing"

    code = compare.main([str(dir_a), str(dir_b)])
    assert code == 1
    assert "FAIL" in capsys.readouterr().err
