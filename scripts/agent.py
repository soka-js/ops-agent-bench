"""Tool-calling agent loop with full event logging and resume support (ADR 0013).

Usage:
    .venv\\Scripts\\python.exe scripts/agent.py run --model no-answer --split dev --store build/store.duckdb --name NAME [--limit N] [--resume] [--confirm-exam]
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import models  # noqa: E402
import tools  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_VERSION = "v1"
DEFAULT_PROMPT_REL = Path("prompts") / "agent_v1.md"
VALID_SPLITS: frozenset[str] = frozenset({"dev", "exam"})
DEFAULT_MAX_STEPS = 12
DEFAULT_RETRY_DELAYS: tuple[float, ...] = (1.0, 2.0, 4.0)
QUESTION_KEYS: frozenset[str] = frozenset({"id", "question"})
RESPONSE_KEYS: frozenset[str] = frozenset({"id", "response"})
RESUME_CHECK_KEYS: tuple[str, ...] = (
    "model",
    "split",
    "prompt_sha256",
    "questions_sha256",
    "store_sha256",
)


class AgentError(Exception):
    """Raised when agent configuration, files, or resume state fail validation."""


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _elapsed_ms(clock: Callable[[], float], start: float) -> int:
    return int(round((clock() - start) * 1000))


def _sha256_file(path: Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _strict_json_loads(text: str) -> Any:
    def reject_constant(token: str) -> Any:
        raise ValueError(f"non-standard JSON constant: {token!r}")

    def no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, val in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key!r}")
            result[key] = val
        return result

    return json.loads(text, object_pairs_hook=no_dups, parse_constant=reject_constant)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    fd, raw_tmp = tempfile.mkstemp(prefix=".run_tmp_", dir=path.parent)
    os.close(fd)
    tmp_path = Path(raw_tmp)
    try:
        tmp_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _validate_run_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise AgentError("--name must be non-empty")
    if name in (".", "..") or "/" in name or "\\" in name or ":" in name:
        raise AgentError(f"invalid run name: {name!r}")
    return name


def _prompt_display_path(prompt_path: Path, root: Path) -> str:
    try:
        return prompt_path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return prompt_path.as_posix()


def _run_git(repo_dir: Path, *git_args: str) -> str:
    proc = subprocess.run(
        ["git", *git_args],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise AgentError(f"git {' '.join(git_args)} failed in {repo_dir}: {proc.stderr.strip()}")
    return proc.stdout


def get_git_info(repo_dir: Path) -> tuple[str, bool]:
    """Return (HEAD commit hash, is_dirty) for repo_dir."""
    commit = _run_git(repo_dir, "rev-parse", "HEAD").strip()
    dirty = bool(_run_git(repo_dir, "status", "--porcelain").strip())
    return commit, dirty


def build_model(model_name: str) -> models.Model:
    """Instantiate a supported CLI model by name."""
    if model_name == "no-answer":
        return models.NoAnswerModel()
    raise AgentError(f"unknown model {model_name!r}; supported: 'no-answer'")


def load_questions(questions_path: Path) -> list[tuple[str, str]]:
    """Read and validate benchmark/v1/<split>/questions.jsonl."""
    if not questions_path.is_file():
        raise AgentError(f"missing questions file: {questions_path}")

    items: list[tuple[str, str]] = []
    seen_ids: set[str] = set()
    with open(questions_path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            try:
                obj = _strict_json_loads(line)
            except (json.JSONDecodeError, ValueError) as exc:
                raise AgentError(f"{questions_path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(obj, dict) or set(obj.keys()) != QUESTION_KEYS:
                raise AgentError(
                    f"{questions_path}:{line_no}: expected JSON object with 'id' and 'question'"
                )
            qid, text = obj["id"], obj["question"]
            if not isinstance(qid, str) or not qid.strip():
                raise AgentError(f"{questions_path}:{line_no}: invalid id")
            if not isinstance(text, str) or not text.strip():
                raise AgentError(f"{questions_path}:{line_no}: invalid question")
            if qid in seen_ids:
                raise AgentError(f"{questions_path}:{line_no}: duplicate id {qid!r}")
            seen_ids.add(qid)
            items.append((qid, text))

    if not items:
        raise AgentError(f"empty questions file: {questions_path}")
    return items


class _RunRecorder:
    """Appends events and responses to disk immediately and tracks run totals."""

    def __init__(
        self,
        run_dir: Path,
        seq: int = 0,
        answered: int = 0,
        steps: int = 0,
        tool_calls: int = 0,
        tool_errors: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        self.run_dir = run_dir
        self.events_path = run_dir / "events.jsonl"
        self.responses_path = run_dir / "responses.jsonl"
        self.seq = seq
        self.answered = answered
        self.steps = steps
        self.tool_calls = tool_calls
        self.tool_errors = tool_errors
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens

    def record_event(
        self,
        question_id: str,
        step: int,
        kind: str,
        content: Any,
        ms: int,
        usage: models.Usage | None = None,
    ) -> dict[str, Any]:
        self.seq += 1
        event: dict[str, Any] = {
            "seq": self.seq,
            "utc": _utc_now(),
            "question_id": question_id,
            "step": step,
            "kind": kind,
            "content": content,
            "ms": ms,
        }
        if usage is not None:
            event["input_tokens"] = usage.input_tokens
            event["output_tokens"] = usage.output_tokens
            self.steps += 1
            self.input_tokens += usage.input_tokens
            self.output_tokens += usage.output_tokens
        elif kind == "tool_call":
            self.tool_calls += 1
        elif kind == "tool_error":
            self.tool_errors += 1

        with open(self.events_path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def record_response(self, question_id: str, response: str) -> None:
        row = {"id": question_id, "response": response}
        with open(self.responses_path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.answered += 1


def _load_existing_responses(
    responses_path: Path, valid_ids: frozenset[str]
) -> set[str]:
    if not responses_path.exists():
        return set()
    done_ids: set[str] = set()
    with open(responses_path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            try:
                obj = _strict_json_loads(line)
            except (json.JSONDecodeError, ValueError) as exc:
                raise AgentError(f"{responses_path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(obj, dict) or set(obj.keys()) != RESPONSE_KEYS:
                raise AgentError(
                    f"{responses_path}:{line_no}: expected 'id' and 'response'"
                )
            qid, resp = obj["id"], obj["response"]
            if not isinstance(qid, str) or not isinstance(resp, str):
                raise AgentError(f"{responses_path}:{line_no}: invalid response row")
            if qid in done_ids:
                raise AgentError(f"{responses_path}:{line_no}: duplicate id {qid!r}")
            if qid not in valid_ids:
                raise AgentError(f"{responses_path}:{line_no}: unknown id {qid!r}")
            done_ids.add(qid)
    return done_ids


def _load_existing_events(events_path: Path) -> dict[str, int]:
    counts = {
        "seq": 0,
        "steps": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }
    if not events_path.exists():
        return counts
    with open(events_path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            try:
                obj = _strict_json_loads(line)
            except (json.JSONDecodeError, ValueError) as exc:
                raise AgentError(f"{events_path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(obj, dict):
                raise AgentError(f"{events_path}:{line_no}: expected JSON object")
            seq = obj.get("seq")
            if isinstance(seq, bool) or not isinstance(seq, int) or seq <= counts["seq"]:
                raise AgentError(f"{events_path}:{line_no}: invalid seq {seq!r}")
            counts["seq"] = seq
            kind = obj.get("kind")
            if kind == "model_reply":
                counts["steps"] += 1
                counts["input_tokens"] += int(obj["input_tokens"])
                counts["output_tokens"] += int(obj["output_tokens"])
            elif kind == "tool_call":
                counts["tool_calls"] += 1
            elif kind == "tool_error":
                counts["tool_errors"] += 1
    return counts


def _load_resume_state(
    run_dir: Path,
    expected: dict[str, Any],
    valid_ids: frozenset[str],
) -> tuple[str, set[str], dict[str, int]]:
    meta_path = run_dir / "run.json"
    if not meta_path.is_file():
        raise AgentError(f"cannot resume: missing {meta_path}")
    try:
        existing = _strict_json_loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError) as exc:
        raise AgentError(f"invalid {meta_path}: {exc}") from exc
    if not isinstance(existing, dict):
        raise AgentError(f"expected JSON object in {meta_path}")

    for key in RESUME_CHECK_KEYS:
        if existing.get(key) != expected[key]:
            raise AgentError(
                f"cannot resume: {key} mismatch (recorded {existing.get(key)!r}, current {expected[key]!r})"
            )

    started_utc = existing.get("started_utc")
    if not isinstance(started_utc, str) or not started_utc:
        raise AgentError(f"{meta_path}: missing valid 'started_utc'")

    done_ids = _load_existing_responses(run_dir / "responses.jsonl", valid_ids)
    counts = _load_existing_events(run_dir / "events.jsonl")
    return started_utc, done_ids, counts


def _call_model_with_retry(
    model: models.Model,
    messages: list[dict[str, Any]],
    tools_spec: list[dict[str, Any]],
    question_id: str,
    step: int,
    recorder: _RunRecorder,
    retry_delays: tuple[float, ...],
    sleep_fn: Callable[[float], None],
    clock: Callable[[], float],
) -> models.ModelReply:
    attempt = 0
    while True:
        t0 = clock()
        try:
            reply = model.step(copy.deepcopy(messages), copy.deepcopy(tools_spec))
        except models.ModelError as exc:
            elapsed_ms = _elapsed_ms(clock, t0)
            if not exc.retryable or attempt >= len(retry_delays):
                raise
            delay = retry_delays[attempt]
            recorder.record_event(
                question_id=question_id,
                step=step,
                kind="retry",
                content={"attempt": attempt + 1, "delay_s": delay, "error": str(exc)},
                ms=elapsed_ms,
            )
            sleep_fn(delay)
            attempt += 1
            continue

        elapsed_ms = _elapsed_ms(clock, t0)
        serialized_calls = [
            {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
            for tc in reply.tool_calls
        ]
        recorder.record_event(
            question_id=question_id,
            step=step,
            kind="model_reply",
            content={"text": reply.text, "tool_calls": serialized_calls},
            ms=elapsed_ms,
            usage=reply.usage,
        )
        return reply


def _execute_tool_call(
    toolbox: Any,
    tc: models.ToolCall,
    question_id: str,
    step: int,
    recorder: _RunRecorder,
    clock: Callable[[], float],
) -> dict[str, Any]:
    recorder.record_event(
        question_id=question_id,
        step=step,
        kind="tool_call",
        content={"id": tc.id, "name": tc.name, "arguments": tc.arguments},
        ms=0,
    )
    t0 = clock()
    try:
        result = toolbox.call(tc.name, tc.arguments)
    except tools.ToolError as exc:
        elapsed_ms = _elapsed_ms(clock, t0)
        recorder.record_event(
            question_id=question_id,
            step=step,
            kind="tool_error",
            content={"id": tc.id, "name": tc.name, "error": str(exc)},
            ms=elapsed_ms,
        )
        return {
            "role": "tool",
            "tool_call_id": tc.id,
            "name": tc.name,
            "content": json.dumps({"error": str(exc)}, ensure_ascii=False),
            "is_error": True,
        }
    elapsed_ms = _elapsed_ms(clock, t0)
    recorder.record_event(
        question_id=question_id,
        step=step,
        kind="tool_result",
        content={"id": tc.id, "name": tc.name, "result": result},
        ms=elapsed_ms,
    )
    return {
        "role": "tool",
        "tool_call_id": tc.id,
        "name": tc.name,
        "content": json.dumps(result, ensure_ascii=False),
        "is_error": False,
    }


def _run_question(
    model: models.Model,
    toolbox: Any,
    prompt_text: str,
    question_id: str,
    question_text: str,
    tools_spec: list[dict[str, Any]],
    max_steps: int,
    recorder: _RunRecorder,
    retry_delays: tuple[float, ...],
    sleep_fn: Callable[[float], None],
    clock: Callable[[], float],
) -> str:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": prompt_text},
        {"role": "user", "content": question_text},
    ]

    for step in range(1, max_steps + 1):
        reply = _call_model_with_retry(
            model=model,
            messages=messages,
            tools_spec=tools_spec,
            question_id=question_id,
            step=step,
            recorder=recorder,
            retry_delays=retry_delays,
            sleep_fn=sleep_fn,
            clock=clock,
        )
        if not reply.tool_calls:
            recorder.record_event(question_id, step, "final", reply.text, 0)
            return reply.text

        serialized_calls = [
            {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
            for tc in reply.tool_calls
        ]
        messages = [
            *messages,
            {"role": "assistant", "content": reply.text, "tool_calls": serialized_calls},
        ]
        for tc in reply.tool_calls:
            tool_msg = _execute_tool_call(toolbox, tc, question_id, step, recorder, clock)
            messages = [*messages, tool_msg]

    recorder.record_event(question_id, max_steps, "max_steps", "", 0)
    return ""


def _build_run_metadata(
    base: dict[str, Any],
    started_utc: str,
    finished_utc: str | None,
    question_count: int,
    recorder: _RunRecorder,
) -> dict[str, Any]:
    return {
        **base,
        "started_utc": started_utc,
        "finished_utc": finished_utc,
        "questions": question_count,
        "answered": recorder.answered,
        "steps": recorder.steps,
        "tool_calls": recorder.tool_calls,
        "tool_errors": recorder.tool_errors,
        "input_tokens": recorder.input_tokens,
        "output_tokens": recorder.output_tokens,
    }


def _prepare_run_inputs(
    root: Path,
    split: str,
    store_path: Path,
    name: str,
    prompt_path: Path | None,
    limit: int | None,
    confirm_exam: bool,
    max_steps: int,
) -> tuple[str, Path, str, Path, list[tuple[str, str]]]:
    if split not in VALID_SPLITS:
        raise AgentError(f"invalid split {split!r}; expected 'dev' or 'exam'")
    if split == "exam" and not confirm_exam:
        raise AgentError("refusing to run on exam split without --confirm-exam")
    run_name = _validate_run_name(name)
    if limit is not None and (isinstance(limit, bool) or limit < 1):
        raise AgentError(f"--limit must be >= 1, got {limit!r}")
    if isinstance(max_steps, bool) or max_steps < 1:
        raise AgentError(f"max_steps must be >= 1, got {max_steps!r}")
    if not store_path.is_file():
        raise AgentError(f"missing store database: {store_path}")

    resolved_prompt = root / DEFAULT_PROMPT_REL if prompt_path is None else prompt_path
    if not resolved_prompt.is_file():
        raise AgentError(f"missing prompt file: {resolved_prompt}")
    prompt_text = resolved_prompt.read_text(encoding="utf-8")
    if not prompt_text.strip():
        raise AgentError(f"empty prompt file: {resolved_prompt}")

    questions_path = root / "benchmark" / BENCHMARK_VERSION / split / "questions.jsonl"
    all_questions = load_questions(questions_path)
    return run_name, resolved_prompt, prompt_text, questions_path, all_questions


def _init_recorder(
    run_dir: Path,
    resume: bool,
    base_meta: dict[str, Any],
    valid_ids: frozenset[str],
) -> tuple[str, set[str], _RunRecorder]:
    if resume:
        started_utc, done_ids, counts = _load_resume_state(
            run_dir=run_dir,
            expected=base_meta,
            valid_ids=valid_ids,
        )
        recorder = _RunRecorder(
            run_dir=run_dir,
            seq=counts["seq"],
            answered=len(done_ids),
            steps=counts["steps"],
            tool_calls=counts["tool_calls"],
            tool_errors=counts["tool_errors"],
            input_tokens=counts["input_tokens"],
            output_tokens=counts["output_tokens"],
        )
        return started_utc, done_ids, recorder

    if run_dir.exists():
        raise AgentError(f"run directory already exists: {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=False)
    return _utc_now(), set(), _RunRecorder(run_dir=run_dir)


def run_agent(
    root: Path,
    model: models.Model,
    split: str,
    store_path: Path,
    name: str,
    prompt_path: Path | None = None,
    limit: int | None = None,
    resume: bool = False,
    confirm_exam: bool = False,
    max_steps: int = DEFAULT_MAX_STEPS,
    retry_delays: tuple[float, ...] = DEFAULT_RETRY_DELAYS,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.perf_counter,
    toolbox: Any = None,
    git_info_fn: Callable[[Path], tuple[str, bool]] = get_git_info,
) -> dict[str, Any]:
    """Run the agent over a benchmark split, recording events, responses, and metadata."""
    run_name, resolved_prompt, prompt_text, questions_path, all_questions = _prepare_run_inputs(
        root=root, split=split, store_path=store_path, name=name,
        prompt_path=prompt_path, limit=limit, confirm_exam=confirm_exam, max_steps=max_steps,
    )
    target_questions = all_questions[:limit]
    code_commit, code_dirty = git_info_fn(ROOT)
    base_meta: dict[str, Any] = {
        "name": run_name,
        "model": model.name,
        "split": split,
        "prompt_file": _prompt_display_path(resolved_prompt, root),
        "prompt_sha256": _sha256_file(resolved_prompt),
        "questions_sha256": _sha256_file(questions_path),
        "store_sha256": _sha256_file(store_path),
        "code_commit": code_commit,
        "code_dirty": code_dirty,
        "max_steps": max_steps,
    }

    run_dir = root / "runs" / run_name
    started_utc, done_ids, recorder = _init_recorder(
        run_dir, resume, base_meta, frozenset(qid for qid, _ in all_questions)
    )
    meta_path = run_dir / "run.json"
    _write_json_atomic(
        meta_path,
        _build_run_metadata(base_meta, started_utc, None, len(target_questions), recorder),
    )

    tb_ctx = nullcontext(toolbox) if toolbox is not None else tools.Toolbox(store_path)
    with tb_ctx as active_toolbox:
        for qid, qtext in target_questions:
            if qid in done_ids:
                continue
            response = _run_question(
                model=model, toolbox=active_toolbox, prompt_text=prompt_text,
                question_id=qid, question_text=qtext, tools_spec=tools.TOOLS,
                max_steps=max_steps, recorder=recorder, retry_delays=retry_delays,
                sleep_fn=sleep_fn, clock=clock,
            )
            recorder.record_response(qid, response)
            _write_json_atomic(
                meta_path,
                _build_run_metadata(
                    base_meta, started_utc, None, len(target_questions), recorder
                ),
            )

    final_meta = _build_run_metadata(
        base_meta, started_utc, _utc_now(), len(target_questions), recorder
    )
    _write_json_atomic(meta_path, final_meta)
    return final_meta


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the financial Q&A agent on benchmark questions.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run the agent on a benchmark split.")
    run_parser.add_argument("--model", required=True, help="Model name (e.g. 'no-answer').")
    run_parser.add_argument("--split", required=True, choices=["dev", "exam"])
    run_parser.add_argument("--store", required=True, help="Path to DuckDB store.")
    run_parser.add_argument("--name", required=True, help="Run directory name under runs/.")
    run_parser.add_argument("--limit", type=int, default=None, help="Maximum number of questions.")
    run_parser.add_argument("--resume", action="store_true", help="Resume an interrupted run.")
    run_parser.add_argument(
        "--confirm-exam",
        action="store_true",
        help="Confirm running on the exam split.",
    )
    return parser


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """CLI entry point for agent runs."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = _build_parser().parse_args(argv)
    try:
        model = build_model(args.model)
        summary = run_agent(
            root=root,
            model=model,
            split=args.split,
            store_path=Path(args.store),
            name=args.name,
            limit=args.limit,
            resume=args.resume,
            confirm_exam=args.confirm_exam,
        )
    except (AgentError, models.ModelError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(
        f"Completed run {summary['name']}: {summary['answered']}/{summary['questions']} answered "
        f"in {summary['steps']} steps"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
