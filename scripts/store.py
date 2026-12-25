"""Build the read-only DuckDB data store from the frozen SEC and CVM ZIP archives.

Usage:
    .venv\\Scripts\\python.exe scripts/store.py --out build/store.duckdb
"""
from __future__ import annotations

import argparse
import csv
import errno
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import duckdb

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import data  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

SEC_TABLES: tuple[tuple[str, str], ...] = (
    ("sub.txt", "sec_sub"),
    ("num.txt", "sec_num"),
    ("tag.txt", "sec_tag"),
)

CVM_STATEMENTS: tuple[tuple[str, bool], ...] = (
    ("BPA", False),
    ("BPP", False),
    ("DRE", True),
    ("DFC_MD", True),
    ("DFC_MI", True),
)

CVM_SCOPES: tuple[str, ...] = ("con", "ind")

CVM_DATA_COLUMNS: tuple[str, ...] = (
    "CNPJ_CIA",
    "DT_REFER",
    "VERSAO",
    "DENOM_CIA",
    "CD_CVM",
    "GRUPO_DFP",
    "MOEDA",
    "ESCALA_MOEDA",
    "ORDEM_EXERC",
    "DT_INI_EXERC",
    "DT_FIM_EXERC",
    "CD_CONTA",
    "DS_CONTA",
    "VL_CONTA",
    "ST_CONTA_FIXA",
)

CVM_LINE_COLUMNS: tuple[str, ...] = (
    "source_id",
    "statement",
    "scope",
    *CVM_DATA_COLUMNS,
)


class StoreError(Exception):
    """Raised when building or verifying the DuckDB store fails."""


def _sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sql_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _verify_zip_entry(
    root: Path, manifest: dict[str, Any], file_id: str
) -> tuple[Path, dict[str, Any]]:
    entry = manifest.get(file_id)
    if not entry:
        raise StoreError(f"{file_id} is missing from data/manifest.json")
    path = root / entry["path"]
    if not path.exists():
        raise StoreError(f"{entry['path']} is missing on disk")
    actual = data.sha256(path)
    expected = entry["sha256"]
    if actual != expected:
        raise StoreError(
            f"{entry['path']}: sha256 {actual} does not match manifest {expected}"
        )
    return path, entry


def _required_columns_for(
    source: dict[str, Any], period: str, member: str
) -> list[str]:
    for table in source["tables"]:
        expanded = [m.format(period=period) for m in table["members"]]
        if member in expanded:
            return list(table["columns"])
    raise StoreError(f"{member} is not configured in config/sources.toml")


def _read_header(path: Path, source: dict[str, Any], member: str) -> list[str]:
    encoding = source["encoding"]
    try:
        with open(path, "r", encoding=encoding, newline="\n") as fh:
            first_line = fh.readline()
    except UnicodeDecodeError as exc:
        raise StoreError(f"{member}: invalid {encoding} header: {exc}") from exc
    if not first_line:
        raise StoreError(f"{member}: file is empty")
    try:
        header, _ = data.split_line(first_line.rstrip("\r\n"), source)
    except csv.Error as exc:
        raise StoreError(f"{member}: invalid header, broken quotes: {exc}") from exc
    if not header or any(col == "" for col in header):
        raise StoreError(f"{member}: invalid header {header!r}")
    if len(set(header)) != len(header):
        raise StoreError(f"{member}: duplicate column names in header {header!r}")
    return header


def _extract_member(
    archive: zipfile.ZipFile,
    member: str,
    tmp_dir: Path,
    source: dict[str, Any],
    period: str,
) -> tuple[Path, list[str]]:
    if member not in archive.namelist():
        raise StoreError(f"missing {member} in {archive.filename}")
    extracted = Path(archive.extract(member, tmp_dir))
    header = _read_header(extracted, source, member)
    required = _required_columns_for(source, period, member)
    missing = [col for col in required if col not in header]
    if missing:
        raise StoreError(f"{member}: missing required columns {missing}")
    return extracted, header


