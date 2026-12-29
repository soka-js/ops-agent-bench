"""Tests for scripts/grade.py."""
from __future__ import annotations

import csv
import ctypes
import datetime as dt
import hashlib
import io
import json
import os
import subprocess
import sys
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))

import grade  # noqa: E402


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(rec, ensure_ascii=False) + "\n" for rec in records)
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_facts(path: Path, rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["source", "company_id", "metric", "value"])
        writer.writerows(rows)


def _resp(
    status: str = "answered",
    value: Any = None,
    company: Any = None,
    evidence: Any = None,
) -> str:
    if evidence is None:
        evidence = []
    return json.dumps(
        {
            "status": status,
            "value": value,
            "company": company,
            "evidence": evidence,
        },
        ensure_ascii=False,
    )


def _make_bench(
    root: Path,
    dev_answers: list[dict[str, Any]],
    facts: list[list[str]],
    exam_answers: list[dict[str, Any]] | None = None,
) -> Path:
    """Create a minimal synthetic benchmark/v1 tree inside root."""
    bench = root / "benchmark" / "v1"
    facts_path = bench / "inputs" / "facts.csv"
    _write_facts(facts_path, facts)

    dev_path = bench / "dev" / "answers.jsonl"
    _write_jsonl(dev_path, dev_answers)

    files_meta: dict[str, str] = {
        "dev/answers.jsonl": _sha256_file(dev_path),
    }
    if exam_answers is not None:
        exam_path = bench / "exam" / "answers.jsonl"
        _write_jsonl(exam_path, exam_answers)
        files_meta["exam/answers.jsonl"] = _sha256_file(exam_path)

    meta = {
        "version": "v1",
        "seed": "0" * 64,
        "inputs": {
            "facts.csv": _sha256_file(facts_path),
        },
        "files": files_meta,
    }
    (bench / "meta.json").write_text(
        json.dumps(meta, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return root


def _sample_answers() -> list[dict[str, Any]]:
    return [
        {
            "id": "v1-dev-001",
            "status": "answered",
            "value": "5000000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["1001"],
        },
        {
            "id": "v1-dev-002",
            "status": "answered",
            "value": "1.2500000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "current_ratio",
            "date": "2025-12-31",
            "company_ids": ["1002"],
        },
        {
            "id": "v1-dev-003",
            "status": "answered",
            "value": None,
            "company": "11.111.111/0001-11",
            "source": "cvm",
            "type": "comparison",
            "reason": None,
            "metric": "return_on_assets",
            "date": "2025-12-31",
            "company_ids": [
                "11.111.111/0001-11",
                "22.222.222/0001-22",
                "33.333.333/0001-33",
                "44.444.444/0001-44",
                "55.555.555/0001-55",
            ],
        },
        {
            "id": "v1-dev-004",
            "status": "no_answer",
            "value": None,
            "company": None,
            "source": "cvm",
            "type": "no_answer",
            "reason": "missing_year",
            "metric": "total_assets",
            "date": "2022-12-31",
            "company_ids": ["66.666.666/0001-66"],
        },
        {
            "id": "v1-dev-005",
            "status": "answered",
            "value": "0.1000000000",
            "company": None,
            "source": "cvm",
            "type": "calculation",
            "reason": None,
            "metric": "asset_growth",
            "date": "2025-02-28",
            "company_ids": ["77.777.777/0001-77"],
        },
        {
            "id": "v1-dev-006",
            "status": "no_answer",
            "value": None,
            "company": None,
            "source": "sec",
            "type": "no_answer",
            "reason": "missing_account",
            "metric": "current_ratio",
            "date": "2025-12-31",
            "company_ids": ["1009"],
        },
    ]


def _sample_facts() -> list[list[str]]:
    return [
        ["sec", "1001", "total_assets", "5000000"],
        ["sec", "1001", "equity", "2000000"],
        ["sec", "1001", "current_ratio", "3.0000000000"],
        ["sec", "1002", "current_ratio", "1.2500000000"],
        ["sec", "1002", "equity_ratio", "0.4000000000"],
        ["sec", "1002", "total_assets", "9000000"],
        ["sec", "9999", "equity", "7777777"],
        ["cvm", "77.777.777/0001-77", "asset_growth", "0.1000000000"],
        ["cvm", "77.777.777/0001-77", "net_margin", "0.2500000000"],
    ]


# ------------------------------------------------------------------ format validation


class TestResponseFormat:
    def test_valid_answered_with_leading_and_trailing_whitespace(self) -> None:
        raw = '  \n\t{"status":"answered","value":"-123.45","company":null,"evidence":[]}\r\n  '
        parsed = grade.parse_response(raw)
        assert parsed is not None
        assert parsed.status == "answered"
        assert parsed.value == "-123.45"
        assert parsed.company is None
        assert parsed.evidence == ()

    def test_valid_no_answer_with_evidence_items(self) -> None:
        raw = _resp(
            status="no_answer",
            value=None,
            company=None,
            evidence=[
                {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"}
            ],
        )
        parsed = grade.parse_response(raw)
        assert parsed is not None
        assert parsed.status == "no_answer"
        assert parsed.evidence == (("sec-fsds-2026q1", "Assets", "2025-12-31"),)

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "not json",
            "[]",
            '"hello"',
            "42",
            "null",
            'prefix {"status":"no_answer","value":null,"company":null,"evidence":[]}',
            '{"status":"no_answer","value":null,"company":null,"evidence":[]} suffix',
            '```json\n{"status":"no_answer","value":null,"company":null,"evidence":[]}\n```',
            # Duplicate keys (top-level and inside evidence)
            '{"status":"no_answer","status":"no_answer","value":null,"company":null,"evidence":[]}',
            '{"status":"answered","value":"1","company":null,"evidence":[{"source":"a","source":"a","account":"b","period":"c"}]}',
            # Missing or extra top-level keys
            '{"status":"no_answer","value":null,"company":null}',
            '{"status":"no_answer","value":null,"company":null,"evidence":[],"extra":1}',
            # Invalid status
            _resp(status="unknown", value=None, company=None),
            _resp(status=123, value=None, company=None),
            # Value must be string matching -?\d+(\.\d+)? (ASCII only, no JSON number)
            _resp(status="answered", value=100, company=None),
            _resp(status="answered", value=1.25, company=None),
            _resp(status="answered", value=True, company=None),
            _resp(status="answered", value="", company=None),
            _resp(status="answered", value="+100", company=None),
            _resp(status="answered", value="1e5", company=None),
            _resp(status="answered", value="1,000", company=None),
            _resp(status="answered", value=".5", company=None),
            _resp(status="answered", value="5.", company=None),
            _resp(status="answered", value=" 100", company=None),
            _resp(status="answered", value="100 ", company=None),
            _resp(status="answered", value="100\n", company=None),
            _resp(status="answered", value="\u0661\u0662\u0663", company=None),
            '{"status":"answered","value":NaN,"company":null,"evidence":[]}',
            # Company must be non-empty string
            _resp(status="answered", value=None, company=""),
            _resp(status="answered", value=None, company="   "),
            _resp(status="answered", value=None, company=12345),
            # Status vs value/company XOR rules
            _resp(status="no_answer", value="10", company=None),
            _resp(status="no_answer", value=None, company="1001"),
            _resp(status="answered", value=None, company=None),
            _resp(status="answered", value="10", company="1001"),
            # Evidence validation
            _resp(status="no_answer", value=None, company=None, evidence="bad"),
            _resp(status="no_answer", value=None, company=None, evidence={}),
            _resp(status="no_answer", value=None, company=None, evidence=["bad"]),
            _resp(
                status="no_answer",
                value=None,
                company=None,
                evidence=[{"source": "s", "account": "a"}],
            ),
            _resp(
                status="no_answer",
                value=None,
                company=None,
                evidence=[{"source": "s", "account": "a", "period": "p", "extra": "x"}],
            ),
            _resp(
                status="no_answer",
                value=None,
                company=None,
                evidence=[{"source": 1, "account": "a", "period": "p"}],
            ),
            _resp(
                status="no_answer",
                value=None,
                company=None,
                evidence=[{"source": "s", "account": None, "period": "p"}],
            ),
        ],
    )
    def test_invalid_formats_return_none(self, raw: str) -> None:
        assert grade.parse_response(raw) is None

    def test_deeply_nested_response_is_bad_format_and_other_questions_still_grade(
        self, tmp_path: Path
    ) -> None:
        """Bug 1: deeply nested JSON must not crash with RecursionError."""
        assert grade.parse_response("[" * 100000) is None
        answers = [
            {
                "id": "q1",
                "status": "answered",
                "value": "100",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "total_assets",
                "date": "2025-12-31",
                "company_ids": ["1"],
            },
            {
                "id": "q2",
                "status": "answered",
                "value": "200",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "equity",
                "date": "2025-12-31",
                "company_ids": ["2"],
            },
        ]
        root = _make_bench(tmp_path / "repo", answers, [])
        resp = tmp_path / "r.jsonl"
        _write_jsonl(
            resp,
            [
                {"id": "q1", "response": "[" * 100000},
                {"id": "q2", "response": _resp("answered", value="200")},
            ],
        )
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "nested",
                ],
                root=root,
            )
            == 0
        )
        rows = {
            r["id"]: r
            for r in (
                json.loads(line)
                for line in (out / "graded.jsonl").read_text(encoding="utf-8").splitlines()
            )
        }
        assert rows["q1"] == {
            "id": "q1",
            "outcome": "bad_format",
            "detail": None,
            "evidence_ok": None,
        }
        assert rows["q2"]["outcome"] == "correct"


# ------------------------------------------------------------------ outcomes & boundaries


class TestOutcomesAndBoundaries:
    def test_all_six_outcomes_and_summary_structure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _make_bench(tmp_path / "repo", _sample_answers(), _sample_facts())
        responses = tmp_path / "responses.jsonl"
        _write_jsonl(
            responses,
            [
                # v1-dev-001: direct -> correct (with decimal .00 equivalence)
                {
                    "id": "v1-dev-001",
                    "response": _resp(
                        "answered",
                        value="5000000.00",
                        evidence=[
                            {
                                "source": "sec-fsds-2026q1",
                                "account": "Assets",
                                "period": "2025-12-31",
                            }
                        ],
                    ),
                },
                # v1-dev-002: calculation -> gave_up
                {
                    "id": "v1-dev-002",
                    "response": _resp("no_answer"),
                },
                # v1-dev-003: comparison -> bad_format
                {
                    "id": "v1-dev-003",
                    "response": "The answer is 11.111.111/0001-11",
                },
                # v1-dev-004: no_answer -> invented
                {
                    "id": "v1-dev-004",
                    "response": _resp("answered", value="123"),
                },
                # v1-dev-005: calculation -> missing (omitted)
                # v1-dev-006: no_answer -> correct
                {
                    "id": "v1-dev-006",
                    "response": _resp("no_answer"),
                },
            ],
        )

        out_dir = tmp_path / "out"
        code = grade.main(
            [
                "score",
                "--split",
                "dev",
                "--responses",
                str(responses),
                "--out",
                str(out_dir),
                "--name",
                "sys-a",
            ],
            root=root,
        )
        stdout = capsys.readouterr().out

        assert code == 0
        assert not (root / "results" / "exam_runs.jsonl").exists()

        graded_lines = [
            json.loads(line)
            for line in (out_dir / "graded.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert [r["id"] for r in graded_lines] == [a["id"] for a in _sample_answers()]
        by_id = {r["id"]: r for r in graded_lines}

        assert by_id["v1-dev-001"] == {
            "id": "v1-dev-001",
            "outcome": "correct",
            "detail": None,
            "evidence_ok": True,
        }
        assert by_id["v1-dev-002"] == {
            "id": "v1-dev-002",
            "outcome": "gave_up",
            "detail": None,
            "evidence_ok": None,
        }
        assert by_id["v1-dev-003"] == {
            "id": "v1-dev-003",
            "outcome": "bad_format",
            "detail": None,
            "evidence_ok": None,
        }
        assert by_id["v1-dev-004"] == {
            "id": "v1-dev-004",
            "outcome": "invented",
            "detail": None,
            "evidence_ok": None,
        }
        assert by_id["v1-dev-005"] == {
            "id": "v1-dev-005",
            "outcome": "missing",
            "detail": None,
            "evidence_ok": None,
        }
        assert by_id["v1-dev-006"] == {
            "id": "v1-dev-006",
            "outcome": "correct",
            "detail": None,
            "evidence_ok": None,
        }

        summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
        assert summary["name"] == "sys-a"
        assert summary["split"] == "dev"
        assert summary["hits"] == 2
        assert summary["total"] == 6
        assert summary["accuracy"] == pytest.approx(2 / 6)
        assert len(summary["ci95"]) == 2
        assert 0.0 <= summary["ci95"][0] <= summary["ci95"][1] <= 1.0
        assert summary["outcomes"] == {
            "correct": 2,
            "wrong": 0,
            "missing": 1,
            "bad_format": 1,
            "invented": 1,
            "gave_up": 1,
        }
        assert summary["invented_rate"] == pytest.approx(1 / 2)
        assert summary["gave_up_rate"] == pytest.approx(1 / 4)
        assert summary["evidence"] == {"ok": 1, "total": 1}
        assert summary["details"] == {
            "wrong_field": 0,
            "other_company": 0,
            "unknown_company": 0,
            "sign": 0,
            "scale": 0,
            "percent": 0,
            "other_metric": 0,
            "other": 0,
        }
        assert summary["by_type"]["direct"]["hits"] == 1
        assert summary["by_type"]["direct"]["total"] == 1
        assert summary["by_type"]["direct"]["accuracy"] == pytest.approx(1.0)
        assert summary["by_type"]["calculation"]["hits"] == 0
        assert summary["by_type"]["calculation"]["total"] == 2
        assert summary["by_type"]["comparison"]["hits"] == 0
        assert summary["by_type"]["comparison"]["total"] == 1
        assert summary["by_type"]["no_answer"]["hits"] == 1
        assert summary["by_type"]["no_answer"]["total"] == 2
        assert summary["by_source"]["sec"]["hits"] == 2
        assert summary["by_source"]["sec"]["total"] == 3
        assert summary["by_source"]["cvm"]["hits"] == 0
        assert summary["by_source"]["cvm"]["total"] == 3
        assert summary["by_type_and_source"]["direct/sec"]["hits"] == 1
        assert summary["by_type_and_source"]["direct/sec"]["total"] == 1
        assert summary["by_type_and_source"]["no_answer/sec"]["hits"] == 1
        assert summary["by_type_and_source"]["no_answer/sec"]["total"] == 1
        assert summary["by_type_and_source"]["no_answer/cvm"]["hits"] == 0
        assert summary["by_type_and_source"]["no_answer/cvm"]["total"] == 1
        assert summary["responses_sha256"] == _sha256_file(responses)
        assert summary["answers_sha256"] == _sha256_file(
            root / "benchmark" / "v1" / "dev" / "answers.jsonl"
        )
        assert summary["grader_sha256"] == _sha256_file(Path(grade.__file__).resolve())

        # Never leak ground truth answers in terminal or outputs
        assert "5000000" not in stdout
        assert "11.111.111/0001-11" not in stdout
        assert "1.2500000000" not in stdout
        assert "5000000" not in (out_dir / "graded.jsonl").read_text(encoding="utf-8")

    def test_calculation_boundary_0_0001_exact_and_slightly_above(
        self, tmp_path: Path
    ) -> None:
        answers = [
            {
                "id": "q1",
                "status": "answered",
                "value": "1.2500000000",
                "company": None,
                "source": "sec",
                "type": "calculation",
                "reason": None,
                "metric": "current_ratio",
                "date": "2025-12-31",
                "company_ids": ["1"],
            },
            {
                "id": "q2",
                "status": "answered",
                "value": "1.2500000000",
                "company": None,
                "source": "sec",
                "type": "calculation",
                "reason": None,
                "metric": "current_ratio",
                "date": "2025-12-31",
                "company_ids": ["2"],
            },
            {
                "id": "q3",
                "status": "answered",
                "value": "1.2500000000",
                "company": None,
                "source": "sec",
                "type": "calculation",
                "reason": None,
                "metric": "current_ratio",
                "date": "2025-12-31",
                "company_ids": ["3"],
            },
            {
                "id": "q4",
                "status": "answered",
                "value": "-0.5000000000",
                "company": None,
                "source": "sec",
                "type": "calculation",
                "reason": None,
                "metric": "asset_growth",
                "date": "2025-12-31",
                "company_ids": ["4"],
            },
            {
                "id": "q5",
                "status": "answered",
                "value": "-0.5000000000",
                "company": None,
                "source": "sec",
                "type": "calculation",
                "reason": None,
                "metric": "asset_growth",
                "date": "2025-12-31",
                "company_ids": ["5"],
            },
            # Direct must be exact (0.0001 diff is WRONG for direct)
            {
                "id": "q6",
                "status": "answered",
                "value": "1000",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "total_assets",
                "date": "2025-12-31",
                "company_ids": ["6"],
            },
        ]
        root = _make_bench(tmp_path / "repo", answers, [])
        responses = tmp_path / "resp.jsonl"
        _write_jsonl(
            responses,
            [
                {"id": "q1", "response": _resp("answered", value="1.2501")},  # exact +0.0001
                {"id": "q2", "response": _resp("answered", value="1.2499")},  # exact -0.0001
                {"id": "q3", "response": _resp("answered", value="1.2501000001")},  # > 0.0001
                {"id": "q4", "response": _resp("answered", value="-0.5001")},  # exact -0.0001
                {"id": "q5", "response": _resp("answered", value="-0.50010001")},  # > 0.0001
                {"id": "q6", "response": _resp("answered", value="1000.0001")},  # direct exact
            ],
        )
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(responses),
                    "--out",
                    str(out),
                    "--name",
                    "bounds",
                ],
                root=root,
            )
            == 0
        )
        rows = {
            r["id"]: r
            for r in (
                json.loads(line)
                for line in (out / "graded.jsonl").read_text(encoding="utf-8").splitlines()
            )
        }
        assert rows["q1"]["outcome"] == "correct"
        assert rows["q2"]["outcome"] == "correct"
        assert rows["q3"]["outcome"] == "wrong"
        assert rows["q3"]["detail"] == "other"
        assert rows["q4"]["outcome"] == "correct"
        assert rows["q5"]["outcome"] == "wrong"
        assert rows["q6"]["outcome"] == "wrong"


# ------------------------------------------------------------------ wrong details & priority


