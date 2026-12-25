"""Unit tests for scripts/restated.py using synthetic ZIP datasets (never reads data/raw/)."""
from __future__ import annotations

import csv
import errno
import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import restated  # noqa: E402

SOURCES_TOML = """
[sources.cvm]
encoding = "latin-1"
delimiter = ";"
requires_contact = false

[[sources.cvm.files]]
id = "cvm-dfp-2024"
period = "2024"
url = "https://example.test/dfp_cia_aberta_2024.zip"

[[sources.cvm.files]]
id = "cvm-dfp-2025"
period = "2025"
url = "https://example.test/dfp_cia_aberta_2025.zip"
"""

BP_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;"
    "ESCALA_MOEDA;ORDEM_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)
FLOW_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;"
    "ESCALA_MOEDA;ORDEM_EXERC;DT_INI_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)
COMPANIES_HEADER = [
    "source",
    "company_id",
    "name",
    "closing_date",
    "missing_current_ratio",
    "missing_2022",
]


def _bp_row(
    cnpj: str,
    dt_refer: str,
    escala: str,
    ordem: str,
    dt_fim: str,
    code: str,
    desc: str,
    val: str,
) -> str:
    return (
        f"{cnpj};{dt_refer};1;TEST SA;1;DF Consolidado;REAL;"
        f"{escala};{ordem};{dt_fim};{code};{desc};{val};S"
    )


def _dre_row(
    cnpj: str,
    dt_refer: str,
    escala: str,
    ordem: str,
    dt_ini: str,
    dt_fim: str,
    code: str,
    desc: str,
    val: str,
) -> str:
    return (
        f"{cnpj};{dt_refer};1;TEST SA;1;DF Consolidado;REAL;"
        f"{escala};{ordem};{dt_ini};{dt_fim};{code};{desc};{val};S"
    )


