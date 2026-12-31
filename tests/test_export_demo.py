"""Tests for scripts/export_demo.py on a tiny exam (ADR 0023)."""
import gzip
import hashlib
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_demo  # noqa: E402

IDS = [f"v2-exam-{n:03d}" for n in range(1, 12)]
RIGHT = {"status": "answered", "value": "5", "company": None}
SAID = json.dumps(RIGHT | {"evidence": []})


def _event(qid: str, kind: str, content: dict | str, ms: float) -> dict:
    return {"question_id": qid, "kind": kind, "content": content, "ms": ms}


def _events() -> list[dict]:
    """Question 1 has every kind of event; the other ten are answered at once."""
    first, calls = IDS[0], [
        {"id": "a", "name": "search_accounts", "arguments": {"text": "ação"}},
        {"id": "b", "name": "calculate", "arguments": {"expression": "2+3"}},
        {"id": "c", "name": "read_values", "arguments": {}},
    ]
    events = [
        _event(first, "model_reply", {"reasoning": "Look.", "text": "", "finish_reason": "tool_calls", "tool_calls": calls}, 1_000_060),
        _event(first, "tool_call", {"id": "a"}, 0),
        _event(first, "tool_result", {"id": "b", "result": {"value": "5"}}, 100),
        _event(first, "tool_result", {"id": "a", "result": ["x"]}, 200),
        _event(first, "tool_result", {"id": "c", "result": {}}, 0),
        _event(first, "model_reply", {"text": "five", "finish_reason": "length", "tool_calls": []}, 2000),
        _event(first, "format_retry", {}, 0),
        _event(first, "error", {}, 0),
        _event(first, "max_steps", {}, 0),
    ]
    for i in IDS[1:]:
        events.append(_event(i, "model_reply", {"reasoning": "", "text": SAID, "finish_reason": "stop", "tool_calls": []}, 400))
        events.append(_event(i, "final", SAID, 0))
    return events


def _lines(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _log(root: Path, events: list[dict]) -> None:
    raw = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events).encode("utf-8")
    folder = root / "results/examen_v2/agente"
    (folder / "events.jsonl.gz").write_bytes(gzip.compress(raw))
    (folder / "events.sha256").write_text(hashlib.sha256(raw).hexdigest() + "  events.jsonl\n", encoding="utf-8")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    exam = tmp_path / "benchmark/v2/exam"
    _lines(exam / "questions.jsonl", [{"id": i, "question": f"¿{i}?"} for i in IDS])
    _lines(exam / "answers.jsonl", [{"id": i, "type": "direct", "source": "cvm", "evidence": [], **RIGHT} for i in IDS])
    _lines(exam / "briefs.jsonl", [{"id": i, "words": "usual"} for i in IDS])
    _lines(exam / "specs.jsonl", [{"id": i, "companies": [{"company_id": "7", "name": "Ação SA", "source": "cvm"}]} for i in IDS])
    for folder, outcome, response in (("agente", "bad_format", ""), ("lexical_v2", "correct", SAID)):
        results = tmp_path / "results/examen_v2" / folder
        _lines(results / "graded.jsonl", [{"id": i, "outcome": outcome if i == IDS[0] else "correct"} for i in IDS])
        _lines(results / "responses.jsonl", [{"id": i, "response": response if i == IDS[0] else SAID} for i in IDS])
    _log(tmp_path, _events())
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/exam-v2-causes.json").write_text(json.dumps({IDS[0]: "made_up"}), encoding="utf-8")
    return tmp_path


def _run(root: Path) -> int:
    return export_demo.main(["--out", str(root / "new/data")], root=root)