def _build_read_csv_clause(header: list[str], source: dict[str, Any]) -> str:
    cols_map = ", ".join(f"{_sql_str(col)}: 'VARCHAR'" for col in header)
    not_null_list = ", ".join(_sql_str(col) for col in header)
    delim = _sql_str(source["delimiter"])
    encoding = _sql_str(source["encoding"])
    quote_char = _sql_str('"') if source.get("quoted") else _sql_str("")
    return (
        f"read_csv(?, header=true, auto_detect=false, "
        f"columns={{{cols_map}}}, force_not_null=[{not_null_list}], "
        f"delim={delim}, quote={quote_char}, escape={quote_char}, "
        f"encoding={encoding}, strict_mode=true)"
    )


def _expected_rows(entry: dict[str, Any], member: str) -> int:
    tables = entry.get("tables", {})
    if member not in tables or "rows" not in tables[member]:
        raise StoreError(f"{member}: missing row count in data/manifest.json")
    return int(tables[member]["rows"])


def _load_sec_tables(
    con: duckdb.DuckDBPyConnection,
    root: Path,
    source: dict[str, Any],
    manifest: dict[str, Any],
    tmp_dir: Path,
) -> dict[str, int]:
    files = source.get("files", [])
    if len(files) != 1:
        raise StoreError(f"expected 1 SEC file in config/sources.toml, found {len(files)}")
    file_cfg = files[0]
    zip_path, entry = _verify_zip_entry(root, manifest, file_cfg["id"])
    counts: dict[str, int] = {}

    try:
        archive_ctx = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise StoreError(f"{zip_path}: not a valid ZIP archive: {exc}") from exc

    with archive_ctx as archive:
        for member, table_name in SEC_TABLES:
            expected = _expected_rows(entry, member)
            extracted, header = _extract_member(
                archive, member, tmp_dir, source, file_cfg["period"]
            )
            try:
                read_clause = _build_read_csv_clause(header, source)
                if table_name == "sec_sub":
                    if "source_id" in header:
                        raise StoreError(f"{member}: unexpected column 'source_id'")
                    select_expr = "? AS source_id, *"
                    params = [file_cfg["id"], str(extracted)]
                else:
                    select_expr = "*"
                    params = [str(extracted)]
                con.execute(
                    f"CREATE TABLE {_sql_ident(table_name)} AS SELECT {select_expr} FROM {read_clause}",
                    params,
                )
            except duckdb.Error as exc:
                raise StoreError(f"{member}: failed to load into {table_name}: {exc}") from exc
            finally:
                if extracted.exists():
                    extracted.unlink()

            actual = con.execute(f"SELECT count(*) FROM {_sql_ident(table_name)}").fetchone()[0]
            if actual != expected:
                raise StoreError(
                    f"{member}: loaded {actual} rows into {table_name}, manifest expects {expected}"
                )
            counts[table_name] = actual

    return counts


def _cvm_select_expressions(has_ini: bool) -> str:
    parts = ["?", "?", "?"]
    for col in CVM_DATA_COLUMNS:
        if col == "DT_INI_EXERC" and not has_ini:
            parts.append("''")
        else:
            parts.append(_sql_ident(col))
    return ", ".join(parts)


def _load_cvm_member(
    con: duckdb.DuckDBPyConnection,
    archive: zipfile.ZipFile,
    entry: dict[str, Any],
    source: dict[str, Any],
    tmp_dir: Path,
    *,
    source_id: str,
    period: str,
    statement: str,
    scope: str,
    has_ini: bool,
    running_total: int,
) -> tuple[int, int]:
    member = f"dfp_cia_aberta_{statement}_{scope}_{period}.csv"
    expected = _expected_rows(entry, member)
    extracted, header = _extract_member(archive, member, tmp_dir, source, period)
    allowed_cols = (
        set(CVM_DATA_COLUMNS) if has_ini else set(CVM_DATA_COLUMNS) - {"DT_INI_EXERC"}
    )
    unexpected = [col for col in header if col not in allowed_cols]
    if unexpected:
        if extracted.exists():
            extracted.unlink()
        raise StoreError(f"{member}: unexpected column(s) {unexpected}")
    try:
        read_clause = _build_read_csv_clause(header, source)
        select_exprs = _cvm_select_expressions(has_ini)
        con.execute(
            f"INSERT INTO cvm_line SELECT {select_exprs} FROM {read_clause}",
            [source_id, statement, scope, str(extracted)],
        )
    except duckdb.Error as exc:
        raise StoreError(f"{member}: failed to load into cvm_line: {exc}") from exc
    finally:
        if extracted.exists():
            extracted.unlink()

    new_total = con.execute("SELECT count(*) FROM cvm_line").fetchone()[0]
    loaded = new_total - running_total
    if loaded != expected:
        raise StoreError(
            f"{member}: loaded {loaded} rows into cvm_line, manifest expects {expected}"
        )
    return new_total, expected