def _write_zip(path: Path, members: dict[str, str]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text.encode("latin-1"))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_dataset(
    root: Path,
    *,
    companies_rows: list[list[str]],
    cvm_2024: dict[str, list[str]] | None = None,
    cvm_2025: dict[str, list[str]] | None = None,
    repeated_2024_con: list[str] | None = None,
    repeated_2024_ind: list[str] | None = None,
    corrupt_sha: str | None = None,
    extra_2024_members: dict[str, str] | None = None,
    extra_2025_members: dict[str, str] | None = None,
    companies_header: list[str] | None = None,
    bp_header_override: str | None = None,
) -> Path:
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "config" / "sources.toml").write_text(SOURCES_TOML, encoding="utf-8")

    inputs_dir = root / "benchmark" / "v1" / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    with open(inputs_dir / "companies.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(companies_header if companies_header is not None else COMPANIES_HEADER)
        w.writerows(companies_rows)

    bp_hdr = bp_header_override if bp_header_override is not None else BP_HEADER
    cvm24_members = {
        "dfp_cia_aberta_BPA_con_2024.csv": "\n".join(
            [bp_hdr, *((cvm_2024 or {}).get("BPA", []))]
        )
        + "\n",
        "dfp_cia_aberta_BPP_con_2024.csv": "\n".join(
            [BP_HEADER, *((cvm_2024 or {}).get("BPP", []))]
        )
        + "\n",
        "dfp_cia_aberta_DRE_con_2024.csv": "\n".join(
            [FLOW_HEADER, *((cvm_2024 or {}).get("DRE", []))]
        )
        + "\n",
    }
    if extra_2024_members:
        cvm24_members.update(extra_2024_members)
    zip24 = root / "data" / "raw" / "cvm" / "dfp_2024.zip"
    sha24 = _write_zip(zip24, cvm24_members)

    cvm25_members = {
        "dfp_cia_aberta_BPA_con_2025.csv": "\n".join(
            [BP_HEADER, *((cvm_2025 or {}).get("BPA", []))]
        )
        + "\n",
        "dfp_cia_aberta_BPP_con_2025.csv": "\n".join(
            [BP_HEADER, *((cvm_2025 or {}).get("BPP", []))]
        )
        + "\n",
        "dfp_cia_aberta_DRE_con_2025.csv": "\n".join(
            [FLOW_HEADER, *((cvm_2025 or {}).get("DRE", []))]
        )
        + "\n",
    }
    if extra_2025_members:
        cvm25_members.update(extra_2025_members)
    zip25 = root / "data" / "raw" / "cvm" / "dfp_2025.zip"
    sha25 = _write_zip(zip25, cvm25_members)

    tables_2024: dict[str, dict] = {}
    if repeated_2024_con:
        tables_2024["dfp_cia_aberta_BPA_con_2024.csv"] = {
            "repeated_keys": {"entities": repeated_2024_con}
        }
    if repeated_2024_ind:
        tables_2024["dfp_cia_aberta_BPA_ind_2024.csv"] = {
            "repeated_keys": {"entities": repeated_2024_ind}
        }

    manifest = {
        "cvm-dfp-2024": {
            "path": "data/raw/cvm/dfp_2024.zip",
            "sha256": "0" * 64 if corrupt_sha == "2024" else sha24,
            "tables": tables_2024,
        },
        "cvm-dfp-2025": {
            "path": "data/raw/cvm/dfp_2025.zip",
            "sha256": "0" * 64 if corrupt_sha == "2025" else sha25,
            "tables": {},
        },
    }
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return root


def _read_restated_csv(path: Path) -> tuple[bytes, list[str]]:
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines()
    return raw, lines


def test_all_six_metrics_scaling_formatting_and_text_sort(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    c1 = "22.000.000/0001-01"
    c2 = "11.000.000/0001-02"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[
            ["cvm", c1, "BETA SA", "2025-12-31", "0", "1"],
            ["cvm", c2, "ALFA SA", "2025-12-31", "0", "1"],
        ],
        cvm_2024={
            "BPA": [
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "1000.50"),
                _bp_row(c1, "2024-12-31", "UNIDADE", "ÚLTIMO", "2024-12-31", "1.01", "Ativo Circulante", "500.250"),
                _bp_row(c2, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "2000"),
            ],
            "BPP": [
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "2.01", "Passivo Circulante", "300"),
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "2.03", "Patrimônio Líquido Consolidado", "-100.00"),
            ],
            "DRE": [
                _dre_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-01-01", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "-0.00"),
                _dre_row(c1, "2024-12-31", "UNIDADE", "ÚLTIMO", "2024-01-01", "2024-12-31", "3.01", "Receita de Venda de Bens e/ou Serviços", "7500.10"),
            ],
        },
        cvm_2025={
            "BPA": [
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "1050"),
                _bp_row(c1, "2025-12-31", "UNIDADE", "PENÚLTIMO", "2024-12-31", "1.01", "Ativo Circulante", "510.750"),
                _bp_row(c2, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "2100"),
            ],
            "BPP": [
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "2.01", "Passivo Circulante", "320"),
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "2.03", "Patrimônio Líquido Consolidado", "-80"),
            ],
            "DRE": [
                _dre_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-01-01", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "50"),
                _dre_row(c1, "2025-12-31", "UNIDADE", "PENÚLTIMO", "2024-01-01", "2024-12-31", "3.01", "Receita de Venda de Bens e/ou Serviços", "7600.00"),
            ],
        },
    )

    out_dir = tmp_path / "nested" / "out"
    rc = restated.main(["--out", str(out_dir)], root=root)
    assert rc == 0
    # Re-running into an existing output directory succeeds
    assert restated.main(["--out", str(out_dir)], root=root) == 0

    captured = capsys.readouterr()
    assert "7" in captured.out
    assert c1 not in captured.out
    assert c2 not in captured.out

    raw, lines = _read_restated_csv(out_dir / "restated.csv")
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert lines[0] == "company_id,metric,filed_2024,filed_2025"
    expected_rows = [
        f"{c2},total_assets,2000000,2100000",
        f"{c1},current_assets,500.25,510.75",
        f"{c1},current_liabilities,300000,320000",
        f"{c1},equity,-100000,-80000",
        f"{c1},net_income,0,50000",
        f"{c1},revenue,7500.1,7600",
        f"{c1},total_assets,1000500,1050000",
    ]
    assert lines[1:] == sorted(expected_rows)


