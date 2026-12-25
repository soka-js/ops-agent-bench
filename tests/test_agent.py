"""Tests for scripts/models.py, prompts/agent_v1.md, and scripts/agent.py."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = str(ROOT / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import agent  # noqa: E402
import grade  # noqa: E402
import models  # noqa: E402
import tools  # noqa: E402

UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


# ------------------------------------------------------------------ test doubles


class FakeToolbox:
    """In-memory tool runner for unit tests."""

    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, dict(arguments)))
        return self._handler(name, arguments)


class FakeClock:
    """Deterministic monotonic clock starting non-zero and advancing by step_s."""

    def __init__(self, step_s: float = 0.05, start_s: float = 10.0) -> None:
        self._now = start_s
        self._step_s = step_s

    def __call__(self) -> float:
        current = self._now
        self._now += self._step_s
        return current


def _fake_git_info(_: Path) -> tuple[str, bool]:
    return ("a" * 40, False)


def _create_empty_store(store_path: Path) -> None:
    store_path.parent.mkdir(parents=True, exist_ok=True)
    if store_path.exists():
        store_path.unlink()
    con = duckdb.connect(str(store_path))
    con.execute(
        "CREATE TABLE sec_sub (source_id VARCHAR, cik VARCHAR, name VARCHAR, adsh VARCHAR, form VARCHAR, fy VARCHAR, period VARCHAR, filed VARCHAR)"
    )
    con.execute(
        "CREATE TABLE sec_num (adsh VARCHAR, tag VARCHAR, version VARCHAR, ddate VARCHAR, qtrs VARCHAR, uom VARCHAR, segments VARCHAR, coreg VARCHAR, value VARCHAR)"
    )
    con.execute("CREATE TABLE sec_tag (tag VARCHAR, version VARCHAR, tlabel VARCHAR)")
    con.execute(
        "CREATE TABLE cvm_line (source_id VARCHAR, statement VARCHAR, scope VARCHAR, CNPJ_CIA VARCHAR, DT_REFER VARCHAR, VERSAO VARCHAR, DENOM_CIA VARCHAR, CD_CVM VARCHAR, GRUPO_DFP VARCHAR, MOEDA VARCHAR, ESCALA_MOEDA VARCHAR, ORDEM_EXERC VARCHAR, DT_INI_EXERC VARCHAR, DT_FIM_EXERC VARCHAR, CD_CONTA VARCHAR, DS_CONTA VARCHAR, VL_CONTA VARCHAR, ST_CONTA_FIXA VARCHAR)"
    )
    con.close()


def _setup_workspace(
    tmp_path: Path,
    questions: list[dict[str, str]] | None = None,
    split: str = "dev",
    prompt_text: str = "Answer with JSON using tools.",
    store_bytes: bytes = b"fake-store-content",
) -> dict[str, Path]:
    """Create a minimal project workspace under tmp_path."""
    q_list = questions or [
        {"id": "v1-dev-001", "question": "What are total assets for ACME?"},
        {"id": "v1-dev-002", "question": "What is current ratio for BETA?"},
    ]
    q_path = tmp_path / "benchmark" / "v1" / split / "questions.jsonl"
    q_path.parent.mkdir(parents=True, exist_ok=True)
    q_path.write_text(
        "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in q_list),
        encoding="utf-8",
        newline="\n",
    )
    prompt_path = tmp_path / "prompts" / "agent_v1.md"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(prompt_text, encoding="utf-8", newline="\n")

    store_path = tmp_path / "build" / "store.duckdb"
    store_path.parent.mkdir(parents=True, exist_ok=True)
    store_path.write_bytes(store_bytes)

    return {
        "root": tmp_path,
        "questions": q_path,
        "prompt": prompt_path,
        "store": store_path,
    }


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _reconstruct_conversation(
    prompt_text: str,
    question_text: str,
    events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Reconstruct the last attempt's messages for one question from events.jsonl."""
    start_idx = 0
    for idx, ev in enumerate(events):
        if ev["step"] == 1 and ev["kind"] == "model_reply":
            start_idx = idx
    attempt_events = events[start_idx:]

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": prompt_text},
        {"role": "user", "content": question_text},
    ]
    for ev in attempt_events:
        kind = ev["kind"]
        content = ev["content"]
        if kind == "model_reply":
            msg: dict[str, Any] = {"role": "assistant", "content": content["text"]}
            if content["tool_calls"]:
                msg["tool_calls"] = content["tool_calls"]
            messages.append(msg)
        elif kind == "tool_result":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": content["id"],
                    "name": content["name"],
                    "content": json.dumps(content["result"], ensure_ascii=False),
                    "is_error": False,
                }
            )
        elif kind == "tool_error":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": content["id"],
                    "name": content["name"],
                    "content": json.dumps({"error": content["error"]}, ensure_ascii=False),
                    "is_error": True,
                }
            )
    return messages


# ------------------------------------------------------------------ models.py tests


class TestModels:
    def test_dataclasses_are_immutable_and_defaults(self) -> None:
        tc = models.ToolCall(id="c1", name="find_company", arguments={"query": "ACME"})
        usage = models.Usage(input_tokens=10, output_tokens=5)
        reply = models.ModelReply(text="ok", tool_calls=(tc,), usage=usage)
        default_reply = models.ModelReply(text="plain")

        assert tc.id == "c1"
        assert tc.name == "find_company"
        assert tc.arguments == {"query": "ACME"}
        assert usage.input_tokens == 10
        assert usage.output_tokens == 5
        assert reply.text == "ok"
        assert reply.tool_calls == (tc,)
        assert reply.usage == usage
        assert default_reply.tool_calls == ()
        assert default_reply.usage == models.Usage(0, 0)

        with pytest.raises(dataclasses.FrozenInstanceError):
            tc.name = "other"  # type: ignore[misc]
        with pytest.raises(dataclasses.FrozenInstanceError):
            usage.input_tokens = 99  # type: ignore[misc]
        with pytest.raises(dataclasses.FrozenInstanceError):
            reply.text = "changed"  # type: ignore[misc]

    def test_model_error_attributes(self) -> None:
        err_retry = models.ModelError(message="rate limit", retryable=True)
        err_fatal = models.ModelError("bad request", False)

        assert str(err_retry) == "rate limit"
        assert err_retry.args == ("rate limit",)
        assert err_retry.message == "rate limit"
        assert err_retry.retryable is True
        assert str(err_fatal) == "bad request"
        assert err_fatal.args == ("bad request",)
        assert err_fatal.message == "bad request"
        assert err_fatal.retryable is False

    def test_scripted_model_returns_in_order_and_fails_when_exhausted(self) -> None:
        r1 = models.ModelReply(text="first", tool_calls=(), usage=models.Usage(1, 2))
        r2 = models.ModelReply(text="second", tool_calls=(), usage=models.Usage(3, 4))
        model = models.ScriptedModel([r1, models.ModelError("boom", retryable=True), r2])

        assert model.name == "scripted"
        msgs = [{"role": "user", "content": "hi"}]
        assert model.step(msgs, []) == r1
        msgs.append({"role": "assistant", "content": "mutated-later"})
        assert len(model.calls[0][0]) == 1

        with pytest.raises(models.ModelError) as exc_info:
            model.step([], [])
        assert exc_info.value.retryable is True

        assert model.step([], []) == r2

        with pytest.raises(models.ModelError) as exc_info:
            model.step([], [])
        assert exc_info.value.retryable is False

    def test_no_answer_model_returns_valid_no_answer_json(self) -> None:
        model = models.NoAnswerModel()
        assert model.name == "no-answer"

        reply = model.step([{"role": "user", "content": "anything"}], tools.TOOLS)
        assert reply.tool_calls == ()
        assert reply.usage == models.Usage(0, 0)

        parsed = grade.parse_response(reply.text)
        assert parsed is not None
        assert parsed.status == "no_answer"
        assert parsed.value is None
        assert parsed.company is None
        assert parsed.evidence == ()


# ------------------------------------------------------------------ prompt tests


class TestPrompt:
    def test_prompt_has_no_forbidden_words_or_exam_mention(self) -> None:
        prompt_path = ROOT / "prompts" / "agent_v1.md"
        assert prompt_path.is_file()
        text = prompt_path.read_text(encoding="utf-8")
        assert len(text.strip()) > 0

        for word in ("scale", "bank", "segment", "consolidated", "MIL"):
            assert re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE) is None, (
                f"prompt must not contain {word!r}"
            )
            assert word.lower() not in text.lower(), f"prompt contains substring {word!r}"

        assert "exam" not in text.lower()

    def test_prompt_contains_valid_adr0008_examples_for_both_statuses(self) -> None:
        prompt_path = ROOT / "prompts" / "agent_v1.md"
        text = prompt_path.read_text(encoding="utf-8")
        json_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("{")]

        statuses: set[str] = set()
        for line in json_lines:
            parsed = grade.parse_response(line)
            assert parsed is not None, f"invalid ADR 0008 example in prompt: {line}"
            statuses.add(parsed.status)

        assert statuses == {"answered", "no_answer"}
        assert "source_id" in text


# ------------------------------------------------------------------ agent loop tests


