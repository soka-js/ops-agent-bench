"""Exact answers for the benchmark, computed with DuckDB SQL from the frozen ZIPs.

    python scripts/calc_sql.py --out build/calc_sql

Implements ADR 0008 (F1, F2, F4 and its output format). It is one of two independent
calculations: it does not import or copy anything from the other scripts. It writes companies.csv
and facts.csv to the output folder, and only if every check passes.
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
WORK = ROOT / "build" / "calc_sql_tmp"
SEC, CVM, CVM_PREVIOUS = "sec-fsds-2026q1", "cvm-dfp-2025", "cvm-dfp-2024"
CVM_FILE = "dfp_cia_aberta_{}.csv"
SEC_MEMBERS = {"sub": "sub.txt", "num": "num.txt"}
CVM_MEMBERS = {
    "bpa_con": "BPA_con_2025", "bpp_con": "BPP_con_2025", "dre_con": "DRE_con_2025",
    "dfc_mi_con": "DFC_MI_con_2025", "dfc_md_con": "DFC_MD_con_2025", "bpa_ind": "BPA_ind_2025"}
CVM_PREVIOUS_MEMBERS = {"bpa_con_prev": "BPA_con_2024", "bpa_ind_prev": "BPA_ind_2024"}

DEFINITIONS = """
create table sec_metric(metric varchar, tag varchar, qtrs varchar, year_before boolean);
insert into sec_metric values
  ('total_assets', 'Assets', '0', false),
  ('total_assets_prev', 'Assets', '0', true),
  ('current_assets', 'AssetsCurrent', '0', false),
  ('current_liabilities', 'LiabilitiesCurrent', '0', false),
  ('equity', 'StockholdersEquity', '0', false),
  ('cash', 'CashAndCashEquivalentsAtCarryingValue', '0', false),
  ('net_income', 'NetIncomeLoss', '4', false),
  ('operating_cash_flow', 'NetCashProvidedByUsedInOperatingActivities', '4', false);

create table cvm_metric(metric varchar, statement varchar, code varchar, account varchar, year_before boolean);
insert into cvm_metric values
  ('total_assets', 'BPA', '1', 'Ativo Total', false),
  ('total_assets_prev', 'BPA', '1', 'Ativo Total', true),
  ('current_assets', 'BPA', '1.01', 'Ativo Circulante', false),
  ('current_liabilities', 'BPP', '2.01', 'Passivo Circulante', false),
  ('equity', 'BPP', '2.03', 'Patrimônio Líquido Consolidado', false),
  ('cash', 'BPA', '1.01.01', 'Caixa e Equivalentes de Caixa', false),
  ('net_income', 'DRE', '3.11', 'Lucro/Prejuízo Consolidado do Período', false),
  ('operating_cash_flow', 'DFC', '6.01', 'Caixa Líquido Atividades Operacionais', false),
  ('revenue', 'DRE', '3.01', 'Receita de Venda de Bens e/ou Serviços', false);

create table ratio(metric varchar, dividend varchar, divisor varchar, is_growth boolean);
insert into ratio values
  ('current_ratio', 'current_assets', 'current_liabilities', false),
  ('return_on_assets', 'net_income', 'total_assets', false),
  ('equity_ratio', 'equity', 'total_assets', false),
  ('asset_growth', 'total_assets', 'total_assets_prev', true),
  ('net_margin', 'net_income', 'revenue', false);
"""

POPULATION = """
create table sec_company as
  select cik as company_id, any_value(adsh) as adsh, any_value(name) as name,
         strptime(any_value(period), '%Y%m%d')::date as closing
  from sub
  where form = '10-K' and fy = '2025' and fp = 'FY'
    and not exists (from excluded x where x.source = 'sec' and x.entity = sub.adsh)
  group by cik having count(*) = 1;

create table cvm_company as
  select distinct CNPJ_CIA as company_id, DENOM_CIA as name, DT_REFER::date as closing
  from bpa_con b
  where not exists (from excluded x where x.source = 'cvm' and x.entity = b.CNPJ_CIA || ' | ' || b.DT_REFER);

create view cvm_line as
  select 'BPA' as statement, CNPJ_CIA, DT_REFER, ORDEM_EXERC, null as DT_INI_EXERC, DT_FIM_EXERC,
         CD_CONTA, DS_CONTA, VL_CONTA, ESCALA_MOEDA, MOEDA from bpa_con
  union all
  select 'BPP', CNPJ_CIA, DT_REFER, ORDEM_EXERC, null, DT_FIM_EXERC,
         CD_CONTA, DS_CONTA, VL_CONTA, ESCALA_MOEDA, MOEDA from bpp_con
  union all
  select 'DRE', CNPJ_CIA, DT_REFER, ORDEM_EXERC, DT_INI_EXERC, DT_FIM_EXERC,
         CD_CONTA, DS_CONTA, VL_CONTA, ESCALA_MOEDA, MOEDA from dre_con
  union all
  select 'DFC', CNPJ_CIA, DT_REFER, ORDEM_EXERC, DT_INI_EXERC, DT_FIM_EXERC,
         CD_CONTA, DS_CONTA, VL_CONTA, ESCALA_MOEDA, MOEDA from dfc_mi_con
  union all
  select 'DFC', CNPJ_CIA, DT_REFER, ORDEM_EXERC, DT_INI_EXERC, DT_FIM_EXERC,
         CD_CONTA, DS_CONTA, VL_CONTA, ESCALA_MOEDA, MOEDA from dfc_md_con;
