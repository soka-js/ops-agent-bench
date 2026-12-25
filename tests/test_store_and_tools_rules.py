"""Rules of scripts/store.py and scripts/tools.py that the first tests did not cover.

Written from the survivors of a mechanical mutation run (task 15), one group per rule.
"""
from __future__ import annotations

import errno
import itertools
import json
import random
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path

import duckdb
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))
import store  # noqa: E402
import tools  # noqa: E402
from test_store import (  # noqa: E402
    CVM_BS_HEADER,
    CVM_FLOW_HEADER,
    MINIMAL_SOURCES_TOML,
    SEC_NUM_HEADER,
    SEC_SUB_HEADER,
    SEC_TAG_HEADER,
    _write_zip,
    build_synthetic_repo,
)

SEC_ID = "sec-fsds-2026q1"
CVM_ID = "cvm-dfp-2025"


# ---- store.py: every problem stops with an error that names it

def edit_manifest(root: Path, change: Callable[[dict], None]) -> None:
    path = root / "data" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    change(manifest)
    path.write_text(json.dumps(manifest), encoding="utf-8")


def edit_zip(root: Path, file_id: str, change: Callable[[dict[str, bytes]], None]) -> None:
    """Change the members of a frozen ZIP and record its new hash, so only the content is wrong."""
    def update(manifest: dict) -> None:
        path = root / manifest[file_id]["path"]
        with zipfile.ZipFile(path) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        change(members)
        manifest[file_id]["sha256"] = _write_zip(path, members)
        manifest[file_id]["bytes"] = path.stat().st_size
    edit_manifest(root, update)


def replace_with_garbage(root: Path, file_id: str) -> None:
    def update(manifest: dict) -> None:
        path = root / manifest[file_id]["path"]
        path.write_bytes(b"this is not a ZIP")
        manifest[file_id]["sha256"] = store.data.sha256(path)
    edit_manifest(root, update)


def edit_header(root: Path, file_id: str, member: str, old: bytes, new: bytes) -> None:
    def change(members: dict[str, bytes]) -> None:
        head, rest = members[member].split(b"\n", 1)
        assert old in head
        members[member] = head.replace(old, new, 1) + b"\n" + rest
    edit_zip(root, file_id, change)


def edit_sources(root: Path, old: str, new: str) -> None:
    path = root / "config" / "sources.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


BPA = "dfp_cia_aberta_BPA_con_2025.csv"
DRE = "dfp_cia_aberta_DRE_con_2025.csv"
SEC_FILES = MINIMAL_SOURCES_TOML[MINIMAL_SOURCES_TOML.index("[[sources.sec.files]]"):]
SEC_FILES = SEC_FILES[: SEC_FILES.index("[[sources.sec.tables]]")]
CVM_FILES = MINIMAL_SOURCES_TOML[MINIMAL_SOURCES_TOML.index("[[sources.cvm.files]]"):]
CVM_FILES = CVM_FILES[: CVM_FILES.index("[[sources.cvm.tables]]")]