def test_company_filtering_source_closing_date_and_repeated_keys(tmp_path: Path) -> None:
    c_ok = "10.000.000/0001-01"
    c_other_date = "20.000.000/0001-02"
    c_rep_con = "30.000.000/0001-03"
    c_rep_ind = "40.000.000/0001-04"
    c_rep_other_dt = "50.000.000/0001-05"
    c_sec = "9999999"
    c_unlisted = "60.000.000/0001-06"

    all_cids = [c_ok, c_other_date, c_rep_con, c_rep_ind, c_rep_other_dt, c_sec, c_unlisted]
    bpa_24 = [
        _bp_row(cid, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100")
        for cid in all_cids
    ]
    bpa_25 = [
        _bp_row(cid, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "120")
        for cid in all_cids
    ]

    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[
            ["cvm", c_ok, "OK SA", "2025-12-31", "0", "1"],
            ["cvm", c_other_date, "MAR SA", "2025-03-31", "0", "1"],
            ["cvm", c_rep_con, "REP CON SA", "2025-12-31", "0", "1"],
            ["cvm", c_rep_ind, "REP IND SA", "2025-12-31", "0", "1"],
            ["cvm", c_rep_other_dt, "REP OTHER DT SA", "2025-12-31", "0", "1"],
            ["sec", c_sec, "SEC INC", "2025-12-31", "0", "1"],
        ],
        cvm_2024={"BPA": bpa_24},
        cvm_2025={"BPA": bpa_25},
        repeated_2024_con=[f"{c_rep_con} | 2024-12-31"],
        repeated_2024_ind=[
            f"{c_rep_ind} | 2024-12-31",
            f"{c_rep_other_dt} | 2024-03-31",
        ],
    )

    out_dir = tmp_path / "out"
    assert restated.main(["--out", str(out_dir)], root=root) == 0
    _, lines = _read_restated_csv(out_dir / "restated.csv")
    assert lines == [
        "company_id,metric,filed_2024,filed_2025",
        f"{c_ok},total_assets,100000,120000",
        f"{c_rep_other_dt},total_assets,100000,120000",
    ]


