"""Unit tests for scripts/calc.py using synthetic ZIP datasets (never reads data/raw/)."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import calc  # noqa: E402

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

[sources.sec]
encoding = "utf-8"
delimiter = "\\t"
quoted = true
requires_contact = false

[[sources.sec.files]]
id = "sec-fsds-2026q1"
period = "2026q1"
url = "https://example.test/2026q1.zip"
"""

SUB_HEADER = "adsh\tcik\tname\tform\tperiod\tfy\tfp"
NUM_HEADER = "adsh\ttag\tversion\tddate\tqtrs\tuom\tsegments\tcoreg\tvalue\tfootnote"
BP_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;"
    "ESCALA_MOEDA;ORDEM_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)
FLOW_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;"
    "ESCALA_MOEDA;ORDEM_EXERC;DT_INI_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)


def _bp_row(
    cnpj: str,
    dt_refer: str,
    name: str,
    escala: str,
    ordem: str,
    dt_fim: str,
    code: str,
    desc: str,
    val: str,
) -> str:
    return (
        f"{cnpj};{dt_refer};1;{name};1;DF Consolidado;REAL;"
        f"{escala};{ordem};{dt_fim};{code};{desc};{val};S"
    )


def _flow_row(
    cnpj: str,
    dt_refer: str,
    name: str,
    escala: str,
    ordem: str,
    dt_ini: str,
    dt_fim: str,
    code: str,
    desc: str,
    val: str,
) -> str:
    return (
        f"{cnpj};{dt_refer};1;{name};1;DF Consolidado;REAL;"
        f"{escala};{ordem};{dt_ini};{dt_fim};{code};{desc};{val};S"
    )


