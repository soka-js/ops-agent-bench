"""Every figure of the README and of the exam analysis comes from results/ (ADR 0022, W2)."""
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import grade  # noqa: E402

SYSTEMS = ("agente", "lexical_v2")
VERDICTS = {"correct": "right", "wrong": "wrong", "gave_up": "gave up", "bad_format": "never answered"}
CAUSES = {
    "went_in_circles": "It went in circles and never answered",
    "sub_total": "It read a sub-total",
    "wrong_year": "It compared the wrong year",
    "number_not_company": "It gave the number, not the company",
    "misread_scale": "It misread a large number",
    "misread_question": "It misread the question",
    "made_up": "It made up an answer",
}


def _rows(path: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


def _summary(name: str) -> dict:
    return json.loads((ROOT / f"results/examen_v2/{name}/summary.json").read_text(encoding="utf-8"))


def _hits(name: str) -> set[str]:
    return {r["id"] for r in _rows(f"results/examen_v2/{name}/graded.jsonl") if r["outcome"] == "correct"}


ANSWERS = {r["id"]: r for r in _rows("benchmark/v2/exam/answers.jsonl")}
UNANSWERABLE = {i for i, r in ANSWERS.items() if r["status"] == "no_answer"}
README = (ROOT / "README.md").read_text(encoding="utf-8")
ANALYSIS = (ROOT / "docs/exam-v2-analysis.md").read_text(encoding="utf-8")


def _expected_table() -> str:
    sums, hits = [_summary(s) for s in SYSTEMS], [_hits(s) for s in SYSTEMS]
    head = [f"{s['hits']} ({s['accuracy']:.1%})" for s in sums]
    cells = [
        ("**Right**", f"**{head[0]}**", head[1]),
        ("95% interval (Wilson)", *(f"{s['ci95'][0]:.1%} to {s['ci95'][1]:.1%}" for s in sums)),
        (f"Right on the {len(ANSWERS) - len(UNANSWERABLE)} that have an answer", *(len(h - UNANSWERABLE) for h in hits)),
        (f"Right on the {len(UNANSWERABLE)} that have none", *(len(h & UNANSWERABLE) for h in hits)),
        (
            f"Right when the figure is described in everyday words ({sums[0]['by_words']['described']['total']})",
            *(s["by_words"]["described"]["hits"] for s in sums),
        ),
        ("Only this one got it right", len(hits[0] - hits[1]), len(hits[1] - hits[0])),
    ]
    lines = [f"| {len(ANSWERS)} exam questions | AI agent | Tuned rules, no AI |", "|---|---|---|"]
    return "\n".join(lines + [f"| {a} | {b} | {c} |" for a, b, c in cells])


def test_the_readme_table_matches_the_results() -> None:
    match = re.search(r"<!-- results -->\n(.*?)\n<!-- /results -->", README, re.S)
    assert match is not None
    assert match.group(1) == _expected_table()


def test_the_p_value_matches_the_results() -> None:
    agent, rules = (_hits(s) for s in SYSTEMS)
    p = grade.mcnemar_p(len(agent - rules), len(rules - agent))
    assert f"p = {p:.7f}." in README


def test_the_chart_matches_the_results() -> None:
    names = ("agente", "lexical_v2", "lexical_v2_sin_glosario", "lexical")
    chart = (ROOT / "docs/img/exam-v2.svg").read_text(encoding="utf-8")
    shown = re.findall(r'font-weight="700" fill="#26232a">(\d+)</text>', chart)
    assert shown == [str(_summary(n)["hits"]) for n in names]
    assert [int(n) for n in re.findall(r"\d+", README.split("![Right")[1].split("]")[0])] == [300, *map(int, shown)]


def test_every_failure_of_the_agent_has_one_cause() -> None:
    causes = json.loads((ROOT / "docs/exam-v2-causes.json").read_text(encoding="utf-8"))
    assert set(causes) == set(ANSWERS) - _hits("agente")
    table = ANALYSIS.split("| Cause | Questions |")[1].split("\n\n")[0]
    shown = {label: int(n) for label, n in re.findall(r"^\| ([^|]+) \| (\d+) \|", table, re.M)}
    assert shown == {CAUSES[cause]: n for cause, n in Counter(causes.values()).items()}


def test_the_analysis_tables_match_the_results() -> None:
    agent, rules = (_summary(s) for s in SYSTEMS)
    assert f"| Right out of 300 | {agent['hits']} | {rules['hits']} |" in ANALYSIS
    for words, label in (("usual", "Usual name"), ("other_name", "Another accepted name"), ("described", "Described")):
        row = next(line for line in ANALYSIS.splitlines() if line.startswith(f"| {label} |"))
        assert row.endswith(f"| {agent['by_words'][words]['hits']} | {rules['by_words'][words]['hits']} |")
    assert f"they gave up on {rules['outcomes']['gave_up']} and got {rules['outcomes']['wrong']} wrong" in ANALYSIS


def test_the_example_questions_come_from_the_exam() -> None:
    ids = {r["question"]: r["id"] for r in _rows("benchmark/v2/exam/questions.jsonl")}
    outcomes = [{r["id"]: r["outcome"] for r in _rows(f"results/examen_v2/{s}/graded.jsonl")} for s in SYSTEMS]
    table = README.split("<!-- examples -->")[1].split("<!-- /examples -->")[0]
    rows = re.findall(r"^\| (.+) \| (.+) \| (.+) \| (.+) \|$", table, re.M)[1:]
    assert len(rows) == 4
    for question, right, *verdicts in rows:
        answer = ANSWERS[ids[question]]
        assert verdicts == [VERDICTS[o[answer["id"]]] for o in outcomes]
        if answer["status"] == "no_answer":
            assert right.startswith("No answer")
        else:
            shown = right.removeprefix("R$").replace(",", "")
            assert shown in (answer["value"], f"{Decimal(answer['value']):.4f}")
