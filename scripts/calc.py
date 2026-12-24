"""Compute exact financial metrics and company flags from frozen SEC and CVM ZIPs.

Usage:
    .venv\\Scripts\\python.exe scripts/calc.py --out build/calc_python
"""
from __future__ import annotations

import argparse
import calendar
import contextlib
import csv
import datetime as dt
import sys
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from pathlib import Path
from typing import Any

from data import DataError, load_manifest, load_sources, read_rows, sha256

ROOT = Path(__file__).resolve().parents[1]

SEC_FILE_ID = "sec-fsds-2026q1"
CVM_2025_FILE_ID = "cvm-dfp-2025"
CVM_2024_FILE_ID = "cvm-dfp-2024"

DECIMAL_PRECISION = 50
RATIO_QUANT = Decimal("0.0000000001")
THOUSAND = Decimal("1000")
UNIT = Decimal("1")

SEC_CLOSING_METRICS: dict[tuple[str, str], str] = {
    ("Assets", "0"): "total_assets",
    ("AssetsCurrent", "0"): "current_assets",
    ("LiabilitiesCurrent", "0"): "current_liabilities",
    ("StockholdersEquity", "0"): "equity",
    ("CashAndCashEquivalentsAtCarryingValue", "0"): "cash",
    ("NetIncomeLoss", "4"): "net_income",
    ("NetCashProvidedByUsedInOperatingActivities", "4"): "operating_cash_flow",
}

CVM_BPA_ACCOUNTS: dict[tuple[str, str], str] = {
    ("1", "Ativo Total"): "total_assets",
    ("1.01", "Ativo Circulante"): "current_assets",
    ("1.01.01", "Caixa e Equivalentes de Caixa"): "cash",
}

CVM_BPP_ACCOUNTS: dict[tuple[str, str], str] = {
    ("2.01", "Passivo Circulante"): "current_liabilities",
    ("2.03", "Patrimônio Líquido Consolidado"): "equity",
}

CVM_DRE_ACCOUNTS: dict[tuple[str, str], str] = {
    ("3.11", "Lucro/Prejuízo Consolidado do Período"): "net_income",
    ("3.01", "Receita de Venda de Bens e/ou Serviços"): "revenue",
}

CVM_DFC_ACCOUNTS: dict[tuple[str, str], str] = {
    ("6.01", "Caixa Líquido Atividades Operacionais"): "operating_cash_flow",
}

CVM_CURRENT_ASSETS_KEY = ("1.01", "Ativo Circulante")
CVM_CURRENT_LIABILITIES_KEY = ("2.01", "Passivo Circulante")
CVM_TOTAL_ASSETS_KEY = ("1", "Ativo Total")


class CalcError(Exception):
    """Raised when an input or calculation rule is violated."""


@dataclass(frozen=True)
class CompanyRow:
    source: str
    company_id: str
    name: str
    closing_date: str
    missing_current_ratio: int
    missing_2022: int


@dataclass(frozen=True)
class FactRow:
    source: str
    company_id: str
    metric: str
    value: str


@dataclass(frozen=True)
class SecFiling:
    adsh: str
    cik: str
    name: str
    closing_date: dt.date
    closing_ddate: str
    prev_ddate: str


@dataclass(frozen=True)
class CvmCompany:
    cnpj: str
    name: str
    closing_date: dt.date
    closing_iso: str


def verify_zip(root: Path, manifest: dict[str, Any], file_id: str) -> Path:
    """Verify that a frozen ZIP exists and matches its SHA-256 in the manifest."""
    entry = manifest.get(file_id)
    if not entry:
        raise CalcError(f"{file_id} is missing from data/manifest.json")
    path = root / entry["path"]
    if not path.exists():
        raise CalcError(f"{entry['path']} is missing on disk")
    actual = sha256(path)
    expected = entry["sha256"]
    if actual != expected:
        raise CalcError(
            f"{entry['path']}: sha256 mismatch (got {actual}, manifest has {expected})"
        )
    return path


