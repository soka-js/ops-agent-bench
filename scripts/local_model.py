"""Local OpenAI-compatible HTTP model connector restricted to loopback (ADR 0018)."""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import sys
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import models  # noqa: E402

DEFAULT_BASE_URL = "http://127.0.0.1:10100/inference/v1"
DEFAULT_TEMPERATURE = 0
DEFAULT_SEED = 2027
DEFAULT_MAX_OUTPUT_TOKENS = 8192
DEFAULT_TIMEOUT_S = 900
MAX_ERROR_BODY_CHARS = 500
ALLOWED_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_CONTEXT_FULL_PATTERNS: tuple[str, ...] = (
    "context",
    "n_ctx",
    "too many tokens",
    "prompt is too long",
)


def _sha256_file(path: Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _validate_non_empty_str(field: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _validate_timeout(timeout_s: Any) -> int | float:
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or timeout_s <= 0:
        raise ValueError(f"timeout_s must be > 0, got {timeout_s!r}")
    return timeout_s


def _validate_base_url(base_url: Any) -> tuple[str, str, int | None, str]:
    if not isinstance(base_url, str):
        raise ValueError("base_url must be a non-empty string")
    if any(ch.isspace() or ord(ch) < 32 or ch == "\\" for ch in base_url):
        raise ValueError(f"invalid characters in base_url: {base_url!r}")
    if "?" in base_url or "#" in base_url:
        raise ValueError(f"base_url must not contain query or fragment: {base_url!r}")
    parsed = urllib.parse.urlsplit(base_url)
    if parsed.scheme != "http":
        raise ValueError(f"base_url must use http scheme: {base_url!r}")
    if parsed.username is not None:
        raise ValueError(f"base_url must not contain credentials: {base_url!r}")
    host = parsed.hostname
    if host not in ALLOWED_HOSTS:
        raise ValueError(
            f"base_url host must be 127.0.0.1, localhost, or ::1, got {host!r}"
        )
    port = parsed.port
    if port is not None and port < 1:
        raise ValueError(f"invalid port in base_url: {port}")
    normalized_url = base_url.rstrip("/")
    endpoint_path = f"{parsed.path.rstrip('/')}/chat/completions"
    return normalized_url, host, port, endpoint_path


def _mentions_context(body_text: str) -> bool:
    lowered = body_text.lower()
    return any(pattern in lowered for pattern in _CONTEXT_FULL_PATTERNS)


def _format_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    wire_messages: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role")
        if role in ("system", "user"):
            wire_messages.append({"role": role, "content": msg["content"]})
        elif role == "assistant":
            wire_msg: dict[str, Any] = {"role": "assistant", "content": msg["content"]}
            if msg.get("reasoning"):
                wire_msg["reasoning_content"] = msg["reasoning"]
            raw_calls = msg.get("tool_calls")
            if raw_calls:
                wire_msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(
                                tc["arguments"], ensure_ascii=False, allow_nan=False
                            ),
                        },
                    }
                    for tc in raw_calls
                ]
            wire_messages.append(wire_msg)
        elif role == "tool":
            wire_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": msg["tool_call_id"],
                    "content": msg["content"],
                }
            )
        else:
            raise models.ModelError(f"unsupported message role: {role!r}", retryable=False)
    return wire_messages


def _format_tools(tools_spec: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }
        for tool in tools_spec
    ]


def _protocol_error(status: int, detail: str, body_text: str) -> models.ModelError:
    snippet = body_text[:MAX_ERROR_BODY_CHARS]
    return models.ModelError(f"HTTP {status}: {detail}: {snippet}", retryable=False)


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
        except json.JSONDecodeError:
            return {"invalid_arguments": raw_args}
        if isinstance(parsed, dict):
            return parsed
        return {"invalid_arguments": raw_args}
    text = "" if raw_args is None else json.dumps(raw_args, ensure_ascii=False)
    return {"invalid_arguments": text}


def _parse_tool_calls(
    raw_tool_calls: Any,
    status: int,
    body_text: str,
    next_id: Callable[[], str],
) -> tuple[models.ToolCall, ...]:
    if raw_tool_calls is None:
        return ()
    if not isinstance(raw_tool_calls, list):
        raise _protocol_error(status, "tool_calls must be a list", body_text)
    parsed_calls: list[models.ToolCall] = []
    for raw_tc in raw_tool_calls:
        if not isinstance(raw_tc, dict):
            raise _protocol_error(status, "tool_call entry must be an object", body_text)
        raw_id = raw_tc.get("id")
        if raw_id is None or (isinstance(raw_id, str) and not raw_id.strip()):
            tc_id = next_id()
        elif isinstance(raw_id, str):
            tc_id = raw_id
        else:
            raise _protocol_error(status, "invalid tool_call id", body_text)
        func = raw_tc.get("function")
        if not isinstance(func, dict):
            raise _protocol_error(status, "tool_call missing function object", body_text)
        tc_name = func.get("name")
        if not isinstance(tc_name, str) or not tc_name.strip():
            raise _protocol_error(status, "tool_call missing function name", body_text)
        tc_args = _parse_tool_arguments(func.get("arguments"))
        parsed_calls.append(models.ToolCall(id=tc_id, name=tc_name, arguments=tc_args))
    return tuple(parsed_calls)


