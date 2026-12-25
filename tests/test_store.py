"""Tests for scripts/store.py using small synthetic ZIP archives."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import duckdb
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))
import store  # noqa: E402


MINIMAL_SOURCES_TOML = """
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

[[sources.cvm.tables]]
members = ["dfp_cia_aberta_{period}.csv"]
columns = ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "CATEG_DOC", "ID_DOC", "DT_RECEB", "LINK_DOC"]
key = ["ID_DOC"]
entity = ["CNPJ_CIA", "DT_REFER"]

[[sources.cvm.tables]]
members = [
  "dfp_cia_aberta_BPA_con_{period}.csv", "dfp_cia_aberta_BPA_ind_{period}.csv",
  "dfp_cia_aberta_BPP_con_{period}.csv", "dfp_cia_aberta_BPP_ind_{period}.csv",
]
columns = ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "GRUPO_DFP", "MOEDA", "ESCALA_MOEDA", "ORDEM_EXERC", "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ST_CONTA_FIXA"]
key = ["CNPJ_CIA", "DT_REFER", "VERSAO", "ORDEM_EXERC", "DT_FIM_EXERC", "CD_CONTA"]
entity = ["CNPJ_CIA", "DT_REFER"]

[[sources.cvm.tables]]
members = [
  "dfp_cia_aberta_DRE_con_{period}.csv", "dfp_cia_aberta_DRE_ind_{period}.csv",
  "dfp_cia_aberta_DFC_MD_con_{period}.csv", "dfp_cia_aberta_DFC_MD_ind_{period}.csv",
  "dfp_cia_aberta_DFC_MI_con_{period}.csv", "dfp_cia_aberta_DFC_MI_ind_{period}.csv",
]
columns = ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "GRUPO_DFP", "MOEDA", "ESCALA_MOEDA", "ORDEM_EXERC", "DT_INI_EXERC", "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ST_CONTA_FIXA"]
key = ["CNPJ_CIA", "DT_REFER", "VERSAO", "ORDEM_EXERC", "DT_INI_EXERC", "DT_FIM_EXERC", "CD_CONTA"]
entity = ["CNPJ_CIA", "DT_REFER"]

[sources.sec]
encoding = "utf-8"
delimiter = "\\t"
quoted = true
requires_contact = true

[[sources.sec.files]]
id = "sec-fsds-2026q1"
period = "2026q1"
url = "https://example.test/2026q1.zip"

[[sources.sec.tables]]
members = ["sub.txt"]
columns = ["adsh", "cik", "name", "sic", "form", "period", "fy", "fp", "filed", "accepted", "prevrpt", "detail", "nciks"]
key = ["adsh"]
entity = ["adsh"]

[[sources.sec.tables]]
members = ["num.txt"]
columns = ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value", "footnote"]
key = ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg"]
entity = ["adsh"]

[[sources.sec.tables]]
members = ["tag.txt"]
columns = ["tag", "version", "custom", "abstract", "datatype", "iord", "crdr", "tlabel", "doc"]
key = ["tag", "version"]
entity = ["tag", "version"]