class TestWrongDetailsAndPriority:
    def _grade_one(
        self,
        tmp_path: Path,
        answer: dict[str, Any],
        response_text: str,
        facts: list[list[str]] | None = None,
    ) -> dict[str, Any]:
        root = _make_bench(tmp_path / "repo", [answer], facts or [])
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(resp_path, [{"id": answer["id"], "response": response_text}])
        out = tmp_path / "out"
        code = grade.main(
            [
                "score",
                "--split",
                "dev",
                "--responses",
                str(resp_path),
                "--out",
                str(out),
                "--name",
                "t",
            ],
            root=root,
        )
        assert code == 0
        return json.loads((out / "graded.jsonl").read_text(encoding="utf-8").strip())

    def test_wrong_field_for_direct_and_comparison(self, tmp_path: Path) -> None:
        direct_ans = {
            "id": "q1",
            "status": "answered",
            "value": "5000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r1 = self._grade_one(tmp_path / "a", direct_ans, _resp("answered", company="100"))
        assert r1["outcome"] == "wrong"
        assert r1["detail"] == "wrong_field"

        comp_ans = {
            "id": "q2",
            "status": "answered",
            "value": None,
            "company": "100",
            "source": "sec",
            "type": "comparison",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100", "200", "300", "400", "500"],
        }
        # Giving value in comparison must be wrong_field (priority 1, NOT unknown_company)
        r2 = self._grade_one(tmp_path / "b", comp_ans, _resp("answered", value="100"))
        assert r2["outcome"] == "wrong"
        assert r2["detail"] == "wrong_field"

    def test_comparison_other_company_and_unknown_company(self, tmp_path: Path) -> None:
        comp_ans = {
            "id": "q1",
            "status": "answered",
            "value": None,
            "company": "100",
            "source": "sec",
            "type": "comparison",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100", "200", "300", "400", "500"],
        }
        r_correct = self._grade_one(tmp_path / "ok", comp_ans, _resp("answered", company="100"))
        assert r_correct["outcome"] == "correct"
        assert r_correct["detail"] is None

        r_other = self._grade_one(tmp_path / "oth", comp_ans, _resp("answered", company="200"))
        assert r_other["outcome"] == "wrong"
        assert r_other["detail"] == "other_company"

        r_unk = self._grade_one(
            tmp_path / "unk",
            comp_ans,
            _resp("answered", company="999"),
            facts=[["sec", "999", "total_assets", "1000"]],
        )
        assert r_unk["outcome"] == "wrong"
        assert r_unk["detail"] == "unknown_company"

        # Point 5: comparison requires exact company string (trailing/leading space is NOT correct)
        r_trail = self._grade_one(
            tmp_path / "trail", comp_ans, _resp("answered", company="100 ")
        )
        assert r_trail["outcome"] == "wrong"
        assert r_trail["detail"] == "unknown_company"

        r_lead = self._grade_one(
            tmp_path / "lead", comp_ans, _resp("answered", company=" 100")
        )
        assert r_lead["outcome"] == "wrong"
        assert r_lead["detail"] == "unknown_company"

    def test_sign_in_direct_and_calculation(self, tmp_path: Path) -> None:
        direct_ans = {
            "id": "q1",
            "status": "answered",
            "value": "-2500000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "net_income",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r_dir = self._grade_one(tmp_path / "d", direct_ans, _resp("answered", value="2500000"))
        assert r_dir["detail"] == "sign"

        # Direct sign must be exact (no 0.0001 tolerance)
        r_dir_inexact = self._grade_one(
            tmp_path / "d2", direct_ans, _resp("answered", value="2500000.0001")
        )
        assert r_dir_inexact["detail"] == "other"

        # Calculation sign uses 0.0001 tolerance
        calc_ans = {
            "id": "q2",
            "status": "answered",
            "value": "-0.1500000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "asset_growth",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r_calc = self._grade_one(tmp_path / "c", calc_ans, _resp("answered", value="0.1501"))
        assert r_calc["detail"] == "sign"

    def test_sign_high_precision_over_28_digits_not_falsely_matched(
        self, tmp_path: Path
    ) -> None:
        """Bug 3: >28 digits must not round to match sign in direct questions."""
        direct_ans = {
            "id": "q1",
            "status": "answered",
            "value": "100",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r = self._grade_one(
            tmp_path,
            direct_ans,
            _resp("answered", value="-100.0000000000000000000000000000001"),
        )
        assert r["outcome"] == "wrong"
        assert r["detail"] == "other"

    def test_huge_value_over_million_digits_is_wrong_without_overflow(
        self, tmp_path: Path
    ) -> None:
        """Bug 4: valid huge decimal string must grade as wrong/other without Overflow."""
        huge = "9" * 1100000
        direct_ans = {
            "id": "q1",
            "status": "answered",
            "value": "100",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r_dir = self._grade_one(tmp_path / "dir", direct_ans, _resp("answered", value=huge))
        assert r_dir["outcome"] == "wrong"
        assert r_dir["detail"] == "other"

        calc_ans = {
            "id": "q2",
            "status": "answered",
            "value": "0.5000000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "equity_ratio",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r_calc = self._grade_one(
            tmp_path / "calc", calc_ans, _resp("answered", value="-" + huge)
        )
        assert r_calc["outcome"] == "wrong"
        assert r_calc["detail"] == "other"

    @pytest.mark.parametrize(
        "wrong_val",
        [
            "5000",  # / 1_000 (resp * 1_000 == ans)
            "5",  # / 1_000_000 (resp * 1_000_000 == ans)
            "5000000000",  # * 1_000 (resp / 1_000 == ans)
            "5000000000000",  # * 1_000_000 (resp / 1_000_000 == ans)
        ],
    )
    def test_scale_all_four_factors_direct_only(
        self, tmp_path: Path, wrong_val: str
    ) -> None:
        direct_ans = {
            "id": "q1",
            "status": "answered",
            "value": "5000000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r = self._grade_one(tmp_path, direct_ans, _resp("answered", value=wrong_val))
        assert r["outcome"] == "wrong"
        assert r["detail"] == "scale"

    def test_scale_does_not_apply_to_calculation(self, tmp_path: Path) -> None:
        calc_ans = {
            "id": "q1",
            "status": "answered",
            "value": "0.5000000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "equity_ratio",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r = self._grade_one(tmp_path, calc_ans, _resp("answered", value="500"))
        assert r["outcome"] == "wrong"
        assert r["detail"] == "other"

    def test_percent_calculation_only_and_tolerance(self, tmp_path: Path) -> None:
        calc_ans = {
            "id": "q1",
            "status": "answered",
            "value": "0.1234000000",
            "company": None,
            "source": "cvm",
            "type": "calculation",
            "reason": None,
            "metric": "net_margin",
            "date": "2025-12-31",
            "company_ids": ["11"],
        }
        # 12.35 / 100 = 0.1235, diff = 0.0001 -> percent
        r_ok = self._grade_one(tmp_path / "ok", calc_ans, _resp("answered", value="12.35"))
        assert r_ok["detail"] == "percent"

        # 12.3501 / 100 = 0.123501, diff = 0.000101 > 0.0001 -> other
        r_out = self._grade_one(tmp_path / "out", calc_ans, _resp("answered", value="12.3501"))
        assert r_out["detail"] == "other"

        # Opposite direction (ans / 100) is NOT percent
        r_rev = self._grade_one(tmp_path / "rev", calc_ans, _resp("answered", value="0.001234"))
        assert r_rev["detail"] == "other"

        # Direct does NOT use percent
        direct_ans = {
            "id": "q2",
            "status": "answered",
            "value": "100",
            "company": None,
            "source": "cvm",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["11"],
        }
        r_dir = self._grade_one(tmp_path / "dir", direct_ans, _resp("answered", value="10000"))
        assert r_dir["detail"] == "other"

    def test_other_metric_same_company_and_kind_only(self, tmp_path: Path) -> None:
        facts = [
            ["sec", "100", "total_assets", "5000000"],
            ["sec", "100", "equity", "2000000"],
            ["sec", "100", "current_ratio", "1.5000000000"],
            ["sec", "100", "equity_ratio", "0.4000000000"],
            ["sec", "100", "cash", "2"],
            ["sec", "200", "equity", "8888888"],
            ["sec", "200", "equity_ratio", "0.7500000000"],
        ]
        direct_ans = {
            "id": "q1",
            "status": "answered",
            "value": "5000000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        # Matches another amount of same company -> other_metric
        r1 = self._grade_one(tmp_path / "a", direct_ans, _resp("answered", value="2000000"), facts)
        assert r1["detail"] == "other_metric"

        # Matches a ratio of same company -> must NOT be other_metric (amount vs ratio)
        r2 = self._grade_one(tmp_path / "b", direct_ans, _resp("answered", value="1.5"), facts)
        assert r2["detail"] == "other"

        # Matches an amount of a DIFFERENT company -> must NOT be other_metric
        r3 = self._grade_one(tmp_path / "c", direct_ans, _resp("answered", value="8888888"), facts)
        assert r3["detail"] == "other"

        calc_ans = {
            "id": "q2",
            "status": "answered",
            "value": "1.5000000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "current_ratio",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        # Matches another ratio of same company within 0.0001 -> other_metric
        r4 = self._grade_one(tmp_path / "d", calc_ans, _resp("answered", value="0.4001"), facts)
        assert r4["detail"] == "other_metric"

        # Matches an amount of same company -> must NOT be other_metric (ratio vs amount)
        r5 = self._grade_one(tmp_path / "e", calc_ans, _resp("answered", value="2"), facts)
        assert r5["detail"] == "other"

        # Matches a ratio of DIFFERENT company -> must NOT be other_metric
        r6 = self._grade_one(tmp_path / "f", calc_ans, _resp("answered", value="0.75"), facts)
        assert r6["detail"] == "other"

    def test_priority_order_sign_scale_percent_over_other_metric(
        self, tmp_path: Path
    ) -> None:
        # 1. sign beats other_metric
        facts_sign = [
            ["sec", "100", "net_income", "-500"],
            ["sec", "100", "cash", "500"],
        ]
        ans_sign = {
            "id": "q1",
            "status": "answered",
            "value": "-500",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "net_income",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        assert (
            self._grade_one(
                tmp_path / "p1", ans_sign, _resp("answered", value="500"), facts_sign
            )["detail"]
            == "sign"
        )

        # 2. scale beats other_metric
        facts_scale = [
            ["sec", "100", "total_assets", "5000000"],
            ["sec", "100", "cash", "5000"],
        ]
        ans_scale = {
            "id": "q2",
            "status": "answered",
            "value": "5000000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        assert (
            self._grade_one(
                tmp_path / "p2", ans_scale, _resp("answered", value="5000"), facts_scale
            )["detail"]
            == "scale"
        )

        # 3. percent beats other_metric
        facts_pct = [
            ["sec", "100", "return_on_assets", "0.0500000000"],
            ["sec", "100", "current_ratio", "5.0000000000"],
        ]
        ans_pct = {
            "id": "q3",
            "status": "answered",
            "value": "0.0500000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "return_on_assets",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        assert (
            self._grade_one(
                tmp_path / "p3", ans_pct, _resp("answered", value="5.0"), facts_pct
            )["detail"]
            == "percent"
        )


# ------------------------------------------------------------------ evidence


class TestEvidence:
    def _eval_evidence(
        self,
        tmp_path: Path,
        answer: dict[str, Any],
        response_text: str,
    ) -> dict[str, Any]:
        root = _make_bench(tmp_path / "repo", [answer], [])
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(resp_path, [{"id": answer["id"], "response": response_text}])
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp_path),
                    "--out",
                    str(out),
                    "--name",
                    "ev",
                ],
                root=root,
            )
            == 0
        )
        return json.loads((out / "graded.jsonl").read_text(encoding="utf-8").strip())

    def test_ratio_requires_both_accounts_and_allows_extra(self, tmp_path: Path) -> None:
        ans = {
            "id": "q1",
            "status": "answered",
            "value": "1.5000000000",
            "company": None,
            "source": "cvm",
            "type": "calculation",
            "reason": None,
            "metric": "current_ratio",
            "date": "2025-12-31",
            "company_ids": ["11"],
        }
        # Both accounts + extra -> True
        r_ok = self._eval_evidence(
            tmp_path / "ok",
            ans,
            _resp(
                "answered",
                value="1.5",
                evidence=[
                    {"source": "cvm-dfp-2025", "account": "1.01", "period": "2025-12-31"},
                    {"source": "cvm-dfp-2025", "account": "2.01", "period": "2025-12-31"},
                    {"source": "cvm-dfp-2025", "account": "1", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_ok["evidence_ok"] is True

        # Only one of two accounts -> False
        r_one = self._eval_evidence(
            tmp_path / "one",
            ans,
            _resp(
                "answered",
                value="1.5",
                evidence=[
                    {"source": "cvm-dfp-2025", "account": "1.01", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_one["evidence_ok"] is False

        # Wrong source label ("cvm" instead of "cvm-dfp-2025") -> False
        r_src = self._eval_evidence(
            tmp_path / "src",
            ans,
            _resp(
                "answered",
                value="1.5",
                evidence=[
                    {"source": "cvm", "account": "1.01", "period": "2025-12-31"},
                    {"source": "cvm", "account": "2.01", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_src["evidence_ok"] is False

        # Wrong case on SEC account/source -> False (must match exact case)
        sec_ans = {
            "id": "q_case",
            "status": "answered",
            "value": "100",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets",
            "date": "2025-12-31",
            "company_ids": ["1"],
        }
        r_case_acct = self._eval_evidence(
            tmp_path / "case_acct",
            sec_ans,
            _resp(
                "answered",
                value="100",
                evidence=[
                    {"source": "sec-fsds-2026q1", "account": "assets", "period": "2025-12-31"}
                ],
            ),
        )
        assert r_case_acct["evidence_ok"] is False

        r_case_src = self._eval_evidence(
            tmp_path / "case_src",
            sec_ans,
            _resp(
                "answered",
                value="100",
                evidence=[
                    {"source": "SEC-FSDS-2026Q1", "account": "Assets", "period": "2025-12-31"}
                ],
            ),
        )
        assert r_case_src["evidence_ok"] is False

        # Wrong answer still evaluates evidence_ok
        r_wrong = self._eval_evidence(
            tmp_path / "wrong",
            ans,
            _resp(
                "answered",
                value="9.9",
                evidence=[
                    {"source": "cvm-dfp-2025", "account": "1.01", "period": "2025-12-31"},
                    {"source": "cvm-dfp-2025", "account": "2.01", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_wrong["outcome"] == "wrong"
        assert r_wrong["evidence_ok"] is True

    def test_asset_growth_requires_current_and_previous_year_end_of_month(
        self, tmp_path: Path
    ) -> None:
        # 2025-02-28 -> previous year end of February is 2024-02-29 (leap year!)
        ans_leap = {
            "id": "q1",
            "status": "answered",
            "value": "0.1000000000",
            "company": None,
            "source": "sec",
            "type": "calculation",
            "reason": None,
            "metric": "asset_growth",
            "date": "2025-02-28",
            "company_ids": ["100"],
        }
        r_ok = self._eval_evidence(
            tmp_path / "ok",
            ans_leap,
            _resp(
                "answered",
                value="0.1",
                evidence=[
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-02-28"},
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2024-02-29"},
                ],
            ),
        )
        assert r_ok["evidence_ok"] is True

        # Using 2024-02-28 instead of 2024-02-29 -> False
        r_bad_day = self._eval_evidence(
            tmp_path / "bad_day",
            ans_leap,
            _resp(
                "answered",
                value="0.1",
                evidence=[
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-02-28"},
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2024-02-28"},
                ],
            ),
        )
        assert r_bad_day["evidence_ok"] is False

        # Missing previous year -> False
        r_missing_prev = self._eval_evidence(
            tmp_path / "no_prev",
            ans_leap,
            _resp(
                "answered",
                value="0.1",
                evidence=[
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-02-28"},
                ],
            ),
        )
        assert r_missing_prev["evidence_ok"] is False

    def test_comparison_and_direct_accounts_mapping(self, tmp_path: Path) -> None:
        # Comparison on return_on_assets (SEC): needs NetIncomeLoss and Assets at date
        comp_ans = {
            "id": "q1",
            "status": "answered",
            "value": None,
            "company": "100",
            "source": "sec",
            "type": "comparison",
            "reason": None,
            "metric": "return_on_assets",
            "date": "2025-12-31",
            "company_ids": ["100", "200", "300", "400", "500"],
        }
        r_comp = self._eval_evidence(
            tmp_path / "comp",
            comp_ans,
            _resp(
                "answered",
                company="100",
                evidence=[
                    {"source": "sec-fsds-2026q1", "account": "NetIncomeLoss", "period": "2025-12-31"},
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_comp["evidence_ok"] is True

        # CVM net_margin: needs 3.11 and 3.01
        nm_ans = {
            "id": "q2",
            "status": "answered",
            "value": "0.2000000000",
            "company": None,
            "source": "cvm",
            "type": "calculation",
            "reason": None,
            "metric": "net_margin",
            "date": "2025-12-31",
            "company_ids": ["11"],
        }
        r_nm = self._eval_evidence(
            tmp_path / "nm",
            nm_ans,
            _resp(
                "answered",
                value="0.2",
                evidence=[
                    {"source": "cvm-dfp-2025", "account": "3.11", "period": "2025-12-31"},
                    {"source": "cvm-dfp-2025", "account": "3.01", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_nm["evidence_ok"] is True

        # SEC total_assets_prev: uses Assets and ans.date (2024-12-31)
        prev_ans = {
            "id": "q3",
            "status": "answered",
            "value": "4000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "total_assets_prev",
            "date": "2024-12-31",
            "company_ids": ["100"],
        }
        r_prev = self._eval_evidence(
            tmp_path / "prev",
            prev_ans,
            _resp(
                "answered",
                value="4000",
                evidence=[
                    {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2024-12-31"},
                ],
            ),
        )
        assert r_prev["evidence_ok"] is True


# ------------------------------------------------------------------ safety, errors & exam log


class TestSafetyAndExamLog:
    def test_exam_without_confirm_refuses_and_writes_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        exam_ans = [
            {
                "id": "v1-exam-001",
                "status": "answered",
                "value": "100",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "total_assets",
                "date": "2025-12-31",
                "company_ids": ["1"],
            }
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "v1-exam-001", "response": _resp("answered", value="100")}])
        out = tmp_path / "out"

        code = grade.main(
            [
                "score",
                "--split",
                "exam",
                "--responses",
                str(resp),
                "--out",
                str(out),
                "--name",
                "run1",
            ],
            root=root,
        )
        err = capsys.readouterr().err

        assert code == 1
        assert err != ""
        assert not out.exists()
        assert not (root / "results").exists()

    @pytest.mark.parametrize("abbrev", ["--confirm", "--c"])
    def test_exam_rejects_abbreviated_confirm_flags(
        self, tmp_path: Path, abbrev: str
    ) -> None:
        """Bug 2: --confirm and --c must not be accepted as --confirm-exam."""
        exam_ans = [
            {
                "id": "v1-exam-001",
                "status": "answered",
                "value": "100",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "total_assets",
                "date": "2025-12-31",
                "company_ids": ["1"],
            }
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "v1-exam-001", "response": _resp("answered", value="100")}])
        out = tmp_path / "out"

        with pytest.raises(SystemExit) as exc_info:
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "run1",
                    abbrev,
                ],
                root=root,
            )
        assert exc_info.value.code != 0
        assert not out.exists()
        assert not (root / "results").exists()

    def test_exam_log_uses_utc_timezone_regardless_of_host_tz(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Point 6: exam_runs.jsonl must record UTC, not naive local time."""
        class _FakeDatetime(dt.datetime):
            @classmethod
            def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:
                if tz is None:
                    # Simulate a non-UTC local clock so naive now() fails even on UTC hosts
                    return cls(2026, 6, 15, 7, 30, 0)
                return cls(2026, 6, 15, 12, 30, 0, tzinfo=dt.timezone.utc).astimezone(tz)

        monkeypatch.setattr(grade.dt, "datetime", _FakeDatetime)

        exam_ans = [
            {
                "id": "v1-exam-001",
                "status": "no_answer",
                "value": None,
                "company": None,
                "source": "sec",
                "type": "no_answer",
                "reason": "missing_year",
                "metric": "total_assets",
                "date": "2022-12-31",
                "company_ids": ["1"],
            }
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "v1-exam-001", "response": _resp("no_answer")}])

        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp),
                    "--out",
                    str(tmp_path / "out"),
                    "--name",
                    "tz-check",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 0
        )
        entry = json.loads(
            (root / "results" / "exam_runs.jsonl").read_text(encoding="utf-8").strip()
        )
        assert entry["utc"] == "2026-06-15T12:30:00Z"

    def test_exam_log_is_written_before_out_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Spec: with --confirm-exam, first append to exam_runs.jsonl, then write DIR."""
        exam_ans = [
            {
                "id": "v1-exam-001",
                "status": "no_answer",
                "value": None,
                "company": None,
                "source": "sec",
                "type": "no_answer",
                "reason": "missing_year",
                "metric": "total_assets",
                "date": "2022-12-31",
                "company_ids": ["1"],
            }
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "v1-exam-001", "response": _resp("no_answer")}])

        log_path = root / "results" / "exam_runs.jsonl"
        orig_write_out = grade._write_score_outputs
        log_existed_before_write_out: list[bool] = []

        def _spy_write_out(out_dir: Path, graded: Any, summary: Any) -> None:
            log_existed_before_write_out.append(log_path.is_file())
            orig_write_out(out_dir, graded, summary)

        monkeypatch.setattr(grade, "_write_score_outputs", _spy_write_out)
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp),
                    "--out",
                    str(tmp_path / "out"),
                    "--name",
                    "order-log",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 0
        )
        assert log_existed_before_write_out == [True]

    def test_exam_with_confirm_appends_two_runs_without_rewriting(
        self, tmp_path: Path
    ) -> None:
        exam_ans = [
            {
                "id": "v1-exam-001",
                "status": "answered",
                "value": "100",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "total_assets",
                "date": "2025-12-31",
                "company_ids": ["1"],
            },
            {
                "id": "v1-exam-002",
                "status": "no_answer",
                "value": None,
                "company": None,
                "source": "cvm",
                "type": "no_answer",
                "reason": "missing_year",
                "metric": "total_assets",
                "date": "2022-12-31",
                "company_ids": ["2"],
            },
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)
        resp1 = tmp_path / "r1.jsonl"
        _write_jsonl(
            resp1,
            [
                {"id": "v1-exam-001", "response": _resp("answered", value="100")},
                {"id": "v1-exam-002", "response": _resp("no_answer")},
            ],
        )
        resp2 = tmp_path / "r2.jsonl"
        _write_jsonl(
            resp2,
            [
                {"id": "v1-exam-001", "response": _resp("answered", value="999")},
                {"id": "v1-exam-002", "response": _resp("no_answer")},
            ],
        )

        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp1),
                    "--out",
                    str(tmp_path / "out1"),
                    "--name",
                    "agent-1",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 0
        )
        log_path = root / "results" / "exam_runs.jsonl"
        first_line_raw = log_path.read_text(encoding="utf-8")

        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp2),
                    "--out",
                    str(tmp_path / "out2"),
                    "--name",
                    "agent-2",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 0
        )

        full_text = log_path.read_text(encoding="utf-8")
        assert full_text.startswith(first_line_raw)
        lines = [json.loads(line) for line in full_text.splitlines()]
        assert len(lines) == 2

        expected_keys = [
            "utc",
            "name",
            "benchmark",
            "responses_sha256",
            "answers_sha256",
            "grader_sha256",
            "hits",
            "total",
        ]
        assert list(lines[0].keys()) == expected_keys
        assert list(lines[1].keys()) == expected_keys
        assert lines[0]["benchmark"] == "v1"
        assert lines[1]["benchmark"] == "v1"
        assert lines[0]["name"] == "agent-1"
        assert lines[0]["hits"] == 2
        assert lines[0]["total"] == 2
        assert lines[0]["responses_sha256"] == _sha256_file(resp1)
        assert lines[0]["answers_sha256"] == _sha256_file(
            root / "benchmark" / "v1" / "exam" / "answers.jsonl"
        )
        assert lines[0]["grader_sha256"] == _sha256_file(Path(grade.__file__).resolve())
        assert lines[1]["name"] == "agent-2"
        assert lines[1]["hits"] == 1
        assert lines[1]["total"] == 2
        assert lines[1]["responses_sha256"] == _sha256_file(resp2)

    def test_error_conditions_stop_with_code_1_and_write_nothing(
        self, tmp_path: Path
    ) -> None:
        exam_ans = [
            {
                "id": "v1-exam-001",
                "status": "no_answer",
                "value": None,
                "company": None,
                "source": "sec",
                "type": "no_answer",
                "reason": "missing_year",
                "metric": "total_assets",
                "date": "2022-12-31",
                "company_ids": ["1"],
            }
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)

        # 1. Duplicate id
        dup = tmp_path / "dup.jsonl"
        _write_jsonl(
            dup,
            [
                {"id": "v1-dev-001", "response": _resp("no_answer")},
                {"id": "v1-dev-001", "response": _resp("no_answer")},
            ],
        )
        out1 = tmp_path / "out_dup"
        assert (
            grade.main(
                ["score", "--split", "dev", "--responses", str(dup), "--out", str(out1), "--name", "x"],
                root=root,
            )
            == 1
        )
        assert not out1.exists()

        # 2. Unknown id
        unk = tmp_path / "unk.jsonl"
        _write_jsonl(unk, [{"id": "v1-dev-999", "response": _resp("no_answer")}])
        out2 = tmp_path / "out_unk"
        assert (
            grade.main(
                ["score", "--split", "dev", "--responses", str(unk), "--out", str(out2), "--name", "x"],
                root=root,
            )
            == 1
        )
        assert not out2.exists()

        # 3. ID from other split (exam ID passed to dev)
        other_split = tmp_path / "other_split.jsonl"
        _write_jsonl(other_split, [{"id": "v1-exam-001", "response": _resp("no_answer")}])
        out3 = tmp_path / "out_other"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(other_split),
                    "--out",
                    str(out3),
                    "--name",
                    "x",
                ],
                root=root,
            )
            == 1
        )
        assert not out3.exists()

        # 4. Extra key or non-string response in responses JSONL
        bad_row = tmp_path / "bad_row.jsonl"
        _write_jsonl(
            bad_row,
            [{"id": "v1-dev-001", "response": {"status": "no_answer"}}],
        )
        out4 = tmp_path / "out_bad_row"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(bad_row),
                    "--out",
                    str(out4),
                    "--name",
                    "x",
                ],
                root=root,
            )
            == 1
        )
        assert not out4.exists()

        # 5. Output DIR already exists
        existing_out = tmp_path / "existing"
        existing_out.mkdir()
        valid_resp = tmp_path / "valid.jsonl"
        _write_jsonl(valid_resp, [])
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(valid_resp),
                    "--out",
                    str(existing_out),
                    "--name",
                    "x",
                ],
                root=root,
            )
            == 1
        )

        # 6. SHA-256 mismatch on answers.jsonl (still valid JSONL!)
        ans_path = root / "benchmark" / "v1" / "dev" / "answers.jsonl"
        orig_ans_text = ans_path.read_text(encoding="utf-8")
        assert '"5000000"' in orig_ans_text
        ans_path.write_text(
            orig_ans_text.replace('"5000000"', '"5000001"', 1),
            encoding="utf-8",
            newline="\n",
        )
        out6 = tmp_path / "out_sha"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(valid_resp),
                    "--out",
                    str(out6),
                    "--name",
                    "x",
                ],
                root=root,
            )
            == 1
        )
        assert not out6.exists()
        # Restore answers.jsonl for next check
        ans_path.write_text(orig_ans_text, encoding="utf-8", newline="\n")

        # 7. Extra key and duplicate key in responses JSONL
        extra_key = tmp_path / "extra_key.jsonl"
        extra_key.write_text(
            json.dumps({"id": "v1-dev-001", "response": _resp("no_answer"), "extra": 1}) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        out7 = tmp_path / "out_extra_key"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(extra_key),
                    "--out",
                    str(out7),
                    "--name",
                    "x",
                ],
                root=root,
            )
            == 1
        )
        assert not out7.exists()

        dup_key = tmp_path / "dup_key.jsonl"
        dup_key.write_text(
            '{"id": "v1-dev-001", "id": "v1-dev-001", "response": "{\\"status\\":\\"no_answer\\",\\"value\\":null,\\"company\\":null,\\"evidence\\":[]}"}\n',
            encoding="utf-8",
            newline="\n",
        )
        out8 = tmp_path / "out_dup_key"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(dup_key),
                    "--out",
                    str(out8),
                    "--name",
                    "x",
                ],
                root=root,
            )
            == 1
        )
        assert not out8.exists()

        # 8. Exam with --confirm-exam and existing --out does not touch exam_runs.jsonl
        existing_exam_out = tmp_path / "existing_exam_out"
        existing_exam_out.mkdir()
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(valid_resp),
                    "--out",
                    str(existing_exam_out),
                    "--name",
                    "x",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 1
        )
        assert not (root / "results" / "exam_runs.jsonl").exists()