def test_the_files_hold_the_index_and_ten_conversations_each(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(root) == 0
    assert _run(root) == 0  # the folder can already be there
    out = root / "new/data"
    assert capsys.readouterr().out == f"Wrote 11 questions to {out}\n" * 2
    assert sorted(p.name for p in out.iterdir()) == ["index.json", "t00.json", "t01.json"]
    assert [q["id"] for q in json.loads((out / "t00.json").read_text(encoding="utf-8"))] == [f"{n:03d}" for n in range(1, 11)]
    assert (out / "t01.json").read_bytes() == (
        '[\n{"id":"011","turns":[{"sec":0.4,"think":"","text":' + json.dumps(SAID) + ',"cut":false,"calls":[]}]}\n]\n'
    ).encode()
    index = (out / "index.json").read_bytes()
    assert index.count(b"\n") == 13 and b"\r" not in index and "Ação SA".encode() in index


def test_each_question_shows_what_both_systems_did(root: Path) -> None:
    index, traces = export_demo.build(root)
    assert index[0] == {
        "id": "001", "q": "¿v2-exam-001?", "type": "direct", "country": "cvm", "words": "usual",
        "agent": "bad_format", "program": "correct", "cause": "made_up", "right": RIGHT,
        "agent_said": None, "program_said": RIGHT, "names": {"7": "Ação SA"}, "sec": 1002, "steps": 2,
    }
    assert all(list(index[1][key]) == ["status", "value", "company"] for key in ("right", "agent_said", "program_said"))
    assert (index[1]["cause"], index[1]["agent_said"], index[1]["sec"], index[1]["steps"]) == (None, RIGHT, 0, 1)
    assert traces[0] == {"id": "001", "turns": [
        {"sec": 1000.1, "think": "Look.", "text": "", "cut": False, "calls": [
            {"name": "search_accounts", "args": {"text": "ação"}, "result": ["x"]},
            {"name": "calculate", "args": {"expression": "2+3"}, "result": {"value": "5"}},
            {"name": "read_values", "args": {}, "result": {}},
        ]},
        {"sec": 2.0, "think": "", "text": "five", "cut": True, "calls": []},
        {"note": "format_retry"}, {"note": "error"}, {"note": "max_steps"},
    ]}


def test_a_log_that_is_not_the_graded_one_stops_the_export(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / "results/examen_v2/agente/events.jsonl.gz").write_bytes(gzip.compress(b"{}\n"))
    assert _run(root) == 1
    assert capsys.readouterr().err == "ERROR: events.jsonl.gz does not match events.sha256\n"
    assert not (root / "new").exists()


@pytest.mark.parametrize("causes", [{}, {IDS[0]: "made_up", IDS[1]: "made_up"}])
def test_a_missing_or_extra_cause_stops_the_export(root: Path, causes: dict, capsys: pytest.CaptureFixture[str]) -> None:
    (root / "docs/exam-v2-causes.json").write_text(json.dumps(causes), encoding="utf-8")
    assert _run(root) == 1
    assert "the causes do not match" in capsys.readouterr().err


@pytest.mark.parametrize(("keep", "extra", "message"), [
    (lambda e: True, [_event(IDS[1], "tool_error", {}, 0)], "the log has an event of an unknown kind: tool_error"),
    (lambda e: True, [_event(IDS[1], "tool_result", {"id": "z", "result": {}}, 0)], "the log has a tool result without its call"),
    (lambda e: e["content"] != {"id": "c", "result": {}}, [], "the log has a tool call without its result"),
    (lambda e: e["question_id"] != IDS[3], [], "the log does not have the same questions as the exam"),
    (lambda e: True, [_event("v2-exam-999", "error", {}, 0)], "the log does not have the same questions as the exam"),
    (lambda e: e["kind"] != "final", [], "the log and responses.jsonl do not end in the same answers"),
])
def test_an_incomplete_log_stops_the_export(
    root: Path, keep: Callable[[dict], bool], extra: list[dict], message: str, capsys: pytest.CaptureFixture[str],
) -> None:
    _log(root, [e for e in _events() if keep(e)] + extra)
    assert _run(root) == 1
    assert capsys.readouterr().err == f"ERROR: {message}\n"
    assert not (root / "new").exists()


@pytest.mark.parametrize("name", [
    *(f"benchmark/v2/exam/{n}.jsonl" for n in ("answers", "briefs", "specs")),
    *(f"results/examen_v2/{s}/{n}.jsonl" for s in ("agente", "lexical_v2") for n in ("graded", "responses")),
])
@pytest.mark.parametrize("change", [lambda lines: lines[1:], lambda lines: [*lines, lines[-1]]])
def test_a_file_with_other_questions_stops_the_export(
    root: Path, name: str, change: Callable[[list[str]], list[str]], capsys: pytest.CaptureFixture[str],
) -> None:
    path = root / name
    path.write_text("".join(change(path.read_text(encoding="utf-8").splitlines(keepends=True))), encoding="utf-8")
    assert _run(root) == 1
    assert capsys.readouterr().err == f"ERROR: {path.name} does not have the same questions as the exam\n"


def test_a_missing_file_is_a_clear_error(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / "docs/exam-v2-causes.json").rename(root / "moved.json")
    assert _run(root) == 1
    assert capsys.readouterr().err.startswith("ERROR: ")


def test_the_output_folder_is_required(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        export_demo.main([], root=root)
    assert "--out" in capsys.readouterr().err


def test_it_runs_from_the_command_line() -> None:
    script = ROOT / "scripts/export_demo.py"
    done = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, encoding="utf-8", check=True)
    assert "Export the v2 exam log for the demo page.\n" in done.stdout
    assert "Folder for the data files.\n" in done.stdout
    assert export_demo.ROOT == ROOT