def repeated_entities(manifest: dict[str, Any], file_id: str) -> set[str]:
    """Collect all entity identifiers flagged under repeated_keys for file_id."""
    entry = manifest.get(file_id, {})
    entities: set[str] = set()
    for table in entry.get("tables", {}).values():
        rk = table.get("repeated_keys")
        if rk:
            entities.update(rk.get("entities", []))
    return entities


def parse_yyyymmdd(text: str, label: str) -> dt.date:
    """Parse a strict YYYYMMDD date string."""
    if len(text) != 8 or not text.isdigit():
        raise CalcError(f"invalid {label} date: {text!r}")
    try:
        return dt.date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    except ValueError as exc:
        raise CalcError(f"invalid {label} date: {text!r}") from exc


def parse_iso_date(text: str, label: str) -> dt.date:
    """Parse a strict YYYY-MM-DD date string."""
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise CalcError(f"invalid {label} date: {text!r}") from exc


def prev_year_month_end(date: dt.date) -> dt.date:
    """Return the last calendar day of the same month one year earlier."""
    prev_year = date.year - 1
    last_day = calendar.monthrange(prev_year, date.month)[1]
    return dt.date(prev_year, date.month, last_day)


def parse_decimal(text: str, context: str) -> Decimal:
    """Parse a non-empty decimal string without losing precision."""
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise CalcError(f"invalid decimal {text!r} at {context}") from exc
    if not value.is_finite():
        raise CalcError(f"non-finite decimal {text!r} at {context}")
    return value


def format_amount(value: Decimal) -> str:
    """Format an exact amount with no trailing fractional zeros and no exponent."""
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def format_ratio(value: Decimal) -> str:
    """Round a ratio to 10 decimal places using ROUND_HALF_EVEN."""
    rounded = value.quantize(RATIO_QUANT, rounding=ROUND_HALF_EVEN)
    if rounded == 0:
        return "0.0000000000"
    return format(rounded, "f")


def set_metric(
    metrics: dict[str, dict[str, Decimal]],
    company_id: str,
    metric: str,
    value: Decimal,
    source: str,
) -> None:
    """Record a metric for a company; fail loudly if the metric is duplicated."""
    company_metrics = metrics[company_id]
    if metric in company_metrics:
        raise CalcError(
            f"duplicate value for {source} company {company_id} metric {metric}: "
            f"{company_metrics[metric]} and {value}"
        )
    company_metrics[metric] = value


def compute_ratios(source: str, amounts: dict[str, Decimal]) -> dict[str, Decimal]:
    """Compute derived ratios per ADR 0008 (F2) with high-precision Decimal arithmetic."""
    ratios: dict[str, Decimal] = {}
    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        if (
            "current_assets" in amounts
            and "current_liabilities" in amounts
            and amounts["current_liabilities"] > 0
        ):
            ratios["current_ratio"] = (
                amounts["current_assets"] / amounts["current_liabilities"]
            )
        if (
            "net_income" in amounts
            and "total_assets" in amounts
            and amounts["total_assets"] > 0
        ):
            ratios["return_on_assets"] = amounts["net_income"] / amounts["total_assets"]
        if (
            "equity" in amounts
            and "total_assets" in amounts
            and amounts["total_assets"] > 0
        ):
            ratios["equity_ratio"] = amounts["equity"] / amounts["total_assets"]
        if (
            "total_assets" in amounts
            and "total_assets_prev" in amounts
            and amounts["total_assets_prev"] > 0
        ):
            ratios["asset_growth"] = (
                amounts["total_assets"] / amounts["total_assets_prev"] - UNIT
            )
        if (
            source == "cvm"
            and "net_income" in amounts
            and "revenue" in amounts
            and amounts["revenue"] > 0
        ):
            ratios["net_margin"] = amounts["net_income"] / amounts["revenue"]
    return ratios


