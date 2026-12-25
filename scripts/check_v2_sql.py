"""Recompute every answer of benchmark v2 with DuckDB SQL and compare it with answers.jsonl.

    python scripts/check_v2_sql.py build/specs_v2/dev/specs.jsonl build/specs_v2/dev --restated build/restated_sql/restated.csv

Implements V7 of ADR 0015. It reads what each question asks for (specs.jsonl) and works out the status, value,
company and reason from companies.csv, facts.csv and the restated.csv of restated_sql.py. It does not import
or copy anything from the other scripts. It only prints counts and the ids that do not match, never the
content: it also runs on the exam.
"""
import argparse
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SPEC = ("{id: 'varchar', block: 'varchar', type: 'varchar', source: 'varchar', metric: 'varchar', first_metric: 'varchar',"
        " condition: 'varchar', date: 'varchar', companies: 'struct(source varchar, company_id varchar, name varchar)[]'}")
ANSWER = ("{id: 'varchar', status: 'varchar', value: 'varchar', company: 'varchar', block: 'varchar', source: 'varchar',"
          " type: 'varchar', reason: 'varchar', metric: 'varchar', date: 'varchar', company_ids: 'varchar[]', v1_id: 'varchar'}")

# One row per question and company, with the two facts it may need. A question compares amounts of
# one metric, so the highest is the row with rank 1, and it has to be alone there.
MEMBERS = """
create table member as
  select s.id, s.type, s.metric, s.first_metric, s.condition, s.date, m.c.source as source, m.c.company_id as company_id,
         k.closing_date, k.missing_current_ratio = '1' as no_current, k.missing_2022 = '1' as no_2022,
         k.name is not distinct from m.c.name as same_name,
         f.value as text, f.value::decimal(38, 10) as amount, g.value::decimal(38, 10) as first_amount,
         r.filed_2024::decimal(38, 10) as filed_2024, r.filed_2025::decimal(38, 10) as filed_2025
  from (select *, unnest(companies) as c from spec) m
  join spec s on s.id = m.id
  left join company k on k.source = m.c.source and k.company_id = m.c.company_id
  left join fact f on f.source = m.c.source and f.company_id = m.c.company_id and f.metric = s.metric
  left join fact g on g.source = m.c.source and g.company_id = m.c.company_id and g.metric = s.first_metric
  left join restated r on m.c.source = 'cvm' and r.company_id = m.c.company_id and r.metric = s.metric;

create table ranked as
  select *, rank() over (partition by id order by case when type in ('two_step', 'trap') then first_amount else amount end desc) as place,
         count(*) over (partition by id) as members,
         count(case when type in ('two_step', 'trap') then first_amount else amount end) over (partition by id) as known
  from member;
"""

# What the date has to be for each kind of question about a single company (ADR 0008).
SOLVED = """
create table solved as
  -- one company, one fact
  select id, case when metric = 'current_ratio' and no_current then 'no_answer'
                  when metric = 'total_assets' and date = strftime(last_day(make_date(2022, month(closing_date::date), 1)), '%Y-%m-%d')
                       and no_2022 then 'no_answer'
                  when date = case when metric = 'total_assets_prev'
                                   then strftime(last_day(closing_date::date - interval 1 year), '%Y-%m-%d')
                                   else closing_date end and text is not null then 'answered' end as status,
         case when status = 'answered' then text end as value, null as company,
         case when status = 'no_answer' then case metric when 'current_ratio' then 'missing_account' else 'missing_year' end end as reason
  from ranked where type in ('direct', 'calculation', 'no_answer') and members = 1
  union all
  -- the company with the highest value
  select id, 'answered', null, company_id, null
  from ranked where type in ('comparison', 'cross') and known = members and members > 1 and date = closing_date
  qualify place = 1 and count(*) over (partition by id, place) = 1
  union all
  -- another fact of the company with the highest first value
  select id, case when metric = 'current_ratio' and no_current then 'no_answer' when text is not null then 'answered' end,
         case when metric = 'current_ratio' and no_current then null else text end, null,
         case when metric = 'current_ratio' and no_current then 'missing_last_step' end
  from ranked where type in ('two_step', 'trap') and known = members and members = 5 and date = closing_date
  qualify place = 1 and count(*) over (partition by id, place) = 1
  union all
  select id, 'answered', count(*) filter (where amount < 0)::varchar, null, null
  from ranked where type = 'count' and condition = 'negative' group by id
  having count(amount) = 5 and count(*) = 5 and count(*) filter (where amount = 0) = 0 and bool_and(date = closing_date)
  union all
  select id, 'answered', rtrim(rtrim((filed_2025 - filed_2024)::varchar, '0'), '.'), null, null
  from ranked where type = 'restated' and members = 1 and date = '2024-12-31' and filed_2024 is not null and filed_2025 is not null;
"""