def test_row_filtering_ordem_dates_accounts_consolidated_dre_period_and_intersection(
    tmp_path: Path,
) -> None:
    c1 = "10.000.000/0001-01"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", c1, "FILTER SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "BPA": [
                # Valid total_assets
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100"),
                # Ignored: wrong ORDEM_EXERC
                _bp_row(c1, "2024-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "999"),
                # Ignored: wrong DT_REFER
                _bp_row(c1, "2024-06-30", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "888"),
                # Ignored: wrong DT_FIM_EXERC
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2023-12-31", "1", "Ativo Total", "777"),
                # Only in 2024 (current_assets missing in 2025)
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1.01", "Ativo Circulante", "40"),
                # Ignored account: cash
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1.01.01", "Caixa e Equivalentes de Caixa", "10"),
                # Ignored: wrong description for code 1
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Outro Nome", "555"),
            ],
            "BPP": [
                # Ignored: bank account with code 2.03 but different DS_CONTA
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "2.03", "Provisões", "50"),
                # Ignored: wrong code with right DS_CONTA
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "2.99", "Passivo Circulante", "50"),
            ],
            "DRE": [
                # Valid 12-month net_income
                _dre_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-01-01", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "20"),
                # Ignored: 9-month revenue in 2024
                _dre_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-04-01", "2024-12-31", "3.01", "Receita de Venda de Bens e/ou Serviços", "300"),
                # Ignored: 13-month net_income in 2024
                _dre_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2023-12-01", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "99"),
            ],
        },
        cvm_2025={
            "BPA": [
                # Valid total_assets
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "110"),
                # Ignored: wrong ORDEM_EXERC
                _bp_row(c1, "2025-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "999"),
                # Ignored: wrong DT_REFER
                _bp_row(c1, "2025-09-30", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "888"),
                # Ignored: wrong DT_FIM_EXERC
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2025-12-31", "1", "Ativo Total", "777"),
            ],
            "BPP": [
                # Only in 2025 (current_liabilities missing in 2024)
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "2.01", "Passivo Circulante", "25"),
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "2.03", "Provisões", "60"),
            ],
            "DRE": [
                # Valid 12-month net_income
                _dre_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-01-01", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "25"),
                # Valid 12-month revenue in 2025, but 2024 only had 9-month -> must NOT be emitted
                _dre_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-01-01", "2024-12-31", "3.01", "Receita de Venda de Bens e/ou Serviços", "310"),
                # Ignored: 11-month net_income in 2025
                _dre_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-02-01", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "88"),
            ],
        },
        extra_2024_members={
            "dfp_cia_aberta_BPA_ind_2024.csv": "\n".join([
                BP_HEADER,
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1.01", "Ativo Circulante", "40"),
            ]) + "\n",
        },
        extra_2025_members={
            "dfp_cia_aberta_BPA_ind_2025.csv": "\n".join([
                BP_HEADER,
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1.01", "Ativo Circulante", "45"),
            ]) + "\n",
        },
    )

    out_dir = tmp_path / "out"
    assert restated.main(["--out", str(out_dir)], root=root) == 0
    _, lines = _read_restated_csv(out_dir / "restated.csv")
    assert lines == [
        "company_id,metric,filed_2024,filed_2025",
        f"{c1},net_income,20000,25000",
        f"{c1},total_assets,100000,110000",
    ]


@pytest.mark.parametrize("corrupt_which", ["2024", "2025"])
def test_corrupt_zip_sha_fails(tmp_path: Path, corrupt_which: str) -> None:
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", "10.000.000/0001-01", "SA", "2025-12-31", "0", "1"]],
        corrupt_sha=corrupt_which,
    )
    assert restated.main(["--out", str(tmp_path / "out")], root=root) == 1


def test_duplicate_value_in_2024_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    c1 = "10.000.000/0001-01"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", c1, "DUP SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "BPA": [
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100"),
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100"),
            ]
        },
        cvm_2025={
            "BPA": [
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "110"),
            ]
        },
    )
    assert restated.main(["--out", str(tmp_path / "out")], root=root) == 1
    err = capsys.readouterr().err
    assert "FAIL" in err
    assert " cvm " in err


def test_duplicate_value_in_2025_fails(tmp_path: Path) -> None:
    c1 = "10.000.000/0001-01"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", c1, "DUP SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "BPA": [
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100"),
            ]
        },
        cvm_2025={
            "BPA": [
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "110"),
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "115"),
            ]
        },
    )
    assert restated.main(["--out", str(tmp_path / "out")], root=root) == 1


@pytest.mark.parametrize("bad_year", ["2024", "2025"])
def test_unknown_scale_fails(tmp_path: Path, bad_year: str) -> None:
    c1 = "10.000.000/0001-01"
    s24 = "BILHAO" if bad_year == "2024" else "MIL"
    s25 = "BILHAO" if bad_year == "2025" else "MIL"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", c1, "SCALE SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "BPA": [_bp_row(c1, "2024-12-31", s24, "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100")]
        },
        cvm_2025={
            "BPA": [_bp_row(c1, "2025-12-31", s25, "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "110")]
        },
    )
    assert restated.main(["--out", str(tmp_path / "out")], root=root) == 1


@pytest.mark.parametrize("bad_val", ["abc", "NaN", ""])
def test_invalid_number_fails(tmp_path: Path, bad_val: str) -> None:
    c1 = "10.000.000/0001-01"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", c1, "NUM SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "BPA": [_bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", bad_val)]
        },
        cvm_2025={
            "BPA": [_bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "110")]
        },
    )
    assert restated.main(["--out", str(tmp_path / "out")], root=root) == 1