def _stream_table(
    archive: zipfile.ZipFile, member: str, source_cfg: dict[str, Any]
) -> contextlib.closing[Iterator[tuple[int, list[str], bool]]]:
    """Return a closing iterator over (line_no, fields, was_quoted) from a ZIP member."""
    return contextlib.closing(read_rows(archive, member, source_cfg))


def _header_map(header: list[str], required: list[str], member: str) -> dict[str, int]:
    missing = [col for col in required if col not in header]
    if missing:
        raise CalcError(f"{member}: missing columns {missing}")
    return {col: header.index(col) for col in header}


# ------------------------------------------------------------------ SEC


def _load_sec_filings(
    archive: zipfile.ZipFile, source_cfg: dict[str, Any], excluded_adsh: set[str]
) -> dict[str, SecFiling]:
    """Select eligible SEC FY2025 10-K filings indexed by adsh."""
    by_cik: dict[str, list[SecFiling]] = defaultdict(list)
    with _stream_table(archive, "sub.txt", source_cfg) as rows:
        _, header, _ = next(rows, (0, [], False))
        idx = _header_map(header, ["adsh", "cik", "name", "form", "period", "fy", "fp"], "sub.txt")
        i_adsh, i_cik, i_name = idx["adsh"], idx["cik"], idx["name"]
        i_form, i_period, i_fy, i_fp = idx["form"], idx["period"], idx["fy"], idx["fp"]
        for _, row, _ in rows:
            if row[i_form] != "10-K" or row[i_fy] != "2025" or row[i_fp] != "FY":
                continue
            adsh = row[i_adsh]
            if adsh in excluded_adsh:
                continue
            closing = parse_yyyymmdd(row[i_period], f"SEC period ({adsh})")
            prev = prev_year_month_end(closing)
            filing = SecFiling(
                adsh=adsh,
                cik=row[i_cik],
                name=row[i_name],
                closing_date=closing,
                closing_ddate=row[i_period],
                prev_ddate=prev.strftime("%Y%m%d"),
            )
            by_cik[filing.cik].append(filing)
    return {
        filings[0].adsh: filings[0]
        for filings in by_cik.values()
        if len(filings) == 1
    }


def _match_sec_metric(
    filing: SecFiling, tag: str, qtrs: str, ddate: str
) -> str | None:
    if ddate == filing.closing_ddate:
        return SEC_CLOSING_METRICS.get((tag, qtrs))
    if ddate == filing.prev_ddate and tag == "Assets" and qtrs == "0":
        return "total_assets_prev"
    return None


def _scan_sec_num(
    archive: zipfile.ZipFile,
    source_cfg: dict[str, Any],
    filings: dict[str, SecFiling],
) -> tuple[dict[str, dict[str, Decimal]], set[str], set[str], set[str]]:
    """Scan num.txt to collect SEC facts and missing-data presence sets."""
    metrics: dict[str, dict[str, Decimal]] = defaultdict(dict)
    seen_ca: set[str] = set()
    seen_cl: set[str] = set()
    seen_2022: set[str] = set()

    with _stream_table(archive, "num.txt", source_cfg) as rows:
        _, header, _ = next(rows, (0, [], False))
        cols = ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value"]
        idx = _header_map(header, cols, "num.txt")
        i_adsh, i_tag, i_ver = idx["adsh"], idx["tag"], idx["version"]
        i_ddate, i_qtrs, i_uom = idx["ddate"], idx["qtrs"], idx["uom"]
        i_seg, i_coreg, i_val = idx["segments"], idx["coreg"], idx["value"]

        for line_no, row, _ in rows:
            adsh = row[i_adsh]
            filing = filings.get(adsh)
            if filing is None:
                continue
            tag, ddate = row[i_tag], row[i_ddate]
            if tag == "AssetsCurrent":
                seen_ca.add(adsh)
            elif tag == "LiabilitiesCurrent":
                seen_cl.add(adsh)
            elif tag == "Assets" and ddate.startswith("2022"):
                seen_2022.add(adsh)

            if (
                row[i_uom] != "USD"
                or row[i_seg] != ""
                or row[i_coreg] != ""
                or not row[i_ver].startswith("us-gaap/")
                or row[i_val] == ""
            ):
                continue

            metric = _match_sec_metric(filing, tag, row[i_qtrs], ddate)
            if metric is not None:
                val = parse_decimal(row[i_val], f"num.txt:{line_no}")
                set_metric(metrics, filing.cik, metric, val, "sec")

    return metrics, seen_ca, seen_cl, seen_2022