@pytest.mark.parametrize(
    "damage,expected",
    [
        (lambda r: edit_manifest(r, lambda m: m.pop(CVM_ID)), [CVM_ID, "missing from"]),
        (lambda r: edit_manifest(r, lambda m: m[SEC_ID]["tables"]["num.txt"].pop("rows")), ["num.txt", "row count"]),
        (lambda r: (r / "data/raw/sec/2026q1.zip").unlink(), ["2026q1.zip", "missing on disk"]),
        (lambda r: replace_with_garbage(r, SEC_ID), ["2026q1.zip", "not a valid ZIP"]),
        (lambda r: replace_with_garbage(r, CVM_ID), ["dfp_cia_aberta_2025.zip", "not a valid ZIP"]),
        (lambda r: edit_zip(r, CVM_ID, lambda m: m.pop(BPA)), [BPA, "missing"]),
        (lambda r: edit_zip(r, SEC_ID, lambda m: m.update({"tag.txt": b""})), ["tag.txt", "empty"]),
        (lambda r: edit_header(r, SEC_ID, "tag.txt", b"iord", b""), ["tag.txt", "invalid header"]),
        (lambda r: edit_header(r, SEC_ID, "sub.txt", b"adsh", b'"adsh'), ["sub.txt", "invalid header, broken quotes"]),
        (lambda r: (r / "data/manifest.json").write_text("null"), ["data/manifest.json", "missing or empty"]),
        (lambda r: edit_header(r, SEC_ID, "tag.txt", b"iord", b"tag"), ["tag.txt", "duplicate column"]),
        (lambda r: edit_header(r, SEC_ID, "tag.txt", b"iord", b"\xff"), ["tag.txt", "invalid utf-8 header"]),
        (lambda r: edit_header(r, CVM_ID, BPA, b"ST_CONTA_FIXA", b"DT_INI_EXERC"), [BPA, "ST_CONTA_FIXA"]),
        (lambda r: edit_sources(r, '"dfp_cia_aberta_DRE_con_{period}.csv", ', ""), ["dfp_cia_aberta_DRE_con_2024.csv", "not configured"]),
        (lambda r: edit_sources(r, SEC_FILES, SEC_FILES + SEC_FILES), ["expected 1 SEC file", "found 2"]),
        (lambda r: edit_sources(r, CVM_FILES, "files = []\n"), ["no CVM files"]),
        (lambda r: edit_sources(r, "sources.cvm", "sources.other"), ["'cvm'", "missing from config/sources.toml"]),
    ],
)
def test_each_problem_stops_and_is_named(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    expected: list[str],
) -> None:
    root = build_synthetic_repo(tmp_path)
    damage(root)
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 1
    err = capsys.readouterr().err
    assert all(text in err for text in expected), err
    assert not (root / "build").exists() or list((root / "build").iterdir()) == []