def test_missing_or_invalid_inputs_fail(tmp_path: Path) -> None:
    # Bad companies.csv header
    root1 = _make_dataset(
        tmp_path / "r1",
        companies_rows=[],
        companies_header=["wrong", "header"],
    )
    assert restated.main(["--out", str(tmp_path / "o1")], root=root1) == 1

    # Missing companies.csv raises RestatedError explicitly
    root2 = _make_dataset(tmp_path / "r2", companies_rows=[])
    (root2 / "benchmark" / "v1" / "inputs" / "companies.csv").unlink()
    with pytest.raises(restated.RestatedError):
        restated.run_restated(root2, tmp_path / "o2")

    # Missing manifest.json
    root3 = _make_dataset(tmp_path / "r3", companies_rows=[])
    (root3 / "data" / "manifest.json").unlink()
    assert restated.main(["--out", str(tmp_path / "o3")], root=root3) == 1

    # Missing cvm source in sources.toml raises RestatedError explicitly
    root4 = _make_dataset(tmp_path / "r4", companies_rows=[])
    (root4 / "config" / "sources.toml").write_text("[sources.sec]\n", encoding="utf-8")
    with pytest.raises(restated.RestatedError):
        restated.run_restated(root4, tmp_path / "o4")

    # Missing column in BPA CSV
    root5 = _make_dataset(
        tmp_path / "r5",
        companies_rows=[["cvm", "10.000.000/0001-01", "SA", "2025-12-31", "0", "1"]],
        bp_header_override="CNPJ_CIA;DT_REFER",
    )
    assert restated.main(["--out", str(tmp_path / "o5")], root=root5) == 1

    # Empty CSV member fails loudly
    root6 = _make_dataset(
        tmp_path / "r6",
        companies_rows=[["cvm", "10.000.000/0001-01", "SA", "2025-12-31", "0", "1"]],
        extra_2024_members={"dfp_cia_aberta_BPA_con_2024.csv": ""},
    )
    with pytest.raises(restated.RestatedError):
        restated.run_restated(root6, tmp_path / "o6")


def test_cross_year_twelve_month_period_root_and_cli_entry(tmp_path: Path) -> None:
    assert restated.ROOT == REPO
    assert restated._is_twelve_month_period("2023-07-01", "2024-06-30", "ctx")
    assert not restated._is_twelve_month_period("2023-06-01", "2024-06-30", "ctx")

    # Missing --out is rejected by argparse
    with pytest.raises(SystemExit) as exc_info:
        restated.main([], root=tmp_path)
    assert exc_info.value.code != 0

    # Running script as __main__ with --help prints usage and exits 0
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "restated.py"), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--out" in proc.stdout


def _make_simple_restated_root(root: Path, val_2025: str = "110") -> Path:
    c1 = "10.000.000/0001-01"
    return _make_dataset(
        root,
        companies_rows=[["cvm", c1, "SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "BPA": [
                _bp_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "2024-12-31", "1", "Ativo Total", "100")
            ]
        },
        cvm_2025={
            "BPA": [
                _bp_row(c1, "2025-12-31", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", val_2025)
            ]
        },
    )


