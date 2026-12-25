"""Extract 2024 CVM consolidated metrics as originally filed (2024) and restated (2025).

Usage:
    .venv\\Scripts\\python.exe scripts/restated.py --out build/restated_py
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import os
import sys
import tempfile
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from build_benchmark import COMPANIES_HEADER
from calc import (
    CVM_2024_FILE_ID,
    CVM_2025_FILE_ID,
    CVM_BPP_ACCOUNTS,
    CVM_DRE_ACCOUNTS,
    THOUSAND,
    UNIT,
    CalcError,
    format_amount,
    parse_decimal,
    parse_iso_date,
    repeated_entities,
    set_metric,
    verify_zip,
)
from data import DataError, load_manifest, load_sources, read_rows

ROOT = Path(__file__).resolve().parents[1]

CLOSING_2024 = "2024-12-31"
CLOSING_2025 = "2025-12-31"
RESTATED_HEADER = ["company_id", "metric", "filed_2024", "filed_2025"]

BPA_ACCOUNTS: dict[tuple[str, str], str] = {
    ("1", "Ativo Total"): "total_assets",
    ("1.01", "Ativo Circulante"): "current_assets",
}

TABLE_SPECS: tuple[tuple[str, dict[tuple[str, str], str], bool], ...] = (
    ("BPA", BPA_ACCOUNTS, False),
    ("BPP", CVM_BPP_ACCOUNTS, False),
    ("DRE", CVM_DRE_ACCOUNTS, True),
)


class RestatedError(Exception):
    """Raised when restated extraction fails validation."""


def _scale_factor(escala: str, context: str) -> Decimal:
    if escala == "MIL":
        return THOUSAND
    if escala == "UNIDADE":
        return UNIT
    raise RestatedError(f"unsupported ESCALA_MOEDA {escala!r} at {context}")


def _is_twelve_month_period(dt_ini: str, dt_fim: str, context: str) -> bool:
    start = parse_iso_date(dt_ini, f"DT_INI_EXERC ({context})")
    end = parse_iso_date(dt_fim, f"DT_FIM_EXERC ({context})")
    return (end.year - start.year) * 12 + (end.month - start.month) + 1 == 12


def _header_indices(header: list[str], required: tuple[str, ...], member: str) -> dict[str, int]:
    missing = [col for col in required if col not in header]
    if missing:
        raise RestatedError(f"{member}: missing columns {missing}")
    return {col: header.index(col) for col in required}


def load_eligible_cvm_companies(root: Path, manifest: dict[str, Any]) -> frozenset[str]:
    """Return CVM company_ids from v1 companies.csv with closing 2025-12-31, excluding 2024 repeats."""
    comp_path = root / "benchmark" / "v1" / "inputs" / "companies.csv"
    if not comp_path.is_file():
        raise RestatedError(f"missing companies file: {comp_path}")

    excluded_2024 = repeated_entities(manifest, CVM_2024_FILE_ID)
    eligible: set[str] = set()
    with open(comp_path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COMPANIES_HEADER:
            raise RestatedError(f"{comp_path}: unexpected header {reader.fieldnames!r}")
        for row in reader:
            if row["source"] != "cvm" or row["closing_date"] != CLOSING_2025:
                continue
            cid = row["company_id"]
            if f"{cid} | {CLOSING_2024}" in excluded_2024:
                continue
            eligible.add(cid)
    return frozenset(eligible)


def _scan_table(
    archive: zipfile.ZipFile,
    member: str,
    source_cfg: dict[str, Any],
    eligible: frozenset[str],
    account_map: dict[tuple[str, str], str],
    dt_refer: str,
    ordem: str,
    require_12m: bool,
    metrics: dict[str, dict[str, Decimal]],
) -> None:
    cols = (
        "CNPJ_CIA",
        "DT_REFER",
        "ESCALA_MOEDA",
        "ORDEM_EXERC",
        "DT_FIM_EXERC",
        "CD_CONTA",
        "DS_CONTA",
        "VL_CONTA",
        *(("DT_INI_EXERC",) if require_12m else ()),
    )
    with contextlib.closing(read_rows(archive, member, source_cfg)) as rows:
        first = next(rows, None)
        if first is None:
            raise RestatedError(f"{member}: empty CSV member")
        _, header, _ = first
        idx = _header_indices(header, cols, member)
        i_cnpj = idx["CNPJ_CIA"]
        i_ref = idx["DT_REFER"]
        i_escala = idx["ESCALA_MOEDA"]
        i_ordem = idx["ORDEM_EXERC"]
        i_fim = idx["DT_FIM_EXERC"]
        i_code = idx["CD_CONTA"]
        i_desc = idx["DS_CONTA"]
        i_val = idx["VL_CONTA"]
        for line_no, row, _ in rows:
            cnpj = row[i_cnpj]
            if (
                cnpj not in eligible
                or row[i_ref] != dt_refer
                or row[i_ordem] != ordem
                or row[i_fim] != CLOSING_2024
            ):
                continue
            metric = account_map.get((row[i_code], row[i_desc]))
            if metric is None:
                continue
            ctx = f"{member}:{line_no}"
            if require_12m and not _is_twelve_month_period(
                row[idx["DT_INI_EXERC"]], row[i_fim], ctx
            ):
                continue
            scale = _scale_factor(row[i_escala], ctx)
            value = parse_decimal(row[i_val], ctx) * scale
            set_metric(metrics, cnpj, metric, value, "cvm")


def _extract_year(
    zip_path: Path,
    year: str,
    dt_refer: str,
    ordem: str,
    source_cfg: dict[str, Any],
    eligible: frozenset[str],
) -> dict[str, dict[str, Decimal]]:
    metrics: dict[str, dict[str, Decimal]] = defaultdict(dict)
    with zipfile.ZipFile(zip_path) as archive:
        for table_code, account_map, require_12m in TABLE_SPECS:
            member = f"dfp_cia_aberta_{table_code}_con_{year}.csv"
            _scan_table(
                archive,
                member,
                source_cfg,
                eligible,
                account_map,
                dt_refer,
                ordem,
                require_12m,
                metrics,
            )
    return metrics


def _format_csv_line(fields: list[str]) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="").writerow(fields)
    return buf.getvalue()


def _write_text_atomic(dest: Path, content: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".restated_tmp_", dir=dest.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(content, encoding="utf-8", newline="\n")
        os.replace(tmp_path, dest)
    except BaseException as exc:
        try:
            tmp_path.unlink()
        except OSError as cleanup_exc:
            exc.add_note(f"cleanup failed for {tmp_path}: {cleanup_exc}")
        raise


def run_restated(root: Path, out_dir: Path) -> int:
    """Compute restated.csv from frozen CVM 2024 and 2025 ZIPs and write to out_dir."""
    sources = load_sources(root)
    if "cvm" not in sources:
        raise RestatedError("missing source 'cvm' in config/sources.toml")
    manifest = load_manifest(root)

    zip_2024 = verify_zip(root, manifest, CVM_2024_FILE_ID)
    zip_2025 = verify_zip(root, manifest, CVM_2025_FILE_ID)
    eligible = load_eligible_cvm_companies(root, manifest)

    filed_2024 = _extract_year(
        zip_2024, "2024", CLOSING_2024, "ÚLTIMO", sources["cvm"], eligible
    )
    filed_2025 = _extract_year(
        zip_2025, "2025", CLOSING_2025, "PENÚLTIMO", sources["cvm"], eligible
    )

    lines: list[str] = []
    for cid, m24 in filed_2024.items():
        m25 = filed_2025.get(cid, {})
        for metric, val_24 in m24.items():
            if metric not in m25:
                continue
            lines.append(
                _format_csv_line(
                    [cid, metric, format_amount(val_24), format_amount(m25[metric])]
                )
            )

    lines.sort()
    header_line = _format_csv_line(RESTATED_HEADER)
    content = "\n".join([header_line, *lines]) + "\n"
    _write_text_atomic(out_dir / "restated.csv", content)
    return len(lines)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(
        description="Write restated.csv comparing 2024 CVM figures as filed in 2024 vs 2025."
    )
    parser.add_argument("--out", required=True, help="Output directory for restated.csv")
    args = parser.parse_args(argv)
    try:
        row_count = run_restated(root, Path(args.out))
    except (RestatedError, CalcError, DataError, OSError, zipfile.BadZipFile) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    print(f"OK  wrote {row_count} restated rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