class TestAgentLoop:
    def test_question_with_two_tools_and_conversation_reconstruction(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "What are total assets of ACME São Paulo?"}],
            prompt_text="Use tools only.",
        )
        final_json = json.dumps(
            {
                "status": "answered",
                "value": "5000",
                "company": None,
                "evidence": [{"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"}],
            }
        )
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="Searching São Paulo.",
                    tool_calls=(models.ToolCall("tc1", "find_company", {"query": "ACME"}),),
                    usage=models.Usage(100, 20),
                ),
                models.ModelReply(
                    text="",
                    tool_calls=(
                        models.ToolCall(
                            "tc2",
                            "get_values",
                            {"source": "sec", "company_id": "123", "account": "Assets"},
                        ),
                    ),
                    usage=models.Usage(150, 25),
                ),
                models.ModelReply(
                    text=final_json,
                    tool_calls=(),
                    usage=models.Usage(200, 30),
                ),
            ],
            name="scripted-test",
        )

        def handler(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if name == "find_company":
                return {"companies": [{"source": "sec", "company_id": "123", "name": "ACME São Paulo"}]}
            if name == "get_values":
                return {"values": [{"period": "2025-12-31", "value": "5000"}]}
            raise AssertionError(f"unexpected tool {name}")

        accented_prompt = ws["root"] / "prompts" / "ação_v1.md"
        accented_prompt.write_text("Use tools only.", encoding="utf-8", newline="\n")
        toolbox = FakeToolbox(handler)
        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="two-tools-run",
            prompt_path=accented_prompt,
            toolbox=toolbox,
            clock=FakeClock(step_s=1.0, start_s=10.0),
            git_info_fn=_fake_git_info,
        )

        run_dir = ws["root"] / "runs" / "two-tools-run"
        raw_meta_text = (run_dir / "run.json").read_text(encoding="utf-8")
        assert "prompts/ação_v1.md" in raw_meta_text
        run_meta = json.loads(raw_meta_text)
        raw_events_text = (run_dir / "events.jsonl").read_text(encoding="utf-8")
        assert "São Paulo" in raw_events_text
        events = _read_jsonl(run_dir / "events.jsonl")
        responses = _read_jsonl(run_dir / "responses.jsonl")

        assert responses == [{"id": "q1", "response": final_json}]
        assert summary == run_meta
        assert run_meta["name"] == "two-tools-run"
        assert run_meta["model"] == "scripted-test"
        assert run_meta["split"] == "dev"
        assert run_meta["prompt_file"] == "prompts/ação_v1.md"
        assert run_meta["prompt_sha256"] == hashlib.sha256(accented_prompt.read_bytes()).hexdigest()
        assert run_meta["resumed"] == []
        assert run_meta["questions_sha256"] == hashlib.sha256(ws["questions"].read_bytes()).hexdigest()
        assert run_meta["store_sha256"] == hashlib.sha256(ws["store"].read_bytes()).hexdigest()
        assert run_meta["code_commit"] == "a" * 40
        assert run_meta["code_dirty"] is False
        assert run_meta["max_steps"] == 12
        assert UTC_RE.match(run_meta["started_utc"])
        assert UTC_RE.match(run_meta["finished_utc"])
        assert run_meta["questions"] == 1
        assert run_meta["answered"] == 1
        assert run_meta["steps"] == 3
        assert run_meta["tool_calls"] == 2
        assert run_meta["tool_errors"] == 0
        assert run_meta["input_tokens"] == 450
        assert run_meta["output_tokens"] == 75

        kinds = [ev["kind"] for ev in events]
        assert kinds == [
            "model_reply",
            "tool_call",
            "tool_result",
            "model_reply",
            "tool_call",
            "tool_result",
            "model_reply",
            "final",
        ]
        assert [ev["seq"] for ev in events] == list(range(1, 9))
        assert [ev["step"] for ev in events] == [1, 1, 1, 2, 2, 2, 3, 3]
        assert all(ev["question_id"] == "q1" for ev in events)
        assert all(UTC_RE.match(ev["utc"]) for ev in events)
        assert events[0]["input_tokens"] == 100
        assert events[0]["output_tokens"] == 20
        assert events[0]["ms"] == 1000
        assert events[1]["content"] == {"id": "tc1", "name": "find_company", "arguments": {"query": "ACME"}}
        assert events[1]["ms"] == 0
        assert events[2]["ms"] == 1000
        assert events[7]["ms"] == 0
        assert "input_tokens" not in events[1]
        assert model.calls[0][1] == tools.TOOLS

        reconstructed = _reconstruct_conversation(
            "Use tools only.",
            "What are total assets of ACME São Paulo?",
            events,
        )
        assert reconstructed[:-1] == model.calls[-1][0]
        assert reconstructed[-1] == {"role": "assistant", "content": final_json}

    def test_tool_error_returned_to_model_and_corrected(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Calculate 10/2."}],
        )
        final_json = '{"status": "answered", "value": "5", "company": null, "evidence": []}'
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "10 / 0"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc2", "calculate", {"expression": "10 / 2"}),),
                    usage=models.Usage(20, 5),
                ),
                models.ModelReply(text=final_json, tool_calls=(), usage=models.Usage(30, 10)),
            ]
        )

        def handler(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if arguments["expression"] == "10 / 0":
                raise tools.ToolError("divisão por zero")
            return {"result": "5"}

        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="tool-err",
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(handler),
            clock=FakeClock(step_s=0.025, start_s=5.0),
            git_info_fn=_fake_git_info,
        )

        assert summary["tool_calls"] == 2
        assert summary["tool_errors"] == 1
        events = _read_jsonl(ws["root"] / "runs" / "tool-err" / "events.jsonl")
        err_event = next(ev for ev in events if ev["kind"] == "tool_error")
        assert err_event["content"] == {"id": "tc1", "name": "calculate", "error": "divisão por zero"}
        assert err_event["ms"] == 25

        second_call_msgs = model.calls[1][0]
        tool_msg = second_call_msgs[-1]
        assert tool_msg["role"] == "tool"
        assert tool_msg["tool_call_id"] == "tc1"
        assert tool_msg["name"] == "calculate"
        assert tool_msg["is_error"] is True
        assert "divisão" in tool_msg["content"]
        assert json.loads(tool_msg["content"]) == {"error": "divisão por zero"}

        responses = _read_jsonl(ws["root"] / "runs" / "tool-err" / "responses.jsonl")
        assert responses == [{"id": "q1", "response": final_json}]

    def test_unexpected_tool_exception_stops_run(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Crash on tool."}],
        )
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "find_company", {"query": "X"}),),
                    usage=models.Usage(10, 5),
                ),
            ]
        )

        def crashing_handler(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            raise RuntimeError("disk offline")

        with pytest.raises(RuntimeError, match="disk offline"):
            agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="tool-crash",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(crashing_handler),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        run_dir = ws["root"] / "runs" / "tool-crash"
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        assert meta["questions"] == 1
        assert meta["answered"] == 0
        assert meta["steps"] == 1
        assert meta["tool_calls"] == 1
        assert meta["input_tokens"] == 10
        assert meta["output_tokens"] == 5
        assert meta["finished_utc"] is None
        events = _read_jsonl(run_dir / "events.jsonl")
        assert [ev["kind"] for ev in events] == ["model_reply", "tool_call", "error"]
        assert events[-1]["content"] == {
            "where": "tool",
            "type": "RuntimeError",
            "error": "disk offline",
        }
        assert events[-1]["ms"] == 50
        responses_path = run_dir / "responses.jsonl"
        assert not responses_path.exists()

    def test_max_steps_produces_empty_response_and_event(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Never finishes."}],
        )
        looping_replies = [
            models.ModelReply(
                text="",
                tool_calls=(models.ToolCall(f"tc{i}", "calculate", {"expression": "1+1"}),),
                usage=models.Usage(10, 2),
            )
            for i in range(1, 15)
        ]
        model = models.ScriptedModel(looping_replies)
        toolbox = FakeToolbox(lambda name, args: {"result": "2"})

        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="max-steps-run",
            prompt_path=ws["prompt"],
            toolbox=toolbox,
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        assert summary["max_steps"] == 12
        assert summary["steps"] == 12
        assert summary["tool_calls"] == 12
        assert summary["answered"] == 1
        assert len(model.calls) == 12

        responses = _read_jsonl(ws["root"] / "runs" / "max-steps-run" / "responses.jsonl")
        assert responses == [{"id": "q1", "response": ""}]

        events = _read_jsonl(ws["root"] / "runs" / "max-steps-run" / "events.jsonl")
        assert events[-1]["kind"] == "max_steps"
        assert events[-1]["step"] == 12
        assert events[-1]["content"] == ""
        assert events[-1]["ms"] == 0

    def test_retry_succeeds_with_default_increasing_delays(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Retry test."}],
        )
        ok_reply = models.ModelReply(text="done", tool_calls=(), usage=models.Usage(5, 1))
        model = models.ScriptedModel(
            [
                models.ModelError("temp 1", retryable=True),
                models.ModelError("temp 2", retryable=True),
                models.ModelError("temp 3", retryable=True),
                ok_reply,
            ]
        )
        slept: list[float] = []

        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="retry-ok",
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(lambda n, a: {}),
            sleep_fn=slept.append,
            clock=FakeClock(step_s=0.02, start_s=20.0),
            git_info_fn=_fake_git_info,
        )

        assert slept == [1.0, 2.0, 4.0]
        assert summary["steps"] == 1
        responses = _read_jsonl(ws["root"] / "runs" / "retry-ok" / "responses.jsonl")
        assert responses == [{"id": "q1", "response": "done"}]

        events = _read_jsonl(ws["root"] / "runs" / "retry-ok" / "events.jsonl")
        assert [ev["kind"] for ev in events] == ["retry", "retry", "retry", "model_reply", "final"]
        assert [ev["content"] for ev in events[:3]] == [
            {"attempt": 1, "delay_s": 1.0, "error": "temp 1"},
            {"attempt": 2, "delay_s": 2.0, "error": "temp 2"},
            {"attempt": 3, "delay_s": 4.0, "error": "temp 3"},
        ]
        assert [ev["ms"] for ev in events[:4]] == [20, 20, 20, 20]

    def test_retry_exhausted_stops_run(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Retry exhausted."}],
        )
        model = models.ScriptedModel(
            [
                models.ModelError("err 1", retryable=True),
                models.ModelError("err 2", retryable=True),
                models.ModelError("err 3", retryable=True),
                models.ModelError("err 4", retryable=True),
            ]
        )
        slept: list[float] = []

        with pytest.raises(models.ModelError, match="err 4"):
            agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="retry-fail",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                retry_delays=(0.1, 0.2, 0.4),
                sleep_fn=slept.append,
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        assert slept == [0.1, 0.2, 0.4]
        assert len(model.calls) == 4
        run_dir = ws["root"] / "runs" / "retry-fail"
        events = _read_jsonl(run_dir / "events.jsonl")
        assert [ev["kind"] for ev in events] == ["retry", "retry", "retry", "error"]
        assert events[-1]["content"] == {
            "where": "model",
            "type": "ModelError",
            "error": "err 4",
        }
        assert events[-1]["ms"] == 50
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        assert meta["finished_utc"] is None
        assert meta["steps"] == 0

    def test_non_retryable_model_error_and_unexpected_model_exception_logged(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Fatal model error."}],
        )
        model = models.ScriptedModel([models.ModelError("auth failed", retryable=False)])
        slept: list[float] = []

        with pytest.raises(models.ModelError, match="auth failed"):
            agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="non-retryable",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                sleep_fn=slept.append,
                clock=FakeClock(step_s=0.03),
                git_info_fn=_fake_git_info,
            )

        assert slept == []
        assert len(model.calls) == 1
        events = _read_jsonl(ws["root"] / "runs" / "non-retryable" / "events.jsonl")
        assert [ev["kind"] for ev in events] == ["error"]
        assert events[0]["content"] == {
            "where": "model",
            "type": "ModelError",
            "error": "auth failed",
        }
        assert events[0]["ms"] == 30

        # Non-ModelError exception from model.step also logs error event
        model2 = models.ScriptedModel([ValueError("bad schema")])
        with pytest.raises(ValueError, match="bad schema"):
            agent.run_agent(
                root=ws["root"],
                model=model2,
                split="dev",
                store_path=ws["store"],
                name="model-value-err",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(step_s=0.04),
                git_info_fn=_fake_git_info,
            )
        events2 = _read_jsonl(ws["root"] / "runs" / "model-value-err" / "events.jsonl")
        assert [ev["kind"] for ev in events2] == ["error"]
        assert events2[0]["content"] == {
            "where": "model",
            "type": "ValueError",
            "error": "bad schema",
        }
        assert events2[0]["ms"] == 40

    def test_two_tools_in_same_step(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Compare two values."}],
        )
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="Calling both tools.",
                    tool_calls=(
                        models.ToolCall("tc1", "calculate", {"expression": "2+2"}),
                        models.ToolCall("tc2", "calculate", {"expression": "3*3"}),
                    ),
                    usage=models.Usage(50, 15),
                ),
                models.ModelReply(text="answer", tool_calls=(), usage=models.Usage(80, 10)),
            ]
        )
        toolbox = FakeToolbox(
            lambda n, args: {"result": "4" if args["expression"] == "2+2" else "9"}
        )

        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="two-in-one",
            prompt_path=ws["prompt"],
            toolbox=toolbox,
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        assert summary["steps"] == 2
        assert summary["tool_calls"] == 2
        assert toolbox.calls == [
            ("calculate", {"expression": "2+2"}),
            ("calculate", {"expression": "3*3"}),
        ]

        second_msgs = model.calls[1][0]
        assert [m["role"] for m in second_msgs] == ["system", "user", "assistant", "tool", "tool"]
        assert second_msgs[3]["tool_call_id"] == "tc1"
        assert second_msgs[3]["name"] == "calculate"
        assert json.loads(second_msgs[3]["content"]) == {"result": "4"}
        assert second_msgs[4]["tool_call_id"] == "tc2"
        assert json.loads(second_msgs[4]["content"]) == {"result": "9"}

        events = _read_jsonl(ws["root"] / "runs" / "two-in-one" / "events.jsonl")
        assert [ev["kind"] for ev in events] == [
            "model_reply",
            "tool_call",
            "tool_result",
            "tool_call",
            "tool_result",
            "model_reply",
            "final",
        ]
        assert [ev["step"] for ev in events[:5]] == [1, 1, 1, 1, 1]

    def test_non_json_response_saved_as_is_and_questions_isolated(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[
                {"id": "q1", "question": "First question"},
                {"id": "q2", "question": "Second question"},
            ],
        )
        model = models.ScriptedModel(
            [
                models.ModelReply(text="Não é JSON!", tool_calls=(), usage=models.Usage(1, 1)),
                models.ModelReply(text="Also plain text", tool_calls=(), usage=models.Usage(1, 1)),
            ]
        )

        agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="non-json",
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        raw_resp = (ws["root"] / "runs" / "non-json" / "responses.jsonl").read_text(encoding="utf-8")
        assert "Não é JSON!" in raw_resp
        responses = _read_jsonl(ws["root"] / "runs" / "non-json" / "responses.jsonl")
        assert responses == [
            {"id": "q1", "response": "Não é JSON!"},
            {"id": "q2", "response": "Also plain text"},
        ]
        assert len(model.calls[1][0]) == 2
        assert model.calls[1][0][1] == {"role": "user", "content": "Second question"}

    def test_real_toolbox_used_when_toolbox_is_none(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Compute 2+3."}],
        )
        _create_empty_store(ws["store"])
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "2+3"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(text="5", tool_calls=(), usage=models.Usage(15, 2)),
            ]
        )
        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="real-toolbox",
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert summary["tool_calls"] == 1
        assert summary["tool_errors"] == 0
        assert json.loads(model.calls[1][0][-1]["content"]) == {"result": "5"}