"""

LINES = """
create table line as
  select 'sec' as source, c.company_id, m.metric, n.value, 'UNIDADE' as scale, n.uom as currency
  from sec_company c
  join num n on n.adsh = c.adsh
  join sec_metric m on m.tag = n.tag and m.qtrs = n.qtrs
  where n.uom = 'USD' and n.segments is null and n.coreg is null
    and starts_with(n.version, 'us-gaap/') and n.value is not null
    and n.ddate = strftime(
          case when m.year_before then last_day(c.closing - interval 1 year) else c.closing end, '%Y%m%d')
  union all
  select 'cvm', c.company_id, m.metric, l.VL_CONTA, l.ESCALA_MOEDA, l.MOEDA
  from cvm_company c
  join cvm_line l on l.CNPJ_CIA = c.company_id and l.DT_REFER::date = c.closing
  join cvm_metric m on m.statement = l.statement and m.code = l.CD_CONTA and m.account = l.DS_CONTA
  where l.ORDEM_EXERC = case when m.year_before then 'PENÚLTIMO' else 'ÚLTIMO' end
    and (not m.year_before or datediff('month', l.DT_FIM_EXERC::date, c.closing) = 12)
    and (l.statement in ('BPA', 'BPP')
         or datediff('month', l.DT_INI_EXERC::date, l.DT_FIM_EXERC::date) + 1 = 12);
"""

# Amounts are exact decimals. Ratios use integers (units of 1e-10), so no float is involved.
FACTS = """
create table amount as
  select source, company_id, metric, exact,
         replace(exact::varchar, '.', '')::hugeint as units
  from (select *, (value::decimal(30, 10)
                   * case scale when 'MIL' then 1000 when 'UNIDADE' then 1 end::decimal(4, 0))::decimal(38, 10) as exact
        from line);

create table quotient as
  select source, company_id, metric, dividend < 0 as is_negative,
         abs(dividend) // divisor * 10000000000::hugeint
           + (2 * (abs(dividend) % divisor) * 10000000000::hugeint + divisor) // (2 * divisor) as units
  from (select a.source, a.company_id, r.metric, b.units as divisor,
               case when r.is_growth then a.units - b.units else a.units end as dividend
        from ratio r
        join amount a on a.metric = r.dividend
        join amount b on b.metric = r.divisor and b.source = a.source and b.company_id = a.company_id
        where b.units > 0);

