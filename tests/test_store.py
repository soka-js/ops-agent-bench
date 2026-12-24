"""Tests for scripts/store.py using small synthetic ZIP archives."""
from __future__ import annotations

import hashlib
import json
import sys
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
    encoding_cvm: str = "latin-1",
    omit_members: set[tuple[str, str]] | None = None,
) -> Path:
    """Create a complete synthetic repo with config, frozen ZIPs, and manifest."""
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "data" / "raw" / "sec").mkdir(parents=True, exist_ok=True)
    (root / "data" / "raw" / "cvm").mkdir(parents=True, exist_ok=True)
    (root / "config" / "sources.toml").write_text(sources_toml, encoding="utf-8")

    if sec_sub_lines is None:
        sec_sub_lines = [
            "\t".join(SEC_SUB_HEADER),
            "0001-26-000001\t00123\tALPHA CORP\t1000\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26 10:00:00\t0\t1\t1",
            "0001-26-000002\t99999\tNULL\t\t8-K\t\t\t\t20260301\t2026-03-01 10:00:00\t0\t1\t1",
        ]
    if sec_num_lines is None:
        sec_num_lines = [
            "\t".join(SEC_NUM_HEADER),
            '0001-26-000001\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1500.50\t"note\twith ""quotes"""',
            '0001-26-000001\tAssetsCurrent\tus-gaap/2025\t20241231\t0\tUSD\t\t\t\t""',
        ]
    if sec_tag_lines is None:
        sec_tag_lines = [
            "\t".join(SEC_TAG_HEADER),
            'AssetsCurrent\tus-gaap/2025\t0\t0\tmonetary\tI\tD\t"Assets, ""Current"""\t"doc\tline"',
            "CustomTag\t0001-26-000001\t1\t0\tmonetary\tI\tD\t\t",
        ]

    omit_members = omit_members or set()
    manifest: dict[str, dict] = {}

    sec_members: dict[str, bytes] = {}
    sec_tables: dict[str, dict] = {}
    for member, lines in [
        ("sub.txt", sec_sub_lines),
        ("num.txt", sec_num_lines),
        ("tag.txt", sec_tag_lines),
    ]:
        if ("sec-fsds-2026q1", member) in omit_members:
            continue
        sec_members[member] = ("\n".join(lines) + "\n").encode("utf-8")
        delta = (manifest_row_adjust or {}).get(("sec-fsds-2026q1", member), 0)
        sec_tables[member] = {"rows": len(lines) - 1 + delta, "columns": len(lines[0].split("\t"))}

    sec_zip = root / "data" / "raw" / "sec" / "2026q1.zip"
    sec_sha = _write_zip(sec_zip, sec_members)
    manifest["sec-fsds-2026q1"] = {
        "path": "data/raw/sec/2026q1.zip",
        "sha256": sec_sha,
        "tables": sec_tables,
    }

    cvm_overrides = cvm_overrides or {}
    for year in ("2024", "2025"):
        source_id = f"cvm-dfp-{year}"
        members: dict[str, bytes] = {}
        tables: dict[str, dict] = {}
        for stmt, scope, has_ini in CVM_STATEMENTS:
            member = f"dfp_cia_aberta_{stmt}_{scope}_{year}.csv"
            if (source_id, member) in omit_members:
                continue
            override = cvm_overrides.get((source_id, stmt, scope))
            if override is not None:
                lines = override
            else:
                header = CVM_FLOW_HEADER if has_ini else CVM_BS_HEADER
                code = {"BPA": "1.01", "BPP": "2.03", "DRE": "3.01", "DFC_MD": "6.01", "DFC_MI": "6.01"}[stmt]
                desc = (
                    'Patrimônio Líquido "Consolidado"'
                    if stmt == "BPP"
                    else f"Conta {stmt} {scope} ÚLTIMO"
                )
                row = [
                    "01.234.567/0001-89",
                    f"{year}-12-31",
                    "1",
                    'EMPRESA "AÇÚCAR" S.A.',
                    "001234",
                    f"DF {scope} - {stmt}",
                    "REAL",
                    "MIL",
                    "ÚLTIMO",
                ]
                if has_ini:
                    row.append(f"{year}-01-01")
                row.extend([f"{year}-12-31", code, desc, "1000.00", "S"])
                lines = [delimiter_cvm.join(header), delimiter_cvm.join(row)]
            members[member] = ("\r\n".join(lines) + "\r\n").encode(encoding_cvm)
            delta = (manifest_row_adjust or {}).get((source_id, member), 0)
            tables[member] = {"rows": len(lines) - 1 + delta, "columns": len(lines[0].split(delimiter_cvm))}

        cvm_zip = root / "data" / "raw" / "cvm" / f"dfp_cia_aberta_{year}.zip"
        cvm_sha = _write_zip(cvm_zip, members)
        manifest[source_id] = {
            "path": f"data/raw/cvm/dfp_cia_aberta_{year}.zip",
            "sha256": cvm_sha,
            "tables": tables,
        }

    (root / "data" / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return root


def test_build_store_creates_all_tables_as_varchar_without_nulls(tmp_path: Path) -> None:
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

        # Exact text preservation: leading zeros, literal "NULL", empty strings
        sub_rows = con.execute("SELECT adsh, cik, name, period, fy FROM sec_sub ORDER BY adsh").fetchall()
        assert sub_rows == [
            ("0001-26-000001", "00123", "ALPHA CORP", "20251231", "2025"),
            ("0001-26-000002", "99999", "NULL", "", ""),
        ]

        # SEC quotes: tab inside quotes, escaped double quotes, quoted empty string
        num_rows = con.execute("SELECT ddate, value, footnote FROM sec_num ORDER BY ddate").fetchall()
        assert num_rows == [
            ("20241231", "", ""),
            ("20251231", "1500.50", 'note\twith "quotes"'),
        ]

        tag_rows = con.execute("SELECT tag, tlabel, doc FROM sec_tag ORDER BY tag").fetchall()
        assert tag_rows == [
            ("AssetsCurrent", 'Assets, "Current"', "doc\tline"),
            ("CustomTag", "", ""),
        ]

        # CVM: 20 tables x 1 row = 20 rows; DT_INI_EXERC empty on BPA/BPP, populated on DRE/DFC
        assert con.execute("SELECT count(*) FROM cvm_line").fetchone()[0] == 20
        bs_ini = con.execute(
            "SELECT DISTINCT DT_INI_EXERC FROM cvm_line WHERE statement IN ('BPA', 'BPP')"
        ).fetchall()
        assert bs_ini == [("",)]
        flow_ini = con.execute(
            "SELECT DISTINCT DT_INI_EXERC FROM cvm_line WHERE statement IN ('DRE', 'DFC_MD', 'DFC_MI') ORDER BY 1"
        ).fetchall()
        assert flow_ini == [("2024-01-01",), ("2025-01-01",)]

        # CVM quotes kept as plain text and latin-1 accents preserved
        cvm_bpp = con.execute(
            "SELECT DENOM_CIA, DS_CONTA, ORDEM_EXERC FROM cvm_line WHERE statement = 'BPP' AND scope = 'con' AND source_id = 'cvm-dfp-2025'"
        ).fetchone()
        assert cvm_bpp == ('EMPRESA "AÇÚCAR" S.A.', 'Patrimônio Líquido "Consolidado"', "ÚLTIMO")


def test_cvm_unbalanced_quotes_are_treated_as_plain_text(tmp_path: Path) -> None:
    unbalanced_row = ";".join([
        "01.234.567/0001-89", "2025-12-31", "1", '"UNBALANCED CIA', "001234",
        "DF con - BPA", "REAL", "MIL", "ÚLTIMO", "2025-12-31", "1",
        'Ativo "Total', "500.00", "S",
    ])
    root = build_synthetic_repo(
        tmp_path,
        cvm_overrides={("cvm-dfp-2025", "BPA", "con"): [";".join(CVM_BS_HEADER), unbalanced_row]},
    )
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0

    with duckdb.connect(str(out), read_only=True) as con:
        row = con.execute(
            "SELECT DENOM_CIA, DS_CONTA FROM cvm_line WHERE source_id = 'cvm-dfp-2025' AND statement = 'BPA' AND scope = 'con'"
        ).fetchone()
        assert row == ('"UNBALANCED CIA', 'Ativo "Total')


def test_wrong_sha256_stops_before_reading_zip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = build_synthetic_repo(tmp_path)
    # Replace ZIP with non-ZIP garbage: SHA-256 must fail before opening as ZIP
    sec_zip = root / "data" / "raw" / "sec" / "2026q1.zip"
    sec_zip.write_bytes(b"not a zip at all")

    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 1
    err = capsys.readouterr().err
    assert "sha256" in err.lower()
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True


def test_wrong_cvm_sha256_stops_and_cleans_up(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = build_synthetic_repo(tmp_path)
    cvm_zip = root / "data" / "raw" / "cvm" / "dfp_cia_aberta_2025.zip"
    cvm_zip.write_bytes(cvm_zip.read_bytes() + b"corrupt")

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
    # +1 on BPA_con_2025 and -1 on BPP_con_2025 leaves total unchanged,
    # so only table-by-table manifest verification catches it.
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


def test_respects_delimiter_from_sources_toml(tmp_path: Path) -> None:
    custom_toml = MINIMAL_SOURCES_TOML.replace('delimiter = ";"', 'delimiter = "|"')
    root = build_synthetic_repo(tmp_path, sources_toml=custom_toml, delimiter_cvm="|")
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 0
    with duckdb.connect(str(out), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM cvm_line").fetchone()[0] == 20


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


def test_extra_unknown_cvm_column_stops_with_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    extra_header = ";".join([*CVM_BS_HEADER, "EXTRA_COL"])
    extra_row = ";".join([
        "01.234.567/0001-89", "2025-12-31", "1", "EMPRESA SA", "001234",
        "DF con - BPA", "REAL", "MIL", "ÚLTIMO", "2025-12-31", "1",
        "Ativo Total", "500.00", "S", "unexpected_value",
    ])
    root = build_synthetic_repo(
        tmp_path,
        cvm_overrides={("cvm-dfp-2025", "BPA", "con"): [extra_header, extra_row]},
    )
    out = root / "build" / "store.duckdb"

    assert store.main(["--out", str(out)], root=root) == 1
    err = capsys.readouterr().err
    assert "EXTRA_COL" in err
    assert not out.exists()
    assert not list((root / "build").iterdir()) if (root / "build").exists() else True
