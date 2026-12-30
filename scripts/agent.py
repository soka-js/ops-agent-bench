"""Tool-calling agent loop with full event logging and resume support (ADR 0013).

Usage:
    .venv\\Scripts\\python.exe scripts/agent.py run [--benchmark v1|v2] --model no-answer --split dev --store build/store.duckdb --name NAME [--limit N] [--resume] [--confirm-exam]
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import grade  # noqa: E402
import local_model  # noqa: E402
import models  # noqa: E402
import tools  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = "v1"
VALID_BENCHMARKS: frozenset[str] = frozenset({"v1", "v2"})
DEFAULT_PROMPTS: dict[str, Path] = {
    "v1": Path("prompts") / "agent_v1.md",
    "v2": Path("prompts") / "agent_v2.md",
}
HOUSE_RULES_REL = Path("prompts") / "house_rules.md"
FORMAT_RETRY_REL = Path("prompts") / "format_retry.md"
VALID_SPLITS: frozenset[str] = frozenset({"dev", "exam"})
DEFAULT_MAX_STEPS = 12
DEFAULT_RETRY_DELAYS: tuple[float, ...] = (1.0, 2.0, 4.0)
QUESTION_KEYS: frozenset[str] = frozenset({"id", "question"})
RESPONSE_KEYS: frozenset[str] = frozenset({"id", "response"})
RESUME_CHECK_KEYS: tuple[str, ...] = (
    "model",
    "model_settings",
    "benchmark",
    "split",
    "prompt_sha256",
    "house_rules_sha256",
    "format_retry_sha256",
    "questions_sha256",
    "store_sha256",
    "max_steps",
)
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")
_RUN_NAME_RE = re.compile(r"^[A-Za-z0-9_-](?:[A-Za-z0-9._-]*[A-Za-z0-9_-])?$")
_WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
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


def _strict_json_dumps(payload: Any, *, indent: int | None = None) -> str:
    dumped = json.dumps(payload, indent=indent, ensure_ascii=False, allow_nan=False)
    return _SURROGATE_RE.sub(lambda m: f"\\u{ord(m.group(0)):04x}", dumped)


def _sanitize_json_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "-Infinity" if value < 0 else "Infinity"
        return value
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise TypeError(f"JSON object key must be str, got {type(k).__name__}")
            sanitized[k] = _sanitize_json_value(v)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_json_value(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_sanitize_json_value(v) for v in value)
    return value


def _validate_token_count(field: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} must be int, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{field} must be >= 0, got {value}")
    return value


def _validate_usage(usage: Any) -> tuple[int | None, int | None, Exception | None]:
    if not isinstance(usage, models.Usage):
        return None, None, TypeError(f"usage must be Usage, got {type(usage).__name__}")
    first_err: Exception | None = None
    in_tok: int | None = None
    out_tok: int | None = None
    try:
        in_tok = _validate_token_count("input_tokens", usage.input_tokens)
    except (TypeError, ValueError) as exc:
        first_err = exc
    try:
        out_tok = _validate_token_count("output_tokens", usage.output_tokens)
    except (TypeError, ValueError) as exc:
        if first_err is None:
            first_err = exc
    return in_tok, out_tok, first_err


def _sanitize_reply(reply: models.ModelReply) -> models.ModelReply:
    sanitized_calls = tuple(
        models.ToolCall(
            id=tc.id,
            name=tc.name,
            arguments=_sanitize_json_value(tc.arguments),
        )
        for tc in reply.tool_calls
    )
    return models.ModelReply(
        text=reply.text,
        tool_calls=sanitized_calls,
        usage=reply.usage,
        reasoning=reply.reasoning,
        finish_reason=reply.finish_reason,
    )


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    fd, raw_tmp = tempfile.mkstemp(prefix=".run_tmp_", dir=path.parent)
    os.close(fd)
    tmp_path = Path(raw_tmp)
    try:
        tmp_path.write_bytes(data)
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    text = _strict_json_dumps(payload, indent=2) + "\n"
    _write_bytes_atomic(path, text.encode("utf-8"))


def _validate_run_name(name: str) -> str:
    if not isinstance(name, str) or _RUN_NAME_RE.fullmatch(name) is None:
        raise AgentError(f"invalid run name: {name!r}")
    if name.partition(".")[0].upper() in _WINDOWS_RESERVED_NAMES:
        raise AgentError(f"reserved Windows run name: {name!r}")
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


def _get_model_settings(model: models.Model) -> dict[str, Any] | None:
    raw = getattr(model, "settings", None)
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise AgentError(f"model.settings must be a dict or None, got {type(raw).__name__}")
    return copy.deepcopy(raw)


def build_model(
    model_name: str,
    *,
    base_url: str = local_model.DEFAULT_BASE_URL,
    weights: str | Path | Sequence[str | Path] | None = None,
    server: str | None = None,
) -> models.Model:
    """Instantiate a supported CLI model by name."""
    if model_name == "no-answer":
        if weights is not None or server is not None:
            raise AgentError("--weights and --server are not accepted with 'no-answer'")
        return models.NoAnswerModel()
    if model_name.startswith("local:"):
        if weights is None:
            raise AgentError("--weights is required with local:<id>")
        if server is None:
            raise AgentError("--server is required with local:<id>")
        try:
            return local_model.LocalModel(
                model_id=model_name[len("local:") :],
                weights_path=weights,
                server=server,
                base_url=base_url,
            )
        except (ValueError, OSError) as exc:
            raise AgentError(str(exc)) from exc
    raise AgentError(f"unknown model {model_name!r}; supported: 'no-answer', 'local:<id>'")


def load_questions(questions_path: Path) -> list[tuple[str, str]]:
    """Read and validate benchmark/<benchmark>/<split>/questions.jsonl."""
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
        input_tokens: int | None = None,
        output_tokens: int | None = None,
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
        if kind == "model_reply":
            self.steps += 1
        elif kind == "tool_call":
            self.tool_calls += 1
        elif kind == "tool_error":
            self.tool_errors += 1

        if input_tokens is not None:
            event["input_tokens"] = input_tokens
            self.input_tokens += input_tokens
        if output_tokens is not None:
            event["output_tokens"] = output_tokens
            self.output_tokens += output_tokens

        with open(self.events_path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(_strict_json_dumps(event) + "\n")
        return event

    def record_response(self, question_id: str, response: str) -> None:
        row = {"id": question_id, "response": response}
        with open(self.responses_path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(_strict_json_dumps(row) + "\n")
        self.answered += 1


def _split_lf_lines(raw: bytes) -> list[bytes]:
    parts = raw.split(b"\n")
    lines = [part + b"\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _read_jsonl_for_resume(
    path: Path,
) -> tuple[list[tuple[int, Any]], bytes | None, str | None]:
    if not path.exists():
        return [], None, None

    raw = path.read_bytes()
    raw_lines = _split_lf_lines(raw)
    parsed: list[tuple[int, Any]] = []
    repaired_bytes: bytes | None = None
    dropped_text: str | None = None

    for line_no, raw_line in enumerate(raw_lines, 1):
        has_newline = raw_line.endswith(b"\n")
        try:
            obj = _strict_json_loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            if not has_newline:
                dropped_text = raw_line.decode("utf-8", errors="backslashreplace")
                repaired_bytes = b"".join(raw_lines[:-1])
                break
            raise AgentError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
        parsed.append((line_no, obj))
        if not has_newline:
            repaired_bytes = raw.rstrip(b"\r") + b"\n"

    return parsed, repaired_bytes, dropped_text


def _validate_existing_responses(
    responses_path: Path,
    rows: list[tuple[int, Any]],
    valid_ids: frozenset[str],
) -> set[str]:
    done_ids: set[str] = set()
    for line_no, obj in rows:
        if not isinstance(obj, dict) or set(obj.keys()) != RESPONSE_KEYS:
            raise AgentError(f"{responses_path}:{line_no}: expected 'id' and 'response'")
        qid, resp = obj["id"], obj["response"]
        if not isinstance(qid, str) or not isinstance(resp, str):
            raise AgentError(f"{responses_path}:{line_no}: invalid response row")
        if qid in done_ids:
            raise AgentError(f"{responses_path}:{line_no}: duplicate id {qid!r}")
        if qid not in valid_ids:
            raise AgentError(f"{responses_path}:{line_no}: unknown id {qid!r}")
        done_ids.add(qid)
    return done_ids


def _validate_existing_events(
    events_path: Path,
    rows: list[tuple[int, Any]],
) -> tuple[dict[str, int], set[str]]:
    counts = {
        "seq": 0,
        "steps": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }
    completed_qids: set[str] = set()
    for line_no, obj in rows:
        if not isinstance(obj, dict):
            raise AgentError(f"{events_path}:{line_no}: expected JSON object")
        seq = obj.get("seq")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq <= counts["seq"]:
            raise AgentError(f"{events_path}:{line_no}: invalid seq {seq!r}")
        counts["seq"] = seq
        kind = obj.get("kind")
        if kind == "model_reply":
            counts["steps"] += 1
        elif kind == "tool_call":
            counts["tool_calls"] += 1
        elif kind == "tool_error":
            counts["tool_errors"] += 1
        elif kind in ("final", "max_steps", "context_full"):
            qid = obj.get("question_id")
            if isinstance(qid, str):
                completed_qids.add(qid)
        if "input_tokens" in obj:
            counts["input_tokens"] += int(obj["input_tokens"])
        if "output_tokens" in obj:
            counts["output_tokens"] += int(obj["output_tokens"])
    return counts, completed_qids


def _validate_resume_meta(meta_path: Path, expected: dict[str, Any]) -> dict[str, Any]:
    try:
        existing = _strict_json_loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError) as exc:
        raise AgentError(f"invalid {meta_path}: {exc}") from exc
    if not isinstance(existing, dict):
        raise AgentError(f"expected JSON object in {meta_path}")

    for key in RESUME_CHECK_KEYS:
        recorded = existing.get(key, DEFAULT_BENCHMARK if key == "benchmark" else None)
        if recorded != expected[key]:
            raise AgentError(
                f"cannot resume: {key} mismatch (recorded {recorded!r}, current {expected[key]!r})"
            )
    if not isinstance(existing.get("started_utc"), str) or not existing["started_utc"]:
        raise AgentError(f"{meta_path}: missing valid 'started_utc'")
    if not isinstance(existing.get("code_commit"), str) or not existing["code_commit"]:
        raise AgentError(f"{meta_path}: missing valid 'code_commit'")
    if not isinstance(existing.get("code_dirty"), bool):
        raise AgentError(f"{meta_path}: missing valid 'code_dirty'")
    if not isinstance(existing.get("resumed"), list):
        raise AgentError(f"{meta_path}: missing valid 'resumed'")
    return existing


def _load_resume_state(
    run_dir: Path,
    expected: dict[str, Any],
    valid_ids: frozenset[str],
    target_ids: frozenset[str],
    limit: int | None,
) -> tuple[
    dict[str, Any],
    set[str],
    _RunRecorder,
    list[dict[str, Any]],
    tuple[tuple[Path, bytes], ...],
]:
    meta_path = run_dir / "run.json"
    responses_path = run_dir / "responses.jsonl"
    events_path = run_dir / "events.jsonl"

    existing = _validate_resume_meta(meta_path, expected)
    resp_rows, resp_repair, resp_dropped = _read_jsonl_for_resume(responses_path)
    done_ids = _validate_existing_responses(responses_path, resp_rows, valid_ids)

    outside_limit = sorted(done_ids - target_ids)
    if outside_limit:
        raise AgentError(
            f"cannot resume: --limit {limit} excludes already answered question(s): {', '.join(outside_limit)}"
        )

    ev_rows, ev_repair, ev_dropped = _read_jsonl_for_resume(events_path)
    counts, completed_qids = _validate_existing_events(events_path, ev_rows)

    missing_events = sorted(done_ids - completed_qids)
    if missing_events:
        raise AgentError(
            f"cannot resume: response(s) without final/max_steps/context_full event: {', '.join(missing_events)}"
        )

    pending_repairs: list[tuple[Path, bytes]] = []
    if ev_repair is not None:
        pending_repairs.append((events_path, ev_repair))
    if resp_repair is not None:
        pending_repairs.append((responses_path, resp_repair))

    dropped: dict[str, str] = {}
    if ev_dropped is not None:
        dropped["events.jsonl"] = ev_dropped
    if resp_dropped is not None:
        dropped["responses.jsonl"] = resp_dropped

    prev_resumed = existing["resumed"]
    prev_dropped = prev_resumed[-1]["dropped"] if prev_resumed else {}
    new_dropped = {k: v for k, v in dropped.items() if prev_dropped.get(k) != v}

    resumed_entry = {
        "utc": _utc_now(),
        "code_commit": expected["code_commit"],
        "code_dirty": expected["code_dirty"],
        "dropped": new_dropped,
    }
    resumed_history = [*prev_resumed, resumed_entry]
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
    return existing, done_ids, recorder, resumed_history, tuple(pending_repairs)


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
            raw_reply = model.step(copy.deepcopy(messages), copy.deepcopy(tools_spec))
        except models.ContextFull as exc:
            elapsed_ms = _elapsed_ms(clock, t0)
            recorder.record_event(
                question_id=question_id,
                step=step,
                kind="context_full",
                content={"error": str(exc)},
                ms=elapsed_ms,
            )
            raise
        except models.ModelError as exc:
            elapsed_ms = _elapsed_ms(clock, t0)
            if exc.retryable and attempt < len(retry_delays):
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
            recorder.record_event(
                question_id=question_id,
                step=step,
                kind="error",
                content={"where": "model", "type": type(exc).__name__, "error": str(exc)},
                ms=elapsed_ms,
            )
            raise
        except Exception as exc:
            elapsed_ms = _elapsed_ms(clock, t0)
            recorder.record_event(
                question_id=question_id,
                step=step,
                kind="error",
                content={"where": "model", "type": type(exc).__name__, "error": str(exc)},
                ms=elapsed_ms,
            )
            raise

        elapsed_ms = _elapsed_ms(clock, t0)
        in_tokens: int | None = None
        out_tokens: int | None = None
        try:
            in_tokens, out_tokens, usage_err = _validate_usage(raw_reply.usage)
            if usage_err is not None:
                raise usage_err
            reply = _sanitize_reply(raw_reply)
            serialized_calls = [
                {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                for tc in reply.tool_calls
            ]
            event_content: dict[str, Any] = {
                "text": reply.text,
                "tool_calls": serialized_calls,
            }
            if reply.reasoning:
                event_content["reasoning"] = reply.reasoning
            if reply.finish_reason:
                event_content["finish_reason"] = reply.finish_reason
            _strict_json_dumps(event_content)
        except Exception as exc:
            requested_tools = [
                tc.name if isinstance(tc.name, str) else f"<{type(tc.name).__name__}>"
                for tc in raw_reply.tool_calls
            ]
            recorder.record_event(
                question_id=question_id,
                step=step,
                kind="error",
                content={
                    "where": "model",
                    "type": type(exc).__name__,
                    "error": str(exc),
                    "tool_calls": requested_tools,
                },
                ms=elapsed_ms,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
            )
            raise
        recorder.record_event(
            question_id=question_id,
            step=step,
            kind="model_reply",
            content=event_content,
            ms=elapsed_ms,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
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
            "content": _strict_json_dumps({"error": str(exc)}),
            "is_error": True,
        }
    except Exception as exc:
        elapsed_ms = _elapsed_ms(clock, t0)
        recorder.record_event(
            question_id=question_id,
            step=step,
            kind="error",
            content={"where": "tool", "type": type(exc).__name__, "error": str(exc)},
            ms=elapsed_ms,
        )
        raise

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
        "content": _strict_json_dumps(result),
        "is_error": False,
    }


def _request_format_retry(
    model: models.Model,
    messages: list[dict[str, Any]],
    first_reply: models.ModelReply,
    format_retry_text: str,
    tools_spec: list[dict[str, Any]],
    question_id: str,
    step: int,
    recorder: _RunRecorder,
    retry_delays: tuple[float, ...],
    sleep_fn: Callable[[float], None],
    clock: Callable[[], float],
) -> str:
    recorder.record_event(
        question_id=question_id,
        step=step,
        kind="format_retry",
        content={"text": first_reply.text},
        ms=0,
    )
    assistant_msg: dict[str, Any] = {
        "role": "assistant",
        "content": first_reply.text,
    }
    if first_reply.reasoning:
        assistant_msg["reasoning"] = first_reply.reasoning
    retry_messages = [
        *messages,
        assistant_msg,
        {"role": "user", "content": format_retry_text},
    ]
    retry_step = step + 1
    try:
        retry_reply = _call_model_with_retry(
            model=model,
            messages=retry_messages,
            tools_spec=tools_spec,
            question_id=question_id,
            step=retry_step,
            recorder=recorder,
            retry_delays=retry_delays,
            sleep_fn=sleep_fn,
            clock=clock,
        )
    except models.ContextFull:
        return ""
    if retry_reply.tool_calls:
        final_text = first_reply.text
    elif retry_reply.finish_reason == "length":
        final_text = ""
    else:
        final_text = retry_reply.text
    recorder.record_event(question_id, retry_step, "final", final_text, 0)
    return final_text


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
    format_retry_text: str | None = None,
) -> str:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": prompt_text},
        {"role": "user", "content": question_text},
    ]

    for step in range(1, max_steps + 1):
        try:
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
        except models.ContextFull:
            return ""
        if not reply.tool_calls:
            if reply.finish_reason == "length":
                recorder.record_event(question_id, step, "final", "", 0)
                return ""
            if format_retry_text is not None and grade.parse_response(reply.text) is None:
                return _request_format_retry(
                    model=model,
                    messages=messages,
                    first_reply=reply,
                    format_retry_text=format_retry_text,
                    tools_spec=tools_spec,
                    question_id=question_id,
                    step=step,
                    recorder=recorder,
                    retry_delays=retry_delays,
                    sleep_fn=sleep_fn,
                    clock=clock,
                )
            recorder.record_event(question_id, step, "final", reply.text, 0)
            return reply.text

        serialized_calls = [
            {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
            for tc in reply.tool_calls
        ]
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": reply.text,
            "tool_calls": serialized_calls,
        }
        if reply.reasoning:
            assistant_msg["reasoning"] = reply.reasoning
        messages = [*messages, assistant_msg]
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
    resumed: list[dict[str, Any]],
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
        "resumed": resumed,
    }


def _prepare_run_inputs(
    root: Path,
    benchmark: str,
    split: str,
    store_path: Path,
    name: str,
    prompt_path: Path | None,
    limit: int | None,
    confirm_exam: bool,
    max_steps: int,
) -> tuple[str, Path, str, str | None, str | None, str | None, Path, list[tuple[str, str]]]:
    if benchmark not in VALID_BENCHMARKS:
        raise AgentError(f"invalid benchmark {benchmark!r}; expected 'v1' or 'v2'")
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

    resolved_prompt = root / DEFAULT_PROMPTS[benchmark] if prompt_path is None else prompt_path
    if not resolved_prompt.is_file():
        raise AgentError(f"missing prompt file: {resolved_prompt}")
    prompt_text = resolved_prompt.read_text(encoding="utf-8")
    if not prompt_text.strip():
        raise AgentError(f"empty prompt file: {resolved_prompt}")

    house_rules_sha256: str | None = None
    format_retry_text: str | None = None
    format_retry_sha256: str | None = None
    if benchmark == "v2":
        house_rules_path = root / HOUSE_RULES_REL
        if not house_rules_path.is_file():
            raise AgentError(f"missing house rules file: {house_rules_path}")
        house_rules_text = house_rules_path.read_text(encoding="utf-8")
        if not house_rules_text.strip():
            raise AgentError(f"empty house rules file: {house_rules_path}")
        prompt_text = f"{prompt_text.rstrip()}\n\n{house_rules_text}"
        house_rules_sha256 = _sha256_file(house_rules_path)

        format_retry_path = root / FORMAT_RETRY_REL
        if not format_retry_path.is_file():
            raise AgentError(f"missing format retry file: {format_retry_path}")
        format_retry_text = format_retry_path.read_text(encoding="utf-8")
        if not format_retry_text.strip():
            raise AgentError(f"empty format retry file: {format_retry_path}")
        format_retry_sha256 = _sha256_file(format_retry_path)

    questions_path = root / "benchmark" / benchmark / split / "questions.jsonl"
    all_questions = load_questions(questions_path)
    return (
        run_name,
        resolved_prompt,
        prompt_text,
        house_rules_sha256,
        format_retry_text,
        format_retry_sha256,
        questions_path,
        all_questions,
    )


def _init_run_state(
    run_dir: Path,
    resume: bool,
    base_meta: dict[str, Any],
    valid_ids: frozenset[str],
    target_ids: frozenset[str],
    limit: int | None,
) -> tuple[
    dict[str, Any],
    str,
    set[str],
    _RunRecorder,
    list[dict[str, Any]],
    tuple[tuple[Path, bytes], ...],
]:
    if resume:
        if not run_dir.is_dir():
            raise AgentError(f"cannot resume: missing {run_dir}")
        meta_path = run_dir / "run.json"
        if not meta_path.exists():
            if not (run_dir / "events.jsonl").exists() and not (run_dir / "responses.jsonl").exists():
                return base_meta, _utc_now(), set(), _RunRecorder(run_dir=run_dir), [], ()
            raise AgentError(f"cannot resume: missing {meta_path}")
        existing, done_ids, recorder, resumed_history, pending_repairs = _load_resume_state(
            run_dir=run_dir,
            expected=base_meta,
            valid_ids=valid_ids,
            target_ids=target_ids,
            limit=limit,
        )
        preserved_meta = {
            **base_meta,
            "code_commit": existing["code_commit"],
            "code_dirty": existing["code_dirty"],
        }
        return (
            preserved_meta,
            existing["started_utc"],
            done_ids,
            recorder,
            resumed_history,
            pending_repairs,
        )

    if run_dir.exists():
        raise AgentError(f"run directory already exists: {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=False)
    return base_meta, _utc_now(), set(), _RunRecorder(run_dir=run_dir), [], ()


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
    benchmark: str = DEFAULT_BENCHMARK,
) -> dict[str, Any]:
    """Run the agent over a benchmark split, recording events, responses, and metadata."""
    (
        run_name,
        resolved_prompt,
        prompt_text,
        house_rules_sha256,
        format_retry_text,
        format_retry_sha256,
        questions_path,
        all_questions,
    ) = _prepare_run_inputs(
        root=root, benchmark=benchmark, split=split, store_path=store_path, name=name,
        prompt_path=prompt_path, limit=limit, confirm_exam=confirm_exam, max_steps=max_steps,
    )
    model_settings = _get_model_settings(model)
    target_questions = all_questions[:limit]
    code_commit, code_dirty = git_info_fn(ROOT)
    current_meta: dict[str, Any] = {
        "name": run_name,
        "model": model.name,
        "model_settings": model_settings,
        "benchmark": benchmark,
        "split": split,
        "prompt_file": _prompt_display_path(resolved_prompt, root),
        "prompt_sha256": _sha256_file(resolved_prompt),
        "house_rules_sha256": house_rules_sha256,
        "format_retry_sha256": format_retry_sha256,
        "questions_sha256": _sha256_file(questions_path),
        "store_sha256": _sha256_file(store_path),
        "code_commit": code_commit,
        "code_dirty": code_dirty,
        "max_steps": max_steps,
    }

    run_dir = root / "runs" / run_name
    base_meta, started_utc, done_ids, recorder, resumed_history, pending_repairs = _init_run_state(
        run_dir=run_dir,
        resume=resume,
        base_meta=current_meta,
        valid_ids=frozenset(qid for qid, _ in all_questions),
        target_ids=frozenset(qid for qid, _ in target_questions),
        limit=limit,
    )
    meta_path = run_dir / "run.json"
    _write_json_atomic(
        meta_path,
        _build_run_metadata(
            base_meta, started_utc, None, len(target_questions), recorder, resumed_history
        ),
    )
    for repair_path, repair_bytes in pending_repairs:
        _write_bytes_atomic(repair_path, repair_bytes)

    tb_ctx = nullcontext(toolbox) if toolbox is not None else tools.Toolbox(store_path)
    with tb_ctx as active_toolbox:
        try:
            for qid, qtext in target_questions:
                if qid in done_ids:
                    continue
                response = _run_question(
                    model=model, toolbox=active_toolbox, prompt_text=prompt_text,
                    question_id=qid, question_text=qtext, tools_spec=tools.TOOLS,
                    max_steps=max_steps, recorder=recorder, retry_delays=retry_delays,
                    sleep_fn=sleep_fn, clock=clock, format_retry_text=format_retry_text,
                )
                recorder.record_response(qid, response)
                _write_json_atomic(
                    meta_path,
                    _build_run_metadata(
                        base_meta, started_utc, None, len(target_questions), recorder, resumed_history
                    ),
                )
        except BaseException:
            _write_json_atomic(
                meta_path,
                _build_run_metadata(
                    base_meta, started_utc, None, len(target_questions), recorder, resumed_history
                ),
            )
            raise

    final_meta = _build_run_metadata(
        base_meta, started_utc, _utc_now(), len(target_questions), recorder, resumed_history
    )
    _write_json_atomic(meta_path, final_meta)
    return final_meta


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the financial Q&A agent on benchmark questions.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run the agent on a benchmark split.")
    run_parser.add_argument(
        "--benchmark",
        default=DEFAULT_BENCHMARK,
        choices=["v1", "v2"],
        help="Benchmark version (default: v1).",
    )
    run_parser.add_argument(
        "--model", required=True, help="Model name (e.g. 'no-answer', 'local:<id>')."
    )
    run_parser.add_argument(
        "--base-url",
        default=local_model.DEFAULT_BASE_URL,
        help="Loopback OpenAI-compatible base URL for local models.",
    )
    run_parser.add_argument(
        "--weights",
        nargs="+",
        action="extend",
        default=None,
        help="Path(s) to the local model weights files (required for local:<id>).",
    )
    run_parser.add_argument(
        "--server",
        default=None,
        help="Local inference server name and version (required for local:<id>).",
    )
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
        model = build_model(
            args.model,
            base_url=args.base_url,
            weights=args.weights,
            server=args.server,
        )
        summary = run_agent(
            root=root,
            model=model,
            split=args.split,
            store_path=Path(args.store),
            name=args.name,
            limit=args.limit,
            resume=args.resume,
            confirm_exam=args.confirm_exam,
            benchmark=args.benchmark,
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
