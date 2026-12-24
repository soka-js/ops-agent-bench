"""The frozen benchmark v1 must never change (ADR 0007, E6).

benchmark/v1/inputs holds the exact values it was built from, so this runs without data/raw/.
If one of these tests fails, fix the code. A real change to the benchmark is a new version.
"""
import hashlib
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import build_benchmark  # noqa: E402
import calc  # noqa: E402
import compare  # noqa: E402

V1 = REPO / "benchmark" / "v1"
FROZEN = {
    "inputs/companies.csv": "fb95f2d55aaea0556eadf2c3474dbcd34b9339a33d1a7bd8ce8ef29e0113d0b2",
    "inputs/facts.csv": "3de70f5f441ae711aaf74ac2f96d059bf9ba125b2c3f99648c722ca47f5c0266",
    "exam/questions.jsonl": "c4a67ec55078726ea98eb3981586983c2d0fa45c9c33531ba09104ec4500ec27",
    "exam/answers.jsonl": "5734c0dac7542c727c11f415768517146990947515001ce7780748668bf829c7",
    "dev/questions.jsonl": "c7f95ae778559b22cbf6c6ff797cb09361beb1cdeae386fd42717cb49c956d71",
    "dev/answers.jsonl": "96341c3601ae7689179346020c604906525fd1dca185ff9fc41cdf3e87b5a580",
    "meta.json": "81d3ce26a6f012b7e27cb115caa97013f4de29f87a44924ced4b973e1729d9f0",
}


def test_v1_has_only_the_frozen_files():
    assert {p.relative_to(V1).as_posix() for p in V1.rglob("*") if p.is_file()} == set(FROZEN)


@pytest.mark.parametrize("name", FROZEN)
def test_v1_file_is_unchanged(name):
    assert hashlib.sha256((V1 / name).read_bytes()).hexdigest() == FROZEN[name]


def test_v1_is_rebuilt_byte_for_byte(tmp_path):
    out = tmp_path / "v1"
    assert build_benchmark.main(["--calc", str(V1 / "inputs"), "--out", str(out)], root=REPO) == 0
    built = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert built == {name: (V1 / name).read_bytes() for name in FROZEN if not name.startswith("inputs/")}


# ---- rules that the frozen data does not exercise

def test_company_with_exactly_one_million_in_assets_is_eligible():
    company = build_benchmark.Company("sec", "1", "EDGE CO", "2025-12-31", 0, 0)
    for value, expected in (("1000000", [company]), ("999999.99", [])):
        facts = {("sec", "1", "total_assets"): (value, Decimal(value))}
        assert build_benchmark.filter_eligible([company], facts, "sec") == expected


@pytest.mark.parametrize("ratio, divisor", [
    ("current_ratio", "current_liabilities"),
    ("return_on_assets", "total_assets"),
    ("equity_ratio", "total_assets"),
    ("asset_growth", "total_assets_prev"),
    ("net_margin", "revenue"),
])
def test_each_ratio_needs_a_positive_divisor(ratio, divisor):
    names = ("current_assets", "current_liabilities", "net_income", "total_assets", "equity",
             "total_assets_prev", "revenue")
    amounts = dict.fromkeys(names, Decimal(10))
    assert ratio in calc.compute_ratios("cvm", amounts)
    for value in (0, -10):
        assert ratio not in calc.compute_ratios("cvm", {**amounts, divisor: Decimal(value)})


def test_match_reports_companies_and_values_in_order(capsys):
    assert compare.main([str(V1 / "inputs"), str(V1 / "inputs")]) == 0
    assert "MATCH  4620 companies, 49417 facts" in capsys.readouterr().out