def _write_zip(path: Path, members: dict[str, tuple[str, str]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for member_name, (text, encoding) in members.items():
            archive.writestr(member_name, text.encode(encoding))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_dataset(
    root: Path,
    *,
    sec_sub: list[str] | None = None,
    sec_num: list[str] | None = None,
    cvm_2025: dict[str, list[str]] | None = None,
    cvm_2024: dict[str, list[str]] | None = None,
    sec_repeated: list[str] | None = None,
    cvm_2025_repeated: list[str] | None = None,
    corrupt_sha: str | None = None,
) -> Path:
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "config" / "sources.toml").write_text(SOURCES_TOML, encoding="utf-8")

    sub_lines = [SUB_HEADER, *(sec_sub or [])]
    num_lines = [NUM_HEADER, *(sec_num or [])]
    sec_zip = root / "data" / "raw" / "sec" / "2026q1.zip"
    sec_sha = _write_zip(
        sec_zip,
        {
            "sub.txt": ("\n".join(sub_lines) + "\n", "utf-8"),
            "num.txt": ("\n".join(num_lines) + "\n", "utf-8"),
        },
    )

    cvm25_tables = {
        "dfp_cia_aberta_BPA_con_2025.csv": BP_HEADER,
        "dfp_cia_aberta_BPA_ind_2025.csv": BP_HEADER,
        "dfp_cia_aberta_BPP_con_2025.csv": BP_HEADER,
        "dfp_cia_aberta_DRE_con_2025.csv": FLOW_HEADER,
        "dfp_cia_aberta_DFC_MI_con_2025.csv": FLOW_HEADER,
        "dfp_cia_aberta_DFC_MD_con_2025.csv": FLOW_HEADER,
    }
    cvm25_members: dict[str, tuple[str, str]] = {}
    for member, header in cvm25_tables.items():
        rows = (cvm_2025 or {}).get(member, [])
        cvm25_members[member] = ("\n".join([header, *rows]) + "\n", "latin-1")
    cvm25_zip = root / "data" / "raw" / "cvm" / "dfp_2025.zip"
    cvm25_sha = _write_zip(cvm25_zip, cvm25_members)

    cvm24_tables = {
        "dfp_cia_aberta_BPA_con_2024.csv": BP_HEADER,
        "dfp_cia_aberta_BPA_ind_2024.csv": BP_HEADER,
    }
    cvm24_members: dict[str, tuple[str, str]] = {}
    for member, header in cvm24_tables.items():
        rows = (cvm_2024 or {}).get(member, [])
        cvm24_members[member] = ("\n".join([header, *rows]) + "\n", "latin-1")
    cvm24_zip = root / "data" / "raw" / "cvm" / "dfp_2024.zip"
    cvm24_sha = _write_zip(cvm24_zip, cvm24_members)

    manifest: dict[str, dict] = {
        "sec-fsds-2026q1": {
            "path": "data/raw/sec/2026q1.zip",
            "sha256": "0" * 64 if corrupt_sha == "sec-fsds-2026q1" else sec_sha,
            "tables": {
                "num.txt": (
                    {"repeated_keys": {"entities": sec_repeated}}
                    if sec_repeated
                    else {}
                )
            },
        },
        "cvm-dfp-2025": {
            "path": "data/raw/cvm/dfp_2025.zip",
            "sha256": "0" * 64 if corrupt_sha == "cvm-dfp-2025" else cvm25_sha,
            "tables": {
                "dfp_cia_aberta_BPA_con_2025.csv": (
                    {"repeated_keys": {"entities": cvm_2025_repeated}}
                    if cvm_2025_repeated
                    else {}
                )
            },
        },
        "cvm-dfp-2024": {
            "path": "data/raw/cvm/dfp_2024.zip",
            "sha256": "0" * 64 if corrupt_sha == "cvm-dfp-2024" else cvm24_sha,
            "tables": {},
        },
    }
    manifest_path = root / "data" / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return root


def _read_outputs(out_dir: Path) -> tuple[dict[tuple[str, str], dict[str, str]], dict[tuple[str, str, str], str]]:
    with open(out_dir / "companies.csv", encoding="utf-8", newline="") as f:
        companies = {(r["source"], r["company_id"]): r for r in csv.DictReader(f)}
    with open(out_dir / "facts.csv", encoding="utf-8", newline="") as f:
        facts = {(r["source"], r["company_id"], r["metric"]): r["value"] for r in csv.DictReader(f)}
    return companies, facts


def test_cvm_mil_and_unidade_scaling_and_ratios(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        cvm_2025={
            "dfp_cia_aberta_BPA_con_2025.csv": [
                _bp_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "2000.500"),
                _bp_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "PENÚLTIMO", "2024-12-31", "1", "Ativo Total", "1000"),
                _bp_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-12-31", "1.01", "Ativo Circulante", "500"),
                _bp_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-12-31", "1.01.01", "Caixa e Equivalentes de Caixa", "125"),
                _bp_row("22.222.222/0001-22", "2025-12-31", "UNI CORP", "UNIDADE", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "5000000.00"),
            ],
            "dfp_cia_aberta_BPP_con_2025.csv": [
                _bp_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-12-31", "2.01", "Passivo Circulante", "300"),
                _bp_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-12-31", "2.03", "Patrimônio Líquido Consolidado", "800"),
            ],
            "dfp_cia_aberta_DRE_con_2025.csv": [
                _flow_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-01-01", "2025-12-31", "3.01", "Receita de Venda de Bens e/ou Serviços", "400"),
                _flow_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-01-01", "2025-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "100"),
            ],
            "dfp_cia_aberta_DFC_MD_con_2025.csv": [
                _flow_row("11.111.111/0001-11", "2025-12-31", "MIL CORP", "MIL", "ÚLTIMO", "2025-01-01", "2025-12-31", "6.01", "Caixa Líquido Atividades Operacionais", "50"),
            ],
        },
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    companies, facts = _read_outputs(out)

    assert companies[("cvm", "11.111.111/0001-11")]["name"] == "MIL CORP"
    assert companies[("cvm", "11.111.111/0001-11")]["missing_current_ratio"] == "0"
    assert companies[("cvm", "11.111.111/0001-11")]["missing_2022"] == "1"
    assert facts[("cvm", "11.111.111/0001-11", "total_assets")] == "2000500"
    assert facts[("cvm", "11.111.111/0001-11", "total_assets_prev")] == "1000000"
    assert facts[("cvm", "11.111.111/0001-11", "current_ratio")] == "1.6666666667"
    assert facts[("cvm", "11.111.111/0001-11", "asset_growth")] == "1.0005000000"
    assert facts[("cvm", "11.111.111/0001-11", "net_margin")] == "0.2500000000"
    assert facts[("cvm", "11.111.111/0001-11", "operating_cash_flow")] == "50000"
    assert facts[("cvm", "22.222.222/0001-22", "total_assets")] == "5000000"
    assert b"\r" not in (out / "companies.csv").read_bytes()
    assert b"\r" not in (out / "facts.csv").read_bytes()