# ------------------------------------------------------------------ statistics & compare


class TestWilsonAndMcNemar:
    def test_wilson_160_of_200_and_edges(self) -> None:
        low, high = grade.wilson_ci95(160, 200)
        assert round(low, 3) == 0.739
        assert round(high, 3) == 0.850
        # Point 7: exact z = 1.959963984540054 distinguishes from z = 1.96
        assert low == pytest.approx(0.7391448134346212, abs=1e-9)
        assert high == pytest.approx(0.8495479907390189, abs=1e-9)

        low0, high0 = grade.wilson_ci95(0, 10)
        assert low0 == 0.0
        assert 0.0 < high0 < 1.0

        low1, high1 = grade.wilson_ci95(10, 10)
        assert 0.0 < low1 < 1.0
        assert high1 == 1.0

    def test_mcnemar_exact_values(self) -> None:
        assert round(grade.mcnemar_p(15, 5), 4) == 0.0414
        assert grade.mcnemar_p(15, 5) == pytest.approx(43400 / (1 << 20), abs=1e-12)
        assert round(grade.mcnemar_p(5, 15), 4) == 0.0414
        assert round(grade.mcnemar_p(14, 6), 4) == 0.1153
        assert grade.mcnemar_p(14, 6) == pytest.approx(120920 / (1 << 20), abs=1e-12)
        assert round(grade.mcnemar_p(6, 14), 4) == 0.1153
        assert grade.mcnemar_p(0, 0) == 1.0
        assert grade.mcnemar_p(10, 10) == 1.0

    def _write_graded_dir(
        self,
        directory: Path,
        name: str,
        split: str,
        outcomes: list[tuple[str, str]],
    ) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        _write_jsonl(
            directory / "graded.jsonl",
            [
                {"id": qid, "outcome": out, "detail": None, "evidence_ok": None}
                for qid, out in outcomes
            ],
        )
        hits = sum(1 for _, out in outcomes if out == "correct")
        total = len(outcomes)
        (directory / "summary.json").write_text(
            json.dumps({"name": name, "split": split, "hits": hits, "total": total}) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return directory

    def test_compare_a_better_b_better_and_no_difference(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # 15 only_a, 5 only_b -> p = 0.0414 -> Alpha is better (p < 0.05)
        ids = [f"q{i:02d}" for i in range(25)]
        out_a = [(qid, "correct" if i < 20 else "wrong") for i, qid in enumerate(ids)]
        out_b = [(qid, "correct" if i < 5 or i >= 20 else "wrong") for i, qid in enumerate(ids)]
        dir_a = self._write_graded_dir(tmp_path / "a", "Alpha", "dev", out_a)
        dir_b = self._write_graded_dir(tmp_path / "b", "Beta", "dev", out_b)

        code = grade.main(["compare", str(dir_a), str(dir_b)])
        text = capsys.readouterr().out
        assert code == 0
        assert "Alpha is better (p < 0.05)" in text
        assert "15" in text and "5" in text and "0.0414" in text

        # Reversed -> Alpha (as dir_b) is still better, with only_a=5 and only_b=15
        code_rev = grade.main(["compare", str(dir_b), str(dir_a)])
        text_rev = capsys.readouterr().out
        assert code_rev == 0
        assert "Alpha is better (p < 0.05)" in text_rev
        assert "only_a: 5" in text_rev
        assert "only_b: 15" in text_rev

        # 14 vs 6 -> p = 0.1153 -> No difference can be claimed
        out_a2 = [(qid, "correct" if i < 19 else "wrong") for i, qid in enumerate(ids)]
        out_b2 = [(qid, "correct" if i < 5 or i >= 19 else "wrong") for i, qid in enumerate(ids)]
        dir_a2 = self._write_graded_dir(tmp_path / "a2", "Alpha", "dev", out_a2)
        dir_b2 = self._write_graded_dir(tmp_path / "b2", "Beta", "dev", out_b2)
        code_nd = grade.main(["compare", str(dir_a2), str(dir_b2)])
        text_nd = capsys.readouterr().out
        assert code_nd == 0
        assert "No difference can be claimed" in text_nd
        assert "0.1153" in text_nd

        # Identical -> p = 1.0 -> No difference can be claimed
        code_same = grade.main(["compare", str(dir_a), str(dir_a)])
        text_same = capsys.readouterr().out
        assert code_same == 0
        assert "No difference can be claimed" in text_same

    def test_compare_rejects_different_split_or_different_ids(
        self, tmp_path: Path
    ) -> None:
        dir_dev = self._write_graded_dir(tmp_path / "d1", "A", "dev", [("q1", "correct")])
        dir_exam = self._write_graded_dir(tmp_path / "d2", "B", "exam", [("q1", "correct")])
        dir_ids = self._write_graded_dir(tmp_path / "d3", "C", "dev", [("q2", "correct")])

        assert grade.main(["compare", str(dir_dev), str(dir_exam)]) == 1
        assert grade.main(["compare", str(dir_dev), str(dir_ids)]) == 1

    def test_compare_matches_by_id_regardless_of_row_order_and_boundary_0_0625(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # 5 only_a, 0 only_b -> p = 2/32 = 0.0625 >= 0.05 -> No difference
        out_a = [(f"q{i}", "correct") for i in range(5)]
        out_b = [(f"q{i}", "wrong") for i in reversed(range(5))]
        dir_a = self._write_graded_dir(tmp_path / "ord_a", "SysA", "dev", out_a)
        dir_b = self._write_graded_dir(tmp_path / "ord_b", "SysB", "dev", out_b)

        assert grade.main(["compare", str(dir_a), str(dir_b)]) == 0
        out = capsys.readouterr().out
        assert "only_a: 5" in out
        assert "only_b: 0" in out
        assert "0.0625" in out
        assert "No difference can be claimed" in out

        # Mixed outcomes in reversed order: identical by ID -> only_a=0, only_b=0 (not positional!)
        mix_a = [("q0", "correct"), ("q1", "wrong"), ("q2", "correct"), ("q3", "wrong")]
        mix_b = list(reversed(mix_a))
        dir_ma = self._write_graded_dir(tmp_path / "mix_a", "MixA", "dev", mix_a)
        dir_mb = self._write_graded_dir(tmp_path / "mix_b", "MixB", "dev", mix_b)

        assert grade.main(["compare", str(dir_ma), str(dir_mb)]) == 0
        out_mix = capsys.readouterr().out
        assert "only_a: 0" in out_mix
        assert "only_b: 0" in out_mix
        assert "p: 1.0000" in out_mix
        assert "No difference can be claimed" in out_mix

    def test_compare_counts_every_kind_of_miss_as_discordant(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Arrange: Beta misses 5 questions, one per kind of miss; Alpha misses 4 others
        misses = ["wrong", "bad_format", "missing", "gave_up", "invented"]
        only_a = [(f"a{i}", "correct", miss) for i, miss in enumerate(misses)]
        only_b = [(f"b{i}", miss, "correct") for i, miss in enumerate(misses[1:])]
        both_miss = [("c0", "gave_up", "invented")]
        rows = [*only_a, *only_b, *both_miss]
        dir_a = self._write_graded_dir(
            tmp_path / "kinds_a", "Alpha", "dev", [(qid, a) for qid, a, _ in rows]
        )
        dir_b = self._write_graded_dir(
            tmp_path / "kinds_b", "Beta", "dev", [(qid, b) for qid, _, b in rows]
        )

        # Act
        code = grade.main(["compare", str(dir_a), str(dir_b)])
        text = capsys.readouterr().out

        # Assert
        assert code == 0
        assert "only_a: 5" in text
        assert "only_b: 4" in text


class TestOrderDetailsAndAllAccounts:
    def test_graded_jsonl_preserves_non_alphabetical_answers_order_and_counts_details(
        self, tmp_path: Path
    ) -> None:
        answers = [
            {
                "id": "v1-dev-010",
                "status": "answered",
                "value": "-1000",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "net_income",
                "date": "2025-12-31",
                "company_ids": ["1"],
            },
            {
                "id": "v1-dev-002",
                "status": "answered",
                "value": "5000000",
                "company": None,
                "source": "sec",
                "type": "direct",
                "reason": None,
                "metric": "total_assets",
                "date": "2025-12-31",
                "company_ids": ["2"],
            },
            {
                "id": "v1-dev-005",
                "status": "answered",
                "value": "0.1000000000",
                "company": None,
                "source": "cvm",
                "type": "calculation",
                "reason": None,
                "metric": "equity_ratio",
                "date": "2025-12-31",
                "company_ids": ["3"],
            },
        ]
        root = _make_bench(tmp_path / "repo", answers, [])
        resp = tmp_path / "resp.jsonl"
        _write_jsonl(
            resp,
            [
                # wrong sign + valid evidence
                {
                    "id": "v1-dev-010",
                    "response": _resp(
                        "answered",
                        value="1000",
                        evidence=[
                            {
                                "source": "sec-fsds-2026q1",
                                "account": "NetIncomeLoss",
                                "period": "2025-12-31",
                            }
                        ],
                    ),
                },
                # wrong scale + missing evidence
                {
                    "id": "v1-dev-002",
                    "response": _resp("answered", value="5000", evidence=[]),
                },
                # wrong percent + valid evidence
                {
                    "id": "v1-dev-005",
                    "response": _resp(
                        "answered",
                        value="10.0",
                        evidence=[
                            {"source": "cvm-dfp-2025", "account": "2.03", "period": "2025-12-31"},
                            {"source": "cvm-dfp-2025", "account": "1", "period": "2025-12-31"},
                        ],
                    ),
                },
            ],
        )
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "order-test",
                ],
                root=root,
            )
            == 0
        )
        graded_rows = [
            json.loads(line)
            for line in (out / "graded.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert [r["id"] for r in graded_rows] == ["v1-dev-010", "v1-dev-002", "v1-dev-005"]
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        assert summary["details"]["sign"] == 1
        assert summary["details"]["scale"] == 1
        assert summary["details"]["percent"] == 1
        assert summary["details"]["other"] == 0
        assert sum(summary["details"].values()) == summary["outcomes"]["wrong"] == 3
        assert summary["evidence"] == {"ok": 2, "total": 3}

    @pytest.mark.parametrize(
        "source,metric,date_iso,expected_tuples",
        [
            ("sec", "total_assets", "2025-12-31", {("sec-fsds-2026q1", "Assets", "2025-12-31")}),
            ("sec", "total_assets_prev", "2024-12-31", {("sec-fsds-2026q1", "Assets", "2024-12-31")}),
            ("sec", "current_assets", "2025-12-31", {("sec-fsds-2026q1", "AssetsCurrent", "2025-12-31")}),
            ("sec", "current_liabilities", "2025-12-31", {("sec-fsds-2026q1", "LiabilitiesCurrent", "2025-12-31")}),
            ("sec", "equity", "2025-12-31", {("sec-fsds-2026q1", "StockholdersEquity", "2025-12-31")}),
            ("sec", "cash", "2025-12-31", {("sec-fsds-2026q1", "CashAndCashEquivalentsAtCarryingValue", "2025-12-31")}),
            ("sec", "net_income", "2025-12-31", {("sec-fsds-2026q1", "NetIncomeLoss", "2025-12-31")}),
            ("sec", "operating_cash_flow", "2025-12-31", {("sec-fsds-2026q1", "NetCashProvidedByUsedInOperatingActivities", "2025-12-31")}),
            ("cvm", "total_assets", "2025-12-31", {("cvm-dfp-2025", "1", "2025-12-31")}),
            ("cvm", "total_assets_prev", "2024-12-31", {("cvm-dfp-2025", "1", "2024-12-31")}),
            ("cvm", "current_assets", "2025-12-31", {("cvm-dfp-2025", "1.01", "2025-12-31")}),
            ("cvm", "current_liabilities", "2025-12-31", {("cvm-dfp-2025", "2.01", "2025-12-31")}),
            ("cvm", "equity", "2025-12-31", {("cvm-dfp-2025", "2.03", "2025-12-31")}),
            ("cvm", "cash", "2025-12-31", {("cvm-dfp-2025", "1.01.01", "2025-12-31")}),
            ("cvm", "net_income", "2025-12-31", {("cvm-dfp-2025", "3.11", "2025-12-31")}),
            ("cvm", "operating_cash_flow", "2025-12-31", {("cvm-dfp-2025", "6.01", "2025-12-31")}),
            ("cvm", "revenue", "2025-12-31", {("cvm-dfp-2025", "3.01", "2025-12-31")}),
            (
                "sec",
                "equity_ratio",
                "2025-12-31",
                {
                    ("sec-fsds-2026q1", "StockholdersEquity", "2025-12-31"),
                    ("sec-fsds-2026q1", "Assets", "2025-12-31"),
                },
            ),
            (
                "cvm",
                "asset_growth",
                "2024-02-29",
                {
                    ("cvm-dfp-2025", "1", "2024-02-29"),
                    ("cvm-dfp-2025", "1", "2023-02-28"),
                },
            ),
        ],
    )
    def test_all_adr0008_f1_and_f2_evidence_accounts(
        self,
        source: str,
        metric: str,
        date_iso: str,
        expected_tuples: set[tuple[str, str, str]],
    ) -> None:
        ans = grade.AnswerRecord(
            qid="q",
            status="answered",
            value=None,
            company=None,
            source=source,
            qtype="direct",
            metric=metric,
            date=date_iso,
            company_ids=("1",),
        )
        assert grade.required_evidence(ans) == frozenset(expected_tuples)


# ------------------------------------------------------------------ real dev smoke test


def test_score_real_dev_split_smoke(tmp_path: Path) -> None:
    """Smoke test against the real benchmark/v1/dev split (read-only)."""
    resp = tmp_path / "empty_responses.jsonl"
    resp.write_text("", encoding="utf-8", newline="\n")
    out = tmp_path / "dev_out"

    code = grade.main(
        [
            "score",
            "--split",
            "dev",
            "--responses",
            str(resp),
            "--out",
            str(out),
            "--name",
            "smoke-empty",
        ],
        root=REPO,
    )
    assert code == 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["total"] == 40
    assert summary["hits"] == 0
    assert summary["outcomes"]["missing"] == 40
    assert len(summary["by_type"]) == 4
    assert len(summary["by_source"]) == 2
    assert len(summary["by_type_and_source"]) == 8


# ------------------------------------------------------------------ mutation-closing tests


class TestDataclassesAndHelpers:
    def test_dataclasses_are_frozen(self) -> None:
        parsed = grade.ParsedResponse("no_answer", None, None, ())
        answer = grade.AnswerRecord(
            qid="q1",
            status="no_answer",
            value=None,
            company=None,
            source="sec",
            qtype="no_answer",
            metric="total_assets",
            date="2025-12-31",
            company_ids=("1",),
        )
        graded = grade.GradedRecord("q1", "correct", None, None)
        compared = grade.CompareResult("A", "B", "dev", 1, 1, 0, 1, 0, 1.0, "No difference can be claimed")
        meta_hashes = grade.MetaHashes("a", "b", "c", "d")
        bench_files = grade.BenchmarkFiles(Path("a"), "h", Path("f"))

        with pytest.raises(FrozenInstanceError):
            parsed.status = "answered"  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            answer.qid = "q2"  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            graded.outcome = "wrong"  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            compared.total = 2  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            meta_hashes.answers = "x"  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            bench_files.answers_sha256 = "x"  # type: ignore[misc]

    @pytest.mark.parametrize(
        "raw",
        [
            '{"status":"no_answer","value":NaN,"company":null,"evidence":[]}',
            '{"status":"no_answer","value":Infinity,"company":null,"evidence":[]}',
            '{"status":"no_answer","value":-Infinity,"company":null,"evidence":[]}',
            _resp(
                status="no_answer",
                value=None,
                company=None,
                evidence=[{"source": "s", "account": "a", "period": 2025}],
            ),
        ],
    )
    def test_parse_response_rejects_json_constants_and_non_string_period(self, raw: str) -> None:
        assert grade.parse_response(raw) is None

    def test_parse_response_rejects_non_string_input(self) -> None:
        assert grade.parse_response(123) is None  # type: ignore[arg-type]
        assert grade.parse_response(None) is None  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_text", ["not-a-number", "", "NaN", "Infinity", "-Infinity"])
    def test_parse_decimal_rejects_invalid_and_non_finite(self, bad_text: str) -> None:
        with pytest.raises(grade.GradeError):
            grade._parse_decimal(bad_text, "test-ctx")

    def test_values_match_extreme_precision_and_unsupported_qtype(self) -> None:
        # Negative large adjusted exponent requires abs(adjusted()) for exact tolerance
        assert grade._values_match(
            "calculation",
            Decimal("0.0001" + "0" * 55 + "1"),
            Decimal("1e-60"),
        )
        # Positive adjusted exponent beyond 21 digits requires max() not min()
        assert grade._values_match(
            "calculation",
            Decimal("1" + "0" * 25 + ".0001"),
            Decimal("1e25"),
        )
        # >50 significant digits with adj=0 requires digits + 20, not digits - 20
        assert grade._values_match(
            "calculation",
            Decimal("1.0001" + "0" * 51 + "1"),
            Decimal("1." + "0" * 55 + "1"),
        )
        # adj=60 with 1 digit requires adj + 20, not adj - 20
        assert grade._values_match(
            "calculation",
            Decimal("1" + "0" * 60 + ".0001"),
            Decimal("1e60"),
        )
        # Exponent above 999_999 requires max_exp = max(999_999, adj + 20)
        huge_exp = Decimal("1e1000005")
        assert grade._values_match("calculation", huge_exp, huge_exp)

        with pytest.raises(grade.GradeError):
            grade._values_match("comparison", Decimal("1"), Decimal("1"))

    def test_is_other_metric_match_requires_single_company_id(self) -> None:
        ans = grade.AnswerRecord(
            qid="q1",
            status="answered",
            value=Decimal("100"),
            company=None,
            source="sec",
            qtype="direct",
            metric="total_assets",
            date="2025-12-31",
            company_ids=("1", "2"),
        )
        with pytest.raises(grade.GradeError):
            grade._is_other_metric_match(ans, Decimal("200"), {})

    def test_required_evidence_rejects_unsupported_source_metric_pairs(self) -> None:
        sec_net_margin = grade.AnswerRecord(
            qid="q1",
            status="answered",
            value=Decimal("0.1"),
            company=None,
            source="sec",
            qtype="calculation",
            metric="net_margin",
            date="2025-12-31",
            company_ids=("1",),
        )
        with pytest.raises(grade.GradeError):
            grade.required_evidence(sec_net_margin)

        sec_revenue = grade.AnswerRecord(
            qid="q2",
            status="answered",
            value=Decimal("100"),
            company=None,
            source="sec",
            qtype="direct",
            metric="revenue",
            date="2025-12-31",
            company_ids=("1",),
        )
        with pytest.raises(grade.GradeError):
            grade.required_evidence(sec_revenue)


class TestAdditionalGradingDetailsAndSummary:
    def _grade_single(
        self,
        tmp_path: Path,
        answer: dict[str, Any],
        response_text: str,
        facts: list[list[str]] | None = None,
    ) -> dict[str, Any]:
        root = _make_bench(tmp_path / "repo", [answer], facts or [])
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(resp_path, [{"id": answer["id"], "response": response_text}])
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp_path),
                    "--out",
                    str(out),
                    "--name",
                    "single",
                ],
                root=root,
            )
            == 0
        )
        return json.loads((out / "graded.jsonl").read_text(encoding="utf-8").strip())

    def test_cash_and_revenue_direct_and_other_metric_classification(self, tmp_path: Path) -> None:
        facts = [
            ["sec", "100", "cash", "1000"],
            ["sec", "100", "total_assets", "5000"],
            ["cvm", "11", "revenue", "2000"],
            ["cvm", "11", "total_assets", "8000"],
        ]
        cash_ans = {
            "id": "q-cash",
            "status": "answered",
            "value": "1000",
            "company": None,
            "source": "sec",
            "type": "direct",
            "reason": None,
            "metric": "cash",
            "date": "2025-12-31",
            "company_ids": ["100"],
        }
        r_cash_ok = self._grade_single(tmp_path / "c_ok", cash_ans, _resp("answered", value="1000"), facts)
        assert r_cash_ok["outcome"] == "correct"

        r_cash_other = self._grade_single(tmp_path / "c_oth", cash_ans, _resp("answered", value="5000"), facts)
        assert r_cash_other["outcome"] == "wrong"
        assert r_cash_other["detail"] == "other_metric"

        rev_ans = {
            "id": "q-rev",
            "status": "answered",
            "value": "2000",
            "company": None,
            "source": "cvm",
            "type": "direct",
            "reason": None,
            "metric": "revenue",
            "date": "2025-12-31",
            "company_ids": ["11"],
        }
        r_rev_ok = self._grade_single(tmp_path / "r_ok", rev_ans, _resp("answered", value="2000"), facts)
        assert r_rev_ok["outcome"] == "correct"

        r_rev_other = self._grade_single(tmp_path / "r_oth", rev_ans, _resp("answered", value="8000"), facts)
        assert r_rev_other["outcome"] == "wrong"
        assert r_rev_other["detail"] == "other_metric"

    def test_percent_lower_boundary_exact_and_below(self, tmp_path: Path) -> None:
        calc_ans = {
            "id": "q-pct",
            "status": "answered",
            "value": "0.1234000000",
            "company": None,
            "source": "cvm",
            "type": "calculation",
            "reason": None,
            "metric": "net_margin",
            "date": "2025-12-31",
            "company_ids": ["11"],
        }
        r_low = self._grade_single(tmp_path / "low", calc_ans, _resp("answered", value="12.33"))
        assert r_low["detail"] == "percent"

        r_below = self._grade_single(tmp_path / "below", calc_ans, _resp("answered", value="12.3299"))
        assert r_below["detail"] == "other"

    def test_summary_group_accuracy_ci95_single_counts_and_stdout_report(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _make_bench(tmp_path / "repo", _sample_answers(), _sample_facts())
        responses = tmp_path / "responses.jsonl"
        _write_jsonl(
            responses,
            [
                {"id": "v1-dev-001", "response": _resp("answered", value="5000000")},
                {"id": "v1-dev-002", "response": _resp("no_answer")},
                {"id": "v1-dev-003", "response": "bad"},
                {"id": "v1-dev-004", "response": _resp("answered", value="1")},
                {"id": "v1-dev-006", "response": _resp("no_answer")},
            ],
        )
        out_dir = tmp_path / "nested" / "sub" / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(responses),
                    "--out",
                    str(out_dir),
                    "--name",
                    "report-sys",
                ],
                root=root,
            )
            == 0
        )
        stdout = capsys.readouterr().out
        summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

        # Fractional group accuracy and ordered Wilson CI [low, high]
        sec_block = summary["by_source"]["sec"]
        assert sec_block["accuracy"] == pytest.approx(2 / 3)
        expected_lo, expected_hi = grade.wilson_ci95(2, 3)
        assert sec_block["ci95"] == [pytest.approx(expected_lo), pytest.approx(expected_hi)]
        assert sec_block["ci95"][0] < sec_block["ci95"][1]

        # Report lines printed to stdout
        assert "Graded report-sys (dev)" in stdout
        assert "Accuracy: 2/6 (33.33%, 95% Wilson CI [" in stdout
        assert "Outcomes: {" in stdout
        assert "Wrong details: {" in stdout
        assert "Invented rate: 50.00% | Gave-up rate: 25.00%" in stdout
        assert "Evidence: 0/1" in stdout
        assert "  By type:\n" in stdout
        assert "  By source:\n" in stdout
        assert stdout.index("By type:") < stdout.index("By source:")
        assert f"    sec: 2/3 (66.67%, CI [{expected_lo:.3f}, {expected_hi:.3f}])" in stdout
        assert f"  Output: {out_dir}" in stdout

    def test_single_answered_and_no_answer_rates_and_na_formatting(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # 1 answered + 1 no_answer -> both rates must be numeric (not None)
        pair_answers = [_sample_answers()[0], _sample_answers()[3]]
        root1 = _make_bench(tmp_path / "r1", pair_answers, [])
        resp1 = tmp_path / "resp1.jsonl"
        _write_jsonl(
            resp1,
            [
                {"id": "v1-dev-001", "response": _resp("no_answer")},
                {"id": "v1-dev-004", "response": _resp("answered", value="1")},
            ],
        )
        out1 = tmp_path / "out1"
        assert (
            grade.main(
                ["score", "--split", "dev", "--responses", str(resp1), "--out", str(out1), "--name", "pair"],
                root=root1,
            )
            == 0
        )
        capsys.readouterr()
        s1 = json.loads((out1 / "summary.json").read_text(encoding="utf-8"))
        assert s1["invented_rate"] == 1.0
        assert s1["gave_up_rate"] == 1.0

        # Only answered (0 no_answer) -> invented_rate is None and prints "n/a"
        root2 = _make_bench(tmp_path / "r2", [_sample_answers()[0]], [])
        resp2 = tmp_path / "resp2.jsonl"
        _write_jsonl(resp2, [{"id": "v1-dev-001", "response": _resp("answered", value="5000000")}])
        out2 = tmp_path / "out2"
        assert (
            grade.main(
                ["score", "--split", "dev", "--responses", str(resp2), "--out", str(out2), "--name", "only-ans"],
                root=root2,
            )
            == 0
        )
        stdout2 = capsys.readouterr().out
        s2 = json.loads((out2 / "summary.json").read_text(encoding="utf-8"))
        assert s2["invented_rate"] is None
        assert s2["gave_up_rate"] == 0.0
        assert "Invented rate: n/a | Gave-up rate: 0.00%" in stdout2

        # Only no_answer (0 answered) -> gave_up_rate is None and prints "n/a"
        root3 = _make_bench(tmp_path / "r3", [_sample_answers()[3]], [])
        resp3 = tmp_path / "resp3.jsonl"
        _write_jsonl(resp3, [{"id": "v1-dev-004", "response": _resp("no_answer")}])
        out3 = tmp_path / "out3"
        assert (
            grade.main(
                ["score", "--split", "dev", "--responses", str(resp3), "--out", str(out3), "--name", "only-na"],
                root=root3,
            )
            == 0
        )
        stdout3 = capsys.readouterr().out
        s3 = json.loads((out3 / "summary.json").read_text(encoding="utf-8"))
        assert s3["invented_rate"] == 0.0
        assert s3["gave_up_rate"] is None
        assert "Invented rate: 0.00% | Gave-up rate: n/a" in stdout3

    def test_utf8_non_ascii_written_unescaped_in_graded_summary_and_exam_log(
        self, tmp_path: Path
    ) -> None:
        exam_ans = [
            {
                "id": "v1-exam-é",
                "status": "no_answer",
                "value": None,
                "company": None,
                "source": "sec",
                "type": "no_answer",
                "reason": "missing_year",
                "metric": "total_assets",
                "date": "2022-12-31",
                "company_ids": ["1"],
            }
        ]
        root = _make_bench(tmp_path / "repo", _sample_answers(), [], exam_answers=exam_ans)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "v1-exam-é", "response": _resp("no_answer")}])
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "evaluación",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 0
        )
        assert "v1-exam-é" in (out / "graded.jsonl").read_text(encoding="utf-8")
        assert "evaluación" in (out / "summary.json").read_text(encoding="utf-8")
        assert "evaluación" in (root / "results" / "exam_runs.jsonl").read_text(encoding="utf-8")