create table fact as
  select source, company_id, metric, rtrim(rtrim(exact::varchar, '0'), '.') as value from amount
  union all
  select source, company_id, metric,
         case when is_negative and units > 0 then '-' else '' end
           || (units // 10000000000::hugeint)::varchar || '.'
           || lpad((units % 10000000000::hugeint)::varchar, 10, '0')
  from quotient;
"""

COMPANIES = """
create table company as
  with known as (select source, company_id from amount where metric = 'total_assets'),
  flags as (
    select 'sec' as source, c.company_id, c.name, c.closing,
           exists (from num n where n.adsh = c.adsh and n.tag = 'AssetsCurrent')
             and exists (from num n where n.adsh = c.adsh and n.tag = 'LiabilitiesCurrent') as has_current,
           exists (from num n where n.adsh = c.adsh and n.tag = 'Assets' and starts_with(n.ddate, '2022')) as has_2022
    from sec_company c
    union all
    select 'cvm', c.company_id, c.name, c.closing,
           exists (from bpa_con b where b.CNPJ_CIA = c.company_id
                     and b.CD_CONTA = '1.01' and b.DS_CONTA = 'Ativo Circulante')
             and exists (from bpp_con b where b.CNPJ_CIA = c.company_id
                     and b.CD_CONTA = '2.01' and b.DS_CONTA = 'Passivo Circulante'),
           exists (from (select CNPJ_CIA, DT_FIM_EXERC from bpa_con
                         union all select CNPJ_CIA, DT_FIM_EXERC from bpa_ind
                         union all select CNPJ_CIA, DT_FIM_EXERC from bpa_con_prev
                         union all select CNPJ_CIA, DT_FIM_EXERC from bpa_ind_prev) b
                   where b.CNPJ_CIA = c.company_id and year(b.DT_FIM_EXERC::date) = 2022)
    from cvm_company c)
  select f.source, f.company_id, f.name, strftime(f.closing, '%Y-%m-%d') as closing_date,
         (k.company_id is not null and not f.has_current)::int::varchar as missing_current_ratio,
         (k.company_id is not null and not f.has_2022)::int::varchar as missing_2022
  from flags f left join known k using (source, company_id);
"""

# Each query must return no rows. Anything it returns stops the run.
CHECKS_BEFORE = {
    "a CVM company with more than one name or closing date":
        "select company_id from cvm_company group by 1 having count(*) > 1",
    "a company without id, name or closing date":
        "select company_id from (select company_id, name, closing from sec_company"
        " union all select company_id, name, closing from cvm_company)"
        " where company_id is null or name is null or closing is null",
    "more than one row for the same metric":
        "select source, company_id, metric from line group by all having count(*) > 1",
    "an unknown scale or currency":
        "select distinct scale, currency from line"
        " where scale is null or currency is null or scale not in ('MIL', 'UNIDADE') or currency not in ('USD', 'REAL')",
    "a value that is not a decimal with at most 10 significant decimals":
        "select company_id, metric, value from line where value is null"
        " or not regexp_full_match(value, '-?\\d{1,20}(\\.\\d+)?')"
        " or length(rtrim(split_part(value, '.', 2), '0')) > 10"}
CHECKS_AFTER = {
    "a fact without value or repeated":
        "select source, company_id, metric from fact group by all having count(*) > 1 or bool_or(value is null)",
    "a repeated company": "select source, company_id from company group by all having count(*) > 1",
    "a flag that is not 0 or 1":
        "select company_id from company where missing_current_ratio is null or missing_2022 is null"
        " or missing_current_ratio not in ('0', '1') or missing_2022 not in ('0', '1')"}


def check_archive(repo, entry):
    path = repo / entry["path"]
    with open(path, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != entry["sha256"]:
        raise SystemExit(f"FAIL  {path}: sha256 {digest}, manifest has {entry['sha256']}")
    return path


def load(con, repo, entry, members, options):
    """Extract each member, load it as text and check its row count against the manifest."""
    with zipfile.ZipFile(check_archive(repo, entry)) as archive:
        for table, member in members.items():
            file = Path(archive.extract(member, WORK))
            con.execute(f"create table {table} as from read_csv(?, header=true, all_varchar=true, {options})", [str(file)])
            rows = con.execute(f"select count(*) from {table}").fetchone()[0]
            expected = entry["tables"][member]["rows"]
            if rows != expected:
                raise SystemExit(f"FAIL  {member}: read {rows} rows, manifest has {expected}")


def run_checks(con, checks):
    for what, sql in checks.items():
        found = con.execute(sql).fetchmany(5)
        if found:
            raise SystemExit(f"FAIL  {what}: {found}")


def exclusions(manifest):
    repeated = lambda name: {e for t in manifest[name]["tables"].values()
                             for e in t.get("repeated_keys", {}).get("entities", [])}
    return [("sec", e) for e in sorted(repeated(SEC))] + [("cvm", e) for e in sorted(repeated(CVM))]


def build(con, repo):
    manifest = json.loads((repo / "data" / "manifest.json").read_text(encoding="utf-8"))
    con.execute("set autoinstall_known_extensions = false")
    con.execute("create table excluded(source varchar, entity varchar)")
    con.executemany("insert into excluded values (?, ?)", exclusions(manifest))
    cvm = "delim=';', quote='', escape='', encoding='latin-1'"
    load(con, repo, manifest[SEC], SEC_MEMBERS, "delim='\t', quote='\"', escape='\"', encoding='utf-8'")
    load(con, repo, manifest[CVM], {t: CVM_FILE.format(m) for t, m in CVM_MEMBERS.items()}, cvm)
    load(con, repo, manifest[CVM_PREVIOUS], {t: CVM_FILE.format(m) for t, m in CVM_PREVIOUS_MEMBERS.items()}, cvm)
    for script in (DEFINITIONS, POPULATION, LINES):
        con.execute(script)
    run_checks(con, CHECKS_BEFORE)
    con.execute(FACTS)
    con.execute(COMPANIES)
    run_checks(con, CHECKS_AFTER)


def write(con, out_dir, name, columns, table):
    rows = con.execute(f"select {columns} from {table} order by all").fetchall()
    with open(out_dir / name, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(columns.split(", "))
        out.writerows(rows)
    print(f"{name}: {len(rows):,} rows")


def main():
    parser = argparse.ArgumentParser(description="Compute the exact answers with SQL from the frozen ZIPs.")
    parser.add_argument("--out", required=True, type=Path, help="output folder for the CSV files")
    out_dir = parser.parse_args().out
    if out_dir.resolve().is_relative_to(WORK):
        raise SystemExit(f"FAIL  --out cannot be inside {WORK}: that folder is deleted at the end")
    if WORK.exists():
        raise SystemExit(f"FAIL  {WORK} already exists: check it and delete it first")
    WORK.mkdir(parents=True)
    try:
        with duckdb.connect() as con:
            build(con, ROOT)
            out_dir.mkdir(parents=True, exist_ok=True)
            write(con, out_dir, "companies.csv", "source, company_id, name, closing_date, missing_current_ratio, missing_2022", "company")
            write(con, out_dir, "facts.csv", "source, company_id, metric, value", "fact")
    finally:
        shutil.rmtree(WORK)


if __name__ == "__main__":
    main()