# ------------------------------------------------------------------ resume & guards tests


class TestResumeAndGuards:
    def test_interrupted_run_resumed_matches_uninterrupted_responses(self, tmp_path: Path) -> None:
        questions = [
            {"id": "q1", "question": "Q1"},
            {"id": "q2", "question": "Q2"},
            {"id": "q3", "question": "Q3"},
        ]
        ws = _setup_workspace(tmp_path, questions=questions)

        def handler(name: str, args: dict[str, Any]) -> dict[str, Any]:
            if args["expression"] == "1/0":
                raise tools.ToolError("division by zero")
            return {"result": "2"}

        # Uninterrupted reference run
        ref_model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("e1", "calculate", {"expression": "1/0"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(text="A1", tool_calls=(), usage=models.Usage(12, 6)),
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "1+1"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(text="A2", tool_calls=(), usage=models.Usage(15, 5)),
                models.ModelReply(text="A3", tool_calls=(), usage=models.Usage(10, 5)),
            ],
            name="same-model",
        )
        agent.run_agent(
            root=ws["root"],
            model=ref_model,
            split="dev",
            store_path=ws["store"],
            name="full-run",
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(handler),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        # Interrupted run: Q1 (with tool_error), then crashes mid-Q2 (after step 1 tool_call)
        cut_model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("e1", "calculate", {"expression": "1/0"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(text="A1", tool_calls=(), usage=models.Usage(12, 6)),
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "1+1"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelError("hard crash", retryable=False),
            ],
            name="same-model",
        )
        with pytest.raises(models.ModelError, match="hard crash"):
            agent.run_agent(
                root=ws["root"],
                model=cut_model,
                split="dev",
                store_path=ws["store"],
                name="resumed-run",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(handler),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        partial_meta = json.loads(
            (ws["root"] / "runs" / "resumed-run" / "run.json").read_text(encoding="utf-8")
        )
        assert partial_meta["finished_utc"] is None
        assert partial_meta["answered"] == 1
        started_before = partial_meta["started_utc"]

        # Resume: Q1 skipped, Q2 repeated from step 1, Q3 runs
        resume_model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "1+1"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(text="A2", tool_calls=(), usage=models.Usage(15, 5)),
                models.ModelReply(text="A3", tool_calls=(), usage=models.Usage(10, 5)),
            ],
            name="same-model",
        )
        resumed_meta = agent.run_agent(
            root=ws["root"],
            model=resume_model,
            split="dev",
            store_path=ws["store"],
            name="resumed-run",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(handler),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        full_bytes = (ws["root"] / "runs" / "full-run" / "responses.jsonl").read_bytes()
        resumed_bytes = (ws["root"] / "runs" / "resumed-run" / "responses.jsonl").read_bytes()
        assert resumed_bytes == full_bytes

        assert resume_model.calls[0][0] == [
            {"role": "system", "content": "Answer with JSON using tools."},
            {"role": "user", "content": "Q2"},
        ]
        assert resumed_meta["started_utc"] == started_before
        assert resumed_meta["finished_utc"] is not None
        assert resumed_meta["answered"] == 3
        assert resumed_meta["steps"] == 6
        assert resumed_meta["tool_calls"] == 3
        assert resumed_meta["tool_errors"] == 1
        assert resumed_meta["input_tokens"] == 67
        assert resumed_meta["output_tokens"] == 31

        events = _read_jsonl(ws["root"] / "runs" / "resumed-run" / "events.jsonl")
        assert [ev["seq"] for ev in events] == list(range(1, len(events) + 1))

    def test_resume_from_crash_before_first_response_or_event(self, tmp_path: Path) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}])
        with pytest.raises(models.ModelError):
            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel([models.ModelError("boom", retryable=False)], name="m"),
                split="dev",
                store_path=ws["store"],
                name="early-crash",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        run_dir = ws["root"] / "runs" / "early-crash"
        assert not (run_dir / "responses.jsonl").exists()
        assert [ev["kind"] for ev in _read_jsonl(run_dir / "events.jsonl")] == ["error"]

        meta = agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel([models.ModelReply(text="ok", usage=models.Usage(2, 1))], name="m"),
            split="dev",
            store_path=ws["store"],
            name="early-crash",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta["answered"] == 1
        assert meta["steps"] == 1
        assert len(meta["resumed"]) == 1
        assert meta["resumed"][0]["dropped"] == {}

    @pytest.mark.parametrize(
        "mismatch", ["model", "prompt", "questions", "store", "split", "max_steps"]
    )
    def test_resume_rejects_each_mismatch(self, tmp_path: Path, mismatch: str) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        exam_q = tmp_path / "benchmark" / "v1" / "exam" / "questions.jsonl"
        exam_q.parent.mkdir(parents=True, exist_ok=True)
        exam_q.write_bytes(ws["questions"].read_bytes())

        agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="check-resume",
            prompt_path=ws["prompt"],
            limit=1,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        resume_model: models.Model = models.NoAnswerModel()
        resume_split = "dev"
        confirm_exam = False
        resume_max_steps = 12
        if mismatch == "model":
            resume_model = models.ScriptedModel([], name="different-model")
        elif mismatch == "prompt":
            ws["prompt"].write_text("Changed prompt text.", encoding="utf-8")
        elif mismatch == "questions":
            ws["questions"].write_text(
                json.dumps({"id": "q1", "question": "Modified Q1"}) + "\n",
                encoding="utf-8",
            )
        elif mismatch == "store":
            ws["store"].write_bytes(b"different-store-bytes")
        elif mismatch == "split":
            resume_split = "exam"
            confirm_exam = True
        elif mismatch == "max_steps":
            resume_max_steps = 6

        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=resume_model,
                split=resume_split,
                store_path=ws["store"],
                name="check-resume",
                prompt_path=ws["prompt"],
                resume=True,
                confirm_exam=confirm_exam,
                max_steps=resume_max_steps,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

    def test_resume_rejects_corrupt_meta_responses_and_events(self, tmp_path: Path) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}])
        base_meta = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="corrupt-check",
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        run_dir = ws["root"] / "runs" / "corrupt-check"
        meta_path = run_dir / "run.json"
        resp_path = run_dir / "responses.jsonl"
        ev_path = run_dir / "events.jsonl"

        def attempt_resume() -> None:
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="corrupt-check",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        # Corrupt run.json variants
        for bad_meta in (
            "{bad json",
            "[]",
            json.dumps({**base_meta, "started_utc": ""}),
            json.dumps({**base_meta, "started_utc": 123}),
            json.dumps({**base_meta, "code_commit": ""}),
            json.dumps({**base_meta, "code_commit": 123}),
            json.dumps({**base_meta, "code_dirty": "no"}),
            json.dumps({**base_meta, "resumed": {}}),
        ):
            meta_path.write_text(bad_meta, encoding="utf-8")
            with pytest.raises(agent.AgentError):
                attempt_resume()
        meta_path.write_text(json.dumps(base_meta), encoding="utf-8")

        # Corrupt responses.jsonl variants
        good_resp = resp_path.read_text(encoding="utf-8")
        for bad_resp in (
            "{bad\n",
            "[]\n",
            '{"id": "q1"}\n',
            '{"id": [], "response": "x"}\n',
            '{"id": 1, "response": "x"}\n',
            '{"id": "", "response": "x"}\n',
            '{"id": "q1", "response": 5}\n',
            '{"id": "q1", "response": "a"}\n{"id": "q1", "response": "b"}\n',
        ):
            resp_path.write_text(bad_resp, encoding="utf-8")
            with pytest.raises(agent.AgentError):
                attempt_resume()
        resp_path.write_text('{"id": "q-other", "response": "a"}\n', encoding="utf-8")
        with pytest.raises(agent.AgentError, match="unknown id"):
            attempt_resume()
        resp_path.write_text(good_resp, encoding="utf-8")

        # Corrupt events.jsonl variants (with valid question_id so seq checks are exercised)
        for bad_ev in (
            "{bad\n",
            "[]\n",
            '{"seq": true, "kind": "final", "question_id": "q1"}\n',
            '{"seq": "1", "kind": "final", "question_id": "q1"}\n',
            '{"seq": 0, "kind": "final", "question_id": "q1"}\n',
            '{"seq": 1, "kind": "final", "question_id": "q1"}\n{"seq": 1, "kind": "final", "question_id": "q1"}\n',
        ):
            ev_path.write_text(bad_ev, encoding="utf-8")
            with pytest.raises(agent.AgentError):
                attempt_resume()
        ev_path.write_text('{"seq": 1, "kind": "final", "question_id": []}\n', encoding="utf-8")
        with pytest.raises(agent.AgentError):
            attempt_resume()

    def test_existing_run_dir_and_missing_resume_dir(self, tmp_path: Path) -> None:
        ws = _setup_workspace(tmp_path)
        agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="dup-run",
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        with pytest.raises(agent.AgentError, match="already exists"):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="dup-run",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="missing-run",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

    def test_exam_split_guards_and_confirm_exam(self, tmp_path: Path) -> None:
        ws = _setup_workspace(tmp_path, split="exam")
        with pytest.raises(agent.AgentError, match="confirm-exam"):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="exam",
                store_path=ws["store"],
                name="exam-nope",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        meta = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="exam",
            store_path=ws["store"],
            name="exam-confirmed-in-tmp",
            prompt_path=ws["prompt"],
            confirm_exam=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta["split"] == "exam"

    def test_validation_guards_and_external_prompt_path(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )

        # Invalid split even if a matching questions file exists
        train_q = tmp_path / "benchmark" / "v1" / "train" / "questions.jsonl"
        train_q.parent.mkdir(parents=True, exist_ok=True)
        train_q.write_bytes(ws["questions"].read_bytes())
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"], model=models.NoAnswerModel(), split="train",
                store_path=ws["store"], name="r1", toolbox=FakeToolbox(lambda n, a: {}),
                git_info_fn=_fake_git_info,
            )

        # Invalid run names (direct and via run_agent)
        for bad_name in ("", "   ", 123, ".", "..", "a/b", "a\\b", "C:foo"):
            with pytest.raises(agent.AgentError):
                agent._validate_run_name(bad_name)  # type: ignore[arg-type]
            with pytest.raises(agent.AgentError):
                agent.run_agent(
                    root=ws["root"], model=models.NoAnswerModel(), split="dev",
                    store_path=ws["store"], name=bad_name,  # type: ignore[arg-type]
                    toolbox=FakeToolbox(lambda n, a: {}), git_info_fn=_fake_git_info,
                )

        # Invalid limit / max_steps
        for bad_limit in (0, True):
            with pytest.raises(agent.AgentError):
                agent.run_agent(
                    root=ws["root"], model=models.NoAnswerModel(), split="dev",
                    store_path=ws["store"], name="r-lim", limit=bad_limit,
                    toolbox=FakeToolbox(lambda n, a: {}), git_info_fn=_fake_git_info,
                )
        for bad_steps in (0, True):
            with pytest.raises(agent.AgentError):
                agent.run_agent(
                    root=ws["root"], model=models.NoAnswerModel(), split="dev",
                    store_path=ws["store"], name="r-steps", max_steps=bad_steps,
                    toolbox=FakeToolbox(lambda n, a: {}), git_info_fn=_fake_git_info,
                )

        # Boundary max_steps == 1 succeeds
        meta1 = agent.run_agent(
            root=ws["root"], model=models.NoAnswerModel(), split="dev",
            store_path=ws["store"], name="r-step1", limit=1, max_steps=1,
            toolbox=FakeToolbox(lambda n, a: {}), clock=FakeClock(), git_info_fn=_fake_git_info,
        )
        assert meta1["max_steps"] == 1
        assert meta1["questions"] == 1

        # Missing store
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"], model=models.NoAnswerModel(), split="dev",
                store_path=tmp_path / "missing.duckdb", name="r-store",
                toolbox=FakeToolbox(lambda n, a: {}), git_info_fn=_fake_git_info,
            )

        # Missing prompt & whitespace prompt
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"], model=models.NoAnswerModel(), split="dev",
                store_path=ws["store"], name="r-pmiss", prompt_path=tmp_path / "no.md",
                toolbox=FakeToolbox(lambda n, a: {}), git_info_fn=_fake_git_info,
            )
        blank_prompt = tmp_path / "blank.md"
        blank_prompt.write_text("   \n", encoding="utf-8")
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"], model=models.NoAnswerModel(), split="dev",
                store_path=ws["store"], name="r-pblank", prompt_path=blank_prompt,
                toolbox=FakeToolbox(lambda n, a: {}), git_info_fn=_fake_git_info,
            )

        # Custom prompt path outside root (different dir)
        ext_root = tmp_path / "subroot"
        ext_ws = _setup_workspace(ext_root)
        ext_prompt = tmp_path / "outside_prompt.md"
        ext_prompt.write_text("Outside prompt.", encoding="utf-8")
        meta_ext = agent.run_agent(
            root=ext_ws["root"], model=models.NoAnswerModel(), split="dev",
            store_path=ext_ws["store"], name="r-ext", prompt_path=ext_prompt,
            toolbox=FakeToolbox(lambda n, a: {}), clock=FakeClock(), git_info_fn=_fake_git_info,
        )
        assert meta_ext["prompt_file"] == ext_prompt.as_posix()

    def test_load_questions_validation_errors(self, tmp_path: Path) -> None:
        missing = tmp_path / "missing.jsonl"
        with pytest.raises(agent.AgentError):
            agent.load_questions(missing)

        qfile = tmp_path / "questions.jsonl"
        for content in (
            "",
            "{invalid\n",
            '{"id": "q1", "question": NaN}\n',
            '{"id": "q1", "id": "q2", "question": "x"}\n',
            "[]\n",
            '{"id": "q1"}\n',
            '{"id": 1, "question": "x"}\n',
            '{"id": "   ", "question": "x"}\n',
            '{"id": "q1", "question": 123}\n',
            '{"id": "q1", "question": "   "}\n',
            '{"id": "q1", "question": "a"}\n{"id": "q1", "question": "b"}\n',
        ):
            qfile.write_text(content, encoding="utf-8")
            with pytest.raises(agent.AgentError):
                agent.load_questions(qfile)

        with pytest.raises(ValueError):
            agent._strict_json_loads('{"x": NaN}')

    def test_write_json_atomic_cleans_up_on_replace_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        target = tmp_path / "run.json"

        def fail_replace(src: Any, dst: Any) -> None:
            raise OSError("replace failed")

        monkeypatch.setattr(agent.os, "replace", fail_replace)
        with pytest.raises(OSError, match="replace failed"):
            agent._write_json_atomic(target, {"ok": True})
        assert list(tmp_path.iterdir()) == []

        def unlink_then_fail(src: Any, dst: Any) -> None:
            Path(src).unlink()
            raise OSError("already gone")

        monkeypatch.setattr(agent.os, "replace", unlink_then_fail)
        with pytest.raises(OSError, match="already gone"):
            agent._write_json_atomic(target, {"ok": True})
        assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ CLI & git tests


