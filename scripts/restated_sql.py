"""2024 figures as filed in the 2024 and in the 2025 CVM reports, computed with DuckDB SQL.

    python scripts/restated_sql.py --out build/restated_sql

Implements the "restated" data of ADR 0015 (V2, V7). It is one of two independent calculations: it does
not import or copy anything from the other scripts. It writes restated.csv, and only if every check passes.
"""
import argparse
import csv
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
REPORTS = {"filed_2024": ("cvm-dfp-2024", "2024"), "filed_2025": ("cvm-dfp-2025", "2025")}
STATEMENTS = ("BPA", "BPP", "DRE")
MEMBER = "dfp_cia_aberta_{}_con_{}.csv"

SETUP = """
create table wanted(metric varchar, statement varchar, code varchar, account varchar);
insert into wanted values
  ('total_assets', 'BPA', '1', 'Ativo Total'),
  ('current_assets', 'BPA', '1.01', 'Ativo Circulante'),
  ('current_liabilities', 'BPP', '2.01', 'Passivo Circulante'),
  ('equity', 'BPP', '2.03', 'Patrimônio Líquido Consolidado'),
  ('net_income', 'DRE', '3.11', 'Lucro/Prejuízo Consolidado do Período'),
  ('revenue', 'DRE', '3.01', 'Receita de Venda de Bens e/ou Serviços');
create table report(filed varchar, refer varchar, exercise varchar);
insert into report values ('filed_2024', '2024-12-31', 'ÚLTIMO'), ('filed_2025', '2025-12-31', 'PENÚLTIMO');
create table excluded(entity varchar);
create table line(filed varchar, statement varchar, company_id varchar, refer varchar, exercise varchar,
                  first_day varchar, last_day varchar, code varchar, account varchar, value varchar, scale varchar);
"""

# The same fact: the year 2024, read once from each report.
FOUND = """
create table found as
  select l.company_id, w.metric, l.filed, l.value, l.scale
  from line l
  join report r on r.filed = l.filed and r.refer = l.refer and r.exercise = l.exercise
  join wanted w on w.statement = l.statement and w.code = l.code and w.account = l.account
  join company c on c.company_id = l.company_id
  where c.source = 'cvm' and c.closing_date = '2025-12-31' and l.last_day = '2024-12-31'
    and not exists (from excluded x where x.entity = l.company_id || ' | 2024-12-31')
    and (l.statement <> 'DRE' or datediff('month', l.first_day::date, l.last_day::date) = 11);
"""

RESTATED = """
create table restated as
  with exact as (
    select company_id, metric, filed,
           (value::decimal(30, 10) * case scale when 'MIL' then 1000 else 1 end::decimal(4, 0))::decimal(38, 10) as amount
    from found)
  select a.company_id, a.metric, rtrim(rtrim(a.amount::varchar, '0'), '.') as filed_2024,
         rtrim(rtrim(b.amount::varchar, '0'), '.') as filed_2025
  from exact a join exact b on b.company_id = a.company_id and b.metric = a.metric
  where a.filed = 'filed_2024' and b.filed = 'filed_2025';
"""

# Each query must return no rows. Anything it returns stops the run.
CHECKS = {
    "a repeated value": "select company_id, metric, filed from found group by all having count(*) > 1",
    "an unknown scale": "select distinct scale from found where scale is null or scale not in ('MIL', 'UNIDADE')",
    "a value that is not a decimal with at most 10 significant decimals":
        "select company_id, metric, value from found where value is null"
        " or not regexp_full_match(value, '-?\\d{1,20}(\\.\\d+)?')"
        " or length(rtrim(split_part(value, '.', 2), '0')) > 10"}


def load(con, root, filed, work):
    """Check the frozen ZIP and copy the three consolidated statements of one report into line."""
    name, year = REPORTS[filed]
    entry = json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))[name]
    with open(root / entry["path"], "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != entry["sha256"]:
        raise SystemExit(f"FAIL  {entry['path']}: sha256 {digest}, manifest has {entry['sha256']}")
    if filed == "filed_2024":
        entities = {e for t in entry["tables"].values() for e in t.get("repeated_keys", {}).get("entities", [])}
        con.executemany("insert into excluded values (?)", [[e] for e in sorted(entities)])
    with zipfile.ZipFile(root / entry["path"]) as archive:
        for statement in STATEMENTS:
            member = MEMBER.format(statement, year)
            first_day = "DT_INI_EXERC" if statement == "DRE" else "null"
            before = con.execute("select count(*) from line").fetchone()[0]
            con.execute(
                f"insert into line select ?, ?, CNPJ_CIA, DT_REFER, ORDEM_EXERC, {first_day}, DT_FIM_EXERC, CD_CONTA,"
                " DS_CONTA, VL_CONTA, ESCALA_MOEDA from read_csv(?, header=true, all_varchar=true, delim=';',"
                " quote='', escape='', encoding='latin-1')", [filed, statement, archive.extract(member, work)])
            rows = con.execute("select count(*) from line").fetchone()[0] - before
            if rows != entry["tables"][member]["rows"]:
                raise SystemExit(f"FAIL  {member}: read {rows} rows, manifest has {entry['tables'][member]['rows']}")


def main():
    parser = argparse.ArgumentParser(description="Compute restated.csv with SQL from the frozen ZIPs.")
    parser.add_argument("--out", required=True, type=Path, help="output folder for restated.csv")
    parser.add_argument("--root", type=Path, default=ROOT, help="repo folder with data/ and benchmark/")
    args = parser.parse_args()
    work = args.root / "build" / "restated_sql_tmp"
    if work.exists():
        raise SystemExit(f"FAIL  {work} already exists: check it and delete it first")
    work.mkdir(parents=True)
    try:
        with duckdb.connect() as con:
            con.execute("set autoinstall_known_extensions = false")
            con.execute(SETUP)
            con.execute("create table company as from read_csv(?, header=true, all_varchar=true)",
                        [str(args.root / "benchmark" / "v1" / "inputs" / "companies.csv")])
            for filed in REPORTS:
                load(con, args.root, filed, work)
            con.execute(FOUND)
            for what, sql in CHECKS.items():
                bad = con.execute(sql).fetchmany(5)
                if bad:
                    raise SystemExit(f"FAIL  {what}: {bad}")
            con.execute(RESTATED)
            rows = con.execute("select company_id, metric, filed_2024, filed_2025 from restated order by all").fetchall()
        args.out.mkdir(parents=True, exist_ok=True)
        with open(args.out / "restated.csv", "w", encoding="utf-8", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(("company_id", "metric", "filed_2024", "filed_2025"))
            out.writerows(rows)
        print(f"restated.csv: {len(rows):,} rows")
    finally:
        shutil.rmtree(work)


if __name__ == "__main__":
    main()