RESULT = """
select s.block, s.type, s.id,
       a.id is not null and v.status is not null and a.status = v.status and a.value is not distinct from v.value
         and a.company is not distinct from v.company and a.reason is not distinct from v.reason as same_answer,
       a.id is not null and a.block = s.block and a.source = s.source and a.type = s.type and a.metric = s.metric
         and a.date = s.date and a.company_ids = list_transform(s.companies, lambda c: c.company_id)
         and (select bool_and(m.same_name) from member m where m.id = s.id) as same_data
from spec s left join answer a on a.id = s.id left join solved v on v.id = s.id
order by s.id
"""

# Each query must return no rows. They only name ids.
CHECKS = {
    "a repeated question": "select id from spec group by id having count(*) > 1",
    "a repeated answer": "select id from answer group by id having count(*) > 1",
    "an answer without question": "select id from answer where id not in (select id from spec)",
    "a question solved twice": "select id from solved group by id having count(*) > 1",
    "a repeated company or fact": "select count(*) from company group by source, company_id having count(*) > 1"
                                  " union all select count(*) from fact group by source, company_id, metric having count(*) > 1"
                                  " union all select count(*) from restated group by company_id, metric having count(*) > 1"}


def main():
    parser = argparse.ArgumentParser(description="Recompute the answers of benchmark v2 with SQL. Prints counts and ids only.")
    parser.add_argument("specs", type=Path, help="specs.jsonl of one split")
    parser.add_argument("answers_dir", type=Path, help="folder with answers.jsonl")
    parser.add_argument("--restated", required=True, type=Path, help="restated.csv written by restated_sql.py")
    parser.add_argument("--inputs", type=Path, default=ROOT / "benchmark" / "v1" / "inputs", help="folder with companies.csv and facts.csv")
    args = parser.parse_args()
    with duckdb.connect() as con:
        con.execute("set autoinstall_known_extensions = false")
        for table, path, columns in (("spec", args.specs, SPEC), ("answer", args.answers_dir / "answers.jsonl", ANSWER)):
            con.execute(f"create table {table} as from read_json(?, format='newline_delimited', columns={columns})", [str(path)])
        for table, path in (("company", args.inputs / "companies.csv"), ("fact", args.inputs / "facts.csv"), ("restated", args.restated)):
            con.execute(f"create table {table} as from read_csv(?, header=true, all_varchar=true)", [str(path)])
        con.execute(MEMBERS)
        con.execute(SOLVED)
        failed = 0
        for what, sql in CHECKS.items():
            bad = [str(row[0]) for row in con.execute(sql).fetchall()]
            if bad:
                failed += len(bad)
                print(f"BAD   {what}: {', '.join(bad[:20])}")
        rows = con.execute(RESULT).fetchall()
    kinds = sorted({(block, kind) for block, kind, *_ in rows})
    for block, kind in kinds:
        group = [r for r in rows if r[:2] == (block, kind)]
        print(f"{block} {kind:<12} {len(group):>4} questions, {sum(r[3] for r in group):>4} same answer, {sum(r[4] for r in group):>4} same data")
    different = [r[2] for r in rows if not (r[3] and r[4])]
    print(f"{len(rows)} questions, {len(different)} different{': ' + ', '.join(different) if different else ''}")
    if failed or different or not rows:
        raise SystemExit("FAIL")
    print("OK")


if __name__ == "__main__":
    main()