def test_cvm_unknown_escala_moeda_stops_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _make_dataset(
        tmp_path,
        cvm_2025={
            "dfp_cia_aberta_BPA_con_2025.csv": [
                _bp_row("11.111.111/0001-11", "2025-12-31", "BAD SCALE", "MILHAO", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "10"),
            ],
        },
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 1
    assert "ESCALA_MOEDA" in capsys.readouterr().err


def test_cvm_wrong_description_and_short_period_are_ignored(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        cvm_2025={
            "dfp_cia_aberta_BPA_con_2025.csv": [
                _bp_row("11.111.111/0001-11", "2025-12-31", "BANK CORP", "MIL", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "5000"),
                _bp_row("11.111.111/0001-11", "2025-12-31", "BANK CORP", "MIL", "ÚLTIMO", "2025-12-31", "1.01", "Caixa", "100"),
            ],
            "dfp_cia_aberta_BPP_con_2025.csv": [
                _bp_row("11.111.111/0001-11", "2025-12-31", "BANK CORP", "MIL", "ÚLTIMO", "2025-12-31", "2.03", "Provisões", "999"),
            ],
            "dfp_cia_aberta_DRE_con_2025.csv": [
                _flow_row("11.111.111/0001-11", "2025-12-31", "BANK CORP", "MIL", "ÚLTIMO", "2025-04-01", "2025-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", "300"),
            ],
            "dfp_cia_aberta_DFC_MI_con_2025.csv": [
                _flow_row("11.111.111/0001-11", "2025-12-31", "BANK CORP", "MIL", "ÚLTIMO", "2025-12-01", "2025-12-31", "6.01", "Caixa Líquido Atividades Operacionais", "50"),
            ],
        },
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    companies, facts = _read_outputs(out)

    assert companies[("cvm", "11.111.111/0001-11")]["missing_current_ratio"] == "1"
    assert ("cvm", "11.111.111/0001-11", "current_assets") not in facts
    assert ("cvm", "11.111.111/0001-11", "equity") not in facts
    assert ("cvm", "11.111.111/0001-11", "net_income") not in facts
    assert ("cvm", "11.111.111/0001-11", "operating_cash_flow") not in facts


def test_sec_filters_segments_coreg_uom_qtrs_empty_and_version(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=[
            "0001\t100\tALPHA INC\t10-K\t20251231\t2025\tFY",
        ],
        sec_num=[
            "0001\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000000\t",
            "0001\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\tDim=1\t\t500\t",
            "0001\tLiabilitiesCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\tSubCo\t250\t",
            "0001\tStockholdersEquity\tus-gaap/2025\t20251231\t0\tEUR\t\t\t300\t",
            "0001\tNetIncomeLoss\tus-gaap/2025\t20251231\t1\tUSD\t\t\t100\t",
            "0001\tCashAndCashEquivalentsAtCarryingValue\tus-gaap/2025\t20251231\t0\tUSD\t\t\t\t",
            "0001\tNetCashProvidedByUsedInOperatingActivities\tcustom/2025\t20251231\t4\tUSD\t\t\t90\t",
        ],
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    companies, facts = _read_outputs(out)

    assert facts == {("sec", "100", "total_assets"): "1000000"}
    # Grey zone: AssetsCurrent and LiabilitiesCurrent appear in num.txt (with segments/coreg),
    # so missing_current_ratio must be 0 even though neither produced a fact.
    assert companies[("sec", "100")]["missing_current_ratio"] == "0"
    assert companies[("sec", "100")]["missing_2022"] == "1"


def test_sec_leap_year_february_prev_date(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=[
            "0001\t101\tFEB25 INC\t10-K\t20250228\t2025\tFY",
            "0002\t102\tFEB24 INC\t10-K\t20240229\t2025\tFY",
        ],
        sec_num=[
            "0001\tAssets\tus-gaap/2025\t20250228\t0\tUSD\t\t\t2200000\t",
            "0001\tAssets\tus-gaap/2025\t20240229\t0\tUSD\t\t\t2000000\t",
            "0002\tAssets\tus-gaap/2025\t20240229\t0\tUSD\t\t\t1500000\t",
            "0002\tAssets\tus-gaap/2025\t20230228\t0\tUSD\t\t\t1000000\t",
        ],
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    _, facts = _read_outputs(out)

    assert facts[("sec", "101", "total_assets_prev")] == "2000000"
    assert facts[("sec", "101", "asset_growth")] == "0.1000000000"
    assert facts[("sec", "102", "total_assets_prev")] == "1000000"
    assert facts[("sec", "102", "asset_growth")] == "0.5000000000"


def test_zero_and_negative_divisors_omit_ratios(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=[
            "0001\t200\tZERO DIV\t10-K\t20251231\t2025\tFY",
            "0002\t201\tNEG DIV\t10-K\t20251231\t2025\tFY",
        ],
        sec_num=[
            "0001\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t0\t",
            "0001\tAssets\tus-gaap/2025\t20241231\t0\tUSD\t\t\t0\t",
            "0001\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t100\t",
            "0001\tLiabilitiesCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t0\t",
            "0001\tNetIncomeLoss\tus-gaap/2025\t20251231\t4\tUSD\t\t\t50\t",
            "0001\tStockholdersEquity\tus-gaap/2025\t20251231\t0\tUSD\t\t\t25\t",
            "0002\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t-100\t",
            "0002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t100\t",
            "0002\tLiabilitiesCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t-10\t",
            "0002\tNetIncomeLoss\tus-gaap/2025\t20251231\t4\tUSD\t\t\t50\t",
        ],
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    _, facts = _read_outputs(out)

    for cik in ("200", "201"):
        for ratio in ("current_ratio", "return_on_assets", "equity_ratio", "asset_growth"):
            assert ("sec", cik, ratio) not in facts


def test_missing_flags_and_grey_zone_sec_and_cvm(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=[
            "0001\t301\tSEC NO ASSETS\t10-K\t20251231\t2025\tFY",
            "0002\t302\tSEC MISSING CR\t10-K\t20251231\t2025\tFY",
            "0003\t303\tSEC HAS 2022\t10-K\t20251231\t2025\tFY",
        ],
        sec_num=[
            # 301 has no total_assets -> both flags must be 0
            "0001\tNetIncomeLoss\tus-gaap/2025\t20251231\t4\tUSD\t\t\t10\t",
            # 302 has total_assets, lacks LiabilitiesCurrent and 2022 Assets -> both flags 1
            "0002\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
            "0002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t500\t",
            # 303 has total_assets, has 2022 Assets (grey zone for 2022 -> flag 0), lacks AssetsCurrent -> flag 1
            "0003\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
            "0003\tAssets\tus-gaap/2025\t20221231\t0\tUSD\t\t\t800\t",
        ],
        cvm_2025={
            "dfp_cia_aberta_BPA_con_2025.csv": [
                # Grey zone for current_ratio: present only in PENÚLTIMO
                _bp_row("33.333.333/0001-33", "2025-12-31", "CVM GREY", "MIL", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "2000"),
                _bp_row("33.333.333/0001-33", "2025-12-31", "CVM GREY", "MIL", "PENÚLTIMO", "2024-12-31", "1.01", "Ativo Circulante", "400"),
            ],
            "dfp_cia_aberta_BPP_con_2025.csv": [
                _bp_row("33.333.333/0001-33", "2025-12-31", "CVM GREY", "MIL", "PENÚLTIMO", "2024-12-31", "2.01", "Passivo Circulante", "200"),
            ],
        },
        cvm_2024={
            "dfp_cia_aberta_BPA_ind_2024.csv": [
                _bp_row("33.333.333/0001-33", "2024-12-31", "CVM GREY", "MIL", "PENÚLTIMO", "2022-12-31", "1", "Ativo Total", "1500"),
            ],
        },
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    companies, facts = _read_outputs(out)

    assert companies[("sec", "301")]["missing_current_ratio"] == "0"
    assert companies[("sec", "301")]["missing_2022"] == "0"
    assert companies[("sec", "302")]["missing_current_ratio"] == "1"
    assert companies[("sec", "302")]["missing_2022"] == "1"
    assert companies[("sec", "303")]["missing_current_ratio"] == "1"
    assert companies[("sec", "303")]["missing_2022"] == "0"
    assert companies[("cvm", "33.333.333/0001-33")]["missing_current_ratio"] == "0"
    assert companies[("cvm", "33.333.333/0001-33")]["missing_2022"] == "0"
    assert ("cvm", "33.333.333/0001-33", "current_ratio") not in facts


def test_repeated_keys_and_duplicate_sec_cik_are_excluded(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=[
            "0001\t401\tGOOD SEC\t10-K\t20251231\t2025\tFY",
            "0002\t402\tREPEATED SEC\t10-K\t20251231\t2025\tFY",
            "0003\t403\tTWO FILINGS A\t10-K\t20251231\t2025\tFY",
            "0004\t403\tTWO FILINGS B\t10-K\t20251231\t2025\tFY",
        ],
        sec_num=[
            "0001\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
            "0002\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
            "0003\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
        ],
        cvm_2025={
            "dfp_cia_aberta_BPA_con_2025.csv": [
                _bp_row("44.444.444/0001-44", "2025-12-31", "GOOD CVM", "MIL", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "100"),
                _bp_row("55.555.555/0001-55", "2025-12-31", "REPEATED CVM", "MIL", "ÚLTIMO", "2025-12-31", "1", "Ativo Total", "100"),
            ],
        },
        sec_repeated=["0002"],
        cvm_2025_repeated=["55.555.555/0001-55 | 2025-12-31"],
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    companies, _ = _read_outputs(out)

    assert sorted(companies) == [("cvm", "44.444.444/0001-44"), ("sec", "401")]


def test_duplicate_metric_value_stops_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=[
            "0001\t501\tDUP METRIC\t10-K\t20251231\t2025\tFY",
        ],
        sec_num=[
            "0001\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
            "0001\tAssets\tus-gaap/2024\t20251231\t0\tUSD\t\t\t1000\t",
        ],
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 1
    assert "duplicate" in capsys.readouterr().err.lower()


def test_zip_sha256_mismatch_stops_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _make_dataset(tmp_path, corrupt_sha="sec-fsds-2026q1")
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 1
    assert "sha256" in capsys.readouterr().err.lower()


def test_round_half_even_on_ratios(tmp_path: Path) -> None:
    root = _make_dataset(
        tmp_path,
        sec_sub=["0001\t601\tROUNDING INC\t10-K\t20251231\t2025\tFY"],
        sec_num=[
            "0001\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t200000000000\t",
            # 1 / 2e11 = 0.000000000005 -> half to even = 0.0000000000
            "0001\tNetIncomeLoss\tus-gaap/2025\t20251231\t4\tUSD\t\t\t1\t",
            # 3 / 2e11 = 0.000000000015 -> half to even = 0.0000000000 (wait: 15 at 11th/12th -> let's use 3e1 / 2e11 = 0.00000000015 -> 0.0000000002)
            "0001\tStockholdersEquity\tus-gaap/2025\t20251231\t0\tUSD\t\t\t30\t",
            # 10 / 2e11 = 0.00000000005 -> half to even = 0.0000000000
            "0001\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t10\t",
            "0001\tLiabilitiesCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t200000000000\t",
        ],
    )
    out = tmp_path / "out"
    assert calc.main(["--out", str(out)], root=root) == 0
    _, facts = _read_outputs(out)

    assert facts[("sec", "601", "current_ratio")] == "0.0000000000"
    assert facts[("sec", "601", "equity_ratio")] == "0.0000000002"