def compute_sec(
    root: Path, manifest: dict[str, Any], source_cfg: dict[str, Any]
) -> tuple[list[CompanyRow], list[FactRow]]:
    """Compute SEC companies and facts according to ADR 0008."""
    zip_path = verify_zip(root, manifest, SEC_FILE_ID)
    excluded_adsh = repeated_entities(manifest, SEC_FILE_ID)

    with zipfile.ZipFile(zip_path) as archive:
        filings = _load_sec_filings(archive, source_cfg, excluded_adsh)
        metrics, seen_ca, seen_cl, seen_2022 = _scan_sec_num(archive, source_cfg, filings)

    info = [
        (
            f.cik,
            f.name,
            f.closing_date.isoformat(),
            f.adsh not in seen_ca or f.adsh not in seen_cl,
            f.adsh not in seen_2022,
        )
        for f in filings.values()
    ]
    return _build_output_rows("sec", info, metrics)


# ------------------------------------------------------------------ CVM


def _cvm_scale(escala: str, context: str) -> Decimal:
    if escala == "MIL":
        return THOUSAND
    if escala == "UNIDADE":
        return UNIT
    raise CalcError(f"unsupported ESCALA_MOEDA {escala!r} at {context}")


def _is_twelve_month_period(dt_ini: str, dt_fim: str, context: str) -> bool:
    start = parse_iso_date(dt_ini, f"DT_INI_EXERC ({context})")
    end = parse_iso_date(dt_fim, f"DT_FIM_EXERC ({context})")
    months = (end.year - start.year) * 12 + (end.month - start.month) + 1
    return months == 12


def _is_twelve_months_before(dt_fim: str, closing: dt.date, context: str) -> bool:
    end = parse_iso_date(dt_fim, f"DT_FIM_EXERC ({context})")
    return end.year == closing.year - 1 and end.month == closing.month


def _load_cvm_companies(
    archive: zipfile.ZipFile,
    member: str,
    source_cfg: dict[str, Any],
    excluded_entities: set[str],
) -> dict[str, CvmCompany]:
    """Collect eligible CVM companies from BPA_con_2025."""
    companies: dict[str, CvmCompany] = {}
    with _stream_table(archive, member, source_cfg) as rows:
        _, header, _ = next(rows, (0, [], False))
        idx = _header_map(header, ["CNPJ_CIA", "DT_REFER", "DENOM_CIA"], member)
        i_cnpj, i_ref, i_name = idx["CNPJ_CIA"], idx["DT_REFER"], idx["DENOM_CIA"]
        for _, row, _ in rows:
            cnpj = row[i_cnpj]
            dt_refer = row[i_ref]
            if f"{cnpj} | {dt_refer}" in excluded_entities:
                continue
            existing = companies.get(cnpj)
            if existing is None:
                closing = parse_iso_date(dt_refer, f"CVM DT_REFER ({cnpj})")
                companies[cnpj] = CvmCompany(
                    cnpj=cnpj,
                    name=row[i_name],
                    closing_date=closing,
                    closing_iso=dt_refer,
                )
            elif existing.closing_iso != dt_refer:
                raise CalcError(
                    f"CVM company {cnpj} has multiple DT_REFER values: "
                    f"{existing.closing_iso} and {dt_refer}"
                )
    return companies


def _record_cvm_presence(
    cnpj: str, key: tuple[str, str], seen_ca: set[str], seen_cl: set[str]
) -> None:
    if key == CVM_CURRENT_ASSETS_KEY:
        seen_ca.add(cnpj)
    elif key == CVM_CURRENT_LIABILITIES_KEY:
        seen_cl.add(cnpj)


