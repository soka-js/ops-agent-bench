"""Provider-independent model interface and local simulated models (ADR 0013)."""
from __future__ import annotations

import copy
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

NO_ANSWER_RESPONSE = json.dumps(
    {"status": "no_answer", "value": None, "company": None, "evidence": []}
)


@dataclass(frozen=True)
class ToolCall:
    """A single tool invocation requested by a model."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    """Token counts reported for a single model turn."""

    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ModelReply:
    """Immutable output of a single model step."""

    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage = Usage(0, 0)
    reasoning: str = ""
    finish_reason: str = ""


class ModelError(Exception):
    """Raised when a model turn fails."""

    def __init__(self, message: str, retryable: bool) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable


class ContextFull(ModelError):
    """Raised when the conversation exceeds the model's context window."""

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


class Model(Protocol):
    """Provider-independent protocol for one turn of an agent conversation."""

    name: str

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelReply: ...


class ScriptedModel:
    """Deterministic model returning pre-configured replies or raising exceptions."""

    def __init__(
        self,
        replies: Sequence[ModelReply | Exception],
        name: str = "scripted",
    ) -> None:
        self.name = name
        self._replies: tuple[ModelReply | Exception, ...] = tuple(replies)
        self._index = 0
        self.calls: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelReply:
        self.calls.append((copy.deepcopy(messages), copy.deepcopy(tools)))
        if self._index >= len(self._replies):
            raise ModelError("scripted model has no more replies", retryable=False)
        item = self._replies[self._index]
        self._index += 1
        if isinstance(item, Exception):
            raise item
        return item


class NoAnswerModel:
    """Baseline model that always returns the ADR 0008 no_answer JSON."""

    name = "no-answer"

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelReply:
        return ModelReply(
            text=NO_ANSWER_RESPONSE,
            tool_calls=(),
            usage=Usage(input_tokens=0, output_tokens=0),
        )