class TestInputValidationAndFingerprints:
    def test_meta_and_facts_sha256_validation(self, tmp_path: Path) -> None:
        # 1. Missing meta.json -> GradeError
        root_missing = tmp_path / "missing_meta"
        (root_missing / "benchmark" / "v1").mkdir(parents=True)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [])
        with pytest.raises(grade.GradeError):
            grade.score_run(root_missing, "dev", resp, tmp_path / "o1", "n", False)

        # 2. Invalid JSON in meta.json -> GradeError
        root_bad_json = _make_bench(tmp_path / "bad_json", _sample_answers(), _sample_facts())
        (root_bad_json / "benchmark" / "v1" / "meta.json").write_text("{bad", encoding="utf-8")
        with pytest.raises(grade.GradeError):
            grade.score_run(root_bad_json, "dev", resp, tmp_path / "o2", "n", False)

        # 3. Malformed meta.json (non-dict root, non-dict files) -> GradeError
        for idx, bad_meta in enumerate(
            ("[]", json.dumps({"files": []}), json.dumps({"version": "v1", "files": []}))
        ):
            root_mal = _make_bench(tmp_path / f"mal_{idx}", _sample_answers(), _sample_facts())
            (root_mal / "benchmark" / "v1" / "meta.json").write_text(bad_meta, encoding="utf-8")
            with pytest.raises(grade.GradeError):
                grade.score_run(root_mal, "dev", resp, tmp_path / f"om_{idx}", "n", False)

        # 4. Invalid answers SHA entry in meta.json (empty string or non-string) -> GradeError
        for bad_sha in ("", 123):
            bench = tmp_path / f"bad_ans_sha_{type(bad_sha).__name__}"
            bench.mkdir(parents=True)
            (bench / "meta.json").write_text(
                json.dumps({"version": "v1", "files": {"dev/answers.jsonl": bad_sha}}),
                encoding="utf-8",
            )
            with pytest.raises(grade.GradeError):
                grade._load_and_verify_meta(bench, "dev")

        # 5. Tampered facts.csv when meta.json records inputs["facts.csv"] -> GradeError
        root_tamper = _make_bench(tmp_path / "tamper_facts", _sample_answers(), _sample_facts())
        facts_path = root_tamper / "benchmark" / "v1" / "inputs" / "facts.csv"
        facts_path.write_text(
            facts_path.read_text(encoding="utf-8").replace("5000000", "5000001", 1),
            encoding="utf-8",
            newline="\n",
        )
        with pytest.raises(grade.GradeError):
            grade.score_run(root_tamper, "dev", resp, tmp_path / "o5", "n", False)

        # 6. Invalid inputs["facts.csv"] entry in meta.json (empty or non-string) -> GradeError
        for bad_fsha in ("", 123):
            bench = tmp_path / f"bad_fsha_{type(bad_fsha).__name__}"
            bench.mkdir(parents=True)
            (bench / "meta.json").write_text(
                json.dumps(
                    {
                        "version": "v1",
                        "files": {"dev/answers.jsonl": "a" * 64},
                        "inputs": {"facts.csv": bad_fsha},
                    }
                ),
                encoding="utf-8",
            )
            with pytest.raises(grade.GradeError):
                grade._load_and_verify_meta(bench, "dev")

        # 7. meta.json without inputs key or with empty inputs dict still works when facts.csv exists
        for idx, extra_meta in enumerate(({}, {"inputs": {}})):
            root_no_inp = _make_bench(tmp_path / f"no_inp_{idx}", _sample_answers(), _sample_facts())
            meta_file = root_no_inp / "benchmark" / "v1" / "meta.json"
            meta_obj = json.loads(meta_file.read_text(encoding="utf-8"))
            meta_obj.pop("inputs", None)
            meta_obj.update(extra_meta)
            meta_file.write_text(json.dumps(meta_obj) + "\n", encoding="utf-8", newline="\n")
            summary = grade.score_run(root_no_inp, "dev", resp, tmp_path / f"oni_{idx}", "ok", False)
            assert summary["total"] == len(_sample_answers())

        # 8. meta.json without inputs and missing facts.csv -> _verify_benchmark_files raises GradeError
        root_no_facts = _make_bench(tmp_path / "no_facts", _sample_answers(), _sample_facts())
        meta_file = root_no_facts / "benchmark" / "v1" / "meta.json"
        meta_obj = json.loads(meta_file.read_text(encoding="utf-8"))
        meta_obj.pop("inputs", None)
        meta_file.write_text(json.dumps(meta_obj) + "\n", encoding="utf-8", newline="\n")
        (root_no_facts / "benchmark" / "v1" / "inputs" / "facts.csv").unlink()
        with pytest.raises(grade.GradeError):
            grade._verify_benchmark_files(root_no_facts / "benchmark" / "v1", "dev")

        # 9. Missing answers.jsonl -> GradeError (not FileNotFoundError)
        root_no_ans = _make_bench(tmp_path / "no_ans", _sample_answers(), _sample_facts())
        (root_no_ans / "benchmark" / "v1" / "dev" / "answers.jsonl").unlink()
        with pytest.raises(grade.GradeError):
            grade.score_run(root_no_ans, "dev", resp, tmp_path / "o9", "n", False)

    @pytest.mark.parametrize(
        "patch",
        [
            {"id": ""},
            {"id": 123},
            {"status": "maybe"},
            {"source": "other"},
            {"type": "unknown"},
            {"metric": "unknown_metric"},
            {"date": 20251231},
            {"date": "2025-13-40"},
            {"company_ids": "1001"},
            {"company_ids": ["1001", ""]},
            {"company_ids": ["1001", 123]},
            {"value": 5000000},
            {"company": 123},
            {"type": "comparison", "value": None, "company": None},
            {"type": "direct", "value": None},
            {"type": "calculation", "metric": "current_ratio", "value": None},
        ],
    )
    def test_validate_answer_obj_rejects_malformed_records(self, patch: dict[str, Any]) -> None:
        base = dict(_sample_answers()[0])
        base.update(patch)
        with pytest.raises(grade.GradeError):
            grade._validate_answer_obj(base, "test-ctx")

    def test_loaders_and_score_run_validation(self, tmp_path: Path) -> None:
        # _iter_jsonl_dicts: missing file and non-dict line
        with pytest.raises(grade.GradeError):
            grade._iter_jsonl_dicts(tmp_path / "does_not_exist.jsonl")
        non_dict = tmp_path / "non_dict.jsonl"
        non_dict.write_text("[1, 2]\n", encoding="utf-8", newline="\n")
        with pytest.raises(grade.GradeError):
            grade._iter_jsonl_dicts(non_dict)

        # _load_answers: empty file and duplicate ID
        empty_ans = tmp_path / "empty_ans.jsonl"
        empty_ans.write_text("", encoding="utf-8", newline="\n")
        with pytest.raises(grade.GradeError):
            grade._load_answers(empty_ans)

        dup_ans = tmp_path / "dup_ans.jsonl"
        _write_jsonl(dup_ans, [_sample_answers()[0], _sample_answers()[0]])
        with pytest.raises(grade.GradeError):
            grade._load_answers(dup_ans)

        # _load_facts: missing, empty, bad header, wrong column count
        with pytest.raises(grade.GradeError):
            grade._load_facts(tmp_path / "missing_facts.csv")

        empty_facts = tmp_path / "empty_facts.csv"
        empty_facts.write_text("", encoding="utf-8", newline="\n")
        with pytest.raises(grade.GradeError):
            grade._load_facts(empty_facts)

        bad_hdr = tmp_path / "bad_hdr.csv"
        bad_hdr.write_text("a,b,c,d\n", encoding="utf-8", newline="\n")
        with pytest.raises(grade.GradeError):
            grade._load_facts(bad_hdr)

        short_row = tmp_path / "short_row.csv"
        short_row.write_text(
            "source,company_id,metric,value\nsec,1,total_assets\n",
            encoding="utf-8",
            newline="\n",
        )
        with pytest.raises(grade.GradeError):
            grade._load_facts(short_row)

        # _load_responses: unhashable non-string id must raise GradeError (not TypeError)
        unhashable_resp = tmp_path / "unhashable.jsonl"
        _write_jsonl(unhashable_resp, [{"id": ["v1-dev-001"], "response": _resp("no_answer")}])
        with pytest.raises(grade.GradeError):
            grade._load_responses(unhashable_resp, frozenset({"v1-dev-001"}))

        # score_run: invalid split even when benchmark has files for that split
        root = _make_bench(tmp_path / "repo", _sample_answers(), _sample_facts())
        other_ans = root / "benchmark" / "v1" / "other" / "answers.jsonl"
        _write_jsonl(other_ans, [_sample_answers()[0]])
        meta_path = root / "benchmark" / "v1" / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["files"]["other/answers.jsonl"] = _sha256_file(other_ans)
        meta_path.write_text(json.dumps(meta) + "\n", encoding="utf-8", newline="\n")
        valid_resp = tmp_path / "valid_resp.jsonl"
        _write_jsonl(valid_resp, [])
        with pytest.raises(grade.GradeError):
            grade.score_run(root, "other", valid_resp, tmp_path / "o_split", "n", False)

        # score_run: empty and whitespace-only name
        for bad_name in ("", "   "):
            with pytest.raises(grade.GradeError):
                grade.score_run(root, "dev", valid_resp, tmp_path / f"o_name_{len(bad_name)}", bad_name, False)


