"""The demo page shows the graded exam and nothing else (ADR 0023)."""
import json
import re
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_demo  # noqa: E402
import grade  # noqa: E402

DEMO = ROOT / "docs/demo"
PAGE = (DEMO / "index.html").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
INDEX = json.loads((DEMO / "data/index.json").read_text(encoding="utf-8"))
BY_ID = {q["id"]: q for q in INDEX}
ANALYSIS = (ROOT / "docs/exam-v2-analysis.md").read_text(encoding="utf-8")
TALKS = {t["id"]: t["turns"] for n in range(30) for t in json.loads((DEMO / f"data/t{n:02d}.json").read_text(encoding="utf-8"))}


def _count(**wanted: object) -> int:
    return sum(all(q[k] == v for k, v in wanted.items()) for q in INDEX)


ONLY_AGENT = sum(q["agent"] == "correct" != q["program"] for q in INDEX)
ONLY_PROGRAM = sum(q["program"] == "correct" != q["agent"] for q in INDEX)


def test_the_data_files_come_from_the_log(tmp_path: Path) -> None:
    export_demo.export(ROOT, tmp_path)
    expected = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert {p.name: p.read_bytes() for p in (DEMO / "data").iterdir()} == expected
    assert len(expected) == 31


def test_the_score_on_the_page_matches_the_results() -> None:
    assert re.findall(r"<span>(?:Agent|Program)</span><b>(\d+)</b>", PAGE) == [
        str(_count(agent="correct")), str(_count(program="correct")),
    ]
    assert f"p = {grade.mcnemar_p(ONLY_AGENT, ONLY_PROGRAM):.7f})" in PAGE
    words = _count(words="described")
    assert (
        f"the program drops to {_count(words='described', program='correct')} of {words} "
        f"while the agent stays at {_count(words='described', agent='correct')}"
    ) in PAGE
    assert all(q["program"] == "correct" for q in INDEX if q["right"]["status"] == "no_answer")
    assert "it never fails to say that a question has no answer" in PAGE
    assert "less than once in 100,000 exams" in PAGE and grade.mcnemar_p(ONLY_AGENT, ONLY_PROGRAM) < 1e-5


def test_the_causes_on_the_page_match_the_results() -> None:
    causes = Counter(q["cause"] for q in INDEX if q["cause"])
    assert set(re.findall(r"^(?:const CAUSES=\[)?\['(\w+)',", PAGE, re.M)) == set(causes)
    assert f"The agent missed {sum(causes.values())}, and more than half for the same reason" in PAGE
    assert causes.most_common(1)[0][1] * 2 > sum(causes.values())


def test_equal_answers_are_counted_from_the_results() -> None:
    same = [q for q in INDEX if q["agent_said"] and q["agent_said"] == q["program_said"]]
    assert all(q["agent"] == q["program"] == "correct" for q in same)
    rest = len(INDEX) - len(same)
    assert f"grid-template-columns:{len(same)}fr {rest}fr" in PAGE
    assert f"<b>{len(same)}</b>same answer, all of them right" in PAGE
    assert f"<b>{rest}</b>different answers: the agent was right in {ONLY_AGENT} and the program in {ONLY_PROGRAM}" in PAGE
    assert f"gave the same answer to {len(same)} questions, and all {len(same)} were right" in README


def test_the_three_shortcuts_open_what_they_say() -> None:
    assert re.findall(r'data-go="(\d{3})"', PAGE) == ["061", "148", "164"]
    assert BY_ID["061"]["agent"] == "correct" != BY_ID["061"]["program"]
    companies = BY_ID["061"]["names"]
    assert (len(companies), len({"/" in i for i in companies})) == (4, 2)  # only the Brazilian ids have a slash
    assert "Which of four companies, from two countries, grew fastest? The program picked Bank of America." in PAGE
    assert BY_ID["061"]["names"][BY_ID["061"]["program_said"]["company"]].upper().startswith("BANK OF AMERICA")
    assert (BY_ID["148"]["cause"], BY_ID["148"]["right"]["status"], BY_ID["148"]["agent_said"]) == ("went_in_circles", "no_answer", None)
    assert "The bank's group accounts do not have the figure. The agent saw that, kept arguing and handed in nothing." in PAGE
    assert BY_ID["164"]["cause"] == "misread_scale"
    assert "PETROBRAS" in BY_ID["164"]["names"][BY_ID["164"]["right"]["company"]]
    assert BY_ID["164"]["agent_said"]["company"] not in (None, BY_ID["164"]["right"]["company"])
    assert "It read Petrobras’s 1.2 trillion reais as 1.2 billion, and named another company." in PAGE