def _load_cvm_table(
    con: duckdb.DuckDBPyConnection,
    root: Path,
    source: dict[str, Any],
    manifest: dict[str, Any],
    tmp_dir: Path,
) -> int:
    files = source.get("files", [])
    if not files:
        raise StoreError("no CVM files configured in config/sources.toml")

    col_defs = ", ".join(f"{_sql_ident(col)} VARCHAR NOT NULL" for col in CVM_LINE_COLUMNS)
    con.execute(f"CREATE TABLE cvm_line ({col_defs})")

    expected_total = 0
    running_total = 0

    for file_cfg in files:
        source_id = file_cfg["id"]
        period = file_cfg["period"]
        zip_path, entry = _verify_zip_entry(root, manifest, source_id)
        try:
            archive_ctx = zipfile.ZipFile(zip_path)
        except zipfile.BadZipFile as exc:
            raise StoreError(f"{zip_path}: not a valid ZIP archive: {exc}") from exc

        with archive_ctx as archive:
            for statement, has_ini in CVM_STATEMENTS:
                for scope in CVM_SCOPES:
                    running_total, expected = _load_cvm_member(
                        con,
                        archive,
                        entry,
                        source,
                        tmp_dir,
                        source_id=source_id,
                        period=period,
                        statement=statement,
                        scope=scope,
                        has_ini=has_ini,
                        running_total=running_total,
                    )
                    expected_total += expected

    final_count = con.execute("SELECT count(*) FROM cvm_line").fetchone()[0]
    if final_count != expected_total:
        raise StoreError(
            f"cvm_line: total {final_count} rows does not match expected sum {expected_total}"
        )
    return final_count


def _move_db_safely(src: Path, dst: Path) -> None:
    if dst.exists():
        raise StoreError(f"output file already exists: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        src.rename(dst)
    except FileExistsError as exc:
        raise StoreError(f"output file already exists: {dst}") from exc
    except OSError as exc:
        if getattr(exc, "errno", None) != errno.EXDEV:
            raise
        if dst.exists():
            raise StoreError(f"output file already exists: {dst}") from exc
        shutil.move(str(src), str(dst))


def build_store(out_path: Path, root: Path = ROOT) -> dict[str, int]:
    """Build the DuckDB store from frozen ZIPs and move it atomically to out_path."""
    if out_path.exists():
        raise StoreError(f"output file already exists: {out_path}")

    sources = data.load_sources(root)
    manifest = data.load_manifest(root)
    if not manifest:
        raise StoreError("data/manifest.json is missing or empty")
    for required_source in ("sec", "cvm"):
        if required_source not in sources:
            raise StoreError(f"source {required_source!r} is missing from config/sources.toml")

    build_dir = root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="store_tmp_", dir=build_dir))

    try:
        tmp_db = tmp_dir / "store.duckdb"
        con = duckdb.connect(str(tmp_db))
        try:
            con.execute("SET autoinstall_known_extensions = false")
            counts = _load_sec_tables(con, root, sources["sec"], manifest, tmp_dir)
            counts["cvm_line"] = _load_cvm_table(con, root, sources["cvm"], manifest, tmp_dir)
            con.execute("CHECKPOINT")
        finally:
            con.close()

        _move_db_safely(tmp_db, out_path)
    finally:
        shutil.rmtree(tmp_dir)

    return counts


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Build the read-only DuckDB data store from frozen SEC and CVM ZIP archives."
    )
    parser.add_argument("--out", required=True, type=Path, help="output DuckDB file path")
    args = parser.parse_args(argv)
    try:
        counts = build_store(args.out, root=root)
    except (StoreError, data.DataError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1

    for table_name, count in counts.items():
        print(f"  ok  {table_name:<12} {count:>10,} rows")
    print(f"OK    {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