class TestCliAndGit:
    def test_root_constant_and_build_model(self) -> None:
        assert agent.ROOT == ROOT
        assert isinstance(agent.build_model("no-answer"), models.NoAnswerModel)
        with pytest.raises(agent.AgentError):
            agent.build_model("unknown-model")

    def test_cli_run_no_answer_and_errors(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ws = _setup_workspace(tmp_path)
        _create_empty_store(ws["store"])

        rc = agent.main(
            [
                "run",
                "--model",
                "no-answer",
                "--split",
                "dev",
                "--store",
                str(ws["store"]),
                "--name",
                "cli-run",
                "--limit",
                "1",
            ],
            root=ws["root"],
        )
        assert rc == 0
        out = capsys.readouterr().out
        assert "cli-run" in out
        assert "1/1" in out

        responses = _read_jsonl(ws["root"] / "runs" / "cli-run" / "responses.jsonl")
        assert len(responses) == 1
        assert responses[0]["id"] == "v1-dev-001"

        # Unknown model prints ERROR to stderr
        rc_bad = agent.main(
            [
                "run",
                "--model",
                "bad",
                "--split",
                "dev",
                "--store",
                str(ws["store"]),
                "--name",
                "cli-bad",
            ],
            root=ws["root"],
        )
        assert rc_bad == 1
        assert "ERROR:" in capsys.readouterr().err

        # Missing required CLI arguments fail parsing
        for bad_argv in (
            [],
            ["run", "--split", "dev", "--store", "x", "--name", "n"],
            ["run", "--model", "no-answer", "--store", "x", "--name", "n"],
            ["run", "--model", "no-answer", "--split", "dev", "--name", "n"],
            ["run", "--model", "no-answer", "--split", "dev", "--store", "x"],
        ):
            with pytest.raises(SystemExit) as exc_info:
                agent.main(bad_argv, root=ws["root"])
            assert exc_info.value.code != 0

    def test_cli_refuses_exam_without_confirm(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ws = _setup_workspace(tmp_path, split="exam")
        rc = agent.main(
            [
                "run",
                "--model",
                "no-answer",
                "--split",
                "exam",
                "--store",
                str(ws["store"]),
                "--name",
                "exam-cli",
            ],
            root=ws["root"],
        )
        assert rc == 1
        assert "ERROR:" in capsys.readouterr().err

    def test_cli_entrypoint_as_script(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "agent.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        assert proc.returncode == 0
        assert "run" in proc.stdout

    def test_get_git_info_clean_dirty_and_errors(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        real_commit, real_dirty = agent.get_git_info(ROOT)
        assert len(real_commit) == 40
        assert isinstance(real_dirty, bool)

        calls: list[list[str]] = []

        def fake_clean(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            calls.append(cmd)
            assert kwargs["cwd"] == tmp_path
            assert kwargs["capture_output"] is True
            assert kwargs["text"] is True
            if cmd[:2] == ["git", "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=("b" * 40) + "\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="   \n", stderr="")

        monkeypatch.setattr(agent.subprocess, "run", fake_clean)
        commit, dirty = agent.get_git_info(tmp_path)
        assert commit == "b" * 40
        assert dirty is False
        assert calls == [["git", "rev-parse", "HEAD"], ["git", "status", "--porcelain"]]

        def fake_dirty(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[:2] == ["git", "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=("c" * 40) + "\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=" M scripts/agent.py\n", stderr="")

        monkeypatch.setattr(agent.subprocess, "run", fake_dirty)
        commit2, dirty2 = agent.get_git_info(tmp_path)
        assert commit2 == "c" * 40
        assert dirty2 is True

        def fake_head_fail(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="not a git repo")

        monkeypatch.setattr(agent.subprocess, "run", fake_head_fail)
        with pytest.raises(agent.AgentError):
            agent.get_git_info(tmp_path)

        def fake_status_fail(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[:2] == ["git", "rev-parse"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=("d" * 40) + "\n", stderr="")
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="status failed")

        monkeypatch.setattr(agent.subprocess, "run", fake_status_fail)
        with pytest.raises(agent.AgentError):
            agent.get_git_info(tmp_path)



# ------------------------------------------------------------------ H1-H6 & N1-N5 tests


class _CutAfterWrite(Exception):
    """Sentinel exception simulating a sudden process kill after a specific write."""


class TestCorrectionsRound:
    def _reference_two_q_run(self, ws: dict[str, Path], run_name: str) -> tuple[bytes, bytes]:
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="",
                    tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "2+2"}),),
                    usage=models.Usage(10, 5),
                ),
                models.ModelReply(text="Ação 1", tool_calls=(), usage=models.Usage(12, 4)),
                models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3)),
            ],
            name="m-cut",
        )
        agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name=run_name,
            prompt_path=ws["prompt"],
            toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        run_dir = ws["root"] / "runs" / run_name
        return (run_dir / "responses.jsonl").read_bytes(), (run_dir / "events.jsonl").read_bytes()

    @pytest.mark.parametrize(
        "cut_kind",
        [
            "resp_no_nl",
            "resp_cr_no_nl",
            "resp_half_line",
            "resp_mid_utf8",
            "ev_no_nl",
            "ev_half_line",
            "ev_mid_utf8",
        ],
    )
    def test_h1_truncated_last_line_and_missing_newline_recovery(
        self, tmp_path: Path, cut_kind: str
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        ref_resp_bytes, _ = self._reference_two_q_run(ws, "ref-run")

        # Run q1 + q2 completely into "target", then simulate cut at the tail
        self._reference_two_q_run(ws, "target")
        run_dir = ws["root"] / "runs" / "target"
        resp_path = run_dir / "responses.jsonl"
        ev_path = run_dir / "events.jsonl"
        resp_lines = resp_path.read_bytes().splitlines(keepends=True)
        ev_lines = ev_path.read_bytes().splitlines(keepends=True)

        expected_dropped_key: str | None = None
        if cut_kind == "resp_no_nl":
            # Keep only q1 without trailing \n; q2 must run on resume
            resp_path.write_bytes(resp_lines[0][:-1])
            ev_path.write_bytes(b"".join(ev_lines[:5]))
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]
        elif cut_kind == "resp_cr_no_nl":
            # Keep q1 with trailing \r and missing \n; repaired file must use LF only
            resp_path.write_bytes(resp_lines[0][:-1] + b"\r")
            ev_path.write_bytes(b"".join(ev_lines[:5]))
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]
        elif cut_kind == "resp_half_line":
            # q1 complete, q2 cut mid-line in responses.jsonl
            resp_path.write_bytes(resp_lines[0] + resp_lines[1][:18])
            expected_dropped_key = "responses.jsonl"
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]
        elif cut_kind == "resp_mid_utf8":
            # q1 complete, q2 cut right inside UTF-8 bytes of "ç" (0xc3 0xa7)
            cut_pos = resp_lines[1].index(b"\xc3\xa7") + 1
            resp_path.write_bytes(resp_lines[0] + resp_lines[1][:cut_pos])
            expected_dropped_key = "responses.jsonl"
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]
        elif cut_kind == "ev_no_nl":
            # q1 done; q2's model_reply missing trailing \n, no q2 response
            resp_path.write_bytes(resp_lines[0])
            ev_path.write_bytes(b"".join(ev_lines[:5]) + ev_lines[5][:-1])
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]
        elif cut_kind == "ev_half_line":
            # q1 done; q2's model_reply cut mid-line in events.jsonl
            resp_path.write_bytes(resp_lines[0])
            ev_path.write_bytes(b"".join(ev_lines[:5]) + ev_lines[5][:20])
            expected_dropped_key = "events.jsonl"
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]
        else:  # ev_mid_utf8
            resp_path.write_bytes(resp_lines[0])
            cut_pos = ev_lines[5].index(b"\xc3\xa7") + 1
            ev_path.write_bytes(b"".join(ev_lines[:5]) + ev_lines[5][:cut_pos])
            expected_dropped_key = "events.jsonl"
            resume_replies = [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))]

        meta = agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel(resume_replies, name="m-cut"),
            split="dev",
            store_path=ws["store"],
            name="target",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        assert resp_path.read_bytes() == ref_resp_bytes
        assert len(meta["resumed"]) == 1
        if expected_dropped_key is None:
            assert meta["resumed"][0]["dropped"] == {}
        else:
            assert set(meta["resumed"][0]["dropped"].keys()) == {expected_dropped_key}
            assert len(meta["resumed"][0]["dropped"][expected_dropped_key]) > 0

        # Subsequent resume on the repaired files parses cleanly (no glued lines)
        meta2 = agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel([], name="m-cut"),
            split="dev",
            store_path=ws["store"],
            name="target",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert len(meta2["resumed"]) == 2
        assert meta2["resumed"][1]["dropped"] == {}
        assert resp_path.read_bytes() == ref_resp_bytes

    def test_h1_corrupt_non_last_line_refused_without_touching_files(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        self._reference_two_q_run(ws, "corrupt-mid")
        run_dir = ws["root"] / "runs" / "corrupt-mid"
        resp_path = run_dir / "responses.jsonl"
        ev_path = run_dir / "events.jsonl"
        meta_path = run_dir / "run.json"

        orig_ev = ev_path.read_bytes()
        orig_meta = meta_path.read_bytes()

        # Non-last line corrupt JSON in responses.jsonl + truncated last line
        bad_resp_bytes = b'{"id": "q1", bad\n{"id": "q2", "res'
        resp_path.write_bytes(bad_resp_bytes)
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel([], name="m-cut"),
                split="dev",
                store_path=ws["store"],
                name="corrupt-mid",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )
        assert resp_path.read_bytes() == bad_resp_bytes
        assert ev_path.read_bytes() == orig_ev
        assert meta_path.read_bytes() == orig_meta

        # Non-last line invalid UTF-8 in events.jsonl
        resp_path.write_bytes(b'{"id": "q1", "response": "A"}\n')
        bad_ev_bytes = b'{"seq": 1, "bad": "\xff"}\n' + orig_ev.splitlines(keepends=True)[1]
        ev_path.write_bytes(bad_ev_bytes)
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel([], name="m-cut"),
                split="dev",
                store_path=ws["store"],
                name="corrupt-mid",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )
        assert ev_path.read_bytes() == bad_ev_bytes
        assert meta_path.read_bytes() == orig_meta

    def test_h1_mismatch_does_not_modify_truncated_files(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        self._reference_two_q_run(ws, "no-touch")
        run_dir = ws["root"] / "runs" / "no-touch"
        resp_path = run_dir / "responses.jsonl"
        orig_lines = resp_path.read_bytes().splitlines(keepends=True)
        truncated = orig_lines[0] + orig_lines[1][:10]
        resp_path.write_bytes(truncated)

        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel([], name="wrong-model"),
                split="dev",
                store_path=ws["store"],
                name="no-touch",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )
        # File must remain untouched when resume check fails
        assert resp_path.read_bytes() == truncated

    def test_h1_real_cut_after_every_write_point(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        ref_resp_bytes, _ = self._reference_two_q_run(ws, "ref-writes")

        # Count total write operations during a normal run:
        # 1: initial run.json, 2..6: q1 events (model_reply, tool_call, tool_result, model_reply, final),
        # 7: q1 response, 8: post-q1 run.json, 9..10: q2 events (model_reply, final), 11: q2 response
        for cut_after in range(1, 12):
            run_name = f"cut-write-{cut_after}"
            write_count = 0
            orig_write_json = agent._write_json_atomic
            orig_rec_event = agent._RunRecorder.record_event
            orig_rec_resp = agent._RunRecorder.record_response

            def wrapped_write_json(path: Path, payload: dict[str, Any]) -> None:
                nonlocal write_count
                orig_write_json(path, payload)
                write_count += 1
                if write_count == cut_after:
                    raise _CutAfterWrite()

            def wrapped_rec_event(self: Any, *args: Any, **kwargs: Any) -> Any:
                nonlocal write_count
                res = orig_rec_event(self, *args, **kwargs)
                write_count += 1
                if write_count == cut_after:
                    raise _CutAfterWrite()
                return res

            def wrapped_rec_resp(self: Any, *args: Any, **kwargs: Any) -> None:
                nonlocal write_count
                orig_rec_resp(self, *args, **kwargs)
                write_count += 1
                if write_count == cut_after:
                    raise _CutAfterWrite()

            monkeypatch.setattr(agent, "_write_json_atomic", wrapped_write_json)
            monkeypatch.setattr(agent._RunRecorder, "record_event", wrapped_rec_event)
            monkeypatch.setattr(agent._RunRecorder, "record_response", wrapped_rec_resp)

            cut_model = models.ScriptedModel(
                [
                    models.ModelReply(
                        text="",
                        tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "2+2"}),),
                        usage=models.Usage(10, 5),
                    ),
                    models.ModelReply(text="Ação 1", tool_calls=(), usage=models.Usage(12, 4)),
                    models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3)),
                ],
                name="m-cut",
            )
            with pytest.raises(_CutAfterWrite):
                agent.run_agent(
                    root=ws["root"],
                    model=cut_model,
                    split="dev",
                    store_path=ws["store"],
                    name=run_name,
                    prompt_path=ws["prompt"],
                    toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
                    clock=FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            monkeypatch.setattr(agent, "_write_json_atomic", orig_write_json)
            monkeypatch.setattr(agent._RunRecorder, "record_event", orig_rec_event)
            monkeypatch.setattr(agent._RunRecorder, "record_response", orig_rec_resp)

            # Determine which questions remain unanswered
            resp_file = ws["root"] / "runs" / run_name / "responses.jsonl"
            done = (
                {json.loads(ln)["id"] for ln in resp_file.read_text(encoding="utf-8").splitlines()}
                if resp_file.exists()
                else set()
            )
            resume_replies: list[models.ModelReply] = []
            if "q1" not in done:
                resume_replies.extend(
                    [
                        models.ModelReply(
                            text="",
                            tool_calls=(models.ToolCall("tc1", "calculate", {"expression": "2+2"}),),
                            usage=models.Usage(10, 5),
                        ),
                        models.ModelReply(text="Ação 1", tool_calls=(), usage=models.Usage(12, 4)),
                    ]
                )
            if "q2" not in done:
                resume_replies.append(
                    models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))
                )

            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel(resume_replies, name="m-cut"),
                split="dev",
                store_path=ws["store"],
                name=run_name,
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert resp_file.read_bytes() == ref_resp_bytes

    def test_h2_h3_nan_infinity_and_surrogates_in_model_reply(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Test edge JSON values."}],
        )
        _create_empty_store(ws["store"])

        nested_args: dict[str, Any] = {
            "source": "sec",
            "company_id": "1",
            "account": "Assets",
            "offset": float("nan"),
        }
        deep_args: dict[str, Any] = {
            "query": "São \ud800",
            "extra": [float("inf"), {"neg": float("-inf"), "ok": 1.5, "tup": (float("nan"),)}],
        }
        final_text = "Resposta São Paulo \ud800 fim"
        model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="Try NaN \ud800",
                    tool_calls=(
                        models.ToolCall("tc1", "get_values", nested_args),
                        models.ToolCall("tc2", "find_company", deep_args),
                    ),
                    usage=models.Usage(40, 10),
                ),
                models.ModelReply(
                    text=final_text,
                    tool_calls=(),
                    usage=models.Usage(50, 12),
                ),
            ],
            name="edge-model",
        )

        # Use real tools.Toolbox so NaN -> "NaN" and surrogate -> ToolError are verified end-to-end
        summary = agent.run_agent(
            root=ws["root"],
            model=model,
            split="dev",
            store_path=ws["store"],
            name="edge-json",
            prompt_path=ws["prompt"],
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        assert summary["answered"] == 1
        assert summary["steps"] == 2
        assert summary["tool_calls"] == 2
        assert summary["tool_errors"] == 2
        assert summary["input_tokens"] == 90
        assert summary["output_tokens"] == 22

        run_dir = ws["root"] / "runs" / "edge-json"
        ev_raw = (run_dir / "events.jsonl").read_text(encoding="utf-8")
        resp_raw = (run_dir / "responses.jsonl").read_text(encoding="utf-8")

        # Accents remain readable unescaped; surrogates are escaped as \ud800
        assert "São Paulo" in resp_raw
        assert "\\ud800" in resp_raw
        assert "\\ud800" in ev_raw

        # Every line is strict JSON (rejects NaN/Infinity constants) and round-trips identically
        events = [agent._strict_json_loads(ln) for ln in ev_raw.splitlines()]
        responses = [agent._strict_json_loads(ln) for ln in resp_raw.splitlines()]
        assert responses == [{"id": "q1", "response": final_text}]

        # Event, next assistant message, and tool saw sanitized string values
        ev_calls = events[0]["content"]["tool_calls"]
        assert ev_calls[0]["arguments"]["offset"] == "NaN"
        assert ev_calls[1]["arguments"]["extra"] == [
            "Infinity",
            {"neg": "-Infinity", "ok": 1.5, "tup": ["NaN"]},
        ]
        assert model.calls[1][0][2]["tool_calls"][0]["arguments"]["offset"] == "NaN"
        assert model.calls[1][0][2]["tool_calls"][1]["arguments"]["extra"] == [
            "Infinity",
            {"neg": "-Infinity", "ok": 1.5, "tup": ("NaN",)},
        ]
        # Original input dict was not mutated
        assert nested_args["offset"] != nested_args["offset"]

        # Resuming the completed run succeeds (proving events.jsonl and responses.jsonl are strict UTF-8 JSON)
        agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel([], name="edge-model"),
            split="dev",
            store_path=ws["store"],
            name="edge-json",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        with pytest.raises(ValueError):
            agent._strict_json_dumps({"x": float("nan")})

        # Verify run.json is persisted before Q1 and updated after Q1 while running
        snapshots: list[dict[str, Any]] = []
        meta_file = ws["root"] / "runs" / "live-meta" / "run.json"

        class ObservingModel:
            name = "obs"

            def step(
                self, messages: list[dict[str, Any]], tool_defs: list[dict[str, Any]]
            ) -> models.ModelReply:
                snapshots.append(json.loads(meta_file.read_text(encoding="utf-8")))
                return models.ModelReply(text="ok", usage=models.Usage(1, 1))

        ws_live = _setup_workspace(
            tmp_path / "live",
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        meta_file = ws_live["root"] / "runs" / "live-meta" / "run.json"
        agent.run_agent(
            root=ws_live["root"],
            model=ObservingModel(),
            split="dev",
            store_path=ws_live["store"],
            name="live-meta",
            prompt_path=ws_live["prompt"],
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert snapshots[0]["answered"] == 0
        assert snapshots[0]["finished_utc"] is None
        assert snapshots[1]["answered"] == 1
        assert snapshots[1]["finished_utc"] is None

    def test_h4_preserves_initial_git_and_records_resumed_history(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        meta1 = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="git-history",
            prompt_path=ws["prompt"],
            limit=1,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=lambda _: ("a" * 40, True),
        )
        assert meta1["code_commit"] == "a" * 40
        assert meta1["code_dirty"] is True
        assert meta1["resumed"] == []

        meta2 = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="git-history",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=lambda _: ("b" * 40, False),
        )
        assert meta2["code_commit"] == "a" * 40
        assert meta2["code_dirty"] is True
        assert len(meta2["resumed"]) == 1
        assert UTC_RE.match(meta2["resumed"][0]["utc"])
        assert meta2["resumed"][0]["code_commit"] == "b" * 40
        assert meta2["resumed"][0]["code_dirty"] is False
        assert meta2["resumed"][0]["dropped"] == {}

    def test_h5_resume_rejects_limit_smaller_than_answered_without_touching_files(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[
                {"id": "q1", "question": "Q1"},
                {"id": "q2", "question": "Q2"},
                {"id": "q3", "question": "Q3"},
            ],
        )
        agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="limit-check",
            prompt_path=ws["prompt"],
            limit=2,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        run_dir = ws["root"] / "runs" / "limit-check"
        orig_meta = (run_dir / "run.json").read_bytes()
        orig_resp = (run_dir / "responses.jsonl").read_bytes()

        # Smaller limit is refused without touching run.json or responses.jsonl
        with pytest.raises(agent.AgentError, match="limit"):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="limit-check",
                prompt_path=ws["prompt"],
                limit=1,
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )
        assert (run_dir / "run.json").read_bytes() == orig_meta
        assert (run_dir / "responses.jsonl").read_bytes() == orig_resp

        # Equal limit succeeds; larger limit runs q3
        meta_eq = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="limit-check",
            prompt_path=ws["prompt"],
            limit=2,
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta_eq["questions"] == 2
        assert meta_eq["answered"] == 2

        meta_gt = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="limit-check",
            prompt_path=ws["prompt"],
            limit=3,
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta_gt["questions"] == 3
        assert meta_gt["answered"] == 3

    def test_n1_resume_empty_run_dir_starts_from_scratch(self, tmp_path: Path) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}])
        empty_dir = ws["root"] / "runs" / "empty-dir"
        empty_dir.mkdir(parents=True)

        meta = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="empty-dir",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta["answered"] == 1
        assert meta["resumed"] == []

        # Missing run.json when events.jsonl or responses.jsonl exists is still refused
        partial_dir = ws["root"] / "runs" / "no-meta-has-resp"
        partial_dir.mkdir(parents=True)
        (partial_dir / "responses.jsonl").write_text('{"id": "q1", "response": "x"}\n', encoding="utf-8")
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="no-meta-has-resp",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        partial_ev = ws["root"] / "runs" / "no-meta-has-ev"
        partial_ev.mkdir(parents=True)
        (partial_ev / "events.jsonl").write_text('{"seq": 1, "kind": "final"}\n', encoding="utf-8")
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="no-meta-has-ev",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

    def test_n2_resume_refuses_responses_without_matching_events(self, tmp_path: Path) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="missing-events",
            prompt_path=ws["prompt"],
            limit=1,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        run_dir = ws["root"] / "runs" / "missing-events"
        ev_path = run_dir / "events.jsonl"
        ev_backup = ev_path.read_bytes()

        # Case 1: events.jsonl completely missing while responses.jsonl has q1
        ev_path.unlink()
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="missing-events",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        # Case 2: events.jsonl exists with retry/model_reply but lacks final/max_steps for q1
        ev_path.write_text(
            json.dumps(
                {
                    "seq": 1,
                    "utc": "2026-12-24T00:00:00Z",
                    "question_id": "q1",
                    "step": 1,
                    "kind": "retry",
                    "content": {"attempt": 1, "delay_s": 1.0, "error": "tmp"},
                    "ms": 10,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        with pytest.raises(agent.AgentError):
            agent.run_agent(
                root=ws["root"],
                model=models.NoAnswerModel(),
                split="dev",
                store_path=ws["store"],
                name="missing-events",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        # Case 3: max_steps counts as completed event for a saved empty response
        ev_path.write_text(
            json.dumps(
                {
                    "seq": 1,
                    "utc": "2026-12-24T00:00:00Z",
                    "question_id": "q1",
                    "step": 12,
                    "kind": "max_steps",
                    "content": "",
                    "ms": 0,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        meta = agent.run_agent(
            root=ws["root"],
            model=models.NoAnswerModel(),
            split="dev",
            store_path=ws["store"],
            name="missing-events",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta["answered"] == 2

    def test_n3_strict_run_name_validation(self) -> None:
        for valid in ("a", "dev-1_2.3", "COM0", "COM10", "LPT0", "LPT10", "NULL", "CONSOLE"):
            assert agent._validate_run_name(valid) == valid

        for invalid in (
            "",
            "   ",
            ".",
            "..",
            "...",
            ".hidden",
            "x.",
            "a/b",
            "a\\b",
            "C:foo",
            "café",
            "has space",
            "CON",
            "con",
            "PRN",
            "AUX",
            "NUL",
            "nul.txt",
            "COM1",
            "COM9",
            "com5.log",
            "LPT1",
            "LPT9",
            "lpt3.json",
        ):
            with pytest.raises(agent.AgentError):
                agent._validate_run_name(invalid)

    def test_n5_full_conversation_reconstruction_multi_question_errors_retries_resume(
        self, tmp_path: Path
    ) -> None:
        questions = [
            {"id": "q1", "question": "First question with two tools and error."},
            {"id": "q2", "question": "Second question with retry and crash/resume."},
        ]
        ws = _setup_workspace(tmp_path, questions=questions, prompt_text="Strict prompt.")

        def handler(name: str, args: dict[str, Any]) -> dict[str, Any]:
            if args.get("expression") == "1/0":
                raise tools.ToolError("division by zero")
            return {"result": args["expression"]}

        # Part 1: q1 completes (2 tools in step 1, one ToolError + one ok, then final);
        # q2 retries once on step 1, calls a tool, then crashes on step 2
        part1_model = models.ScriptedModel(
            [
                models.ModelReply(
                    text="Running both tools.",
                    tool_calls=(
                        models.ToolCall("tc1", "calculate", {"expression": "1/0"}),
                        models.ToolCall("tc2", "calculate", {"expression": "2+2"}),
                    ),
                    usage=models.Usage(20, 10),
                ),
                models.ModelReply(text="A1", tool_calls=(), usage=models.Usage(30, 5)),
                models.ModelError("transient", retryable=True),
                models.ModelReply(
                    text="Step 1 on q2.",
                    tool_calls=(models.ToolCall("tc3", "calculate", {"expression": "3+3"}),),
                    usage=models.Usage(25, 8),
                ),
                models.ModelError("fatal mid-q2", retryable=False),
            ],
            name="n5-model",
        )
        with pytest.raises(models.ModelError, match="fatal mid-q2"):
            agent.run_agent(
                root=ws["root"],
                model=part1_model,
                split="dev",
                store_path=ws["store"],
                name="n5-run",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(handler),
                retry_delays=(0.0, 0.0, 0.0),
                sleep_fn=lambda _: None,
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        # Part 2: resume repeats q2 from scratch with a retry on step 1 and completes
        part2_model = models.ScriptedModel(
            [
                models.ModelError("transient on resume", retryable=True),
                models.ModelReply(
                    text="Step 1 resumed.",
                    tool_calls=(models.ToolCall("tc4", "calculate", {"expression": "4+4"}),),
                    usage=models.Usage(22, 6),
                ),
                models.ModelReply(text="A2", tool_calls=(), usage=models.Usage(28, 4)),
            ],
            name="n5-model",
        )
        agent.run_agent(
            root=ws["root"],
            model=part2_model,
            split="dev",
            store_path=ws["store"],
            name="n5-run",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(handler),
            retry_delays=(0.0, 0.0, 0.0),
            sleep_fn=lambda _: None,
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        all_events = _read_jsonl(ws["root"] / "runs" / "n5-run" / "events.jsonl")
        q1_events = [ev for ev in all_events if ev["question_id"] == "q1"]
        q2_events = [ev for ev in all_events if ev["question_id"] == "q2"]

        q1_reconstructed = _reconstruct_conversation(
            "Strict prompt.", questions[0]["question"], q1_events
        )
        # part1_model.calls[1][0] is the exact messages received by model at q1 step 2
        assert q1_reconstructed[:-1] == part1_model.calls[1][0]
        assert q1_reconstructed[-1] == {"role": "assistant", "content": "A1"}

        q2_reconstructed = _reconstruct_conversation(
            "Strict prompt.", questions[1]["question"], q2_events
        )
        # part2_model.calls[-1][0] is the exact messages received by model at resumed q2 step 2
        assert q2_reconstructed[:-1] == part2_model.calls[-1][0]
        assert q2_reconstructed[-1] == {"role": "assistant", "content": "A2"}

        # Also verify the interrupted first attempt of q2 was recorded with its retry and error
        assert any(ev["kind"] == "retry" for ev in q2_events)
        assert any(ev["kind"] == "error" for ev in q2_events)

    def test_p5_dropped_saved_in_run_json_before_repair_and_not_duplicated_on_second_resume(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        ref_resp_bytes, _ = self._reference_two_q_run(ws, "p5-ref")
        self._reference_two_q_run(ws, "p5-target")

        run_dir = ws["root"] / "runs" / "p5-target"
        resp_path = run_dir / "responses.jsonl"
        ev_path = run_dir / "events.jsonl"
        meta_path = run_dir / "run.json"

        # Do one clean resume first so prev_resumed has an earlier entry with dropped={},
        # verifying we inspect prev_resumed[-1] rather than prev_resumed[0].
        agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel([], name="m-cut"),
            split="dev",
            store_path=ws["store"],
            name="p5-target",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        resp_lines = resp_path.read_bytes().splitlines(keepends=True)
        ev_lines = ev_path.read_bytes().splitlines(keepends=True)
        truncated_ev = b"".join(ev_lines[:5]) + ev_lines[5][:20]
        truncated_resp = resp_lines[0] + resp_lines[1][:15]
        expected_ev_drop = ev_lines[5][:20].decode("utf-8")
        expected_resp_drop = resp_lines[1][:15].decode("utf-8")
        ev_path.write_bytes(truncated_ev)
        resp_path.write_bytes(truncated_resp)

        # Simulate process death right after run.json is written, BEFORE repairing events/responses
        orig_write_bytes = agent._write_bytes_atomic
        write_order: list[str] = []

        def crash_before_repair(path: Path, data: bytes) -> None:
            write_order.append(path.name)
            if path.name != "run.json":
                raise _CutAfterWrite("died before repairing jsonl")
            orig_write_bytes(path, data)

        monkeypatch.setattr(agent, "_write_bytes_atomic", crash_before_repair)

        with pytest.raises(_CutAfterWrite):
            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel([], name="m-cut"),
                split="dev",
                store_path=ws["store"],
                name="p5-target",
                prompt_path=ws["prompt"],
                resume=True,
                toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
                clock=FakeClock(),
                git_info_fn=_fake_git_info,
            )

        # run.json MUST have been written FIRST, and already holds both dropped fragments
        assert write_order[0] == "run.json"
        meta_mid = json.loads(meta_path.read_text(encoding="utf-8"))
        assert len(meta_mid["resumed"]) == 2
        assert meta_mid["resumed"][0]["dropped"] == {}
        assert meta_mid["resumed"][1]["dropped"] == {
            "events.jsonl": expected_ev_drop,
            "responses.jsonl": expected_resp_drop,
        }
        assert meta_mid["finished_utc"] is None
        # Both JSONL files are still unrepaired
        assert ev_path.read_bytes() == truncated_ev
        assert resp_path.read_bytes() == truncated_resp

        # Next resume after dying between the two steps: completes without duplicating dropped
        monkeypatch.setattr(agent, "_write_bytes_atomic", orig_write_bytes)
        meta_final = agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel(
                [models.ModelReply(text="Ação 2", tool_calls=(), usage=models.Usage(8, 3))],
                name="m-cut",
            ),
            split="dev",
            store_path=ws["store"],
            name="p5-target",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {"result": "4"}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )

        assert resp_path.read_bytes() == ref_resp_bytes
        assert len(meta_final["resumed"]) == 3
        assert meta_final["resumed"][0]["dropped"] == {}
        assert meta_final["resumed"][1]["dropped"] == {
            "events.jsonl": expected_ev_drop,
            "responses.jsonl": expected_resp_drop,
        }
        assert meta_final["resumed"][2]["dropped"] == {}

    @pytest.mark.parametrize(
        "case",
        ["tuple_key", "duplicate_str_key", "deep_nesting", "unserializable_val", "non_str_tool_name"],
    )
    def test_p6_unserializable_model_reply_logs_error_tokens_and_allows_resume(
        self, tmp_path: Path, case: str
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}],
        )

        extra_calls: tuple[models.ToolCall, ...] = ()
        expected_tool_names = ["get_values", "calculate"]
        if case == "tuple_key":
            bad_args: Any = {(1, 2): "bad"}
            expected_exc: type[BaseException] = TypeError
        elif case == "duplicate_str_key":
            bad_args = {1: "a", "1": "b"}
            expected_exc = TypeError
        elif case == "deep_nesting":
            nested: Any = "leaf"
            for _ in range(1500):
                nested = {"n": nested}
            bad_args = nested
            expected_exc = RecursionError
        elif case == "unserializable_val":
            bad_args = {"bad": object()}
            expected_exc = TypeError
        else:
            bad_args = {"ok": "val"}
            extra_calls = (models.ToolCall("tc3", object(), {}),)  # type: ignore[arg-type]
            expected_tool_names = ["get_values", "calculate", "<object>"]
            expected_exc = TypeError

        bad_reply = models.ModelReply(
            text="calling tool",
            tool_calls=(
                models.ToolCall("tc1", "get_values", bad_args),
                models.ToolCall("tc2", "calculate", {"expression": "1+1"}),
                *extra_calls,
            ),
            usage=models.Usage(input_tokens=120, output_tokens=35),
        )
        model = models.ScriptedModel([bad_reply], name="p6-model")

        with pytest.raises(expected_exc):
            agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name=f"p6-{case}",
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(step_s=0.05),
                git_info_fn=_fake_git_info,
            )

        run_dir = ws["root"] / "runs" / f"p6-{case}"
        events = [
            agent._strict_json_loads(line)
            for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert len(events) == 1
        ev = events[0]
        assert ev["kind"] == "error"
        assert ev["question_id"] == "q1"
        assert ev["step"] == 1
        assert ev["ms"] == 50
        assert ev["input_tokens"] == 120
        assert ev["output_tokens"] == 35
        assert ev["content"]["where"] == "model"
        assert ev["content"]["type"] == expected_exc.__name__
        assert ev["content"]["tool_calls"] == expected_tool_names
        assert isinstance(ev["content"]["error"], str) and ev["content"]["error"]

        meta_after_err = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        assert meta_after_err["finished_utc"] is None
        assert meta_after_err["steps"] == 0
        assert meta_after_err["answered"] == 0
        assert meta_after_err["input_tokens"] == 120
        assert meta_after_err["output_tokens"] == 35

        # Run can be resumed cleanly afterwards and tokens from the error event are preserved
        meta_resumed = agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel(
                [models.ModelReply(text="recovered", tool_calls=(), usage=models.Usage(80, 15))],
                name="p6-model",
            ),
            split="dev",
            store_path=ws["store"],
            name=f"p6-{case}",
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta_resumed["answered"] == 1
        assert meta_resumed["steps"] == 1
        assert meta_resumed["input_tokens"] == 200
        assert meta_resumed["output_tokens"] == 50
        assert _read_jsonl(run_dir / "responses.jsonl") == [{"id": "q1", "response": "recovered"}]

    @pytest.mark.parametrize(
        "bad_usage,expected_exc,expected_field",
        [
            (models.Usage(None, None), TypeError, "input_tokens"),  # type: ignore[arg-type]
            (models.Usage(10, None), TypeError, "output_tokens"),  # type: ignore[arg-type]
            (models.Usage(None, 5), TypeError, "input_tokens"),  # type: ignore[arg-type]
            (models.Usage(True, 0), TypeError, "input_tokens"),
            (models.Usage(0, False), TypeError, "output_tokens"),
            (models.Usage(1.5, 0), TypeError, "input_tokens"),  # type: ignore[arg-type]
            (models.Usage("10", 0), TypeError, "input_tokens"),  # type: ignore[arg-type]
            (models.Usage(-1, 0), ValueError, "input_tokens"),
            (models.Usage(0, -1), ValueError, "output_tokens"),
            (None, TypeError, "usage"),
        ],
    )
    def test_p14_invalid_usage_logs_error_without_tokens_and_allows_resume(
        self, tmp_path: Path, bad_usage: Any, expected_exc: type[BaseException], expected_field: str
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}],
        )
        bad_reply = models.ModelReply(
            text="calling tool",
            tool_calls=(models.ToolCall("tc1", "find_company", {"query": "ACME"}),),
            usage=bad_usage,
        )
        run_name = "p14-bad-usage"
        with pytest.raises(expected_exc):
            agent.run_agent(
                root=ws["root"],
                model=models.ScriptedModel([bad_reply], name="p14-model"),
                split="dev",
                store_path=ws["store"],
                name=run_name,
                prompt_path=ws["prompt"],
                toolbox=FakeToolbox(lambda n, a: {}),
                clock=FakeClock(step_s=0.05),
                git_info_fn=_fake_git_info,
            )

        run_dir = ws["root"] / "runs" / run_name
        events = [
            agent._strict_json_loads(line)
            for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert len(events) == 1
        ev = events[0]
        assert ev["kind"] == "error"
        assert ev["question_id"] == "q1"
        assert ev["step"] == 1
        assert ev["ms"] == 50
        assert "input_tokens" not in ev
        assert "output_tokens" not in ev
        assert ev["content"]["where"] == "model"
        assert ev["content"]["type"] == expected_exc.__name__
        assert ev["content"]["tool_calls"] == ["find_company"]
        assert ev["content"]["error"].startswith(f"{expected_field} ")

        meta_after_err = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        assert meta_after_err["finished_utc"] is None
        assert meta_after_err["steps"] == 0
        assert meta_after_err["answered"] == 0
        assert meta_after_err["input_tokens"] == 0
        assert meta_after_err["output_tokens"] == 0

        # Run can be resumed cleanly afterwards
        meta_resumed = agent.run_agent(
            root=ws["root"],
            model=models.ScriptedModel(
                [models.ModelReply(text="ok", tool_calls=(), usage=models.Usage(20, 5))],
                name="p14-model",
            ),
            split="dev",
            store_path=ws["store"],
            name=run_name,
            prompt_path=ws["prompt"],
            resume=True,
            toolbox=FakeToolbox(lambda n, a: {}),
            clock=FakeClock(),
            git_info_fn=_fake_git_info,
        )
        assert meta_resumed["answered"] == 1
        assert meta_resumed["steps"] == 1
        assert meta_resumed["input_tokens"] == 20
        assert meta_resumed["output_tokens"] == 5
        assert _read_jsonl(run_dir / "responses.jsonl") == [{"id": "q1", "response": "ok"}]