[[sources.sec.tables]]
members = ["pre.txt"]
columns = ["adsh", "report", "line", "stmt", "inpth", "rfile", "tag", "version", "plabel", "negating"]
key = ["adsh", "report", "line"]
entity = ["adsh"]
"""

SEC_SUB_HEADER = [
    "adsh", "cik", "name", "sic", "form", "period", "fy", "fp",
    "filed", "accepted", "prevrpt", "detail", "nciks",
]
SEC_NUM_HEADER = [
    "adsh", "tag", "version", "ddate", "qtrs", "uom", "segments",
    "coreg", "value", "footnote",
]
SEC_TAG_HEADER = [
    "tag", "version", "custom", "abstract", "datatype", "iord",
    "crdr", "tlabel", "doc",
]
SEC_PRE_HEADER = [
    "adsh", "report", "line", "stmt", "inpth", "rfile", "tag",
    "version", "plabel", "negating",
]
CVM_INDEX_HEADER = [
    "CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM",
    "CATEG_DOC", "ID_DOC", "DT_RECEB", "LINK_DOC",
]
CVM_BS_HEADER = [
    "CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "GRUPO_DFP",
    "MOEDA", "ESCALA_MOEDA", "ORDEM_EXERC", "DT_FIM_EXERC", "CD_CONTA",
    "DS_CONTA", "VL_CONTA", "ST_CONTA_FIXA",
]
CVM_FLOW_HEADER = [
    "CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "GRUPO_DFP",
    "MOEDA", "ESCALA_MOEDA", "ORDEM_EXERC", "DT_INI_EXERC", "DT_FIM_EXERC",
    "CD_CONTA", "DS_CONTA", "VL_CONTA", "ST_CONTA_FIXA",
]

CVM_STATEMENTS = [
    ("BPA", "con", False),
    ("BPA", "ind", False),
    ("BPP", "con", False),
    ("BPP", "ind", False),
    ("DRE", "con", True),
    ("DRE", "ind", True),
    ("DFC_MD", "con", True),
    ("DFC_MD", "ind", True),
    ("DFC_MI", "con", True),
    ("DFC_MI", "ind", True),
]


def _sha256_bytes(data_bytes: bytes) -> str:
    return hashlib.sha256(data_bytes).hexdigest()


def _write_zip(path: Path, members: dict[str, bytes]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        for name, raw in members.items():
            zf.writestr(name, raw)
    return _sha256_bytes(path.read_bytes())


def build_synthetic_repo(
    root: Path,
    *,
    sources_toml: str = MINIMAL_SOURCES_TOML,
    sec_sub_lines: list[str] | None = None,
    sec_num_lines: list[str] | None = None,
    sec_tag_lines: list[str] | None = None,
    cvm_overrides: dict[tuple[str, str, str], list[str]] | None = None,
    manifest_row_adjust: dict[tuple[str, str], int] | None = None,
    delimiter_cvm: str = ";",
    delimiter_sec: str = "\t",
    encoding_cvm: str = "latin-1",
    encoding_sec: str = "utf-8",
    omit_members: set[tuple[str, str]] | None = None,
) -> Path:
    """Create a complete synthetic repo with config, frozen ZIPs, and manifest."""
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "data" / "raw" / "sec").mkdir(parents=True, exist_ok=True)
    (root / "data" / "raw" / "cvm").mkdir(parents=True, exist_ok=True)
    (root / "config" / "sources.toml").write_text(sources_toml, encoding="utf-8")

    if sec_sub_lines is None:
        sec_sub_lines = [
            delimiter_sec.join([*SEC_SUB_HEADER, "countryba"]),
            delimiter_sec.join([
                "0001-26-000001", "00123", " ALPHA CORP ", "1000", "10-K",
                "20251231", "2025", "FY", "20260226", "2026-02-26 10:00:00",
                "0", "1", "1", "US",
            ]),
            delimiter_sec.join([
                "0001-26-000002", "99999", "NULL", "", "8-K",
                "", "", "", "20260301", "2026-03-01 10:00:00",
                "0", "1", "1", "",
            ]),
        ]
    if sec_num_lines is None:
        sec_num_lines = [
            delimiter_sec.join(SEC_NUM_HEADER),
            delimiter_sec.join([
                "0001-26-000001", "AssetsCurrent", "us-gaap/2025", "20251231", "0",
                "USD", "", "", " 1500.5000 ", f'" note{delimiter_sec}with ""quotes"" "',
            ]),
            delimiter_sec.join([
                "0001-26-000001", "AssetsCurrent", "us-gaap/2025", "20241231", "0",
                "USD", "", "", "", '""',
            ]),
        ]
    if sec_tag_lines is None:
        sec_tag_lines = [
            delimiter_sec.join(SEC_TAG_HEADER),
            delimiter_sec.join([
                "AssetsCurrent", "us-gaap/2025", "0", "0", "monetary", "I", "D",
                '" Assets, ""Current"" "', f'"doc{delimiter_sec}line"',
            ]),
            delimiter_sec.join([
                "CustomTag", "0001-26-000001", "1", "0", "monetary", "I", "D", "", "",
            ]),
        ]

    sec_pre_lines = [
        delimiter_sec.join(SEC_PRE_HEADER),
        delimiter_sec.join([
            "0001-26-000001", "1", "1", "BS", "0", "H", "AssetsCurrent", "us-gaap/2025", "Assets", "0",
        ]),
    ]

    omit_members = omit_members or set()
    manifest: dict[str, dict] = {}

    sec_members: dict[str, bytes] = {}
    sec_tables: dict[str, dict] = {}
    for member, lines in [
        ("sub.txt", sec_sub_lines),
        ("num.txt", sec_num_lines),
        ("tag.txt", sec_tag_lines),
        ("pre.txt", sec_pre_lines),
    ]:
        if ("sec-fsds-2026q1", member) in omit_members:
            continue
        sec_members[member] = ("\n".join(lines) + "\n").encode(encoding_sec)
        delta = (manifest_row_adjust or {}).get(("sec-fsds-2026q1", member), 0)
        sec_tables[member] = {
            "rows": len(lines) - 1 + delta,
            "columns": len(lines[0].split(delimiter_sec)),
        }

    sec_zip = root / "data" / "raw" / "sec" / "2026q1.zip"
    sec_sha = _write_zip(sec_zip, sec_members)
    manifest["sec-fsds-2026q1"] = {
        "path": "data/raw/sec/2026q1.zip",
        "bytes": sec_zip.stat().st_size,
        "sha256": sec_sha,
        "tables": sec_tables,
    }

    cvm_overrides = cvm_overrides or {}
    for year_idx, year in enumerate(("2024", "2025"), start=1):
        source_id = f"cvm-dfp-{year}"
        members: dict[str, bytes] = {}
        tables: dict[str, dict] = {}

        # Include the filing index CSV to verify store.py does not load it into cvm_line
        idx_member = f"dfp_cia_aberta_{year}.csv"
        idx_lines = [
            delimiter_cvm.join(CVM_INDEX_HEADER),
            delimiter_cvm.join([
                "01.234.567/0001-89", f"{year}-12-31", "1", ' EMPRESA "AÇÚCAR" S.A. ',
                "001234", "DFP", f"DOC-{year}", f"{year}-03-31", "https://example.test",
            ]),
        ]
        members[idx_member] = ("\r\n".join(idx_lines) + "\r\n").encode(encoding_cvm)
        tables[idx_member] = {"rows": 1, "columns": len(CVM_INDEX_HEADER)}

        for stmt_idx, (stmt, scope, has_ini) in enumerate(CVM_STATEMENTS, start=1):
            member = f"dfp_cia_aberta_{stmt}_{scope}_{year}.csv"
            if (source_id, member) in omit_members:
                continue
            override = cvm_overrides.get((source_id, stmt, scope))
            if override is not None:
                lines = override
            else:
                header = CVM_FLOW_HEADER if has_ini else CVM_BS_HEADER
                code = f"{stmt_idx}.{year_idx}"
                desc = (
                    f' Patrimônio Líquido "Consolidado" {stmt} {scope} {year} '
                    if stmt == "BPP"
                    else f" Conta {stmt} {scope} {year} ÚLTIMO "
                )
                val = f"{year_idx}{stmt_idx:02d}0.0000"
                row = [
                    "01.234.567/0001-89",
                    f"{year}-12-31",
                    "1",
                    ' EMPRESA "AÇÚCAR" S.A. ',
                    "001234",
                    f"DF {scope} - {stmt}",
                    "REAL",
                    "MIL",
                    "ÚLTIMO",
                ]
                if has_ini:
                    row.append(f"{year}-01-01")
                row.extend([f"{year}-12-31", code, desc, val, "S"])
                lines = [delimiter_cvm.join(header), delimiter_cvm.join(row)]
            members[member] = ("\r\n".join(lines) + "\r\n").encode(encoding_cvm)
            delta = (manifest_row_adjust or {}).get((source_id, member), 0)
            tables[member] = {
                "rows": len(lines) - 1 + delta,
                "columns": len(lines[0].split(delimiter_cvm)),
            }

        cvm_zip = root / "data" / "raw" / "cvm" / f"dfp_cia_aberta_{year}.zip"
        cvm_sha = _write_zip(cvm_zip, members)
        manifest[source_id] = {
            "path": f"data/raw/cvm/dfp_cia_aberta_{year}.zip",
            "bytes": cvm_zip.stat().st_size,
            "sha256": cvm_sha,
            "tables": tables,
        }

    (root / "data" / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return root


def test_build_store_preserves_exact_text_schema_and_all_20_cvm_files(tmp_path: Path) -> None:
    root = build_synthetic_repo(tmp_path)
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 0
    assert out.exists()
    # Extracted temp directories must be removed
    assert list((root / "build").iterdir()) == [out]

    with duckdb.connect(str(out), read_only=True) as con:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        assert tables == {"sec_sub", "sec_num", "sec_tag", "cvm_line"}

        for table in tables:
            cols = con.execute(f"DESCRIBE {table}").fetchall()
            assert all(col[1] == "VARCHAR" for col in cols), f"Non-VARCHAR column in {table}: {cols}"
            for col in cols:
                nulls = con.execute(f'SELECT count(*) FROM {table} WHERE "{col[0]}" IS NULL').fetchone()[0]
                assert nulls == 0, f"Found NULL in {table}.{col[0]}"

        # Exact column list preserved in sec_sub (source_id from sources.toml + sub.txt columns)
        sub_cols = [c[0] for c in con.execute("DESCRIBE sec_sub").fetchall()]
        assert sub_cols == ["source_id", *SEC_SUB_HEADER, "countryba"]

        # Leading/trailing spaces, leading zeros, literal "NULL", empty strings preserved verbatim
        sub_rows = con.execute(
            "SELECT source_id, adsh, cik, name, period, fy, countryba FROM sec_sub ORDER BY adsh"
        ).fetchall()
        assert sub_rows == [
            ("sec-fsds-2026q1", "0001-26-000001", "00123", " ALPHA CORP ", "20251231", "2025", "US"),
            ("sec-fsds-2026q1", "0001-26-000002", "99999", "NULL", "", "", ""),
        ]

        # SEC quotes + leading/trailing spaces + trailing decimal zeros preserved verbatim
        num_rows = con.execute("SELECT ddate, value, footnote FROM sec_num ORDER BY ddate").fetchall()
        assert num_rows == [
            ("20241231", "", ""),
            ("20251231", " 1500.5000 ", ' note\twith "quotes" '),
        ]

        tag_rows = con.execute("SELECT tag, tlabel, doc FROM sec_tag ORDER BY tag").fetchall()
        assert tag_rows == [
            ("AssetsCurrent", ' Assets, "Current" ', "doc\tline"),
            ("CustomTag", "", ""),
        ]

        # CVM: exact 20 rows (2 years x 5 statements x 2 scopes), distinguishing every file
        cvm_rows = con.execute(
            """
            SELECT source_id, statement, scope, DENOM_CIA, DT_INI_EXERC, DT_FIM_EXERC,
                   CD_CONTA, DS_CONTA, VL_CONTA, ORDEM_EXERC
            FROM cvm_line
            ORDER BY source_id, statement, scope
            """
        ).fetchall()
        assert len(cvm_rows) == 20
        expected_cvm = []
        for year_idx, year in enumerate(("2024", "2025"), start=1):
            for stmt_idx, (stmt, scope, has_ini) in enumerate(CVM_STATEMENTS, start=1):
                desc = (
                    f' Patrimônio Líquido "Consolidado" {stmt} {scope} {year} '
                    if stmt == "BPP"
                    else f" Conta {stmt} {scope} {year} ÚLTIMO "
                )
                expected_cvm.append((
                    f"cvm-dfp-{year}",
                    stmt,
                    scope,
                    ' EMPRESA "AÇÚCAR" S.A. ',
                    f"{year}-01-01" if has_ini else "",
                    f"{year}-12-31",
                    f"{stmt_idx}.{year_idx}",
                    desc,
                    f"{year_idx}{stmt_idx:02d}0.0000",
                    "ÚLTIMO",
                ))
        expected_cvm.sort(key=lambda r: (r[0], r[1], r[2]))
        assert cvm_rows == expected_cvm


def test_cvm_unbalanced_quotes_are_treated_as_plain_text(tmp_path: Path) -> None:
    unbalanced_row = ";".join([
        "01.234.567/0001-89", "2025-12-31", "1", '"UNBALANCED CIA', "001234",
        "DF con - BPA", "REAL", "MIL", "ÚLTIMO", "2025-12-31", "1",
        'Ativo "Total', "500.0000", "S",
    ])
    root = build_synthetic_repo(
        tmp_path,
        cvm_overrides={("cvm-dfp-2025", "BPA", "con"): [";".join(CVM_BS_HEADER), unbalanced_row]},
    )
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0

    with duckdb.connect(str(out), read_only=True) as con:
        row = con.execute(
            "SELECT DENOM_CIA, DS_CONTA, VL_CONTA FROM cvm_line WHERE source_id = 'cvm-dfp-2025' AND statement = 'BPA' AND scope = 'con'"
        ).fetchone()
        assert row == ('"UNBALANCED CIA', 'Ativo "Total', "500.0000")


def test_wrong_sha256_stops_before_reading_zip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = build_synthetic_repo(tmp_path)
    sec_zip = root / "data" / "raw" / "sec" / "2026q1.zip"
    sec_zip.write_bytes(b"not a zip at all")

    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 1
    assert "sha256" in capsys.readouterr().err.lower()
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True


@pytest.mark.parametrize(
    "zip_rel,member,old_byte,new_byte",
    [
        ("data/raw/sec/2026q1.zip", "num.txt", b"1500.5000", b"1500.5001"),
        ("data/raw/cvm/dfp_cia_aberta_2024.zip", "dfp_cia_aberta_BPA_con_2024.csv", b"1010.0000", b"1010.0001"),
        ("data/raw/cvm/dfp_cia_aberta_2025.zip", "dfp_cia_aberta_BPA_con_2025.csv", b"2010.0000", b"2010.0001"),
    ],
)
def test_same_size_altered_valid_zip_still_fails_sha256(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    zip_rel: str,
    member: str,
    old_byte: bytes,
    new_byte: bytes,
) -> None:
    """Altering 1 byte inside a valid ZIP without changing file size must still fail SHA-256."""
    root = build_synthetic_repo(tmp_path)
    zip_path = root / zip_rel
    original_size = zip_path.stat().st_size

    with zipfile.ZipFile(zip_path, "r") as zf:
        members = {name: zf.read(name) for name in zf.namelist()}
    assert old_byte in members[member]
    members[member] = members[member].replace(old_byte, new_byte, 1)
    _write_zip(zip_path, members)
    assert zip_path.stat().st_size == original_size

    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 1
    assert "sha256" in capsys.readouterr().err.lower()
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True


@pytest.mark.parametrize(
    "source_id,member,delta",
    [
        ("sec-fsds-2026q1", "sub.txt", 1),
        ("sec-fsds-2026q1", "sub.txt", -1),
        ("sec-fsds-2026q1", "num.txt", 1),
        ("sec-fsds-2026q1", "num.txt", -1),
        ("sec-fsds-2026q1", "tag.txt", 1),
        ("sec-fsds-2026q1", "tag.txt", -1),
        ("cvm-dfp-2024", "dfp_cia_aberta_BPA_con_2024.csv", 1),
        ("cvm-dfp-2024", "dfp_cia_aberta_DRE_ind_2024.csv", -1),
        ("cvm-dfp-2025", "dfp_cia_aberta_DFC_MI_con_2025.csv", 1),
        ("cvm-dfp-2025", "dfp_cia_aberta_BPP_ind_2025.csv", -1),
    ],
)
def test_row_count_mismatch_stops_and_leaves_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    source_id: str,
    member: str,
    delta: int,
) -> None:
    root = build_synthetic_repo(tmp_path, manifest_row_adjust={(source_id, member): delta})
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 1
    assert member in capsys.readouterr().err
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True


def test_offsetting_cvm_row_mismatches_still_fail_table_by_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = build_synthetic_repo(
        tmp_path,
        manifest_row_adjust={
            ("cvm-dfp-2025", "dfp_cia_aberta_BPA_con_2025.csv"): 1,
            ("cvm-dfp-2025", "dfp_cia_aberta_BPP_con_2025.csv"): -1,
        },
    )
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 1
    assert "dfp_cia_aberta_BPA_con_2025.csv" in capsys.readouterr().err
    assert not out.exists()


def test_existing_output_file_stops_without_overwriting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = build_synthetic_repo(tmp_path)
    out = root / "build" / "store.duckdb"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"sentinel-keep-me")

    assert store.main(["--out", str(out)], root=root) == 1
    assert "already exists" in capsys.readouterr().err.lower()
    assert out.read_bytes() == b"sentinel-keep-me"


def test_output_outside_build_still_cleans_build_temp_dir(tmp_path: Path) -> None:
    root = build_synthetic_repo(tmp_path)
    out = root / "custom_out" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0
    assert out.exists()
    assert (root / "build").exists()
    assert list((root / "build").iterdir()) == []


def test_temp_dir_is_created_inside_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = build_synthetic_repo(tmp_path)
    parents: list[Path] = []
    real_mkdtemp = tempfile.mkdtemp

    def recording_mkdtemp(*args: object, **kwargs: object) -> str:
        created = real_mkdtemp(*args, **kwargs)
        parents.append(Path(created).resolve().parent)
        return created

    monkeypatch.setattr(tempfile, "mkdtemp", recording_mkdtemp)
    assert store.main(["--out", str(root / "build" / "store.duckdb")], root=root) == 0
    assert parents == [(root / "build").resolve()]


def test_broken_sec_quotes_stop_and_clean_temp_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad_num = [
        "\t".join(SEC_NUM_HEADER),
        '0001-26-000001\tAssets\tus-gaap/2025\t20251231\t0\tUSD\t\t\t10\t"unterminated',
    ]
    root = build_synthetic_repo(tmp_path, sec_num_lines=bad_num)
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 1
    assert capsys.readouterr().err.strip() != ""
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True


def test_missing_zip_member_stops(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = build_synthetic_repo(
        tmp_path, omit_members={("cvm-dfp-2025", "dfp_cia_aberta_DFC_MD_ind_2025.csv")}
    )
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 1
    assert "dfp_cia_aberta_DFC_MD_ind_2025.csv" in capsys.readouterr().err
    assert not out.exists()


def test_respects_delimiter_and_encoding_from_sources_toml(tmp_path: Path) -> None:
    custom_toml = (
        MINIMAL_SOURCES_TOML
        .replace('delimiter = ";"', 'delimiter = "|"')
        .replace('delimiter = "\\t"', 'delimiter = ","')
    )
    root = build_synthetic_repo(
        tmp_path,
        sources_toml=custom_toml,
        delimiter_cvm="|",
        delimiter_sec=",",
    )
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 0
    with duckdb.connect(str(out), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM cvm_line").fetchone()[0] == 20
        assert con.execute("SELECT count(*) FROM sec_sub").fetchone()[0] == 2


def test_encoding_of_each_source_comes_from_sources_toml(tmp_path: Path) -> None:
    # Swapped on purpose: the real config has CVM in latin-1 and SEC in utf-8.
    swapped = (
        MINIMAL_SOURCES_TOML
        .replace('encoding = "latin-1"', 'encoding = "CVM"')
        .replace('encoding = "utf-8"', 'encoding = "latin-1"')
        .replace('encoding = "CVM"', 'encoding = "utf-8"')
    )
    assert swapped != MINIMAL_SOURCES_TOML
    sub_lines = [
        "\t".join(SEC_SUB_HEADER),
        "0001-26-000001\t123\tCAFÉ CORP\t1000\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26\t0\t1\t1",
    ]
    root = build_synthetic_repo(
        tmp_path,
        sources_toml=swapped,
        sec_sub_lines=sub_lines,
        encoding_cvm="utf-8",
        encoding_sec="latin-1",
    )
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 0
    with duckdb.connect(str(out), read_only=True) as con:
        assert con.execute("SELECT DISTINCT DENOM_CIA FROM cvm_line").fetchall() == [
            (' EMPRESA "AÇÚCAR" S.A. ',)
        ]
        assert con.execute("SELECT name FROM sec_sub").fetchall() == [("CAFÉ CORP",)]


def test_missing_required_column_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad_sub = [
        "\t".join(c for c in SEC_SUB_HEADER if c != "cik"),
        "0001-26-000001\tALPHA\t1000\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26\t0\t1\t1",
    ]
    root = build_synthetic_repo(tmp_path, sec_sub_lines=bad_sub)
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 1
    assert "cik" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("stmt,header,base_row", [
    (
        "BPA",
        CVM_BS_HEADER,
        [
            "01.234.567/0001-89", "2025-12-31", "1", "EMPRESA SA", "001234",
            "DF con - BPA", "REAL", "MIL", "ÚLTIMO", "2025-12-31", "1",
            "Ativo Total", "500.00", "S",
        ],
    ),
    (
        "DRE",
        CVM_FLOW_HEADER,
        [
            "01.234.567/0001-89", "2025-12-31", "1", "EMPRESA SA", "001234",
            "DF con - DRE", "REAL", "MIL", "ÚLTIMO", "2025-01-01", "2025-12-31",
            "3.01", "Receita", "500.00", "S",
        ],
    ),
])
def test_extra_unknown_cvm_column_stops_with_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    stmt: str,
    header: list[str],
    base_row: list[str],
) -> None:
    extra_header = ";".join([*header, "EXTRA_COL"])
    extra_row = ";".join([*base_row, "unexpected_value"])
    root = build_synthetic_repo(
        tmp_path,
        cvm_overrides={("cvm-dfp-2025", stmt, "con"): [extra_header, extra_row]},
    )
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 1
    assert "EXTRA_COL" in capsys.readouterr().err
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True



def test_sec_sub_source_id_comes_from_sources_toml_and_rejects_duplicate_col(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    custom_id = "sec-custom-2027q2"
    custom_toml = MINIMAL_SOURCES_TOML.replace("sec-fsds-2026q1", custom_id)
    root = build_synthetic_repo(tmp_path / "custom", sources_toml=custom_toml)
    manifest_path = root / "data" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest[custom_id] = manifest.pop("sec-fsds-2026q1")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0
    with duckdb.connect(str(out), read_only=True) as con:
        assert con.execute("SELECT DISTINCT source_id FROM sec_sub").fetchall() == [(custom_id,)]
        assert "source_id" not in [c[0] for c in con.execute("DESCRIBE sec_num").fetchall()]
        assert "source_id" not in [c[0] for c in con.execute("DESCRIBE sec_tag").fetchall()]

    # sub.txt already containing a source_id column stops loudly
    dup_sub = [
        "\t".join([*SEC_SUB_HEADER, "source_id"]),
        "0001-26-000001\t123\tALPHA\t1000\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26\t0\t1\t1\tx",
    ]
    root2 = build_synthetic_repo(tmp_path / "dup", sec_sub_lines=dup_sub)
    out2 = root2 / "build" / "store.duckdb"
    assert store.main(["--out", str(out2)], root=root2) == 1
    assert "source_id" in capsys.readouterr().err
    assert not out2.exists()