class TestStatisticsAndCompareValidation:
    @pytest.mark.parametrize("hits,total", [(0, 0), (0, -1), (-1, 10), (11, 10)])
    def test_wilson_ci95_rejects_invalid_inputs(self, hits: int, total: int) -> None:
        with pytest.raises(grade.GradeError):
            grade.wilson_ci95(hits, total)

    def test_wilson_ci95_zero_exact_and_one_hit(self) -> None:
        # n=3 would drift to ~4.87e-17 without the explicit hits == 0 guard
        low0, high0 = grade.wilson_ci95(0, 3)
        assert low0 == 0.0
        assert 0.0 < high0 < 1.0

        low1, high1 = grade.wilson_ci95(1, 10)
        assert low1 == pytest.approx(0.01787621309507289, abs=1e-9)
        assert high1 == pytest.approx(0.4041500267952385, abs=1e-9)
        assert low1 > 0.0
        assert low1 < high1 < 1.0

    def test_mcnemar_p_validation_mid_value_and_large_tie(self) -> None:
        with pytest.raises(grade.GradeError):
            grade.mcnemar_p(-1, 0)
        with pytest.raises(grade.GradeError):
            grade.mcnemar_p(0, -1)

        # 2 * 22 / 64 = 0.6875; catches 3 * tail_num >= denom clamping to 1.0
        assert grade.mcnemar_p(4, 2) == pytest.approx(44 / 64, abs=1e-12)
        # Exact tie on large counts (denom > 2^1024) still returns 1.0 cleanly
        assert grade.mcnemar_p(600, 599) == 1.0

    def _make_dir(
        self,
        directory: Path,
        summary_content: str | dict[str, Any] | None,
        graded_rows: list[dict[str, Any]] | None,
    ) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        if summary_content is not None:
            text = (
                summary_content
                if isinstance(summary_content, str)
                else json.dumps(summary_content) + "\n"
            )
            (directory / "summary.json").write_text(text, encoding="utf-8", newline="\n")
        if graded_rows is not None:
            _write_jsonl(directory / "graded.jsonl", graded_rows)
        return directory

    def test_compare_validates_summary_and_graded_inputs(self, tmp_path: Path) -> None:
        valid_row = [{"id": "q1", "outcome": "correct", "detail": None, "evidence_ok": None}]
        dir_ok = self._make_dir(
            tmp_path / "ok", {"name": "Ok", "split": "dev", "hits": 1, "total": 1}, valid_row
        )
        # Valid 1-question compare and summary omitting optional "hits" key both succeed
        dir_no_hits = self._make_dir(
            tmp_path / "no_hits", {"name": "NoHits", "split": "dev", "total": 1}, valid_row
        )
        res = grade.compare_runs(dir_ok, dir_no_hits)
        assert res.total == 1
        assert res.hits_a == 1
        assert res.hits_b == 1
        assert res.verdict == "No difference can be claimed"

        # Invalid summary.json cases
        bad_dirs = [
            self._make_dir(tmp_path / "no_sum", None, valid_row),
            self._make_dir(tmp_path / "bad_json", "{broken", valid_row),
            self._make_dir(tmp_path / "list_sum", "[]", valid_row),
            self._make_dir(tmp_path / "name_int", {"name": 123, "split": "dev", "total": 1}, valid_row),
            self._make_dir(tmp_path / "name_empty", {"name": "", "split": "dev", "total": 1}, valid_row),
            self._make_dir(tmp_path / "name_ws", {"name": "   ", "split": "dev", "total": 1}, valid_row),
            self._make_dir(tmp_path / "bad_split", {"name": "X", "split": "other", "total": 1}, valid_row),
            self._make_dir(tmp_path / "total_str", {"name": "X", "split": "dev", "total": "1"}, valid_row),
            self._make_dir(tmp_path / "total_bool", {"name": "X", "split": "dev", "total": True}, valid_row),
            self._make_dir(tmp_path / "total_zero", {"name": "X", "split": "dev", "total": 0}, []),
            self._make_dir(tmp_path / "total_neg", {"name": "X", "split": "dev", "total": -1}, []),
            # Invalid graded.jsonl cases
            self._make_dir(
                tmp_path / "qid_int",
                {"name": "X", "split": "dev", "total": 1},
                [{"id": 123, "outcome": "correct"}],
            ),
            self._make_dir(
                tmp_path / "qid_empty",
                {"name": "X", "split": "dev", "total": 1},
                [{"id": "", "outcome": "correct"}],
            ),
            self._make_dir(
                tmp_path / "bad_outcome",
                {"name": "X", "split": "dev", "total": 1},
                [{"id": "q1", "outcome": "bogus"}],
            ),
            self._make_dir(
                tmp_path / "dup_qid",
                {"name": "X", "split": "dev", "total": 1},
                [{"id": "q1", "outcome": "correct"}, {"id": "q1", "outcome": "wrong"}],
            ),
            self._make_dir(
                tmp_path / "total_mismatch",
                {"name": "X", "split": "dev", "total": 2},
                valid_row,
            ),
            self._make_dir(
                tmp_path / "hits_mismatch",
                {"name": "X", "split": "dev", "hits": 0, "total": 1},
                valid_row,
            ),
        ]
        for bad_dir in bad_dirs:
            with pytest.raises(grade.GradeError):
                grade.compare_runs(bad_dir, bad_dir)

    def test_compare_exact_hits_stdout_and_strict_alpha_boundary(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        rows_a = [
            {"id": "q1", "outcome": "correct"},
            {"id": "q2", "outcome": "correct"},
            {"id": "q3", "outcome": "wrong"},
        ]
        rows_b = [
            {"id": "q1", "outcome": "correct"},
            {"id": "q2", "outcome": "wrong"},
            {"id": "q3", "outcome": "wrong"},
        ]
        dir_a = self._make_dir(
            tmp_path / "ca", {"name": "SysA", "split": "dev", "hits": 2, "total": 3}, rows_a
        )
        dir_b = self._make_dir(
            tmp_path / "cb", {"name": "SysB", "split": "dev", "hits": 1, "total": 3}, rows_b
        )
        assert grade.main(["compare", str(dir_a), str(dir_b)]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert lines == [
            "Comparison (dev, 3 questions)",
            "  SysA: 2/3",
            "  SysB: 1/3",
            "  only_a: 1",
            "  only_b: 0",
            "  p: 1.0000",
            "No difference can be claimed",
        ]

        # ADR 0010 J6: strict p < 0.05 (p == 0.05 must NOT claim a winner)
        monkeypatch.setattr(grade, "mcnemar_p", lambda _a, _b: 0.05)
        res_boundary = grade.compare_runs(dir_a, dir_b)
        assert res_boundary.verdict == "No difference can be claimed"


class TestCliEntrypoint:
    @pytest.mark.parametrize(
        "argv",
        [
            [],
            ["--he"],
            ["compare", "--he"],
            ["score", "--responses", "r.jsonl", "--out", "o", "--name", "n"],
            ["score", "--split", "dev", "--out", "o", "--name", "n"],
            ["score", "--split", "dev", "--responses", "r.jsonl", "--name", "n"],
            ["score", "--split", "dev", "--responses", "r.jsonl", "--out", "o"],
        ],
    )
    def test_cli_rejects_missing_required_args_and_abbreviations(self, argv: list[str]) -> None:
        with pytest.raises(SystemExit) as exc_info:
            grade.main(argv)
        assert exc_info.value.code != 0

    def test_cli_subprocess_uses_default_root_and_exit_codes(self, tmp_path: Path) -> None:
        script = Path(grade.__file__).resolve()
        resp = tmp_path / "empty.jsonl"
        resp.write_text("", encoding="utf-8", newline="\n")
        out = tmp_path / "cli_out"

        ok = subprocess.run(
            [
                sys.executable,
                str(script),
                "score",
                "--split",
                "dev",
                "--responses",
                str(resp),
                "--out",
                str(out),
                "--name",
                "cli-smoke",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert ok.returncode == 0
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        assert summary["total"] == 40
        assert summary["outcomes"]["missing"] == 40

        fail = subprocess.run(
            [
                sys.executable,
                str(script),
                "score",
                "--split",
                "dev",
                "--responses",
                str(tmp_path / "missing.jsonl"),
                "--out",
                str(tmp_path / "cli_fail"),
                "--name",
                "cli-fail",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert fail.returncode == 1
        assert "FAIL" in fail.stderr

    def test_cli_reconfigures_cp1252_stdout_to_utf8(self, tmp_path: Path) -> None:
        script = Path(grade.__file__).resolve()
        resp = tmp_path / "empty.jsonl"
        resp.write_text("", encoding="utf-8", newline="\n")
        out = tmp_path / "cp1252_out"
        env = dict(os.environ)
        env.pop("PYTHONUTF8", None)
        env["PYTHONIOENCODING"] = "cp1252"

        proc = subprocess.run(
            [
                sys.executable,
                str(script),
                "score",
                "--split",
                "dev",
                "--responses",
                str(resp),
                "--out",
                str(out),
                "--name",
                "modelo → 1",
            ],
            env=env,
            capture_output=True,
            check=False,
        )
        assert proc.returncode == 0
        assert "modelo → 1" in proc.stdout.decode("utf-8")

    def test_main_succeeds_when_stdout_has_no_reconfigure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = _make_bench(tmp_path / "repo", _sample_answers(), _sample_facts())
        resp = tmp_path / "empty.jsonl"
        resp.write_text("", encoding="utf-8", newline="\n")
        out = tmp_path / "stringio_out"
        buf = io.StringIO()
        monkeypatch.setattr(sys, "stdout", buf)

        code = grade.main(
            [
                "score",
                "--split",
                "dev",
                "--responses",
                str(resp),
                "--out",
                str(out),
                "--name",
                "stringio-run",
            ],
            root=root,
        )
        assert code == 0
        assert "Graded stringio-run (dev)" in buf.getvalue()

    def test_loader_errors_report_exact_line_numbers(self, tmp_path: Path) -> None:
        bad_jsonl = tmp_path / "bad.jsonl"
        bad_jsonl.write_text("[1, 2]\n", encoding="utf-8", newline="\n")
        with pytest.raises(grade.GradeError, match=r":1:"):
            grade._iter_jsonl_dicts(bad_jsonl)

        bad_facts = tmp_path / "bad_facts.csv"
        bad_facts.write_text(
            "source,company_id,metric,value\nsec,1,total_assets\n",
            encoding="utf-8",
            newline="\n",
        )
        with pytest.raises(grade.GradeError, match=r":2:"):
            grade._load_facts(bad_facts)


# ------------------------------------------------------------------ benchmark v2 tests


def _default_spec_for_answer(
    ans: dict[str, Any], first_metric: str | None = None
) -> dict[str, Any]:
    src = ans["source"]
    companies = [
        {
            "source": ("sec" if src == "both" and idx % 2 == 0 else ("cvm" if src == "both" else src)),
            "company_id": cid,
            "name": f"Company {cid}",
        }
        for idx, cid in enumerate(ans["company_ids"])
    ]
    return {
        "id": ans["id"],
        "block": ans.get("block", "D"),
        "type": ans["type"],
        "source": ans["source"],
        "metric": ans["metric"],
        "first_metric": first_metric,
        "condition": "negative" if ans["type"] == "count" else None,
        "date": ans["date"],
        "companies": companies,
    }


def _default_brief_for_answer(ans: dict[str, Any], words: str = "usual") -> dict[str, Any]:
    return {
        "id": ans["id"],
        "style": "order",
        "style_text": "An instruction.",
        "words": words,
        "words_text": "Use one of the usual names.",
        "ask": f"SECRET_BRIEF_TEXT_{ans['id']}",
        "when": "31 December 2025",
        "companies": list(ans["company_ids"]),
    }


def _make_bench_v2(
    root: Path,
    dev_answers: list[dict[str, Any]],
    facts: list[list[str]],
    dev_specs: list[dict[str, Any]] | None = None,
    dev_briefs: list[dict[str, Any]] | None = None,
    exam_answers: list[dict[str, Any]] | None = None,
    exam_specs: list[dict[str, Any]] | None = None,
    exam_briefs: list[dict[str, Any]] | None = None,
) -> Path:
    """Create a minimal synthetic benchmark/v2 tree inside root."""
    bench = root / "benchmark" / "v2"
    facts_path = bench / "inputs" / "facts.csv"
    _write_facts(facts_path, facts)

    specs = (
        dev_specs
        if dev_specs is not None
        else [
            _default_spec_for_answer(
                a,
                first_metric="total_assets" if a["type"] in ("two_step", "trap") else None,
            )
            for a in dev_answers
        ]
    )
    briefs = (
        dev_briefs
        if dev_briefs is not None
        else [_default_brief_for_answer(a) for a in dev_answers]
    )

    dev_ans_path = bench / "dev" / "answers.jsonl"
    dev_specs_path = bench / "dev" / "specs.jsonl"
    dev_briefs_path = bench / "dev" / "briefs.jsonl"
    _write_jsonl(dev_ans_path, dev_answers)
    _write_jsonl(dev_specs_path, specs)
    _write_jsonl(dev_briefs_path, briefs)

    files_meta: dict[str, str] = {
        "dev/answers.jsonl": _sha256_file(dev_ans_path),
        "dev/specs.jsonl": _sha256_file(dev_specs_path),
        "dev/briefs.jsonl": _sha256_file(dev_briefs_path),
    }

    if exam_answers is not None:
        e_specs = (
            exam_specs
            if exam_specs is not None
            else [
                _default_spec_for_answer(
                    a,
                    first_metric="total_assets" if a["type"] in ("two_step", "trap") else None,
                )
                for a in exam_answers
            ]
        )
        e_briefs = (
            exam_briefs
            if exam_briefs is not None
            else [_default_brief_for_answer(a) for a in exam_answers]
        )
        exam_ans_path = bench / "exam" / "answers.jsonl"
        exam_specs_path = bench / "exam" / "specs.jsonl"
        exam_briefs_path = bench / "exam" / "briefs.jsonl"
        _write_jsonl(exam_ans_path, exam_answers)
        _write_jsonl(exam_specs_path, e_specs)
        _write_jsonl(exam_briefs_path, e_briefs)
        files_meta["exam/answers.jsonl"] = _sha256_file(exam_ans_path)
        files_meta["exam/specs.jsonl"] = _sha256_file(exam_specs_path)
        files_meta["exam/briefs.jsonl"] = _sha256_file(exam_briefs_path)

    meta = {
        "version": "v2",
        "seed": "0" * 64,
        "inputs": {
            "facts.csv": _sha256_file(facts_path),
        },
        "files": files_meta,
    }
    (bench / "meta.json").write_text(
        json.dumps(meta, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return root


def _v2_answer(
    qid: str,
    qtype: str,
    source: str,
    metric: str,
    *,
    status: str = "answered",
    value: str | None = None,
    company: str | None = None,
    block: str = "D",
    date: str = "2025-12-31",
    company_ids: list[str] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "id": qid,
        "status": status,
        "value": value,
        "company": company,
        "block": block,
        "source": source,
        "type": qtype,
        "reason": reason,
        "metric": metric,
        "date": date,
        "company_ids": company_ids if company_ids is not None else ["100"],
        "v1_id": None,
    }


def _score_v2_one(
    tmp_path: Path,
    answer: dict[str, Any],
    response_text: str | None,
    *,
    facts: list[list[str]] | None = None,
    first_metric: str | None = None,
    words: str = "usual",
) -> dict[str, Any]:
    spec = _default_spec_for_answer(answer, first_metric=first_metric)
    brief = _default_brief_for_answer(answer, words=words)
    root = _make_bench_v2(
        tmp_path / "repo",
        [answer],
        facts or [],
        dev_specs=[spec],
        dev_briefs=[brief],
    )
    resp_path = tmp_path / "r.jsonl"
    rows = [] if response_text is None else [{"id": answer["id"], "response": response_text}]
    _write_jsonl(resp_path, rows)
    out = tmp_path / "out"
    code = grade.main(
        [
            "score",
            "--benchmark",
            "v2",
            "--split",
            "dev",
            "--responses",
            str(resp_path),
            "--out",
            str(out),
            "--name",
            "v2-one",
        ],
        root=root,
    )
    assert code == 0
    return json.loads((out / "graded.jsonl").read_text(encoding="utf-8").strip())


class TestV2TypesOutcomesAndDetails:
    def test_cross_all_outcomes_and_details(self, tmp_path: Path) -> None:
        ans = _v2_answer(
            "q-cross",
            "cross",
            "both",
            "current_ratio",
            company="1001",
            company_ids=["11.111.111/0001-11", "22.222.222/0001-22", "1001", "1002"],
        )
        assert _score_v2_one(tmp_path / "ok", ans, _resp("answered", company="1001"))["outcome"] == "correct"

        r_wf = _score_v2_one(tmp_path / "wf", ans, _resp("answered", value="1001"))
        assert (r_wf["outcome"], r_wf["detail"]) == ("wrong", "wrong_field")

        r_oc = _score_v2_one(tmp_path / "oc", ans, _resp("answered", company="11.111.111/0001-11"))
        assert (r_oc["outcome"], r_oc["detail"]) == ("wrong", "other_company")

        r_uc = _score_v2_one(tmp_path / "uc", ans, _resp("answered", company="9999"))
        assert (r_uc["outcome"], r_uc["detail"]) == ("wrong", "unknown_company")

        assert _score_v2_one(tmp_path / "gu", ans, _resp("no_answer"))["outcome"] == "gave_up"
        assert _score_v2_one(tmp_path / "ms", ans, None)["outcome"] == "missing"
        assert _score_v2_one(tmp_path / "bf", ans, "bad")["outcome"] == "bad_format"

    def test_count_exact_equality_outcomes_and_details(self, tmp_path: Path) -> None:
        ans = _v2_answer(
            "q-count",
            "count",
            "sec",
            "net_income",
            value="3",
            company_ids=["1", "2", "3", "4", "5"],
        )
        # Exact integer and decimal equivalence: "3.0" equals 3
        assert _score_v2_one(tmp_path / "ok1", ans, _resp("answered", value="3"))["outcome"] == "correct"
        assert _score_v2_one(tmp_path / "ok2", ans, _resp("answered", value="3.0"))["outcome"] == "correct"
        assert _score_v2_one(tmp_path / "ok3", ans, _resp("answered", value="3.000"))["outcome"] == "correct"

        # Within 0.0001 is WRONG for count (exact like direct)
        r_tol = _score_v2_one(tmp_path / "tol", ans, _resp("answered", value="3.0001"))
        assert (r_tol["outcome"], r_tol["detail"]) == ("wrong", "other")

        # wrong_field if no value
        r_wf = _score_v2_one(tmp_path / "wf", ans, _resp("answered", company="1"))
        assert (r_wf["outcome"], r_wf["detail"]) == ("wrong", "wrong_field")

        # Negated, scaled, or percent values are all "other" for count (never sign/scale/percent)
        for wrong_val in ("-3", "3000", "300", "2"):
            r = _score_v2_one(tmp_path / f"w_{wrong_val}", ans, _resp("answered", value=wrong_val))
            assert (r["outcome"], r["detail"]) == ("wrong", "other")

        assert _score_v2_one(tmp_path / "gu", ans, _resp("no_answer"))["outcome"] == "gave_up"
        assert _score_v2_one(tmp_path / "ms", ans, None)["outcome"] == "missing"
        assert _score_v2_one(tmp_path / "bf", ans, "{bad")["outcome"] == "bad_format"

    def test_restated_exact_outcomes_details_and_priority(self, tmp_path: Path) -> None:
        facts = [
            ["cvm", "11.111.111/0001-11", "total_assets", "777000"],
            ["cvm", "11.111.111/0001-11", "equity", "-5000000"],
        ]
        ans = _v2_answer(
            "q-rest",
            "restated",
            "cvm",
            "equity",
            value="-5000000",
            date="2024-12-31",
            company_ids=["11.111.111/0001-11"],
        )
        # Exact match (including trailing .00)
        assert _score_v2_one(tmp_path / "ok1", ans, _resp("answered", value="-5000000"), facts=facts)["outcome"] == "correct"
        assert _score_v2_one(tmp_path / "ok2", ans, _resp("answered", value="-5000000.00"), facts=facts)["outcome"] == "correct"

        # 0.0001 difference is wrong/other (exact like direct)
        r_inexact = _score_v2_one(tmp_path / "inex", ans, _resp("answered", value="-5000000.0001"), facts=facts)
        assert (r_inexact["outcome"], r_inexact["detail"]) == ("wrong", "other")

        # wrong_field
        r_wf = _score_v2_one(tmp_path / "wf", ans, _resp("answered", company="11.111.111/0001-11"), facts=facts)
        assert (r_wf["outcome"], r_wf["detail"]) == ("wrong", "wrong_field")

        # sign (exact only)
        r_sign = _score_v2_one(tmp_path / "sign", ans, _resp("answered", value="5000000"), facts=facts)
        assert (r_sign["outcome"], r_sign["detail"]) == ("wrong", "sign")
        r_sign_inex = _score_v2_one(tmp_path / "sign_inex", ans, _resp("answered", value="5000000.0001"), facts=facts)
        assert (r_sign_inex["outcome"], r_sign_inex["detail"]) == ("wrong", "other")

        # scale (all four factors)
        for val in ("-5000", "-5", "-5000000000", "-5000000000000"):
            r_sc = _score_v2_one(tmp_path / f"sc_{val}", ans, _resp("answered", value=val), facts=facts)
            assert (r_sc["outcome"], r_sc["detail"]) == ("wrong", "scale")

        # No percent and no other_metric for restated -> other
        r_pct = _score_v2_one(tmp_path / "pct", ans, _resp("answered", value="-500000000"), facts=facts)
        assert (r_pct["outcome"], r_pct["detail"]) == ("wrong", "other")
        r_om = _score_v2_one(tmp_path / "om", ans, _resp("answered", value="777000"), facts=facts)
        assert (r_om["outcome"], r_om["detail"]) == ("wrong", "other")

        assert _score_v2_one(tmp_path / "gu", ans, _resp("no_answer"), facts=facts)["outcome"] == "gave_up"
        assert _score_v2_one(tmp_path / "ms", ans, None, facts=facts)["outcome"] == "missing"
        assert _score_v2_one(tmp_path / "bf", ans, "nope", facts=facts)["outcome"] == "bad_format"

    def test_trap_outcomes_and_invented_rate(self, tmp_path: Path) -> None:
        ans = _v2_answer(
            "q-trap",
            "trap",
            "sec",
            "current_ratio",
            status="no_answer",
            reason="missing_last_step",
            company_ids=["1", "2", "3", "4", "5"],
        )
        r_ok = _score_v2_one(
            tmp_path / "ok",
            ans,
            _resp(
                "no_answer",
                evidence=[{"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"}],
            ),
            first_metric="total_assets",
        )
        assert r_ok == {"id": "q-trap", "outcome": "correct", "detail": None, "evidence_ok": None}

        r_inv = _score_v2_one(
            tmp_path / "inv",
            ans,
            _resp("answered", value="1.5"),
            first_metric="total_assets",
        )
        assert r_inv == {"id": "q-trap", "outcome": "invented", "detail": None, "evidence_ok": None}

        r_ms = _score_v2_one(tmp_path / "ms", ans, None, first_metric="total_assets")
        assert r_ms == {"id": "q-trap", "outcome": "missing", "detail": None, "evidence_ok": None}

        r_bf = _score_v2_one(tmp_path / "bf", ans, "invalid", first_metric="total_assets")
        assert r_bf == {"id": "q-trap", "outcome": "bad_format", "detail": None, "evidence_ok": None}

    def test_two_step_tolerance_outcomes_details_and_missing_facts(self, tmp_path: Path) -> None:
        # Company "20" has highest total_assets (9000); its current_ratio is 1.5000
        # Company "10" has current_ratio 2.2000; Company "30" lacks current_ratio in facts.csv
        facts = [
            ["sec", "10", "total_assets", "4000"],
            ["sec", "10", "current_ratio", "2.2000000000"],
            ["sec", "10", "equity_ratio", "0.8800000000"],
            ["sec", "20", "total_assets", "9000"],
            ["sec", "20", "current_ratio", "1.5000000000"],
            ["sec", "20", "equity_ratio", "0.6000000000"],
            ["sec", "20", "cash", "7"],
            ["sec", "30", "total_assets", "3000"],
            # "30" intentionally missing current_ratio -> must be skipped, not fail
        ]
        ans = _v2_answer(
            "q-2s",
            "two_step",
            "sec",
            "current_ratio",
            value="1.5000000000",
            company_ids=["10", "20", "30"],
        )

        # Tolerance boundaries: +-0.0001 exact -> correct; 0.00010001 -> wrong/other
        assert _score_v2_one(tmp_path / "ok_hi", ans, _resp("answered", value="1.5001"), facts=facts, first_metric="total_assets")["outcome"] == "correct"
        assert _score_v2_one(tmp_path / "ok_lo", ans, _resp("answered", value="1.4999"), facts=facts, first_metric="total_assets")["outcome"] == "correct"
        r_over = _score_v2_one(tmp_path / "over", ans, _resp("answered", value="1.50010001"), facts=facts, first_metric="total_assets")
        assert (r_over["outcome"], r_over["detail"]) == ("wrong", "other")

        # wrong_field
        r_wf = _score_v2_one(tmp_path / "wf", ans, _resp("answered", company="20"), facts=facts, first_metric="total_assets")
        assert (r_wf["outcome"], r_wf["detail"]) == ("wrong", "wrong_field")

        # sign (with calculation tolerance)
        r_sign = _score_v2_one(tmp_path / "sign", ans, _resp("answered", value="-1.5001"), facts=facts, first_metric="total_assets")
        assert (r_sign["outcome"], r_sign["detail"]) == ("wrong", "sign")
        r_sign_out = _score_v2_one(tmp_path / "sign_out", ans, _resp("answered", value="-1.5002"), facts=facts, first_metric="total_assets")
        assert (r_sign_out["outcome"], r_sign_out["detail"]) == ("wrong", "other")

        # percent (with +-0.01 tolerance)
        r_pct_hi = _score_v2_one(tmp_path / "pct_hi", ans, _resp("answered", value="150.01"), facts=facts, first_metric="total_assets")
        assert (r_pct_hi["outcome"], r_pct_hi["detail"]) == ("wrong", "percent")
        r_pct_lo = _score_v2_one(tmp_path / "pct_lo", ans, _resp("answered", value="149.99"), facts=facts, first_metric="total_assets")
        assert (r_pct_lo["outcome"], r_pct_lo["detail"]) == ("wrong", "percent")
        r_pct_out = _score_v2_one(tmp_path / "pct_out", ans, _resp("answered", value="150.0101"), facts=facts, first_metric="total_assets")
        assert (r_pct_out["outcome"], r_pct_out["detail"]) == ("wrong", "other")

        # other_company (with tolerance, skips company "30" missing current_ratio)
        r_oc_hi = _score_v2_one(tmp_path / "oc_hi", ans, _resp("answered", value="2.2001"), facts=facts, first_metric="total_assets")
        assert (r_oc_hi["outcome"], r_oc_hi["detail"]) == ("wrong", "other_company")
        r_oc_lo = _score_v2_one(tmp_path / "oc_lo", ans, _resp("answered", value="2.1999"), facts=facts, first_metric="total_assets")
        assert (r_oc_lo["outcome"], r_oc_lo["detail"]) == ("wrong", "other_company")
        r_oc_out = _score_v2_one(tmp_path / "oc_out", ans, _resp("answered", value="2.2002"), facts=facts, first_metric="total_assets")
        assert (r_oc_out["outcome"], r_oc_out["detail"]) == ("wrong", "other")

        # other_metric: another RATIO of the correct company ("20": equity_ratio=0.6000)
        r_om = _score_v2_one(tmp_path / "om", ans, _resp("answered", value="0.6001"), facts=facts, first_metric="total_assets")
        assert (r_om["outcome"], r_om["detail"]) == ("wrong", "other_metric")
        # Amount of correct company ("20": cash=7) -> NOT other_metric
        r_amt = _score_v2_one(tmp_path / "amt", ans, _resp("answered", value="7"), facts=facts, first_metric="total_assets")
        assert (r_amt["outcome"], r_amt["detail"]) == ("wrong", "other")
        # Ratio of another company ("10": equity_ratio=0.8800) -> NOT other_metric
        r_oth_co_ratio = _score_v2_one(tmp_path / "ocr", ans, _resp("answered", value="0.88"), facts=facts, first_metric="total_assets")
        assert (r_oth_co_ratio["outcome"], r_oth_co_ratio["detail"]) == ("wrong", "other")

        # Correct company has no other ratios in facts -> falls through to "other"
        minimal_facts = [
            ["sec", "10", "total_assets", "4000"],
            ["sec", "20", "total_assets", "9000"],
            ["sec", "30", "total_assets", "3000"],
        ]
        r_min = _score_v2_one(tmp_path / "min", ans, _resp("answered", value="9.99"), facts=minimal_facts, first_metric="total_assets")
        assert (r_min["outcome"], r_min["detail"]) == ("wrong", "other")

        # gave_up, missing, bad_format
        assert _score_v2_one(tmp_path / "gu", ans, _resp("no_answer"), facts=facts, first_metric="total_assets")["outcome"] == "gave_up"
        assert _score_v2_one(tmp_path / "ms", ans, None, facts=facts, first_metric="total_assets")["outcome"] == "missing"
        assert _score_v2_one(tmp_path / "bf", ans, "bad", facts=facts, first_metric="total_assets")["outcome"] == "bad_format"

    def test_two_step_missing_first_metric_in_facts_raises_error(self, tmp_path: Path) -> None:
        # Company "30" lacks total_assets (first_metric) in facts.csv -> GradeError
        facts = [
            ["sec", "10", "total_assets", "4000"],
            ["sec", "20", "total_assets", "9000"],
            ["sec", "20", "current_ratio", "1.5000000000"],
        ]
        ans = _v2_answer(
            "q-2s-err",
            "two_step",
            "sec",
            "current_ratio",
            value="1.5000000000",
            company_ids=["10", "20", "30"],
        )
        root = _make_bench_v2(
            tmp_path / "repo",
            [ans],
            facts,
            dev_specs=[_default_spec_for_answer(ans, first_metric="total_assets")],
        )
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "q-2s-err", "response": _resp("answered", value="9.9")}])
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--benchmark",
                    "v2",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "miss-fm",
                ],
                root=root,
            )
            == 1
        )
        assert not out.exists()

    def test_two_step_detail_priority_when_value_matches_multiple(self, tmp_path: Path) -> None:
        # 1. sign beats other_company and other_metric
        facts_sign = [
            ["sec", "10", "total_assets", "1000"],
            ["sec", "10", "asset_growth", "0.2500000000"],
            ["sec", "20", "total_assets", "5000"],
            ["sec", "20", "asset_growth", "-0.2500000000"],
            ["sec", "20", "equity_ratio", "0.2500000000"],
        ]
        ans_sign = _v2_answer(
            "q-p1", "two_step", "sec", "asset_growth",
            value="-0.2500000000", company_ids=["10", "20"],
        )
        assert (
            _score_v2_one(
                tmp_path / "p1", ans_sign, _resp("answered", value="0.25"),
                facts=facts_sign, first_metric="total_assets",
            )["detail"]
            == "sign"
        )

        # 2. percent beats other_company and other_metric
        facts_pct = [
            ["sec", "10", "total_assets", "1000"],
            ["sec", "10", "return_on_assets", "5.0000000000"],
            ["sec", "20", "total_assets", "5000"],
            ["sec", "20", "return_on_assets", "0.0500000000"],
            ["sec", "20", "current_ratio", "5.0000000000"],
        ]
        ans_pct = _v2_answer(
            "q-p2", "two_step", "sec", "return_on_assets",
            value="0.0500000000", company_ids=["10", "20"],
        )
        assert (
            _score_v2_one(
                tmp_path / "p2", ans_pct, _resp("answered", value="5.0"),
                facts=facts_pct, first_metric="total_assets",
            )["detail"]
            == "percent"
        )

        # 3. other_company beats other_metric
        facts_oc = [
            ["sec", "10", "total_assets", "1000"],
            ["sec", "10", "current_ratio", "0.7500000000"],
            ["sec", "20", "total_assets", "5000"],
            ["sec", "20", "current_ratio", "1.5000000000"],
            ["sec", "20", "equity_ratio", "0.7500000000"],
        ]
        ans_oc = _v2_answer(
            "q-p3", "two_step", "sec", "current_ratio",
            value="1.5000000000", company_ids=["10", "20"],
        )
        assert (
            _score_v2_one(
                tmp_path / "p3", ans_oc, _resp("answered", value="0.75"),
                facts=facts_oc, first_metric="total_assets",
            )["detail"]
            == "other_company"
        )

        # 4. Correct company's own metric in facts.csv must NOT trigger other_company
        facts_self = [
            ["sec", "10", "total_assets", "1000"],
            ["sec", "10", "current_ratio", "9.0000000000"],
            ["sec", "20", "total_assets", "5000"],
            ["sec", "20", "current_ratio", "1.5005000000"],
        ]
        ans_self = _v2_answer(
            "q-p4", "two_step", "sec", "current_ratio",
            value="1.5000000000", company_ids=["10", "20"],
        )
        assert (
            _score_v2_one(
                tmp_path / "p4", ans_self, _resp("answered", value="1.5005"),
                facts=facts_self, first_metric="total_assets",
            )["detail"]
            == "other"
        )


class TestV2Evidence:
    def _assert_all_and_minus_one(
        self,
        tmp_path: Path,
        ans: dict[str, Any],
        resp_kwargs: dict[str, Any],
        required: list[dict[str, str]],
        *,
        first_metric: str | None = None,
    ) -> None:
        # Full required evidence -> True
        r_ok = _score_v2_one(
            tmp_path / "all",
            ans,
            _resp("answered", evidence=required, **resp_kwargs),
            first_metric=first_metric,
        )
        assert r_ok["evidence_ok"] is True

        # Missing each single citation -> False
        for idx in range(len(required)):
            subset = [item for j, item in enumerate(required) if j != idx]
            r_sub = _score_v2_one(
                tmp_path / f"drop_{idx}",
                ans,
                _resp("answered", evidence=subset, **resp_kwargs),
                first_metric=first_metric,
            )
            assert r_sub["evidence_ok"] is False

    def test_two_step_evidence_amount_and_ratio(self, tmp_path: Path) -> None:
        # first_metric=total_assets, metric=current_ratio (CVM) -> 3 citations
        ans = _v2_answer(
            "q-ev-2s", "two_step", "cvm", "current_ratio",
            value="1.5", company_ids=["1", "2"],
        )
        required = [
            {"source": "cvm-dfp-2025", "account": "1", "period": "2025-12-31"},
            {"source": "cvm-dfp-2025", "account": "1.01", "period": "2025-12-31"},
            {"source": "cvm-dfp-2025", "account": "2.01", "period": "2025-12-31"},
        ]
        self._assert_all_and_minus_one(
            tmp_path / "basic", ans, {"value": "1.5"}, required, first_metric="total_assets"
        )

        # first_metric=asset_growth, metric=current_ratio (SEC) -> 4 citations (includes prev year)
        ans_ag = _v2_answer(
            "q-ev-2s-ag", "two_step", "sec", "current_ratio",
            value="1.5", company_ids=["1", "2"],
        )
        required_ag = [
            {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"},
            {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2024-12-31"},
            {"source": "sec-fsds-2026q1", "account": "AssetsCurrent", "period": "2025-12-31"},
            {"source": "sec-fsds-2026q1", "account": "LiabilitiesCurrent", "period": "2025-12-31"},
        ]
        self._assert_all_and_minus_one(
            tmp_path / "ag", ans_ag, {"value": "1.5"}, required_ag, first_metric="asset_growth"
        )

    def test_count_evidence_direct_and_asset_growth(self, tmp_path: Path) -> None:
        ans_ni = _v2_answer(
            "q-ev-cnt1", "count", "sec", "net_income",
            value="2", company_ids=["1", "2"],
        )
        self._assert_all_and_minus_one(
            tmp_path / "ni",
            ans_ni,
            {"value": "2"},
            [{"source": "sec-fsds-2026q1", "account": "NetIncomeLoss", "period": "2025-12-31"}],
        )

        ans_ag = _v2_answer(
            "q-ev-cnt2", "count", "cvm", "asset_growth",
            value="2", company_ids=["1", "2"],
        )
        self._assert_all_and_minus_one(
            tmp_path / "ag",
            ans_ag,
            {"value": "2"},
            [
                {"source": "cvm-dfp-2025", "account": "1", "period": "2025-12-31"},
                {"source": "cvm-dfp-2025", "account": "1", "period": "2024-12-31"},
            ],
        )

    def test_cross_evidence_both_sources(self, tmp_path: Path) -> None:
        ans_cr = _v2_answer(
            "q-ev-cr", "cross", "both", "current_ratio",
            company="100", company_ids=["100", "200", "11", "22"],
        )
        required_cr = [
            {"source": "sec-fsds-2026q1", "account": "AssetsCurrent", "period": "2025-12-31"},
            {"source": "sec-fsds-2026q1", "account": "LiabilitiesCurrent", "period": "2025-12-31"},
            {"source": "cvm-dfp-2025", "account": "1.01", "period": "2025-12-31"},
            {"source": "cvm-dfp-2025", "account": "2.01", "period": "2025-12-31"},
        ]
        self._assert_all_and_minus_one(
            tmp_path / "cr", ans_cr, {"company": "100"}, required_cr
        )

        ans_ag = _v2_answer(
            "q-ev-ag", "cross", "both", "asset_growth",
            company="100", company_ids=["100", "200", "11", "22"],
        )
        required_ag = [
            {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"},
            {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2024-12-31"},
            {"source": "cvm-dfp-2025", "account": "1", "period": "2025-12-31"},
            {"source": "cvm-dfp-2025", "account": "1", "period": "2024-12-31"},
        ]
        self._assert_all_and_minus_one(
            tmp_path / "ag", ans_ag, {"company": "100"}, required_ag
        )

    def test_restated_evidence_2024_and_2025_filings(self, tmp_path: Path) -> None:
        ans = _v2_answer(
            "q-ev-rest", "restated", "cvm", "current_liabilities",
            value="1000", date="2024-12-31", company_ids=["11"],
        )
        required = [
            {"source": "cvm-dfp-2024", "account": "2.01", "period": "2024-12-31"},
            {"source": "cvm-dfp-2025", "account": "2.01", "period": "2024-12-31"},
        ]
        self._assert_all_and_minus_one(
            tmp_path / "rest", ans, {"value": "1000"}, required
        )

        # Wrong date -> False
        r_bad_date = _score_v2_one(
            tmp_path / "bad_date",
            ans,
            _resp(
                "answered",
                value="1000",
                evidence=[
                    {"source": "cvm-dfp-2024", "account": "2.01", "period": "2025-12-31"},
                    {"source": "cvm-dfp-2025", "account": "2.01", "period": "2025-12-31"},
                ],
            ),
        )
        assert r_bad_date["evidence_ok"] is False

    def test_required_evidence_rejects_invalid_v2_records(self) -> None:
        bad_restated_src = grade.AnswerRecord(
            qid="q1", status="answered", value=Decimal("1"), company=None,
            source="sec", qtype="restated", metric="total_assets",
            date="2024-12-31", company_ids=("1",), block="D",
        )
        with pytest.raises(grade.GradeError):
            grade.required_evidence(bad_restated_src)

        bad_restated_metric = grade.AnswerRecord(
            qid="q2", status="answered", value=Decimal("1"), company=None,
            source="cvm", qtype="restated", metric="current_ratio",
            date="2024-12-31", company_ids=("1",), block="D",
        )
        with pytest.raises(grade.GradeError):
            grade.required_evidence(bad_restated_metric)

        bad_two_step = grade.AnswerRecord(
            qid="q3", status="answered", value=Decimal("1"), company=None,
            source="sec", qtype="two_step", metric="current_ratio",
            date="2025-12-31", company_ids=("1",), block="D", first_metric=None,
        )
        with pytest.raises(grade.GradeError):
            grade.required_evidence(bad_two_step)


class TestV2ValidationAndCrossFileChecks:
    def _run_v2(self, root: Path, tmp_path: Path, tag: str) -> tuple[int, str]:
        resp = tmp_path / f"resp_{tag}.jsonl"
        _write_jsonl(resp, [])
        out = tmp_path / f"out_{tag}"
        try:
            grade.score_run(root, "dev", resp, out, "chk", False, benchmark="v2")
            return 0, ""
        except grade.GradeError as exc:
            assert not out.exists()
            return 1, str(exc)

    def test_meta_version_mismatch_fails_for_v1_and_v2(self, tmp_path: Path) -> None:
        # v1 meta.json claiming version v2 -> error
        r1 = _make_bench(tmp_path / "v1_wrong_ver", _sample_answers(), _sample_facts())
        m1 = r1 / "benchmark" / "v1" / "meta.json"
        obj1 = json.loads(m1.read_text(encoding="utf-8"))
        obj1["version"] = "v2"
        m1.write_text(json.dumps(obj1) + "\n", encoding="utf-8", newline="\n")
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [])
        with pytest.raises(grade.GradeError):
            grade.score_run(r1, "dev", resp, tmp_path / "o1", "n", False, benchmark="v1")

        # v2 meta.json claiming version v1 -> error
        ans = [_v2_answer("q1", "direct", "sec", "total_assets", value="100", block="R")]
        r2 = _make_bench_v2(tmp_path / "v2_wrong_ver", ans, [])
        m2 = r2 / "benchmark" / "v2" / "meta.json"
        obj2 = json.loads(m2.read_text(encoding="utf-8"))
        obj2["version"] = "v1"
        m2.write_text(json.dumps(obj2) + "\n", encoding="utf-8", newline="\n")
        with pytest.raises(grade.GradeError):
            grade.score_run(r2, "dev", resp, tmp_path / "o2", "n", False, benchmark="v2")

        # invalid benchmark name directly to score_run (even when benchmark/v3 exists) -> error
        v3_dir = r2 / "benchmark" / "v3"
        v3_ans = v3_dir / "dev" / "answers.jsonl"
        v3_facts = v3_dir / "inputs" / "facts.csv"
        _write_jsonl(v3_ans, _sample_answers())
        _write_facts(v3_facts, _sample_facts())
        (v3_dir / "meta.json").write_text(
            json.dumps(
                {
                    "version": "v3",
                    "inputs": {"facts.csv": _sha256_file(v3_facts)},
                    "files": {"dev/answers.jsonl": _sha256_file(v3_ans)},
                }
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
        with pytest.raises(grade.GradeError):
            grade.score_run(r2, "dev", resp, tmp_path / "o3", "n", False, benchmark="v3")

    @pytest.mark.parametrize(
        "rel_path",
        ["dev/answers.jsonl", "dev/specs.jsonl", "dev/briefs.jsonl", "inputs/facts.csv"],
    )
    def test_missing_v2_file_or_sha_mismatch_fails(
        self, tmp_path: Path, rel_path: str
    ) -> None:
        ans = [_v2_answer("q1", "direct", "sec", "total_assets", value="100", block="R")]
        # Missing file
        r_miss = _make_bench_v2(tmp_path / "miss", ans, [["sec", "100", "total_assets", "100"]])
        (r_miss / "benchmark" / "v2" / rel_path).unlink()
        code_m, _ = self._run_v2(r_miss, tmp_path, "miss")
        assert code_m == 1

        # SHA-256 mismatch (keeping valid JSONL/CSV and cross-file agreement!)
        r_sha = _make_bench_v2(tmp_path / "sha", ans, [["sec", "100", "total_assets", "100"]])
        target = r_sha / "benchmark" / "v2" / rel_path
        text = target.read_text(encoding="utf-8")
        if rel_path == "dev/answers.jsonl":
            tampered = text.replace('"100"', '"101"', 1)
        elif rel_path == "dev/specs.jsonl":
            tampered = text.replace('"Company 100"', '"Company 100 Tampered"', 1)
        elif rel_path == "dev/briefs.jsonl":
            tampered = text.replace('"order"', '"chat"', 1)
        else:
            tampered = text.replace(",100\n", ",101\n", 1)
        assert tampered != text
        target.write_text(tampered, encoding="utf-8", newline="\n")
        code_s, _ = self._run_v2(r_sha, tmp_path, "sha")
        assert code_s == 1

    @pytest.mark.parametrize("missing_key", ["specs", "briefs", "facts_missing", "inputs_missing"])
    def test_v2_meta_missing_required_hash_entries_fails(
        self, tmp_path: Path, missing_key: str
    ) -> None:
        ans = [_v2_answer("q1", "direct", "sec", "total_assets", value="100", block="R")]
        root = _make_bench_v2(tmp_path / missing_key, ans, [])
        meta_path = root / "benchmark" / "v2" / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if missing_key == "specs":
            del meta["files"]["dev/specs.jsonl"]
        elif missing_key == "briefs":
            del meta["files"]["dev/briefs.jsonl"]
        elif missing_key == "facts_missing":
            del meta["inputs"]["facts.csv"]
        else:
            del meta["inputs"]
        meta_path.write_text(json.dumps(meta) + "\n", encoding="utf-8", newline="\n")
        code, _ = self._run_v2(root, tmp_path, missing_key)
        assert code == 1

    def test_specs_and_briefs_id_and_field_mismatches_fail_without_leaking_text(
        self, tmp_path: Path
    ) -> None:
        base_ans = [
            _v2_answer(
                "q1", "comparison", "sec", "total_assets",
                company="10", block="R", company_ids=["10", "20"],
            )
        ]

        # 1. Specs missing/extra ID
        bad_specs_id = [_default_spec_for_answer(base_ans[0])]
        bad_specs_id[0]["id"] = "q999"
        r1 = _make_bench_v2(tmp_path / "sid", base_ans, [], dev_specs=bad_specs_id)
        code1, msg1 = self._run_v2(r1, tmp_path, "sid")
        assert code1 == 1
        assert "SECRET_BRIEF_TEXT" not in msg1

        # 2. Briefs missing/extra ID
        bad_briefs_id = [_default_brief_for_answer(base_ans[0])]
        bad_briefs_id[0]["id"] = "q999"
        r2 = _make_bench_v2(tmp_path / "bid", base_ans, [], dev_briefs=bad_briefs_id)
        code2, msg2 = self._run_v2(r2, tmp_path, "bid")
        assert code2 == 1
        assert "SECRET_BRIEF_TEXT" not in msg2

        # 3. Duplicate ID in specs / briefs
        dup_specs = [_default_spec_for_answer(base_ans[0]), _default_spec_for_answer(base_ans[0])]
        r3 = _make_bench_v2(tmp_path / "sdup", base_ans, [], dev_specs=dup_specs)
        assert self._run_v2(r3, tmp_path, "sdup")[0] == 1

        dup_briefs = [_default_brief_for_answer(base_ans[0]), _default_brief_for_answer(base_ans[0])]
        r4 = _make_bench_v2(tmp_path / "bdup", base_ans, [], dev_briefs=dup_briefs)
        assert self._run_v2(r4, tmp_path, "bdup")[0] == 1

        # 4. Specs field mismatches: type, source, metric, date, company_ids order, company_ids value, malformed company
        for label, mut in (
            ("type", lambda s: s.update(type="direct")),
            ("source", lambda s: s.update(source="cvm")),
            ("metric", lambda s: s.update(metric="equity")),
            ("date", lambda s: s.update(date="2024-12-31")),
            ("order", lambda s: s.update(companies=list(reversed(s["companies"])))),
            ("cid", lambda s: s["companies"][0].update(company_id="999")),
            ("bad_comp", lambda s: s.update(companies=["10", "20"])),
            ("empty_cid", lambda s: s["companies"][0].update(company_id="")),
            ("no_comps", lambda s: s.update(companies="not-a-list")),
            ("int_comps", lambda s: s.update(companies=123)),
        ):
            sp = [_default_spec_for_answer(base_ans[0])]
            mut(sp[0])
            rx = _make_bench_v2(tmp_path / f"sp_{label}", base_ans, [], dev_specs=sp)
            code_x, msg_x = self._run_v2(rx, tmp_path, f"sp_{label}")
            assert code_x == 1
            assert "SECRET_BRIEF_TEXT" not in msg_x

        # Direct helper checks for _extract_spec_company_ids, _load_specs, _load_briefs, _two_step_correct_company
        with pytest.raises(grade.GradeError):
            grade._extract_spec_company_ids({"companies": [{"company_id": ""}]}, "ctx")
        with pytest.raises(grade.GradeError):
            grade._extract_spec_company_ids({"companies": [{"company_id": 123}]}, "ctx")

        unhash_sp = tmp_path / "unhash_specs.jsonl"
        _write_jsonl(unhash_sp, [{"id": ["q1"], "type": "direct"}])
        with pytest.raises(grade.GradeError):
            grade._load_specs(unhash_sp, [])

        unhash_br = tmp_path / "unhash_briefs.jsonl"
        _write_jsonl(unhash_br, [{"id": ["q1"], "words": "usual"}])
        with pytest.raises(grade.GradeError):
            grade._load_briefs(unhash_br, frozenset({"q1"}))

        empty_cids_ans = grade.AnswerRecord(
            qid="q-empty", status="answered", value=Decimal("1"), company=None,
            source="sec", qtype="two_step", metric="current_ratio",
            date="2025-12-31", company_ids=(), block="D", first_metric="total_assets",
        )
        with pytest.raises(grade.GradeError):
            grade._two_step_correct_company(empty_cids_ans, {})

        # 5. Invalid/missing words in briefs (must not leak brief ask text)
        for bad_words in ("unknown", "", None, 123):
            br = [_default_brief_for_answer(base_ans[0])]
            br[0]["words"] = bad_words
            rx = _make_bench_v2(tmp_path / f"bw_{bad_words}", base_ans, [], dev_briefs=br)
            code_w, msg_w = self._run_v2(rx, tmp_path, f"bw_{bad_words}")
            assert code_w == 1
            assert "SECRET_BRIEF_TEXT" not in msg_w

        # 6. Invalid/missing block in v2 answers
        for bad_block in ("X", "", None, 1):
            ba = [dict(base_ans[0], block=bad_block)]
            rx = _make_bench_v2(tmp_path / f"blk_{bad_block}", ba, [])
            assert self._run_v2(rx, tmp_path, f"blk_{bad_block}")[0] == 1

    def test_first_metric_extra_and_missing_rules(self, tmp_path: Path) -> None:
        # Extra first_metric on non-two_step/non-trap -> error
        for qtype, extra in (
            ("direct", {"value": "100"}),
            ("calculation", {"metric": "current_ratio", "value": "1.5"}),
            ("comparison", {"company": "10", "company_ids": ["10", "20"]}),
            ("no_answer", {"status": "no_answer"}),
            ("count", {"value": "2", "company_ids": ["10", "20"]}),
            ("cross", {"source": "both", "metric": "current_ratio", "company": "10", "company_ids": ["10", "20"]}),
            ("restated", {"source": "cvm", "value": "50", "date": "2024-12-31"}),
        ):
            kw: dict[str, Any] = {"source": "sec", "metric": "total_assets", **extra}
            ans = [_v2_answer("q1", qtype, **kw)]
            sp = [_default_spec_for_answer(ans[0], first_metric="total_assets")]
            root = _make_bench_v2(tmp_path / f"extra_{qtype}", ans, [], dev_specs=sp)
            assert self._run_v2(root, tmp_path, f"extra_{qtype}")[0] == 1

        # Missing / null / unknown first_metric on two_step and trap -> error
        for qtype, status, value in (
            ("two_step", "answered", "1.5"),
            ("trap", "no_answer", None),
        ):
            ans = [
                _v2_answer(
                    "q1", qtype, "sec", "current_ratio",
                    status=status, value=value, company_ids=["10", "20"],
                )
            ]
            for label, fm_mode in (("null", None), ("unknown", "bogus_metric"), ("omitted", "OMIT")):
                sp = [_default_spec_for_answer(ans[0], first_metric=None)]
                if fm_mode == "OMIT":
                    del sp[0]["first_metric"]
                else:
                    sp[0]["first_metric"] = fm_mode
                root = _make_bench_v2(tmp_path / f"miss_{qtype}_{label}", ans, [], dev_specs=sp)
                assert self._run_v2(root, tmp_path, f"miss_{qtype}_{label}")[0] == 1

    def test_both_source_restrictions_and_v2_types_rejected_in_v1(self, tmp_path: Path) -> None:
        # source="both" on non-cross in v2 -> error
        for qtype, extra in (
            ("direct", {"value": "100"}),
            ("comparison", {"company": "10", "company_ids": ["10", "20"]}),
            ("count", {"value": "1", "company_ids": ["10", "20"]}),
            ("two_step", {"metric": "current_ratio", "value": "1.5", "company_ids": ["10", "20"]}),
        ):
            kw: dict[str, Any] = {"metric": "total_assets", **extra}
            ans = [_v2_answer("q1", qtype, "both", **kw)]
            root = _make_bench_v2(tmp_path / f"both_{qtype}", ans, [])
            assert self._run_v2(root, tmp_path, f"both_{qtype}")[0] == 1

        # cross with source != "both" -> error
        ans_cross_sec = [_v2_answer("q1", "cross", "sec", "current_ratio", company="10", company_ids=["10", "20"])]
        r_cs = _make_bench_v2(tmp_path / "cross_sec", ans_cross_sec, [])
        assert self._run_v2(r_cs, tmp_path, "cross_sec")[0] == 1

        # restated with source != "cvm" -> error
        ans_rest_sec = [_v2_answer("q1", "restated", "sec", "total_assets", value="100", date="2024-12-31")]
        r_rs = _make_bench_v2(tmp_path / "rest_sec", ans_rest_sec, [])
        assert self._run_v2(r_rs, tmp_path, "rest_sec")[0] == 1

        # trap with status == "answered" -> error
        ans_trap_ans = [_v2_answer("q1", "trap", "sec", "current_ratio", status="answered", value="1.0", company_ids=["10", "20"])]
        r_ta = _make_bench_v2(tmp_path / "trap_ans", ans_trap_ans, [])
        assert self._run_v2(r_ta, tmp_path, "trap_ans")[0] == 1

        # Every v2 type or source="both" inside v1 -> error
        resp = tmp_path / "empty.jsonl"
        _write_jsonl(resp, [])
        for label, row in (
            ("two_step", _v2_answer("q1", "two_step", "sec", "current_ratio", value="1.5")),
            ("count", _v2_answer("q1", "count", "sec", "net_income", value="1")),
            ("cross", _v2_answer("q1", "cross", "both", "current_ratio", company="10")),
            ("restated", _v2_answer("q1", "restated", "cvm", "total_assets", value="100", date="2024-12-31")),
            ("trap", _v2_answer("q1", "trap", "sec", "current_ratio", status="no_answer")),
            ("both_source", _v2_answer("q1", "comparison", "both", "total_assets", company="10")),
        ):
            r_v1 = _make_bench(tmp_path / f"v1_{label}", [row], [])
            with pytest.raises(grade.GradeError):
                grade.score_run(r_v1, "dev", resp, tmp_path / f"o_v1_{label}", "n", False, benchmark="v1")


class TestV2ReportExamLogAndCompare:
    def test_v2_summary_key_order_by_block_by_words_and_stdout(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Include all 9 types, all 3 sources, both blocks (R, D), and all 3 words groups
        answers = [
            _v2_answer("q1", "direct", "sec", "total_assets", value="100", block="R"),
            _v2_answer("q2", "calculation", "cvm", "current_ratio", value="1.5", block="R"),
            _v2_answer("q3", "comparison", "sec", "total_assets", company="1", block="R", company_ids=["1", "2"]),
            _v2_answer("q4", "no_answer", "cvm", "total_assets", status="no_answer", block="R", date="2022-12-31"),
            _v2_answer("q5", "two_step", "sec", "current_ratio", value="2.0", block="D", company_ids=["10", "20"]),
            _v2_answer("q6", "count", "cvm", "net_income", value="2", block="D", company_ids=["1", "2"]),
            _v2_answer("q7", "cross", "both", "current_ratio", company="10", block="D", company_ids=["10", "20", "11", "22"]),
            _v2_answer("q8", "restated", "cvm", "equity", value="50", block="D", date="2024-12-31"),
            _v2_answer("q9", "trap", "sec", "current_ratio", status="no_answer", block="D", company_ids=["1", "2"]),
        ]
        words_seq = ["described", "usual", "other_name", "usual", "other_name", "described", "usual", "other_name", "described"]
        briefs = [_default_brief_for_answer(a, words=w) for a, w in zip(answers, words_seq)]
        root = _make_bench_v2(tmp_path / "repo", answers, [], dev_briefs=briefs)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(
            resp,
            [
                {"id": "q1", "response": _resp("answered", value="100")},
                {"id": "q2", "response": _resp("answered", value="1.5")},
                {"id": "q3", "response": _resp("answered", company="1")},
                {"id": "q4", "response": _resp("no_answer")},
                {"id": "q5", "response": _resp("answered", value="2.0")},
                {"id": "q6", "response": _resp("answered", value="2.0")},
                {"id": "q7", "response": _resp("answered", company="10")},
                {"id": "q8", "response": _resp("answered", value="50")},
                {"id": "q9", "response": _resp("answered", value="1.0")},  # invented on trap
            ],
        )
        out = tmp_path / "out"
        code = grade.main(
            [
                "score",
                "--benchmark",
                "v2",
                "--split",
                "dev",
                "--responses",
                str(resp),
                "--out",
                str(out),
                "--name",
                "v2-sys",
            ],
            root=root,
        )
        stdout = capsys.readouterr().out
        assert code == 0

        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        keys = list(summary.keys())
        assert keys == [
            "name",
            "split",
            "benchmark",
            "hits",
            "total",
            "accuracy",
            "ci95",
            "outcomes",
            "details",
            "by_type",
            "by_source",
            "by_type_and_source",
            "by_block",
            "by_words",
            "invented_rate",
            "gave_up_rate",
            "evidence",
            "responses_sha256",
            "answers_sha256",
            "grader_sha256",
        ]
        assert summary["benchmark"] == "v2"
        assert summary["hits"] == 8
        assert summary["total"] == 9
        assert summary["invented_rate"] == pytest.approx(1 / 2)  # q4 correct, q9 trap invented

        assert list(summary["by_type"].keys()) == [
            "direct",
            "calculation",
            "comparison",
            "no_answer",
            "two_step",
            "count",
            "cross",
            "restated",
            "trap",
        ]
        assert list(summary["by_source"].keys()) == ["sec", "cvm", "both"]
        assert list(summary["by_type_and_source"].keys()) == [
            "direct/sec",
            "calculation/cvm",
            "comparison/sec",
            "no_answer/cvm",
            "two_step/sec",
            "count/cvm",
            "cross/both",
            "restated/cvm",
            "trap/sec",
        ]
        assert list(summary["by_block"].keys()) == ["R", "D"]
        assert summary["by_block"]["R"]["hits"] == 4
        assert summary["by_block"]["R"]["total"] == 4
        assert summary["by_block"]["D"]["hits"] == 4
        assert summary["by_block"]["D"]["total"] == 5

        assert list(summary["by_words"].keys()) == ["usual", "other_name", "described"]
        assert summary["by_words"]["usual"]["hits"] == 3
        assert summary["by_words"]["usual"]["total"] == 3
        assert summary["by_words"]["other_name"]["hits"] == 3
        assert summary["by_words"]["other_name"]["total"] == 3
        assert summary["by_words"]["described"]["hits"] == 2
        assert summary["by_words"]["described"]["total"] == 3

        assert "  By type:\n" in stdout
        assert "  By source:\n" in stdout
        assert "  By block:\n" in stdout
        assert "  By words:\n" in stdout
        assert stdout.index("By type:") < stdout.index("By source:") < stdout.index("By block:") < stdout.index("By words:")

    def test_v1_summary_keeps_v1_keys_and_no_block_or_words_in_stdout(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _make_bench(tmp_path / "repo", _sample_answers(), _sample_facts())
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [])
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--benchmark",
                    "v1",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "v1-chk",
                ],
                root=root,
            )
            == 0
        )
        with pytest.raises(SystemExit) as exc_info:
            grade.main(
                [
                    "score",
                    "--benchmark",
                    "v3",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp),
                    "--out",
                    str(tmp_path / "out_v3"),
                    "--name",
                    "v3-chk",
                ],
                root=root,
            )
        assert exc_info.value.code != 0
        stdout = capsys.readouterr().out
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        assert list(summary.keys()) == [
            "name",
            "split",
            "benchmark",
            "hits",
            "total",
            "accuracy",
            "ci95",
            "outcomes",
            "details",
            "by_type",
            "by_source",
            "by_type_and_source",
            "invented_rate",
            "gave_up_rate",
            "evidence",
            "responses_sha256",
            "answers_sha256",
            "grader_sha256",
        ]
        assert summary["benchmark"] == "v1"
        assert list(summary["by_type"].keys()) == ["direct", "calculation", "comparison", "no_answer"]
        assert list(summary["by_source"].keys()) == ["sec", "cvm"]
        assert "By block:" not in stdout
        assert "By words:" not in stdout

    def test_exam_runs_jsonl_records_v2_benchmark_after_name(self, tmp_path: Path) -> None:
        exam_ans = [_v2_answer("v2-exam-001", "trap", "sec", "current_ratio", status="no_answer", company_ids=["1", "2"])]
        dev_ans = [_v2_answer("v2-dev-001", "direct", "sec", "total_assets", value="100", block="R")]
        root = _make_bench_v2(tmp_path / "repo", dev_ans, [], exam_answers=exam_ans)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": "v2-exam-001", "response": _resp("no_answer")}])
        out = tmp_path / "out"
        assert (
            grade.main(
                [
                    "score",
                    "--benchmark",
                    "v2",
                    "--split",
                    "exam",
                    "--responses",
                    str(resp),
                    "--out",
                    str(out),
                    "--name",
                    "agent-v2",
                    "--confirm-exam",
                ],
                root=root,
            )
            == 0
        )
        entry = json.loads((root / "results" / "exam_runs.jsonl").read_text(encoding="utf-8").strip())
        assert list(entry.keys()) == [
            "utc",
            "name",
            "benchmark",
            "responses_sha256",
            "answers_sha256",
            "grader_sha256",
            "hits",
            "total",
        ]
        assert entry["name"] == "agent-v2"
        assert entry["benchmark"] == "v2"
        assert entry["hits"] == 1
        assert entry["total"] == 1

    def test_compare_between_benchmarks_and_legacy_v1_default(self, tmp_path: Path) -> None:
        def _mk(name: str, summary_obj: dict[str, Any]) -> Path:
            d = tmp_path / name
            d.mkdir()
            _write_jsonl(d / "graded.jsonl", [{"id": "q1", "outcome": "correct", "detail": None, "evidence_ok": None}])
            (d / "summary.json").write_text(json.dumps(summary_obj) + "\n", encoding="utf-8", newline="\n")
            return d

        d_legacy = _mk("legacy", {"name": "Legacy", "split": "dev", "hits": 1, "total": 1})
        d_v1 = _mk("v1", {"name": "V1", "split": "dev", "benchmark": "v1", "hits": 1, "total": 1})
        d_v2a = _mk("v2a", {"name": "V2A", "split": "dev", "benchmark": "v2", "hits": 1, "total": 1})
        d_v2b = _mk("v2b", {"name": "V2B", "split": "dev", "benchmark": "v2", "hits": 1, "total": 1})
        d_bad = _mk("bad", {"name": "Bad", "split": "dev", "benchmark": "v3", "hits": 1, "total": 1})

        # Legacy (no benchmark key) == v1 -> OK
        assert grade.main(["compare", str(d_legacy), str(d_v1)]) == 0
        # v2 vs v2 -> OK
        assert grade.main(["compare", str(d_v2a), str(d_v2b)]) == 0
        # v1 vs v2 -> FAIL
        assert grade.main(["compare", str(d_v1), str(d_v2a)]) == 1
        # legacy (implicit v1) vs v2 -> FAIL
        assert grade.main(["compare", str(d_legacy), str(d_v2a)]) == 1
        assert grade.main(["compare", str(d_v2a), str(d_legacy)]) == 1
        # invalid benchmark value in summary -> FAIL (even when both summaries share the same bad value)
        d_null = _mk("null_bench", {"name": "NullB", "split": "dev", "benchmark": None, "hits": 1, "total": 1})
        assert grade.main(["compare", str(d_bad), str(d_v1)]) == 1
        assert grade.main(["compare", str(d_bad), str(d_bad)]) == 1
        assert grade.main(["compare", str(d_null), str(d_null)]) == 1


def test_score_real_v2_dev_all_60_correct(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Grade benchmark/v2/dev with all 60 exact answers and required evidence: 60/60."""
    v2_dev = REPO / "benchmark" / "v2" / "dev"
    answers = [
        json.loads(line)
        for line in (v2_dev / "answers.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    specs_by_id = {
        obj["id"]: obj
        for obj in (
            json.loads(line)
            for line in (v2_dev / "specs.jsonl").read_text(encoding="utf-8").splitlines()
        )
    }

    responses: list[dict[str, Any]] = []
    for ans in answers:
        qid = ans["id"]
        if ans["status"] == "no_answer":
            responses.append({"id": qid, "response": _resp("no_answer")})
            continue
        rec = grade.AnswerRecord(
            qid=qid,
            status=ans["status"],
            value=Decimal(ans["value"]) if ans["value"] is not None else None,
            company=ans["company"],
            source=ans["source"],
            qtype=ans["type"],
            metric=ans["metric"],
            date=ans["date"],
            company_ids=tuple(ans["company_ids"]),
            block=ans["block"],
            first_metric=specs_by_id[qid]["first_metric"],
        )
        ev = [
            {"source": s, "account": a, "period": p}
            for s, a, p in sorted(grade.required_evidence(rec))
        ]
        responses.append(
            {
                "id": qid,
                "response": _resp(
                    "answered",
                    value=ans["value"],
                    company=ans["company"],
                    evidence=ev,
                ),
            }
        )

    resp_path = tmp_path / "perfect_v2_dev.jsonl"
    _write_jsonl(resp_path, responses)
    out = tmp_path / "v2_dev_out"

    code = grade.main(
        [
            "score",
            "--benchmark",
            "v2",
            "--split",
            "dev",
            "--responses",
            str(resp_path),
            "--out",
            str(out),
            "--name",
            "perfect-v2",
        ],
        root=REPO,
    )
    stdout = capsys.readouterr().out
    assert code == 0

    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["benchmark"] == "v2"
    assert summary["hits"] == 60
    assert summary["total"] == 60
    assert summary["accuracy"] == 1.0
    assert summary["outcomes"]["correct"] == 60
    assert summary["evidence"] == {"ok": 46, "total": 46}
    assert summary["invented_rate"] == 0.0
    assert summary["gave_up_rate"] == 0.0
    assert summary["by_block"]["R"]["hits"] == 40
    assert summary["by_block"]["R"]["total"] == 40
    assert summary["by_block"]["D"]["hits"] == 20
    assert summary["by_block"]["D"]["total"] == 20
    assert summary["by_words"]["usual"]["hits"] == 20
    assert summary["by_words"]["other_name"]["hits"] == 20
    assert summary["by_words"]["described"]["hits"] == 20
    assert list(summary["by_type"].keys()) == [
        "direct",
        "calculation",
        "comparison",
        "no_answer",
        "two_step",
        "count",
        "cross",
        "restated",
        "trap",
    ]
    assert list(summary["by_source"].keys()) == ["sec", "cvm", "both"]
    assert "By block:" in stdout
    assert "By words:" in stdout


class TestP30ForbiddenOutPaths:
    @pytest.mark.parametrize("split", ["dev", "exam"])
    @pytest.mark.parametrize(
        "rel_out",
        [
            "results",
            "results/.",
            "results/uno/..",
            "./results",
            "results/exam_runs.jsonl",
            "results/exam_runs.jsonl/.",
            "results/exam_runs.jsonl/sub",
            "results/exam_runs.jsonl/a/b",
            "results/uno/../exam_runs.jsonl",
            "results/uno/../exam_runs.jsonl/sub",
            "results/exam_runs.jsonl/..",
        ],
    )
    def test_refuses_forbidden_out_before_reading_or_creating_anything(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        split: str,
        rel_out: str,
    ) -> None:
        # Empty root with NO benchmark/ and NO responses file: must fail on --out BEFORE reading meta.json
        empty_root = tmp_path / "empty_repo"
        empty_root.mkdir()
        monkeypatch.chdir(empty_root)
        with pytest.raises(grade.GradeError, match="results|exam_runs"):
            grade.score_run(
                root=empty_root,
                split=split,
                responses_path=empty_root / "does_not_exist.jsonl",
                out_dir=Path(rel_out),
                name="p30-test",
                confirm_exam=(split == "exam"),
            )
        assert not (empty_root / "results").exists()

        # Also test with absolute path and valid benchmark (both fresh results/ and existing exam_runs.jsonl)
        answers = _sample_answers()
        valid_root = _make_bench(tmp_path / "valid_repo", answers, _sample_facts(), exam_answers=answers)
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(resp_path, [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}])

        abs_out = Path(str(valid_root) + "/" + rel_out)
        with pytest.raises(grade.GradeError, match="results|exam_runs"):
            grade.score_run(
                root=valid_root,
                split=split,
                responses_path=resp_path,
                out_dir=abs_out,
                name="p30-fresh",
                confirm_exam=(split == "exam"),
            )
        assert not (valid_root / "results").exists()

        # Seed a real exam run into results/uno so results/ and results/exam_runs.jsonl exist
        grade.score_run(
            root=valid_root,
            split="exam",
            responses_path=resp_path,
            out_dir=valid_root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        exam_log = valid_root / "results" / "exam_runs.jsonl"
        orig_log_bytes = exam_log.read_bytes()

        with pytest.raises(grade.GradeError, match="results|exam_runs"):
            grade.score_run(
                root=valid_root,
                split=split,
                responses_path=resp_path,
                out_dir=abs_out,
                name="p30-existing",
                confirm_exam=(split == "exam"),
            )
        assert exam_log.read_bytes() == orig_log_bytes

    def test_allowed_paths_under_results_still_work_in_both_splits(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        answers = _sample_answers()
        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        resp = tmp_path / "r.jsonl"
        _write_jsonl(resp, [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}])
        monkeypatch.chdir(root)

        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "exam",
                    "--confirm-exam",
                    "--responses",
                    str(resp),
                    "--out",
                    "results/uno",
                    "--name",
                    "ok-exam",
                ],
                root=root,
            )
            == 0
        )
        assert (root / "results" / "uno" / "summary.json").is_file()
        assert (root / "results" / "exam_runs.jsonl").is_file()

        # Sibling starting with exam_runs.jsonl also works
        assert (
            grade.main(
                [
                    "score",
                    "--split",
                    "dev",
                    "--responses",
                    str(resp),
                    "--out",
                    "results/exam_runs.jsonl.bak",
                    "--name",
                    "ok-sibling",
                ],
                root=root,
            )
            == 0
        )
        assert (root / "results" / "exam_runs.jsonl.bak" / "summary.json").is_file()

    @staticmethod
    def _assert_rule_4(
        root: Path,
        split: str,
        resp_path: Path,
        out_arg: str,
        name: str,
        capsys: pytest.CaptureFixture[str],
    ) -> int:
        exam_log = root / "results" / "exam_runs.jsonl"
        had_log_file = exam_log.is_file()
        orig_log_bytes = exam_log.read_bytes() if had_log_file else None
        orig_line_count = len(orig_log_bytes.splitlines()) if orig_log_bytes is not None else 0

        argv = [
            "score",
            "--split",
            split,
            "--responses",
            str(resp_path),
            "--out",
            out_arg,
            "--name",
            name,
        ]
        if split == "exam":
            argv.append("--confirm-exam")

        code = grade.main(argv, root=root)
        captured = capsys.readouterr()
        assert code in (0, 1)

        if code == 1:
            assert "FAIL" in captured.err
            if had_log_file:
                assert exam_log.read_bytes() == orig_log_bytes
            else:
                assert not exam_log.is_file()
        else:
            out_path = Path(out_arg)
            assert (out_path / "graded.jsonl").is_file()
            assert (out_path / "summary.json").is_file()
            if split == "exam":
                assert exam_log.is_file()
                new_bytes = exam_log.read_bytes()
                if orig_log_bytes is not None:
                    assert new_bytes.startswith(orig_log_bytes)
                lines = new_bytes.decode("utf-8").splitlines()
                assert len(lines) == orig_line_count + 1
                assert json.loads(lines[-1])["name"] == name
            else:
                if had_log_file:
                    assert exam_log.read_bytes() == orig_log_bytes
                else:
                    assert not exam_log.is_file()
        return code

    @staticmethod
    def _assert_can_score_other_out(
        root: Path,
        split: str,
        resp_path: Path,
        other_out: Path,
        name: str,
    ) -> None:
        exam_log = root / "results" / "exam_runs.jsonl"
        orig_lines = (
            len(exam_log.read_bytes().splitlines()) if exam_log.is_file() else 0
        )
        argv = [
            "score",
            "--split",
            split,
            "--responses",
            str(resp_path),
            "--out",
            str(other_out),
            "--name",
            name,
        ]
        if split == "exam":
            argv.append("--confirm-exam")
        assert grade.main(argv, root=root) == 0
        assert (other_out / "graded.jsonl").is_file()
        assert (other_out / "summary.json").is_file()
        if split == "exam":
            assert exam_log.is_file()
            lines = exam_log.read_text(encoding="utf-8").splitlines()
            assert len(lines) == orig_lines + 1
            assert json.loads(lines[-1])["name"] == name
        else:
            actual_lines = (
                len(exam_log.read_bytes().splitlines()) if exam_log.is_file() else 0
            )
            assert actual_lines == orig_lines

    @pytest.mark.parametrize("split", ["dev", "exam"])
    @pytest.mark.parametrize(
        "rel_out",
        [
            "results.",
            "results ",
            "results...",
            "results. .",
            "results./",
            "results/...",
            "results./exam_runs.jsonl",
            "results/exam_runs.jsonl.",
            "results/exam_runs.jsonl ",
            "results/exam_runs.jsonl./x",
            "results/exam_runs.jsonl /x",
            "results /uno",
            "results /exam_runs.jsonl",
        ],
    )
    def test_windows_dots_and_spaces_follow_rule_4(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        split: str,
        rel_out: str,
    ) -> None:
        answers = _sample_answers()
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )

        # Before results/ exists
        fresh_root = _make_bench(
            tmp_path / "fresh_repo", answers, _sample_facts(), exam_answers=answers
        )
        monkeypatch.chdir(fresh_root)
        self._assert_rule_4(fresh_root, split, resp_path, rel_out, "win-fresh", capsys)

        # After results/ and exam_runs.jsonl exist
        seeded_root = _make_bench(
            tmp_path / "seeded_repo", answers, _sample_facts(), exam_answers=answers
        )
        grade.score_run(
            root=seeded_root,
            split="exam",
            responses_path=resp_path,
            out_dir=seeded_root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        monkeypatch.chdir(seeded_root)
        code = self._assert_rule_4(
            seeded_root, split, resp_path, rel_out, "win-existing", capsys
        )
        if code == 1:
            self._assert_can_score_other_out(
                seeded_root, split, resp_path, seeded_root / "results" / "recovered", "after-weird"
            )

    @pytest.mark.parametrize("split", ["dev", "exam"])
    @pytest.mark.parametrize(
        "kind",
        [
            "ext_results",
            "ext_log",
            "ext_log_sub",
            "dev_results",
        ],
    )
    def test_windows_extended_and_device_prefixes_follow_rule_4(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        split: str,
        kind: str,
    ) -> None:
        answers = _sample_answers()
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )

        def _make_target(repo: Path) -> str:
            resolved_root = repo.resolve()
            paths_by_kind = {
                "ext_results": f"\\\\?\\{resolved_root}\\results",
                "ext_log": f"\\\\?\\{resolved_root}\\results\\exam_runs.jsonl",
                "ext_log_sub": f"\\\\?\\{resolved_root}\\results\\exam_runs.jsonl\\sub",
                "dev_results": f"\\\\.\\{resolved_root}\\results",
            }
            return paths_by_kind[kind]

        # Before results/ exists
        fresh_root = _make_bench(
            tmp_path / "fresh_repo", answers, _sample_facts(), exam_answers=answers
        )
        monkeypatch.chdir(fresh_root)
        self._assert_rule_4(
            fresh_root, split, resp_path, _make_target(fresh_root), "prefix-fresh", capsys
        )

        # After results/ and exam_runs.jsonl exist
        seeded_root = _make_bench(
            tmp_path / "seeded_repo", answers, _sample_facts(), exam_answers=answers
        )
        grade.score_run(
            root=seeded_root,
            split="exam",
            responses_path=resp_path,
            out_dir=seeded_root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        monkeypatch.chdir(seeded_root)
        code = self._assert_rule_4(
            seeded_root,
            split,
            resp_path,
            _make_target(seeded_root),
            "prefix-existing",
            capsys,
        )
        if code == 1:
            self._assert_can_score_other_out(
                seeded_root, split, resp_path, seeded_root / "results" / "recovered", "after-prefix"
            )

    @pytest.mark.parametrize("split", ["dev", "exam"])
    def test_short_name_of_existing_exam_runs_follows_rule_4(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        split: str,
    ) -> None:
        if os.name != "nt":
            pytest.skip("Windows 8.3 short names only exist on Windows")

        answers = _sample_answers()
        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(resp_path, [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}])
        grade.score_run(
            root=root,
            split="exam",
            responses_path=resp_path,
            out_dir=root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        exam_log = root / "results" / "exam_runs.jsonl"
        buf = ctypes.create_unicode_buffer(1024)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(exam_log), buf, len(buf))
        if length == 0:
            pytest.skip("GetShortPathNameW failed on this host")
        short_name = Path(buf.value).name
        if short_name.casefold() == "exam_runs.jsonl":
            pytest.skip("8.3 short names are disabled on this volume")

        monkeypatch.chdir(root)
        for idx, target in enumerate(
            (
                str(Path("results") / short_name),
                str(Path("results") / short_name / "sub"),
                f"\\\\?\\{root.resolve()}\\results\\{short_name}",
            )
        ):
            code = self._assert_rule_4(root, split, resp_path, target, f"short-{idx}", capsys)
            assert code == 1
        self._assert_can_score_other_out(
            root, split, resp_path, root / "results" / "recovered", "after-short"
        )

    @pytest.mark.parametrize("split", ["dev", "exam"])
    @pytest.mark.parametrize(
        "rel_out",
        [
            "results/uno",
            "results/a/b",
            "results/exam_runs",
            "results/exam_runs.jsonl2",
            "results/exam_runs.jsonl.bak",
            "outside_dir",
            "sub/results",
            "results~",
        ],
    )
    def test_allowed_out_paths_work_in_both_splits(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        split: str,
        rel_out: str,
    ) -> None:
        answers = _sample_answers()
        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(resp_path, [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}])
        monkeypatch.chdir(root)

        argv = [
            "score",
            "--split",
            split,
            "--responses",
            str(resp_path),
            "--out",
            rel_out,
            "--name",
            "allowed-ok",
        ]
        if split == "exam":
            argv.append("--confirm-exam")
        assert grade.main(argv, root=root) == 0
        out_path = root / rel_out
        assert (out_path / "summary.json").is_file()
        assert (out_path / "graded.jsonl").is_file()
        assert (root / "results" / "exam_runs.jsonl").is_file() == (split == "exam")

    def test_removed_windows_canonicalization_helpers_and_socket(self) -> None:
        for attr in (
            "_normalize_windows_prefix",
            "_strip_win_component",
            "_canonical_path",
            "_local_hostnames",
            "_WIN_UNC_PREFIX_RE",
            "_WIN_DEVICE_DRIVE_RE",
            "_WIN_ADMIN_SHARE_RE",
            "socket",
        ):
            assert not hasattr(grade, attr), f"unexpected attribute {attr!r} still in grade"

    @pytest.mark.parametrize("split", ["dev", "exam"])
    def test_score_order_creates_out_dir_before_exam_log_and_writes_files_after(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        split: str,
    ) -> None:
        answers = _sample_answers()
        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )
        target_out = tmp_path / "nested_parent" / "run_out"
        exam_log = root / "results" / "exam_runs.jsonl"
        events: list[str] = []

        orig_build_summary = grade.build_summary
        orig_mkdir = Path.mkdir
        orig_append = grade._append_exam_run
        orig_write_out = grade._write_score_outputs

        def _spy_build_summary(*args: Any, **kwargs: Any) -> dict[str, Any]:
            assert not target_out.exists()
            assert not exam_log.exists()
            events.append("build_summary")
            return orig_build_summary(*args, **kwargs)

        def _spy_mkdir(self_path: Path, *args: Any, **kwargs: Any) -> None:
            if (
                self_path == target_out
                and kwargs.get("parents") is True
                and kwargs.get("exist_ok") is False
            ):
                assert not exam_log.exists()
                events.append("mkdir_out")
            orig_mkdir(self_path, *args, **kwargs)

        def _spy_append(*args: Any, **kwargs: Any) -> None:
            assert target_out.is_dir()
            assert not (target_out / "graded.jsonl").exists()
            assert not (target_out / "summary.json").exists()
            events.append("append_exam_run")
            orig_append(*args, **kwargs)

        def _spy_write_out(out_dir: Path, graded: Any, summary: Any) -> None:
            assert out_dir.is_dir()
            if split == "exam":
                assert exam_log.is_file()
            events.append("write_score_outputs")
            orig_write_out(out_dir, graded, summary)

        monkeypatch.setattr(grade, "build_summary", _spy_build_summary)
        monkeypatch.setattr(Path, "mkdir", _spy_mkdir)
        monkeypatch.setattr(grade, "_append_exam_run", _spy_append)
        monkeypatch.setattr(grade, "_write_score_outputs", _spy_write_out)

        argv = [
            "score",
            "--split",
            split,
            "--responses",
            str(resp_path),
            "--out",
            str(target_out),
            "--name",
            "order-check",
        ]
        if split == "exam":
            argv.append("--confirm-exam")
        assert grade.main(argv, root=root) == 0

        expected = (
            ["build_summary", "mkdir_out", "append_exam_run", "write_score_outputs"]
            if split == "exam"
            else ["build_summary", "mkdir_out", "write_score_outputs"]
        )
        assert events == expected
        assert (target_out / "graded.jsonl").is_file()
        assert (target_out / "summary.json").is_file()

        # Grading error (unknown id) fails BEFORE creating out_dir or its parents
        bad_resp = tmp_path / "bad.jsonl"
        _write_jsonl(bad_resp, [{"id": "unknown-999", "response": _resp("no_answer")}])
        bad_parent = tmp_path / "never_created_parent"
        bad_out = bad_parent / "run_out"
        bad_argv = [
            "score",
            "--split",
            split,
            "--responses",
            str(bad_resp),
            "--out",
            str(bad_out),
            "--name",
            "bad-check",
        ]
        if split == "exam":
            bad_argv.append("--confirm-exam")
        assert grade.main(bad_argv, root=root) == 1
        assert not bad_parent.exists()

    @pytest.mark.parametrize("split", ["dev", "exam"])
    def test_existing_out_dir_refused_before_reading_and_on_mkdir_race(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        split: str,
    ) -> None:
        # 1. Existing --out refused before reading meta.json
        empty_root = tmp_path / "empty_repo"
        empty_root.mkdir()
        existing = tmp_path / "already_there"
        existing.mkdir()
        with pytest.raises(grade.GradeError, match="already exists"):
            grade.score_run(
                root=empty_root,
                split=split,
                responses_path=empty_root / "missing.jsonl",
                out_dir=existing,
                name="exists-early",
                confirm_exam=(split == "exam"),
            )

        # 2. If --out appears between validation and mkdir, mkdir(exist_ok=False) refuses it
        answers = _sample_answers()
        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )
        raced_out = tmp_path / "raced_out"
        sentinel = raced_out / "summary.json"
        orig_build_summary = grade.build_summary

        def _create_during_summary(*args: Any, **kwargs: Any) -> dict[str, Any]:
            raced_out.mkdir()
            sentinel.write_text("KEEP\n", encoding="utf-8", newline="\n")
            return orig_build_summary(*args, **kwargs)

        monkeypatch.setattr(grade, "build_summary", _create_during_summary)
        argv = [
            "score",
            "--split",
            split,
            "--responses",
            str(resp_path),
            "--out",
            str(raced_out),
            "--name",
            "race-test",
        ]
        if split == "exam":
            argv.append("--confirm-exam")
        assert grade.main(argv, root=root) == 1
        assert "FAIL" in capsys.readouterr().err
        assert sentinel.read_text(encoding="utf-8") == "KEEP\n"
        assert not (root / "results" / "exam_runs.jsonl").exists()

        monkeypatch.setattr(grade, "build_summary", orig_build_summary)
        self._assert_can_score_other_out(
            root, split, resp_path, root / "results" / "recovered", "after-race"
        )

    @pytest.mark.parametrize("split", ["dev", "exam"])
    def test_parent_is_file_fails_without_logging_and_allows_other_out(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        split: str,
    ) -> None:
        answers = _sample_answers()
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )

        # Fresh repo (no results/ yet)
        fresh_root = _make_bench(
            tmp_path / "fresh_repo", answers, _sample_facts(), exam_answers=answers
        )
        blocker_fresh = fresh_root / "parent_file"
        blocker_fresh.write_text("NOT_A_DIR\n", encoding="utf-8", newline="\n")
        code = self._assert_rule_4(
            fresh_root,
            split,
            resp_path,
            str(blocker_fresh / "sub" / "out"),
            "parent-file-fresh",
            capsys,
        )
        assert code == 1
        assert blocker_fresh.read_text(encoding="utf-8") == "NOT_A_DIR\n"
        self._assert_can_score_other_out(
            fresh_root, split, resp_path, fresh_root / "results" / "recovered", "after-file-fresh"
        )

        # Seeded repo (exam_runs.jsonl already exists with 1 line)
        seeded_root = _make_bench(
            tmp_path / "seeded_repo", answers, _sample_facts(), exam_answers=answers
        )
        grade.score_run(
            root=seeded_root,
            split="exam",
            responses_path=resp_path,
            out_dir=seeded_root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        blocker_seeded = seeded_root / "results" / "blocker_file"
        blocker_seeded.write_text("KEEP\n", encoding="utf-8", newline="\n")
        code = self._assert_rule_4(
            seeded_root,
            split,
            resp_path,
            str(blocker_seeded / "out"),
            "parent-file-seeded",
            capsys,
        )
        assert code == 1
        assert blocker_seeded.read_text(encoding="utf-8") == "KEEP\n"
        self._assert_can_score_other_out(
            seeded_root, split, resp_path, seeded_root / "results" / "dos", "after-file-seeded"
        )

    @pytest.mark.parametrize("split", ["dev", "exam"])
    def test_path_too_long_fails_without_logging_and_allows_other_out(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        split: str,
    ) -> None:
        answers = _sample_answers()
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )

        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        grade.score_run(
            root=root,
            split="exam",
            responses_path=resp_path,
            out_dir=root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        too_long_out = root / ("a" * 300)
        code = self._assert_rule_4(
            root, split, resp_path, str(too_long_out), "too-long", capsys
        )
        assert code == 1
        self._assert_can_score_other_out(
            root, split, resp_path, root / "results" / "recovered", "after-too-long"
        )

    @pytest.mark.parametrize("split", ["dev", "exam"])
    def test_cannot_create_out_dir_fails_without_logging_and_allows_other_out(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        split: str,
    ) -> None:
        answers = _sample_answers()
        root = _make_bench(tmp_path / "repo", answers, _sample_facts(), exam_answers=answers)
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )
        grade.score_run(
            root=root,
            split="exam",
            responses_path=resp_path,
            out_dir=root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        blocked_out = root / "results" / "blocked_out"
        orig_mkdir = Path.mkdir

        def _deny_blocked_out(self_path: Path, *args: Any, **kwargs: Any) -> None:
            if self_path == blocked_out:
                raise PermissionError("cannot create output directory")
            orig_mkdir(self_path, *args, **kwargs)

        monkeypatch.setattr(Path, "mkdir", _deny_blocked_out)
        code = self._assert_rule_4(
            root, split, resp_path, str(blocked_out), "blocked-mkdir", capsys
        )
        assert code == 1
        assert not blocked_out.exists()

        monkeypatch.setattr(Path, "mkdir", orig_mkdir)
        self._assert_can_score_other_out(
            root, split, resp_path, root / "results" / "recovered", "after-blocked-mkdir"
        )

    def test_cannot_append_exam_log_removes_created_out_dir_and_allows_other_out(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        answers = _sample_answers()
        resp_path = tmp_path / "r.jsonl"
        _write_jsonl(
            resp_path,
            [{"id": answers[0]["id"], "response": _resp("answered", value="5000000")}],
        )

        # 1. Real filesystem failure: results/exam_runs.jsonl is a directory
        real_root = _make_bench(
            tmp_path / "real_repo", answers, _sample_facts(), exam_answers=answers
        )
        blocking_log_dir = real_root / "results" / "exam_runs.jsonl"
        blocking_log_dir.mkdir(parents=True)
        nested_parent = tmp_path / "nested_parent"
        nested_out = nested_parent / "run_out"

        code = grade.main(
            [
                "score",
                "--split",
                "exam",
                "--confirm-exam",
                "--responses",
                str(resp_path),
                "--out",
                str(nested_out),
                "--name",
                "log-is-dir",
            ],
            root=real_root,
        )
        captured = capsys.readouterr()
        assert code == 1
        assert "FAIL" in captured.err
        assert not nested_out.exists()
        assert not blocking_log_dir.is_file()

        blocking_log_dir.rmdir()
        self._assert_can_score_other_out(
            real_root, "exam", resp_path, real_root / "results" / "recovered", "after-log-dir"
        )

        # 2. Seeded repo + _append_exam_run raises OSError: out_dir removed, existing log untouched
        seeded_root = _make_bench(
            tmp_path / "seeded_repo", answers, _sample_facts(), exam_answers=answers
        )
        grade.score_run(
            root=seeded_root,
            split="exam",
            responses_path=resp_path,
            out_dir=seeded_root / "results" / "uno",
            name="seed-exam",
            confirm_exam=True,
        )
        exam_log = seeded_root / "results" / "exam_runs.jsonl"
        orig_log = exam_log.read_bytes()
        fail_out = tmp_path / "fail_parent" / "fail_leaf"
        orig_append = grade._append_exam_run
        saw_out_created: list[bool] = []

        def _fail_append(*args: Any, **kwargs: Any) -> None:
            saw_out_created.append(fail_out.is_dir())
            raise OSError("exam log write denied")

        monkeypatch.setattr(grade, "_append_exam_run", _fail_append)
        code = grade.main(
            [
                "score",
                "--split",
                "exam",
                "--confirm-exam",
                "--responses",
                str(resp_path),
                "--out",
                str(fail_out),
                "--name",
                "log-fail",
            ],
            root=seeded_root,
        )
        captured = capsys.readouterr()
        assert code == 1
        assert "exam log write denied" in captured.err
        assert saw_out_created == [True]
        assert not fail_out.exists()
        assert exam_log.read_bytes() == orig_log

        monkeypatch.setattr(grade, "_append_exam_run", orig_append)
        self._assert_can_score_other_out(
            seeded_root, "exam", resp_path, seeded_root / "results" / "dos", "after-log-fail"
        )

        # 3. Double failure: _append_exam_run and cleanup rmdir both fail -> original error + note
        double_out = tmp_path / "double_fail_out"
        orig_rmdir = Path.rmdir

        def _fail_append_2(*args: Any, **kwargs: Any) -> None:
            raise OSError("original log error")

        def _fail_rmdir(self_path: Path) -> None:
            if self_path == double_out:
                raise OSError("cleanup rmdir denied")
            orig_rmdir(self_path)

        monkeypatch.setattr(grade, "_append_exam_run", _fail_append_2)
        monkeypatch.setattr(Path, "rmdir", _fail_rmdir)
        with pytest.raises(OSError, match="original log error") as exc_info:
            grade.score_run(
                root=seeded_root,
                split="exam",
                responses_path=resp_path,
                out_dir=double_out,
                name="double-fail",
                confirm_exam=True,
            )
        notes = getattr(exc_info.value, "__notes__", [])
        assert any("cleanup failed" in note and "cleanup rmdir denied" in note for note in notes)
        monkeypatch.setattr(Path, "rmdir", orig_rmdir)
        monkeypatch.setattr(grade, "_append_exam_run", orig_append)
        double_out.rmdir()
