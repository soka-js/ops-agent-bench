"""Tests for scripts/mutate.py on a tiny repo."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))
import mutate  # noqa: E402

SOURCE = '''"""Not touched: 1 + 1."""
LIMITS: dict[str, int] = {}


def big(n: int, _unused: tuple[int, str] = ()) -> bool:
    if n < 0:
        raise ValueError("negative: 5")
    return n > 10
'''
STRONG = '''import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tiny import big


def test_big():
    assert [big(n) for n in (0, 9, 10, 11, 12)] == [False, False, False, True, True]
    for n in (-1, -2):
        with pytest.raises(ValueError):
            big(n)
'''


def tiny_repo(root: Path, test: str = STRONG) -> Path:
    for name, text in {"scripts/tiny.py": SOURCE, "tests/test_tiny.py": test, "benchmark/v1/exam/answers.jsonl": "{}"}.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / "build").mkdir()
    return root


def run(root: Path, *extra: str) -> int:
    return mutate.main(["scripts/tiny.py", "--tests", "tests/test_tiny.py", "--jobs", "2", *extra], root=root)


def test_rules_on_a_small_function() -> None:
    found = {(m.rule, m.old, m.new) for m in mutate.Mutator(SOURCE).mutants("scripts/tiny.py")}
    assert found == {
        ("comparison", " < ", " <= "), ("comparison", " > ", " >= "),
        ("always true", "n < 0", "True"), ("always false", "n < 0", "False"),
        ("plus one", "0", "1"), ("plus one", "10", "11"), ("minus one", "10", "9"),
        ("delete statement", 'raise ValueError("negative: 5")', "pass"),
    }


def test_sql_rules() -> None:
    source = 'con.execute("SELECT DISTINCT a FROM t WHERE x = ? AND y = ? ORDER BY a DESC, b", [one, two])\n'
    news = {m.rule: m.new for m in mutate.Mutator(source).mutants("s")}
    assert news["sql: DISTINCT -> nothing"] == '"SELECT a FROM t WHERE x = ? AND y = ? ORDER BY a DESC, b"'
    assert news["sql: no x = ?"] == '"SELECT DISTINCT a FROM t WHERE y = ? ORDER BY a DESC, b"'
    assert news["sql: DESC -> ASC"].endswith('ORDER BY a ASC, b"')
    assert news["sql: ORDER BY without a DESC"].endswith('ORDER BY b"')
    assert news["sql: no ORDER BY"].endswith('y = ? "')
    assert news["SQL with one inside"] == 'f"""SELECT DISTINCT a FROM t WHERE x = \'{one}\' AND y = ? ORDER BY a DESC, b""", [two]'
    assert news["swap order"] == "two, one"


def test_ids_are_stable_and_do_not_depend_on_the_line() -> None:
    first = mutate.Mutator(SOURCE).mutants("s")
    moved = mutate.Mutator(SOURCE.replace("def big", "X = big = None\n\n\ndef big")).mutants("s")
    ids = [m.id for m in first]
    assert len(set(ids)) == len(ids)
    assert set(ids) <= {m.id for m in moved}


def test_strong_tests_leave_nothing_pending(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tiny_repo(tmp_path)
    assert run(root) == 0
    assert "8 changes, 8 noticed, 0 accepted with a reason, 0 pending" in capsys.readouterr().out
    assert (root / "scripts/tiny.py").read_text(encoding="utf-8") == SOURCE
    assert [p.name for p in (root / "build").iterdir()] == ["mutate-tiny.json"]


def test_weak_tests_are_reported_until_accepted_with_a_reason(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tiny_repo(tmp_path, STRONG.replace("(0, 9, 10, 11, 12)", "(1, 9, 10, 11, 12)"))
    assert run(root) == 1
    out = capsys.readouterr().out
    assert out.count("UNNOTICED") == 2 and "2 pending" in out
    report = json.loads((root / "build/mutate-tiny.json").read_text(encoding="utf-8"))
    ids = [r["id"] for r in report if r["result"] == "unnoticed"]

    accepted = root / mutate.ACCEPTED
    accepted.write_text(f'[[accepted]]\nreason = "zero is not used"\nids = {json.dumps(ids)}\n', encoding="utf-8")
    assert run(root) == 0
    assert "2 accepted with a reason, 0 pending" in capsys.readouterr().out

    accepted.write_text(f'[[accepted]]\nreason = " "\nids = {json.dumps(ids)}\n', encoding="utf-8")
    assert run(root) == 2
    accepted.write_text(f'[[accepted]]\nreason = "x"\nids = {json.dumps(ids * 2)}\n', encoding="utf-8")
    assert run(root) == 2


def test_refuses_failing_tests_leftovers_and_the_exam(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tiny_repo(tmp_path, STRONG.replace("False, True, True]", "True, True, True]"))
    assert run(root) == 2
    assert "fail without any change" in capsys.readouterr().err
    for name in ("benchmark/v1/exam", "benchmark"):
        assert run(root, "--also", name) == 2
        assert "the exam is never copied" in capsys.readouterr().err
    (root / "build/mutate").mkdir()
    assert run(root) == 2
    assert (root / "build/mutate").exists()