def _scan_cvm_balance_sheet(
    archive: zipfile.ZipFile,
    member: str,
    source_cfg: dict[str, Any],
    companies: dict[str, CvmCompany],
    account_map: dict[tuple[str, str], str],
    metrics: dict[str, dict[str, Decimal]],
    seen_ca: set[str],
    seen_cl: set[str],
    include_prev_assets: bool,
) -> None:
    """Extract balance sheet metrics and current-ratio presence flags from BPA/BPP."""
    cols = ["CNPJ_CIA", "DT_REFER", "ESCALA_MOEDA", "ORDEM_EXERC", "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA"]
    with _stream_table(archive, member, source_cfg) as rows:
        _, header, _ = next(rows, (0, [], False))
        idx = _header_map(header, cols, member)
        i_cnpj, i_ref, i_escala = idx["CNPJ_CIA"], idx["DT_REFER"], idx["ESCALA_MOEDA"]
        i_ordem, i_fim = idx["ORDEM_EXERC"], idx["DT_FIM_EXERC"]
        i_code, i_desc, i_val = idx["CD_CONTA"], idx["DS_CONTA"], idx["VL_CONTA"]

        for line_no, row, _ in rows:
            scale = _cvm_scale(row[i_escala], f"{member}:{line_no}")
            cnpj = row[i_cnpj]
            comp = companies.get(cnpj)
            if comp is None or row[i_ref] != comp.closing_iso:
                continue
            key = (row[i_code], row[i_desc])
            _record_cvm_presence(cnpj, key, seen_ca, seen_cl)

            ordem = row[i_ordem]
            metric: str | None = None
            if ordem == "ÚLTIMO":
                metric = account_map.get(key)
            elif (
                include_prev_assets
                and ordem == "PENÚLTIMO"
                and key == CVM_TOTAL_ASSETS_KEY
                and _is_twelve_months_before(row[i_fim], comp.closing_date, f"{member}:{line_no}")
            ):
                metric = "total_assets_prev"

            if metric is not None:
                val = parse_decimal(row[i_val], f"{member}:{line_no}") * scale
                set_metric(metrics, cnpj, metric, val, "cvm")


def _scan_cvm_flow_table(
    archive: zipfile.ZipFile,
    member: str,
    source_cfg: dict[str, Any],
    companies: dict[str, CvmCompany],
    account_map: dict[tuple[str, str], str],
    metrics: dict[str, dict[str, Decimal]],
    seen_ca: set[str],
    seen_cl: set[str],
) -> None:
    """Extract 12-month DRE/DFC metrics from consolidated CVM tables."""
    cols = [
        "CNPJ_CIA", "DT_REFER", "ESCALA_MOEDA", "ORDEM_EXERC",
        "DT_INI_EXERC", "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA",
    ]
    with _stream_table(archive, member, source_cfg) as rows:
        _, header, _ = next(rows, (0, [], False))
        idx = _header_map(header, cols, member)
        i_cnpj, i_ref, i_escala = idx["CNPJ_CIA"], idx["DT_REFER"], idx["ESCALA_MOEDA"]
        i_ordem, i_ini, i_fim = idx["ORDEM_EXERC"], idx["DT_INI_EXERC"], idx["DT_FIM_EXERC"]
        i_code, i_desc, i_val = idx["CD_CONTA"], idx["DS_CONTA"], idx["VL_CONTA"]

        for line_no, row, _ in rows:
            scale = _cvm_scale(row[i_escala], f"{member}:{line_no}")
            cnpj = row[i_cnpj]
            comp = companies.get(cnpj)
            if comp is None or row[i_ref] != comp.closing_iso:
                continue
            key = (row[i_code], row[i_desc])
            _record_cvm_presence(cnpj, key, seen_ca, seen_cl)

            if row[i_ordem] != "ÚLTIMO":
                continue
            metric = account_map.get(key)
            if metric is None or not _is_twelve_month_period(row[i_ini], row[i_fim], f"{member}:{line_no}"):
                continue
            val = parse_decimal(row[i_val], f"{member}:{line_no}") * scale
            set_metric(metrics, cnpj, metric, val, "cvm")