def _with(check: Callable[[dict], object]) -> set[str]:
    return {i for i, turns in TALKS.items() if any(check(t) for t in turns)}


def _right(ids: set[str]) -> int:
    return sum(BY_ID[i]["agent"] == "correct" for i in ids)


def _words(question: str) -> str:
    return "\n".join(t["think"] + "\n" + t["text"] for t in TALKS[question] if "note" not in t)


def test_what_the_analysis_says_about_the_conversations() -> None:
    circles = {q["id"] for q in INDEX if q["cause"] == "went_in_circles"}
    cut, steps = _with(lambda t: t.get("cut")), _with(lambda t: t.get("note") == "max_steps")
    assert cut | steps == circles and (len(circles), len(cut), len(steps)) == (12, 8, 4)
    assert "In eight, the model spent its 8,192 tokens in a single thought. In four, it used all 12 steps." in ANALYSIS
    assert sum(BY_ID[i]["right"]["status"] == "no_answer" for i in circles) == 10
    assert 'In ten of the twelve the right answer was "no answer".' in ANALYSIS
    reminded = _with(lambda t: t.get("note") == "format_retry")
    assert len(reminded) == _right(reminded) == 10
    assert "That happened in 10 questions, and all 10 ended up right." in ANALYSIS
    for question, times in (("008", 18), ("057", 24)):
        sentences = re.split(r"(?<=[.?!])\s+|\n+", TALKS[question][-1]["think"])
        assert Counter(s for s in sentences if len(s) > 40).most_common(1)[0][1] == times
    assert "In `008` and `057` the model got stuck repeating the same sentence, 18 and 24 times." in ANALYSIS
    for i in steps:
        restarts = [n for n, t in enumerate(TALKS[i]) if t.get("note") == "error"]
        assert sum("note" not in t for t in TALKS[i][max(restarts, default=-1) + 1:]) == 12
    assert "if(t.note==='error')n=0" in PAGE  # the steps start again with the question, so the last one is 12


def _parent_only(question: str) -> bool:
    """The tools showed the agent both current totals of a company, but only in the parent company's accounts."""
    seen: dict[str, set[tuple[str, str]]] = {}
    for call in (c for t in TALKS[question] for c in t.get("calls", [])):
        found = call["result"] if isinstance(call["result"], dict) else {}
        for line in [*(found.get("accounts") or []), *(found.get("values") or [])]:
            if line.get("label") in ("Ativo Circulante", "Passivo Circulante"):
                seen.setdefault(call["args"]["company_id"], set()).add((line["scope"], line["label"]))
    return any({scope for scope, _ in lines} == {"ind"} and len(lines) == 2 for lines in seen.values())


def test_the_suspicion_counts_in_the_analysis() -> None:
    none = {q["id"] for q in INDEX if q["right"]["status"] == "no_answer"}
    said = {i for i in TALKS if re.search(r"\b(trap|trick|tests?|testing)\b", _words(i), re.I)}
    assert f"finds {len(said)} of the 300, and {len(said & none)} of those had no answer" in ANALYSIS
    assert (
        f"it got {_right(said & none)} of {len(said & none)} right when those words appear "
        f"and {_right(none - said)} of {len(none - said)} when they do not"
    ) in ANALYSIS


def test_the_agent_only_misses_one_kind_of_question_without_answer() -> None:
    lines = (ROOT / "benchmark/v2/exam/specs.jsonl").read_text(encoding="utf-8").splitlines()
    metric = {spec["id"][-3:]: spec["metric"] for spec in map(json.loads, lines)}
    asked = Counter((metric[q["id"]], q["agent"] == "correct") for q in INDEX if q["right"]["status"] == "no_answer")
    assert asked == {("current_ratio", True): 34, ("current_ratio", False): 11, ("total_assets", True): 25}
    assert "59 against 70 out of 70. Eleven of those were missed: ten this way and one made up." in ANALYSIS
    assert "a year that is not in the data, the agent got 25 out of 25." in ANALYSIS
    assert "The agent missed 11 of those 70. All 11 asked for a current ratio" in README
    missed = {q["id"] for q in INDEX if q["right"]["status"] == "no_answer" and q["agent"] != "correct"}
    assert {i for i in missed if _parent_only(i)} == {"057", "148", "166", "289"}
    assert "In four of them (`057`, `148`, `166` and `289`) a Brazilian bank gives it only for the parent company." in ANALYSIS