def test_balance_sheet_with_a_start_date_stops(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Dropping the column in silence would hide a change in the CVM format.
    row = ["01.234.567/0001-89", "2025-12-31", "1", "EMPRESA SA", "001234", "DF con - BPA", "REAL", "MIL",
           "ÚLTIMO", "2025-01-01", "2025-12-31", "1", "Ativo Total", "500.00", "S"]
    lines = [";".join(CVM_FLOW_HEADER), ";".join(row)]
    root = build_synthetic_repo(tmp_path, cvm_overrides={(CVM_ID, "BPA", "con"): lines})
    assert store.main(["--out", str(root / "build" / "store.duckdb")], root=root) == 1
    assert "DT_INI_EXERC" in capsys.readouterr().err


def test_builds_next_to_other_files_and_reports_every_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = build_synthetic_repo(tmp_path)
    (root / "build").mkdir()
    (root / "build" / "other.txt").write_text("keep", encoding="utf-8")
    out = root / "new" / "folder" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0
    printed = [line.split() for line in capsys.readouterr().out.splitlines()]
    assert printed == [
        ["ok", "sec_sub", "2", "rows"], ["ok", "sec_num", "2", "rows"], ["ok", "sec_tag", "2", "rows"],
        ["ok", "cvm_line", "20", "rows"], ["OK", str(out)],
    ]
    assert [p.name for p in (root / "build").iterdir()] == ["other.txt"]


def test_column_names_and_text_with_odd_characters(tmp_path: Path) -> None:
    row = ["01.234.567/0001-89", "2025-12-31", "1", "~EMPRESA~", "001234", "DF con - BPA", "REAL", "MIL",
           "ÚLTIMO", "2025-12-31", "1", "~Ativo~", "500.00", "S"]
    root = build_synthetic_repo(
        tmp_path,
        sec_tag_lines=["\t".join([*SEC_TAG_HEADER, "o'dd \"name"]).replace('"', ""), "A\tv\t0\t0\tm\tI\tD\tl\td\tx"],
        cvm_overrides={(CVM_ID, "BPA", "con"): [";".join(CVM_BS_HEADER), ";".join(row)]},
    )
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0
    with duckdb.connect(str(out), read_only=True) as con:
        assert con.execute("SELECT \"o'dd name\" FROM sec_tag").fetchall() == [("x",)]
        assert con.execute("SELECT DS_CONTA FROM cvm_line WHERE DENOM_CIA = '~EMPRESA~'").fetchall() == [("~Ativo~",)]


def rename_fails_with(monkeypatch: pytest.MonkeyPatch, error: OSError, side_effect: Callable[[Path], None] = lambda p: None) -> None:
    def rename(self: Path, target: Path) -> Path:
        side_effect(Path(target))
        raise error
    monkeypatch.setattr(Path, "rename", rename)


def test_move_never_overwrites(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.write_bytes(b"new")
    dst.write_bytes(b"old")
    with pytest.raises(store.StoreError, match="already exists"):
        store._move_db_safely(src, dst)
    assert (src.read_bytes(), dst.read_bytes()) == (b"new", b"old")

    dst.unlink()
    rename_fails_with(monkeypatch, FileExistsError(errno.EEXIST, "exists"))
    with pytest.raises(store.StoreError, match="already exists"):
        store._move_db_safely(src, dst)

    # Another process creates the file while the rename fails because of the other drive.
    rename_fails_with(monkeypatch, OSError(errno.EXDEV, "other drive"), lambda p: p.write_bytes(b"old"))
    with pytest.raises(store.StoreError, match="already exists"):
        store._move_db_safely(src, dst)
    assert (src.read_bytes(), dst.read_bytes()) == (b"new", b"old")


def test_move_never_overwrites_where_rename_replaces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # On Linux and macOS, rename replaces an existing file without an error. On Windows it fails.
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.write_bytes(b"new")
    dst.write_bytes(b"old")
    monkeypatch.setattr(Path, "rename", Path.replace)
    with pytest.raises(store.StoreError, match="already exists"):
        store._move_db_safely(src, dst)
    assert (src.read_bytes(), dst.read_bytes()) == (b"new", b"old")


def test_move_to_another_drive_and_other_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.write_bytes(b"new")
    rename_fails_with(monkeypatch, PermissionError(errno.EACCES, "denied"))
    with pytest.raises(PermissionError):
        store._move_db_safely(src, dst)
    assert src.exists() and not dst.exists()

    # shutil.move uses os.rename, so it still works while Path.rename fails.
    rename_fails_with(monkeypatch, OSError(errno.EXDEV, "other drive"))
    store._move_db_safely(src, dst)
    assert dst.read_bytes() == b"new" and not src.exists()


def test_a_checkpoint_that_fails_stops_the_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # close() hides this error and leaves a file without tables.
    root = build_synthetic_repo(tmp_path)
    load = store._load_cvm_table

    def load_then_break(con: duckdb.DuckDBPyConnection, *args: object) -> int:
        count = load(con, *args)
        con.execute("SET debug_checkpoint_abort = 'before_header'")
        return count

    monkeypatch.setattr(store, "_load_cvm_table", load_then_break)
    out = root / "build" / "store.duckdb"
    with pytest.raises(duckdb.Error):
        store.build_store(out, root=root)
    assert list((root / "build").iterdir()) == []


def test_the_store_is_closed_before_it_moves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # On Windows an open store cannot be copied to another drive.
    root = build_synthetic_repo(tmp_path)
    opened: list[duckdb.DuckDBPyConnection] = []
    connect, move = duckdb.connect, store._move_db_safely

    def recording_connect(*args: object, **kwargs: object) -> duckdb.DuckDBPyConnection:
        opened.append(connect(*args, **kwargs))
        return opened[-1]

    def checking_move(src: Path, dst: Path) -> None:
        for con in opened:
            with pytest.raises(duckdb.ConnectionException):
                con.execute("SELECT 1")
        move(src, dst)

    monkeypatch.setattr(store.duckdb, "connect", recording_connect)
    monkeypatch.setattr(store, "_move_db_safely", checking_move)
    out = root / "build" / "store.duckdb"
    store.build_store(out, root=root)
    assert len(opened) == 1 and out.exists()


def test_a_broken_row_stops_even_if_the_manifest_expects_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    member = "dfp_cia_aberta_DFC_MI_ind_2025.csv"
    lines = [";".join(CVM_FLOW_HEADER), "only;three;fields"]
    root = build_synthetic_repo(tmp_path, cvm_overrides={(CVM_ID, "DFC_MI", "ind"): lines})
    edit_manifest(root, lambda m: m[CVM_ID]["tables"][member].update(rows=0))
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 1
    assert member in capsys.readouterr().err and not out.exists()


def test_runs_as_a_script_from_the_repo() -> None:
    assert store.ROOT == REPO
    done = subprocess.run([sys.executable, str(REPO / "scripts" / "store.py")], capture_output=True, text=True)
    assert done.returncode == 2 and "--out" in done.stderr


# ---- tools.py: a store built to break ties, renames and quoting

SEC_ORDER = ("adsh", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value")
SEC_CHOICES = (("a-1", "a-2"), ("us-gaap/2024", "us-gaap/2025"), ("20241231", "20251231"), ("0", "4"),
               ("EUR", "USD"), ("", "S=1;"), ("", "Sub"), ("10.0000", "9.0000"))
CVM_CHOICES = (("cvm-dfp-2024", "cvm-dfp-2025"), ("DFC_MD", "DRE"), ("con", "ind"), ("2024-12-31", "2025-12-31"),
               ("PENÚLTIMO", "ÚLTIMO"), ("2024-01-01", "2025-01-01"), ("2024-06-30", "2025-06-30"),
               ("MIL", "UNIDADE"), ("REAL", "USD"), ("Conta A", "Conta B"), ("10.00", "9.00"))
CVM_KEYS = ("source_id", "statement", "scope", "filing_period", "order", "period_start", "period_end",
            "scale", "currency", "label", "value")
QUOTED_CIK, QUOTED_TAG = "8'8", "Odd'Tag"
QUOTED_CNPJ, QUOTED_CODE = "88.000.001/0001-0'0", "1.0'1"
PAIRED_CNPJS = tuple(f"61.000.0{i:02d}/0001-00" for i in range(40))


def shuffled(rows: list, seed: int) -> list:
    return random.Random(seed).sample(rows, len(rows))


def sub_row(adsh: str, cik: str, name: str, fy: str, period: str, filed: str, form: str = "10-K") -> str:
    return "\t".join([adsh, cik, name, "1000", form, period, fy, "FY", filed, "", "0", "1", "1"])


def cvm_row(cnpj: str, name: str, refer: str, version: str = "1", code: str = "1", label: str = "Ativo") -> str:
    return ";".join([cnpj, refer, version, name, "1", "DF", "REAL", "MIL", "ÚLTIMO", refer, code, label, "1.00", "S"])


@pytest.fixture(scope="module")
def ties_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    sub = [
        # Fiscal year 2025 ends in January 2026. Same company, two accession numbers.
        sub_row("a-1", "500", "TIES INC", "2025", "20260131", "20260320"),
        sub_row("a-2", "500", "TIES INC", "2025", "20260131", "20260320"),
        # Renamed. The current name is the one filed last, not the one of the latest period.
        sub_row("b-1", "600", "NAME OF THE LATEST PERIOD", "2025", "20251231", "20260301"),
        sub_row("b-2", "600", "NAME FILED LAST", "2024", "20241231", "20260401", "10-K/A"),
        sub_row("b-4", "600", "NAME FILED FIRST", "2024", "20241231", "20250301"),
        sub_row("b-3", "600", "NAME FILED FIRST", "2024", "20241231", "20250301"),
        # Filed on the same day: the latest period decides, and then the accession number.
        sub_row("c-9", "700", "SAME DAY OLD PERIOD", "2024", "20241231", "20260301"),
        sub_row("c-1", "700", "SAME DAY FIRST NUMBER", "2025", "20251231", "20260301"),
        sub_row("c-2", "700", "SAME DAY LAST NUMBER", "2025", "20251231", "20260301"),
        sub_row("d-1", QUOTED_CIK, "QUOTED INC", "2025", "20251231", "20260301"),
    ]
    num = ["\t".join([r[0], "Tied", *r[1:], ""]) for r in itertools.product(*SEC_CHOICES)]
    num += ["\t".join(["a-1", "ManyVersions", f"v{i:02d}", "20251231", "0", "USD", "", "", "1", ""]) for i in range(40)]
    num += ["\t".join(["d-1", QUOTED_TAG, "v", "20251231", "0", "USD", "", "", "1", ""])]
    num += ["\t".join(["b-1", "SameKey", "v", "20251231", "0", "USD", "", "", "1", ""])]
    # data.py records repeated keys but does not stop, so tag.txt may hold one key with several labels.
    tag = [f"SameKey\tv\t0\t0\tm\tI\tD\tLabel {i:02d}\t" for i in shuffled(list(range(40)), 5)]

    overrides: dict[tuple[str, str, str], list[str]] = {}
    groups: dict[tuple[str, str, str], list[str]] = {}
    for src, stmt, scope, refer, order, ini, fim, scale, money, label, value in itertools.product(*CVM_CHOICES):
        groups.setdefault((src, stmt, scope), []).append(
            ";".join(["50.000.001/0001-00", refer, "1", "TIES SA", "1", "DF", money, scale, order, ini, fim, "3.01", label, value, "S"])
        )
    for seed, (key, rows) in enumerate(groups.items()):
        overrides[key] = [";".join(CVM_FLOW_HEADER), *shuffled(rows, seed)]
    names_2024 = [
        cvm_row("60.000.001/0001-00", "NOME ANTIGO SA", "2024-12-31"),
        cvm_row("60.000.002/0001-00", "MESMA DATA 2024", "2025-06-30"),
        # The 2025 archive holds an older reference date than the 2024 one.
        cvm_row("60.000.005/0001-00", "DATA NOVA", "2025-06-30"),
        # Many companies with two filings of the same date, so no order comes out right by chance.
        *[cvm_row(cnpj, "PAR DE INFORMES", "2025-06-30") for cnpj in PAIRED_CNPJS],
    ]
    names_2025 = [
        cvm_row("60.000.001/0001-00", "NOME NOVO SA", "2025-12-31"),
        cvm_row("60.000.002/0001-00", "MESMA DATA 2025", "2025-06-30"),
        cvm_row("60.000.003/0001-00", "VERSAO 2", "2025-12-31", version="2"),
        cvm_row("60.000.003/0001-00", "VERSAO 1", "2025-12-31", version="1"),
        cvm_row("60.000.005/0001-00", "DATA VELHA", "2024-06-30"),
        *[cvm_row("60.000.004/0001-00", f"EMPATE {i:02d}", "2025-12-31") for i in shuffled(list(range(40)), 1)],
        *[cvm_row("60.000.006/0001-00", "ROTULOS", "2025-12-31", label=f"Conta {i:02d}") for i in shuffled(list(range(40)), 2)],
        cvm_row(QUOTED_CNPJ, "ASPAS SA", "2025-12-31", code=QUOTED_CODE),
        *[cvm_row(cnpj, "PAR DE INFORMES", "2025-06-30") for cnpj in PAIRED_CNPJS],
    ]
    overrides["cvm-dfp-2024", "BPA", "con"] = [";".join(CVM_BS_HEADER), *names_2024]
    overrides["cvm-dfp-2025", "BPA", "con"] = [";".join(CVM_BS_HEADER), *names_2025]

    root = build_synthetic_repo(
        tmp_path_factory.mktemp("ties"),
        sec_sub_lines=["\t".join(SEC_SUB_HEADER), *shuffled(sub, 3)],
        sec_num_lines=["\t".join(SEC_NUM_HEADER), *shuffled(num, 4)],
        sec_tag_lines=["\t".join(SEC_TAG_HEADER), "Tied\tus-gaap/2025\t0\t0\tm\tI\tD\tTied\t", *tag],
        cvm_overrides=overrides,
    )
    out = root / "build" / "store.duckdb"
    assert store.main(["--out", str(out)], root=root) == 0
    return out


@pytest.fixture
def ties(ties_db: Path) -> tools.Toolbox:
    with tools.Toolbox(ties_db) as toolbox:
        yield toolbox


def company(box: tools.Toolbox, query: str) -> dict:
    result = box.call("find_company", {"query": query})
    assert result["total"] == 1
    return result["companies"][0]


def test_fiscal_year_is_not_the_year_of_the_period(ties: tools.Toolbox) -> None:
    assert company(ties, "500")["filings"] == [
        {"filing_id": f"a-{i}", "form": "10-K", "fiscal_year": "2025", "period": "2026-01-31", "filed": "2026-03-20"}
        for i in (1, 2)
    ]


@pytest.mark.parametrize(
    "query,name,filing_ids",
    [
        ("600", "NAME FILED LAST", ["b-3", "b-4", "b-2", "b-1"]),
        ("700", "SAME DAY LAST NUMBER", ["c-9", "c-1", "c-2"]),
        ("60.000.001/0001-00", "NOME NOVO SA", ["cvm-dfp-2024", "cvm-dfp-2025"]),
        ("60.000.002/0001-00", "MESMA DATA 2025", ["cvm-dfp-2024", "cvm-dfp-2025"]),
        ("60.000.003/0001-00", "VERSAO 2", ["cvm-dfp-2025"]),
        ("60.000.004/0001-00", "EMPATE 00", ["cvm-dfp-2025"]),
        ("60.000.005/0001-00", "DATA NOVA", ["cvm-dfp-2025", "cvm-dfp-2024"]),
    ],
)
def test_renamed_companies_and_order_of_filings(
    ties: tools.Toolbox, query: str, name: str, filing_ids: list[str]
) -> None:
    found = company(ties, query)
    assert found["name"] == name
    assert [f["filing_id"] for f in found["filings"]] == filing_ids


def test_filings_of_the_same_date_keep_one_order(ties: tools.Toolbox) -> None:
    found = ties.call("find_company", {"query": "par de informes"})["companies"]
    assert [c["company_id"] for c in found] == list(PAIRED_CNPJS)
    assert {tuple(f["filing_id"] for f in c["filings"]) for c in found} == {("cvm-dfp-2024", "cvm-dfp-2025")}


def read_from(box: tools.Toolbox, arguments: dict, start: int, step: int) -> list[dict]:
    rows: list[dict] = []
    offset = start
    while True:
        page = box.call("get_values", {**arguments, "offset": offset})
        assert page["truncated"] is (offset + len(page["values"]) < page["total"])
        rows += page["values"][:step]
        offset += step
        if offset >= page["total"]:
            return rows


@pytest.mark.parametrize("start,step", [(0, 50), (0, 37), (7, 50), (13, 11)])
def test_values_keep_one_total_order_from_any_offset(ties: tools.Toolbox, start: int, step: int) -> None:
    sec_keys = ("filing_id", "version", "period", "quarters", "unit", "segments", "coreg", "value")
    got = read_from(ties, {"source": "sec", "company_id": "500", "account": "Tied"}, start, step)
    want = sorted(itertools.product(*SEC_CHOICES))[start:]
    assert [tuple(r[k].replace("-", "") if k == "period" else r[k] for k in sec_keys) for r in got] == want

    got = read_from(ties, {"source": "cvm", "company_id": "50.000.001/0001-00", "account": "3.01"}, start, step)
    assert [tuple(r[k] for k in CVM_KEYS) for r in got] == sorted(itertools.product(*CVM_CHOICES))[start:]


def test_accounts_with_the_same_name_keep_one_order(ties: tools.Toolbox) -> None:
    sec = ties.call("search_accounts", {"source": "sec", "company_id": "500", "text": "many versions"})
    assert [a["version"] for a in sec["accounts"]] == [f"v{i:02d}" for i in range(40)]
    cvm = ties.call("search_accounts", {"source": "cvm", "company_id": "60.000.006/0001-00", "text": ""})
    assert [a["label"] for a in cvm["accounts"]] == [f"Conta {i:02d}" for i in range(40)]
    repeated = ties.call("search_accounts", {"source": "sec", "company_id": "600", "text": "same key"})
    assert [a["label"] for a in repeated["accounts"]] == [f"Label {i:02d}" for i in range(40)]


@pytest.mark.parametrize(
    "source,company_id,account", [("sec", QUOTED_CIK, QUOTED_TAG), ("cvm", QUOTED_CNPJ, QUOTED_CODE)]
)
def test_quotes_in_identifiers_are_data_not_sql(
    ties: tools.Toolbox, source: str, company_id: str, account: str
) -> None:
    base = {"source": source, "company_id": company_id}
    assert company(ties, company_id)["company_id"] == company_id
    assert [a["account"] for a in ties.call("search_accounts", {**base, "text": ""})["accounts"]] == [account]
    assert ties.call("get_values", {**base, "account": account})["total"] == 1
    everything = "x' OR '1'='1"
    assert ties.call("search_accounts", {**base, "company_id": everything, "text": ""})["total"] == 0
    assert ties.call("get_values", {**base, "company_id": everything, "account": account})["total"] == 0
    assert ties.call("get_values", {**base, "account": everything})["total"] == 0


@pytest.mark.parametrize(
    "source,company_id,text,total",
    [
        ("sec", "500", "TIED", 2),
        ("sec", "500", "MANYVERSIONS", 40),
        ("sec", "500", "  ManyVersions ", 40),
        ("sec", "500", "MANY Versions", 40),
        ("sec", "500", "~", 0),
        ("cvm", "60.000.006/0001-00", "CÓNTA 07", 1),
        ("cvm", "60.000.006/0001-00", "  conta   07 ", 1),
    ],
)
def test_search_ignores_case_accents_and_outer_spaces(
    ties: tools.Toolbox, source: str, company_id: str, text: str, total: int
) -> None:
    assert ties.call("search_accounts", {"source": source, "company_id": company_id, "text": text})["total"] == total


@pytest.mark.parametrize("raw", ["", "~", "2025", "2025ABCD", "202512310"])
def test_dates_that_are_not_eight_digits_stay_as_they_are(raw: str) -> None:
    assert tools._format_sec_date(raw) == raw


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("get_values", None),
        ("get_values", []),
        ("search_accounts", None),
        ([], {}),
        # JSON always gives text names. Python code may not.
        ("calculate", {"expression": "1", 1: 2}),
        ("calculate", {"expression": "1", 1: 2, "x": 3}),
        ("get_values", {"source": "sec", "company_id": "500", "account": "Tied", None: 1}),
    ],
)
def test_wrong_types_raise_tool_error(ties: tools.Toolbox, name: object, arguments: object) -> None:
    with pytest.raises(tools.ToolError):
        ties.call(name, arguments)  # type: ignore[arg-type]


def test_toolbox_closes_the_store(ties_db: Path) -> None:
    # An open file cannot be moved or deleted on Windows.
    with tools.Toolbox(ties_db) as inside:
        pass
    alone = tools.Toolbox(ties_db)
    alone.close()
    for closed in (inside, alone):
        with pytest.raises(duckdb.ConnectionException):
            closed.call("get_values", {"source": "sec", "company_id": "500", "account": "Tied"})


@pytest.mark.parametrize(
    "expression,expected",
    [
        ("7 / 1", "7"),
        ("0 * 1e5", "0"),
        ("0.1234567890123", "0.123456789012"),
        # 50 significant digits: 38 + 12 fit, 39 + 12 do not.
        ("1e38 / 3", "3" * 38 + "." + "3" * 12),
        ("1e39 / 3", "3" * 39 + "." + "3" * 11),
        ("1" * 51, "1" * 50 + "0"),
        ("1e100", "1" + "0" * 100),
        # Zero is zero, whatever its exponent.
        ("0 * 1e200", "0"),
        ("1e200 - 1e200", "0"),
    ],
)
def test_calculate_precision_and_limits(expression: str, expected: str) -> None:
    assert tools.calculate_expression(expression) == expected


@pytest.mark.parametrize("expression", ["1e101", "1e999999 * 1e999999", "1e9999999999999999999", "0 / 0"])
def test_calculate_refuses_what_does_not_fit(expression: str) -> None:
    with pytest.raises(tools.ToolError):
        tools.calculate_expression(expression)



def test_p1_extra_non_string_argument_names_never_call_str_and_report_type(
    ties: tools.Toolbox,
) -> None:
    class UnstringableKey:
        def __str__(self) -> str:
            raise AssertionError("__str__ must not be called on non-string argument names")

    with pytest.raises(tools.ToolError) as exc_big:
        ties.call("calculate", {"expression": "1", 10**5000: 2})
    assert "<int>" in str(exc_big.value)

    with pytest.raises(tools.ToolError) as exc_obj:
        ties.call("calculate", {"expression": "1", UnstringableKey(): 2})
    assert "<UnstringableKey>" in str(exc_obj.value)

    with pytest.raises(tools.ToolError) as exc_mix:
        ties.call("calculate", {"expression": "1", "extra_name": 1, None: 2})
    assert "extra_name" in str(exc_mix.value)
    assert "<NoneType>" in str(exc_mix.value)