def _scan_cvm_bpa_for_2022(
    archive: zipfile.ZipFile,
    members: list[str],
    source_cfg: dict[str, Any],
    companies: dict[str, CvmCompany],
    seen_2022: set[str],
) -> None:
    """Record CVM companies that have any BPA_con/BPA_ind row with DT_FIM_EXERC in 2022."""
    for member in members:
        with _stream_table(archive, member, source_cfg) as rows:
            _, header, _ = next(rows, (0, [], False))
            idx = _header_map(header, ["CNPJ_CIA", "DT_FIM_EXERC"], member)
            i_cnpj, i_fim = idx["CNPJ_CIA"], idx["DT_FIM_EXERC"]
            for _, row, _ in rows:
                cnpj = row[i_cnpj]
                if cnpj in companies and row[i_fim].startswith("2022"):
                    seen_2022.add(cnpj)


def _scan_cvm_2025_tables(
    archive: zipfile.ZipFile,
    source_cfg: dict[str, Any],
    companies: dict[str, CvmCompany],
) -> tuple[dict[str, dict[str, Decimal]], set[str], set[str], set[str]]:
    """Scan all consolidated 2025 tables and 2025 BPA tables for CVM metrics and flags."""
    metrics: dict[str, dict[str, Decimal]] = defaultdict(dict)
    seen_ca: set[str] = set()
    seen_cl: set[str] = set()
    seen_2022: set[str] = set()

    bp_specs = [
        ("dfp_cia_aberta_BPA_con_2025.csv", CVM_BPA_ACCOUNTS, True),
        ("dfp_cia_aberta_BPP_con_2025.csv", CVM_BPP_ACCOUNTS, False),
    ]
    for member, account_map, include_prev in bp_specs:
        _scan_cvm_balance_sheet(
            archive, member, source_cfg, companies, account_map, metrics, seen_ca, seen_cl, include_prev
        )

    flow_specs = [
        ("dfp_cia_aberta_DRE_con_2025.csv", CVM_DRE_ACCOUNTS),
        ("dfp_cia_aberta_DFC_MI_con_2025.csv", CVM_DFC_ACCOUNTS),
        ("dfp_cia_aberta_DFC_MD_con_2025.csv", CVM_DFC_ACCOUNTS),
    ]
    for member, account_map in flow_specs:
        _scan_cvm_flow_table(archive, member, source_cfg, companies, account_map, metrics, seen_ca, seen_cl)

    _scan_cvm_bpa_for_2022(
        archive, ["dfp_cia_aberta_BPA_con_2025.csv", "dfp_cia_aberta_BPA_ind_2025.csv"], source_cfg, companies, seen_2022
    )
    return metrics, seen_ca, seen_cl, seen_2022


def compute_cvm(
    root: Path, manifest: dict[str, Any], source_cfg: dict[str, Any]
) -> tuple[list[CompanyRow], list[FactRow]]:
    """Compute CVM companies and facts according to ADR 0008."""
    zip_2025 = verify_zip(root, manifest, CVM_2025_FILE_ID)
    zip_2024 = verify_zip(root, manifest, CVM_2024_FILE_ID)
    excluded_entities = repeated_entities(manifest, CVM_2025_FILE_ID)

    with zipfile.ZipFile(zip_2025) as archive25:
        companies = _load_cvm_companies(
            archive25, "dfp_cia_aberta_BPA_con_2025.csv", source_cfg, excluded_entities
        )
        metrics, seen_ca, seen_cl, seen_2022 = _scan_cvm_2025_tables(archive25, source_cfg, companies)

    with zipfile.ZipFile(zip_2024) as archive24:
        _scan_cvm_bpa_for_2022(
            archive24, ["dfp_cia_aberta_BPA_con_2024.csv", "dfp_cia_aberta_BPA_ind_2024.csv"], source_cfg, companies, seen_2022
        )

    info = [
        (c.cnpj, c.name, c.closing_iso, c.cnpj not in seen_ca or c.cnpj not in seen_cl, c.cnpj not in seen_2022)
        for c in companies.values()
    ]
    return _build_output_rows("cvm", info, metrics)