def _is_valid_token_count(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= 0


def _parse_usage(raw_usage: Any, status: int, body_text: str) -> models.Usage:
    if not isinstance(raw_usage, dict):
        raise _protocol_error(status, "missing or invalid usage", body_text)
    prompt_tokens = raw_usage.get("prompt_tokens")
    completion_tokens = raw_usage.get("completion_tokens")
    if not _is_valid_token_count(prompt_tokens) or not _is_valid_token_count(completion_tokens):
        raise _protocol_error(status, "invalid usage token counts", body_text)
    return models.Usage(input_tokens=prompt_tokens, output_tokens=completion_tokens)


def _parse_optional_str(value: Any, field: str, status: int, body_text: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise _protocol_error(status, f"{field} must be string or null", body_text)
    return value


def _parse_completion(
    raw_body: bytes,
    status: int,
    next_id: Callable[[], str],
) -> models.ModelReply:
    body_text = raw_body.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _protocol_error(status, "invalid JSON response", body_text) from exc

    if not isinstance(data, dict):
        raise _protocol_error(status, "response must be a JSON object", body_text)
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise _protocol_error(status, "missing or invalid choices", body_text)

    choice = choices[0]
    message = choice.get("message")
    if not isinstance(message, dict):
        raise _protocol_error(status, "missing or invalid message", body_text)

    usage = _parse_usage(data.get("usage"), status, body_text)
    text = _parse_optional_str(message.get("content"), "content", status, body_text)
    reasoning = _parse_optional_str(
        message.get("reasoning_content"), "reasoning_content", status, body_text
    )
    finish_reason = _parse_optional_str(
        choice.get("finish_reason"), "finish_reason", status, body_text
    )
    tool_calls = _parse_tool_calls(message.get("tool_calls"), status, body_text, next_id)

    return models.ModelReply(
        text=text,
        tool_calls=tool_calls,
        usage=usage,
        reasoning=reasoning,
        finish_reason=finish_reason,
    )


class LocalModel:
    """OpenAI-compatible model talking strictly to an HTTP loopback server."""

    def __init__(
        self,
        model_id: str,
        weights_path: Path | str,
        server: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: int | float = DEFAULT_TIMEOUT_S,
    ) -> None:
        clean_id = _validate_non_empty_str("model_id", model_id)
        clean_server = _validate_non_empty_str("server", server)
        clean_timeout = _validate_timeout(timeout_s)
        normalized_url, host, port, endpoint_path = _validate_base_url(base_url)

        weights = Path(weights_path)
        if not weights.is_file():
            raise ValueError(f"weights file not found: {weights}")
        weights_sha256 = _sha256_file(weights)

        self._model_id = clean_id
        self.name = f"local:{clean_id}"
        self._host = host
        self._port = port
        self._endpoint_path = endpoint_path
        self._timeout_s = clean_timeout
        self._call_seq = 0
        self._settings: dict[str, Any] = {
            "base_url": normalized_url,
            "server": clean_server,
            "weights_file": weights.name,
            "weights_sha256": weights_sha256,
            "temperature": DEFAULT_TEMPERATURE,
            "seed": DEFAULT_SEED,
            "max_output_tokens": DEFAULT_MAX_OUTPUT_TOKENS,
            "timeout_s": clean_timeout,
        }

    @property
    def settings(self) -> dict[str, Any]:
        return dict(self._settings)

    def _next_call_id(self) -> str:
        self._call_seq += 1
        return f"call_{self._call_seq}"

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> models.ModelReply:
        payload = {
            "model": self._model_id,
            "messages": _format_messages(messages),
            "tools": _format_tools(tools),
            "temperature": DEFAULT_TEMPERATURE,
            "seed": DEFAULT_SEED,
            "max_tokens": DEFAULT_MAX_OUTPUT_TOKENS,
            "stream": False,
        }
        request_bytes = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        try:
            conn = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout_s)
            with contextlib.closing(conn):
                conn.request("POST", self._endpoint_path, body=request_bytes, headers=headers)
                response = conn.getresponse()
                status = response.status
                raw_body = response.read()
        except (OSError, http.client.HTTPException) as exc:
            raise models.ModelError(f"connection error: {exc}", retryable=True) from exc

        if status != 200:
            body_text = raw_body.decode("utf-8", errors="replace")
            message = f"HTTP {status}: {body_text[:MAX_ERROR_BODY_CHARS]}"
            if status in (400, 413) and _mentions_context(body_text):
                raise models.ContextFull(message)
            retryable = status == 429 or 500 <= status <= 599
            raise models.ModelError(message, retryable=retryable)

        return _parse_completion(raw_body, status, self._next_call_id)