@pytest.mark.parametrize("has_previous", [False, True])
def test_atomic_write_mid_write_failure_preserves_destination_and_cleans_temp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    has_previous: bool,
) -> None:
    root = _make_simple_restated_root(tmp_path / "repo")
    out_dir = tmp_path / "out"
    dest = out_dir / "restated.csv"
    prev_bytes = b"company_id,metric,filed_2024,filed_2025\n99,total_assets,1,2\n"
    if has_previous:
        out_dir.mkdir(parents=True)
        dest.write_bytes(prev_bytes)

    real_write_text = Path.write_text

    def failing_write(self: Path, data: str, *args: object, **kwargs: object) -> int:
        # Simulate partial write followed by ENOSPC (OSError(28))
        real_write_text(self, data[:10], *args, **kwargs)
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "write_text", failing_write)

    rc = restated.main(["--out", str(out_dir)], root=root)
    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "No space left on device" in captured.err

    if has_previous:
        assert dest.read_bytes() == prev_bytes
        assert [p.name for p in out_dir.iterdir()] == ["restated.csv"]
    else:
        assert not dest.exists()
        assert list(out_dir.iterdir()) == []

    # Retrying after the failure succeeds cleanly
    monkeypatch.setattr(Path, "write_text", real_write_text)
    assert restated.main(["--out", str(out_dir)], root=root) == 0
    assert dest.read_text(encoding="utf-8") == (
        "company_id,metric,filed_2024,filed_2025\n"
        "10.000.000/0001-01,total_assets,100000,110000\n"
    )
    assert [p.name for p in out_dir.iterdir()] == ["restated.csv"]


@pytest.mark.parametrize("has_previous", [False, True])
def test_atomic_write_replace_failure_preserves_destination_and_cleans_temp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    has_previous: bool,
) -> None:
    root = _make_simple_restated_root(tmp_path / "repo")
    out_dir = tmp_path / "out"
    dest = out_dir / "restated.csv"
    prev_bytes = b"company_id,metric,filed_2024,filed_2025\n99,total_assets,1,2\n"
    if has_previous:
        out_dir.mkdir(parents=True)
        dest.write_bytes(prev_bytes)

    real_replace = os.replace

    def failing_replace(src: object, dst: object) -> None:
        raise OSError(errno.EACCES, "replace blocked")

    monkeypatch.setattr(os, "replace", failing_replace)

    rc = restated.main(["--out", str(out_dir)], root=root)
    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "replace blocked" in captured.err

    if has_previous:
        assert dest.read_bytes() == prev_bytes
        assert [p.name for p in out_dir.iterdir()] == ["restated.csv"]
    else:
        assert not dest.exists()
        assert list(out_dir.iterdir()) == []

    # Retrying succeeds
    monkeypatch.setattr(os, "replace", real_replace)
    assert restated.main(["--out", str(out_dir)], root=root) == 0
    assert [p.name for p in out_dir.iterdir()] == ["restated.csv"]


def test_atomic_write_cleanup_failure_preserves_original_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _make_simple_restated_root(tmp_path / "repo")
    out_dir = tmp_path / "out"

    def failing_write(self: Path, data: str, *args: object, **kwargs: object) -> int:
        raise OSError(errno.ENOSPC, "disk full original")

    def failing_unlink(self: Path, *args: object, **kwargs: object) -> None:
        raise OSError(errno.EACCES, "cleanup denied")

    monkeypatch.setattr(Path, "write_text", failing_write)
    monkeypatch.setattr(Path, "unlink", failing_unlink)

    with pytest.raises(OSError, match="disk full original") as exc_info:
        restated.run_restated(root, out_dir)
    assert any("cleanup denied" in note for note in getattr(exc_info.value, "__notes__", []))

    rc = restated.main(["--out", str(out_dir)], root=root)
    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "disk full original" in captured.err


def test_invalid_dre_start_date_fails(tmp_path: Path) -> None:
    c1 = "10.000.000/0001-01"
    root = _make_dataset(
        tmp_path / "repo",
        companies_rows=[["cvm", c1, "DRE SA", "2025-12-31", "0", "1"]],
        cvm_2024={
            "DRE": [
                _dre_row(c1, "2024-12-31", "MIL", "ÚLTIMO", "not-a-date", "2024-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "10"),
            ]
        },
        cvm_2025={},
    )
    assert restated.main(["--out", str(tmp_path / "out")], root=root) == 1