# ------------------------------------------------------------------ output


def _build_output_rows(
    source: str,
    companies_info: list[tuple[str, str, str, bool, bool]],
    metrics: dict[str, dict[str, Decimal]],
) -> tuple[list[CompanyRow], list[FactRow]]:
    """Build immutable company and fact rows for one source."""
    company_rows: list[CompanyRow] = []
    fact_rows: list[FactRow] = []

    for company_id, name, closing_iso, lacks_cr, lacks_2022 in companies_info:
        amounts = metrics.get(company_id, {})
        has_total_assets = "total_assets" in amounts
        company_rows.append(
            CompanyRow(
                source=source,
                company_id=company_id,
                name=name,
                closing_date=closing_iso,
                missing_current_ratio=int(has_total_assets and lacks_cr),
                missing_2022=int(has_total_assets and lacks_2022),
            )
        )
        for metric, value in amounts.items():
            fact_rows.append(
                FactRow(
                    source=source,
                    company_id=company_id,
                    metric=metric,
                    value=format_amount(value),
                )
            )
        for metric, value in compute_ratios(source, amounts).items():
            fact_rows.append(
                FactRow(
                    source=source,
                    company_id=company_id,
                    metric=metric,
                    value=format_ratio(value),
                )
            )

    return company_rows, fact_rows


def write_csv_outputs(
    out_dir: Path, companies: list[CompanyRow], facts: list[FactRow]
) -> None:
    """Write sorted UTF-8 LF companies.csv and facts.csv to out_dir."""
    sorted_companies = sorted(companies, key=lambda c: (c.source, c.company_id))
    sorted_facts = sorted(facts, key=lambda f: (f.source, f.company_id, f.metric))

    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "companies.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "source",
                "company_id",
                "name",
                "closing_date",
                "missing_current_ratio",
                "missing_2022",
            ]
        )
        for c in sorted_companies:
            writer.writerow(
                [
                    c.source,
                    c.company_id,
                    c.name,
                    c.closing_date,
                    str(c.missing_current_ratio),
                    str(c.missing_2022),
                ]
            )

    with open(out_dir / "facts.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["source", "company_id", "metric", "value"])
        for fact in sorted_facts:
            writer.writerow([fact.source, fact.company_id, fact.metric, fact.value])


def run_calc(root: Path, out_dir: Path) -> tuple[int, int]:
    """Execute both SEC and CVM calculations and write CSV outputs."""
    sources = load_sources(root)
    for required in ("sec", "cvm"):
        if required not in sources:
            raise CalcError(f"missing source {required!r} in config/sources.toml")
    manifest = load_manifest(root)
    if not manifest:
        raise CalcError("data/manifest.json is missing or empty")

    sec_companies, sec_facts = compute_sec(root, manifest, sources["sec"])
    cvm_companies, cvm_facts = compute_cvm(root, manifest, sources["cvm"])

    all_companies = [*sec_companies, *cvm_companies]
    all_facts = [*sec_facts, *cvm_facts]
    write_csv_outputs(out_dir, all_companies, all_facts)
    return len(all_companies), len(all_facts)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Compute exact financial facts from frozen SEC and CVM ZIPs."
    )
    parser.add_argument("--out", required=True, help="Output directory for CSV files")
    args = parser.parse_args(argv)
    try:
        company_count, fact_count = run_calc(root, Path(args.out))
    except (CalcError, DataError, OSError, zipfile.BadZipFile) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    print(f"OK  wrote {company_count} companies and {fact_count} facts to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
