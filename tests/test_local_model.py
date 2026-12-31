"""Tests for scripts/local_model.py and end-to-end local model integration with agent.py."""
from __future__ import annotations

import hashlib
import http.server
import json
import socket
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = str(ROOT / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import agent  # noqa: E402
import local_model  # noqa: E402
import models  # noqa: E402
import tools  # noqa: E402


# ------------------------------------------------------------------ fake local HTTP server


class FakeHTTPServer:
    """In-process HTTP server on loopback recording every request."""

    def __init__(
        self,
        handler: Callable[[str, dict[str, str], bytes], tuple[int, dict[str, str], bytes]],
        host: str = "127.0.0.1",
        address_family: int = socket.AF_INET,
    ) -> None:
        self.requests: list[dict[str, Any]] = []
        self._handler = handler
        self._lock = threading.Lock()
        outer = self

        class _RequestHandler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length)
                headers = {k.lower(): v for k, v in self.headers.items()}
                try:
                    parsed_body: Any = json.loads(raw_body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    parsed_body = None
                with outer._lock:
                    outer.requests.append(
                        {
                            "method": "POST",
                            "path": self.path,
                            "headers": headers,
                            "raw_body": raw_body,
                            "json": parsed_body,
                        }
                    )
                status, resp_headers, resp_body = outer._handler(self.path, headers, raw_body)
                try:
                    self.send_response(status)
                    for hk, hv in resp_headers.items():
                        self.send_header(hk, hv)
                    self.send_header("Content-Length", str(len(resp_body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    if resp_body:
                        self.wfile.write(resp_body)
                except OSError:
                    return

            def do_GET(self) -> None:  # noqa: N802
                with outer._lock:
                    outer.requests.append({"method": "GET", "path": self.path})
                self.send_response(200)
                body = b"unexpected-get"
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:
                return

        class _Server(http.server.ThreadingHTTPServer):
            allow_reuse_address = True

            def __init__(self, server_address: tuple[str, int], req_cls: type) -> None:
                self.address_family = address_family
                super().__init__(server_address, req_cls)

        self._server = _Server((host, 0), _RequestHandler)
        self.host = host
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )

    @property
    def base_url(self) -> str:
        host_part = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host_part}:{self.port}/inference/v1"

    def __enter__(self) -> FakeHTTPServer:
        self._thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


def _json_response(payload: dict[str, Any], status: int = 200) -> tuple[int, dict[str, str], bytes]:
    return status, {"Content-Type": "application/json"}, json.dumps(payload).encode("utf-8")


def _make_weights(tmp_path: Path, name: str = "model-q4.gguf", content: bytes = b"fake-weights") -> Path:
    path = tmp_path / "weights" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _create_store(store_path: Path) -> None:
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
    prompt_text: str = "Use tools and return JSON.",
    real_store: bool = False,
) -> dict[str, Path]:
    q_list = questions or [
        {"id": "q1", "question": "Compute 2+3 and 4*5."},
        {"id": "q2", "question": "Compute 6+7."},
    ]
    q_path = tmp_path / "benchmark" / "v1" / "dev" / "questions.jsonl"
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
    if real_store:
        _create_store(store_path)
    else:
        store_path.parent.mkdir(parents=True, exist_ok=True)
        store_path.write_bytes(b"fake-store-content")

    return {
        "root": tmp_path,
        "questions": q_path,
        "prompt": prompt_path,
        "store": store_path,
    }


class _DummyToolbox:
    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError(f"unexpected tool call {name}")


def _fake_git_info(_: Path) -> tuple[str, bool]:
    return ("b" * 40, False)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class _FakeClock:
    def __init__(self, step_s: float = 0.01) -> None:
        self._now = 100.0
        self._step_s = step_s

    def __call__(self) -> float:
        cur = self._now
        self._now += self._step_s
        return cur


# ------------------------------------------------------------------ constructor & URL security tests


class TestLocalModelConstructionAndSecurity:
    def test_name_and_default_settings(self, tmp_path: Path) -> None:
        weights = _make_weights(tmp_path, "qwen3-8b-q4.gguf", b"gguf-bytes-12345")
        expected_sha = hashlib.sha256(b"gguf-bytes-12345").hexdigest()

        model = local_model.LocalModel(
            model_id="qwen3-8b",
            weights_path=weights,
            server="Magnitude 1.4.0",
        )

        assert model.name == "local:qwen3-8b"
        assert model.settings == {
            "base_url": "http://127.0.0.1:10100/inference/v1",
            "server": "Magnitude 1.4.0",
            "weights": [
                {
                    "file": "qwen3-8b-q4.gguf",
                    "bytes": len(b"gguf-bytes-12345"),
                    "sha256": expected_sha,
                }
            ],
            "temperature": 0,
            "seed": 2027,
            "max_output_tokens": 8192,
            "timeout_s": 900,
        }
        assert "weights_file" not in model.settings
        assert "weights_sha256" not in model.settings
        # Mutating returned settings dict (including nested weights list/dicts) does not mutate the model
        s = model.settings
        s["seed"] = 9999
        s["weights"][0]["sha256"] = "tampered"
        s["weights"].append({"file": "extra.gguf", "bytes": 1, "sha256": "0" * 64})
        assert model.settings["seed"] == 2027
        assert model.settings["weights"] == [
            {
                "file": "qwen3-8b-q4.gguf",
                "bytes": len(b"gguf-bytes-12345"),
                "sha256": expected_sha,
            }
        ]

    @pytest.mark.parametrize(
        "url,expected_base",
        [
            ("http://127.0.0.1:10100/inference/v1", "http://127.0.0.1:10100/inference/v1"),
            ("http://127.0.0.1:10100/inference/v1/", "http://127.0.0.1:10100/inference/v1"),
            ("http://127.0.0.1:1/v1!", "http://127.0.0.1:1/v1!"),
            ("http://127.0.0.1:10100/v1~", "http://127.0.0.1:10100/v1~"),
            ("http://localhost:8080/v1", "http://localhost:8080/v1"),
            ("http://[::1]:10100/inference/v1", "http://[::1]:10100/inference/v1"),
            ("http://[::1]/v1", "http://[::1]/v1"),
            ("http://127.0.0.1", "http://127.0.0.1"),
        ],
    )
    def test_accepts_loopback_http_urls(
        self, tmp_path: Path, url: str, expected_base: str
    ) -> None:
        weights = _make_weights(tmp_path)
        model = local_model.LocalModel(
            model_id="m1",
            base_url=url,
            weights_path=weights,
            server="Magnitude 1.0",
        )
        assert model.settings["base_url"] == expected_base

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "   ",
            "https://127.0.0.1:10100/inference/v1",
            "https://localhost:10100/inference/v1",
            "https://[::1]:10100/inference/v1",
            "ftp://127.0.0.1:10100/v1",
            "file:///etc/passwd",
            "127.0.0.1:10100/v1",
            "http://example.com/v1",
            "http://api.openai.com/v1",
            "http://192.168.1.10:10100/v1",
            "http://10.0.0.1:10100/v1",
            "http://0.0.0.0:10100/v1",
            "http://127.0.0.2:10100/v1",
            "http://localhost.evil.com:10100/v1",
            "http://127.0.0.1.nip.io:10100/v1",
            "http://localhost.:10100/v1",
            "http://[::ffff:127.0.0.1]:10100/v1",
            "http://[0:0:0:0:0:0:0:1]:10100/v1",
            "http://127.0.0.1@evil.com/v1",
            "http://user:pass@127.0.0.1:10100/v1",
            "http://:pass@127.0.0.1:10100/v1",
            "http://user@127.0.0.1:10100/v1",
            "http://127.0.0.1:10100/v1?x=1",
            "http://127.0.0.1:10100/v1#frag",
            "http://127.0.0.1:10100/v1?",
            "http://127.0.0.1:10100/v1#",
            "http://127.0.0.1:0/v1",
            "http://127.0.0.1:70000/v1",
            "http://127.0.0.1:notaport/v1",
            "http://127.0.0.1:10100/v1 ",
            " http://127.0.0.1:10100/v1",
            "http://127.0.0.1:10100/v1\r\nX-Injected: 1",
            "http://127.0.0.1:10100/v1\x00null",
            "http://127.0.0.1:10100/v1\x1fctrl",
            "http://127.0.0.1:10100/v1\x7fdel",
            "http://127.0.0.1:10100/v1/ação",
            "http://127.0.0.1:10100/v1/\u00a0nbsp",
            "http://127.0.0.1:10100/v1\\foo",
            "http://127.0.0.1\\@evil.com/v1",
            "http:///v1",
        ],
    )
    def test_rejects_disallowed_or_malformed_urls(self, tmp_path: Path, bad_url: str) -> None:
        weights = _make_weights(tmp_path)
        with pytest.raises(ValueError):
            local_model.LocalModel(
                model_id="m1",
                base_url=bad_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )

    def test_rejects_invalid_model_id_server_weights_and_numeric_params(
        self, tmp_path: Path
    ) -> None:
        weights = _make_weights(tmp_path)

        for bad_id in ("", "   ", 123):
            with pytest.raises(ValueError, match="model_id "):
                local_model.LocalModel(
                    model_id=bad_id,  # type: ignore[arg-type]
                    weights_path=weights,
                    server="Magnitude 1.0",
                )

        for bad_server in ("", "   ", 123):
            with pytest.raises(ValueError, match="server "):
                local_model.LocalModel(
                    model_id="m1",
                    weights_path=weights,
                    server=bad_server,  # type: ignore[arg-type]
                )

        with pytest.raises(ValueError):
            local_model.LocalModel(
                model_id="m1",
                weights_path=tmp_path / "missing.gguf",
                server="Magnitude 1.0",
            )

        with pytest.raises(ValueError):
            local_model.LocalModel(
                model_id="m1",
                weights_path=tmp_path,  # directory, not file
                server="Magnitude 1.0",
            )

        with pytest.raises(ValueError):
            local_model.LocalModel(
                model_id="m1",
                base_url=123,  # type: ignore[arg-type]
                weights_path=weights,
                server="Magnitude 1.0",
            )

        for bad_timeout in (0, True, "10"):
            with pytest.raises(ValueError):
                local_model.LocalModel(
                    model_id="m1",
                    weights_path=weights,
                    server="Magnitude 1.0",
                    timeout_s=bad_timeout,  # type: ignore[arg-type]
                )

    def test_does_not_follow_redirects(self, tmp_path: Path) -> None:
        weights = _make_weights(tmp_path)

        # Target server that must NEVER be contacted
        target_hits: list[str] = []

        def target_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            target_hits.append(path)
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "leaked"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                }
            )

        with FakeHTTPServer(target_handler) as target_srv:
            for redirect_code in (301, 302, 303, 307, 308):
                def redirect_handler(
                    path: str, headers: dict[str, str], body: bytes, code: int = redirect_code
                ) -> tuple[int, dict[str, str], bytes]:
                    return (
                        code,
                        {"Location": f"{target_srv.base_url}/chat/completions"},
                        f"redirecting {code}".encode("utf-8"),
                    )

                with FakeHTTPServer(redirect_handler) as redir_srv:
                    model = local_model.LocalModel(
                        model_id="m1",
                        base_url=redir_srv.base_url,
                        weights_path=weights,
                        server="Magnitude 1.0",
                    )
                    with pytest.raises(models.ModelError) as exc_info:
                        model.step([{"role": "user", "content": "hi"}], [])
                    assert exc_info.value.retryable is False
                    assert str(redirect_code) in str(exc_info.value)
                    assert f"redirecting {redirect_code}" in str(exc_info.value)

        assert target_hits == []

    def test_ignores_system_proxy_environment(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        weights = _make_weights(tmp_path)
        proxy_hits: list[str] = []

        def proxy_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            proxy_hits.append(path)
            return (502, {}, b"proxy should never be called")

        def model_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "direct-ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                }
            )

        with FakeHTTPServer(proxy_handler) as proxy_srv, FakeHTTPServer(model_handler) as model_srv:
            proxy_url = f"http://127.0.0.1:{proxy_srv.port}"
            monkeypatch.setenv("HTTP_PROXY", proxy_url)
            monkeypatch.setenv("http_proxy", proxy_url)
            monkeypatch.setenv("ALL_PROXY", proxy_url)
            monkeypatch.setenv("all_proxy", proxy_url)

            model = local_model.LocalModel(
                model_id="m1",
                base_url=model_srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            reply = model.step([{"role": "user", "content": "hi"}], [])
            assert reply.text == "direct-ok"
            assert len(model_srv.requests) == 1
            assert proxy_hits == []

    def test_works_over_ipv6_loopback_and_localhost(self, tmp_path: Path) -> None:
        weights = _make_weights(tmp_path)

        def ok_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 1},
                }
            )

        with FakeHTTPServer(ok_handler) as srv:
            localhost_model = local_model.LocalModel(
                model_id="m1",
                base_url=f"http://localhost:{srv.port}/inference/v1",
                weights_path=weights,
                server="Magnitude 1.0",
            )
            assert localhost_model.step([{"role": "user", "content": "hi"}], []).text == "ok"

        with FakeHTTPServer(ok_handler, host="::1", address_family=socket.AF_INET6) as srv6:
            ipv6_model = local_model.LocalModel(
                model_id="m1",
                base_url=srv6.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            assert ipv6_model.step([{"role": "user", "content": "hi"}], []).text == "ok"
            assert srv6.requests[0]["path"] == "/inference/v1/chat/completions"

    def test_ipv6_without_port_uses_port_80(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        weights = _make_weights(tmp_path)
        captured: list[tuple[str, int | None, Any]] = []

        class _FakeResponse:
            status = 200

            def read(self) -> bytes:
                return json.dumps(
                    {
                        "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                    }
                ).encode("utf-8")

        orig_conn_cls = local_model.http.client.HTTPConnection

        class _SpyConn:
            def __init__(self, host: str, port: int | None = None, timeout: Any = None) -> None:
                # Verify real HTTPConnection accepts (host, port) without misparsing ::1
                real_conn = orig_conn_cls(host, port, timeout=timeout)
                captured.append((real_conn.host, real_conn.port, timeout))
                real_conn.close()

            def request(self, method: str, path: str, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
                assert method == "POST"
                assert path == "/v1/chat/completions"

            def getresponse(self) -> _FakeResponse:
                return _FakeResponse()

            def close(self) -> None:
                return

        monkeypatch.setattr(local_model.http.client, "HTTPConnection", _SpyConn)
        model = local_model.LocalModel(
            model_id="m1",
            base_url="http://[::1]/v1",
            weights_path=weights,
            server="Magnitude 1.0",
        )
        reply = model.step([{"role": "user", "content": "hi"}], [])
        assert reply.text == "ok"
        assert captured == [("::1", 80, 900)]


# ------------------------------------------------------------------ protocol & two-step conversation tests


class TestLocalModelProtocolAndConversation:
    def test_exact_two_step_two_tools_with_reasoning_and_tool_id_generation(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[
                {"id": "q1", "question": "Calculate 2+3 and 4*5."},
                {"id": "q2", "question": "Second question isolated."},
            ],
            prompt_text="System prompt text.",
            real_store=True,
        )
        weights = _make_weights(tmp_path, "qwen3.gguf", b"weights-v1")
        expected_sha = hashlib.sha256(b"weights-v1").hexdigest()

        final_q1 = json.dumps(
            {"status": "answered", "value": "25", "company": None, "evidence": []}
        )
        final_q2 = json.dumps(
            {"status": "no_answer", "value": None, "company": None, "evidence": []}
        )

        # Turn 1 (q1 step 1): two tool calls (one with id, one without id), content null, with reasoning
        # Turn 2 (q1 step 2): final answer with reasoning and finish_reason="stop"
        # Turn 3 (q2 step 1): final answer with no reasoning (verifies isolation between questions)
        responses_queue = [
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "reasoning_content": "First I will compute both expressions.",
                                "tool_calls": [
                                    {
                                        "id": "call_a",
                                        "type": "function",
                                        "function": {
                                            "name": "calculate",
                                            "arguments": '{"expression": "2+3"}',
                                        },
                                    },
                                    {
                                        "type": "function",
                                        "function": {
                                            "name": "calculate",
                                            "arguments": '{"expression": "4*5"}',
                                        },
                                    },
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 110, "completion_tokens": 45},
                }
            ),
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": final_q1,
                                "reasoning_content": "5 + 20 = 25.",
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 220, "completion_tokens": 30},
                }
            ),
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": final_q2,
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 90, "completion_tokens": 15},
                }
            ),
        ]
        call_idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal call_idx
            resp = responses_queue[call_idx]
            call_idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="qwen3-8b",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.4.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="local-two-step",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            expected_wire_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools.TOOLS
            ]

            assert len(srv.requests) == 3
            assert all(r["path"] == "/inference/v1/chat/completions" for r in srv.requests)
            assert srv.requests[0]["headers"]["content-type"] == "application/json"
            assert srv.requests[0]["headers"]["accept"] == "application/json"

            # Exact body of request 1 (q1 step 1)
            assert srv.requests[0]["json"] == {
                "model": "qwen3-8b",
                "messages": [
                    {"role": "system", "content": "System prompt text."},
                    {"role": "user", "content": "Calculate 2+3 and 4*5."},
                ],
                "tools": expected_wire_tools,
                "temperature": 0,
                "seed": 2027,
                "max_tokens": 8192,
                "stream": False,
            }

            # Exact body of request 2 (q1 step 2): carries assistant content, tool_calls (with generated id),
            # reasoning_content, and both tool responses with tool_call_id and content only.
            req2 = srv.requests[1]["json"]
            generated_id = req2["messages"][2]["tool_calls"][1]["id"]
            assert isinstance(generated_id, str) and len(generated_id) > 0
            assert generated_id != "call_a"
            assert req2 == {
                "model": "qwen3-8b",
                "messages": [
                    {"role": "system", "content": "System prompt text."},
                    {"role": "user", "content": "Calculate 2+3 and 4*5."},
                    {
                        "role": "assistant",
                        "content": "",
                        "reasoning_content": "First I will compute both expressions.",
                        "tool_calls": [
                            {
                                "id": "call_a",
                                "type": "function",
                                "function": {
                                    "name": "calculate",
                                    "arguments": '{"expression": "2+3"}',
                                },
                            },
                            {
                                "id": generated_id,
                                "type": "function",
                                "function": {
                                    "name": "calculate",
                                    "arguments": '{"expression": "4*5"}',
                                },
                            },
                        ],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": "call_a",
                        "content": '{"result": "5"}',
                    },
                    {
                        "role": "tool",
                        "tool_call_id": generated_id,
                        "content": '{"result": "20"}',
                    },
                ],
                "tools": expected_wire_tools,
                "temperature": 0,
                "seed": 2027,
                "max_tokens": 8192,
                "stream": False,
            }

            # Exact body of request 3 (q2 step 1): fresh conversation, no leakage from q1
            assert srv.requests[2]["json"] == {
                "model": "qwen3-8b",
                "messages": [
                    {"role": "system", "content": "System prompt text."},
                    {"role": "user", "content": "Second question isolated."},
                ],
                "tools": expected_wire_tools,
                "temperature": 0,
                "seed": 2027,
                "max_tokens": 8192,
                "stream": False,
            }

        run_dir = ws["root"] / "runs" / "local-two-step"
        run_meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        meta_keys = list(run_meta.keys())
        assert meta_keys.index("model") + 1 == meta_keys.index("model_settings")
        assert run_meta["model"] == "local:qwen3-8b"
        assert run_meta["model_settings"] == {
            "base_url": srv.base_url,
            "server": "Magnitude 1.4.0",
            "weights": [
                {
                    "file": "qwen3.gguf",
                    "bytes": len(b"weights-v1"),
                    "sha256": expected_sha,
                }
            ],
            "temperature": 0,
            "seed": 2027,
            "max_output_tokens": 8192,
            "timeout_s": 900,
        }
        assert summary["input_tokens"] == 420
        assert summary["output_tokens"] == 90
        assert summary["answered"] == 2

        events = _read_jsonl(run_dir / "events.jsonl")
        model_replies = [ev for ev in events if ev["kind"] == "model_reply"]
        assert model_replies[0]["content"]["reasoning"] == "First I will compute both expressions."
        assert model_replies[0]["content"]["finish_reason"] == "tool_calls"
        assert model_replies[1]["content"]["reasoning"] == "5 + 20 = 25."
        assert model_replies[1]["content"]["finish_reason"] == "stop"
        assert "reasoning" not in model_replies[2]["content"]
        assert model_replies[2]["content"]["finish_reason"] == "stop"

        responses = _read_jsonl(run_dir / "responses.jsonl")
        assert responses == [
            {"id": "q1", "response": final_q1},
            {"id": "q2", "response": final_q2},
        ]

    def test_assistant_without_tool_calls_or_reasoning_and_unknown_role(
        self, tmp_path: Path
    ) -> None:
        weights = _make_weights(tmp_path)

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "done"}, "finish_reason": None}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 4},
                }
            )

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            reply = model.step(
                [
                    {"role": "system", "content": "sys"},
                    {"role": "user", "content": "u1"},
                    {"role": "assistant", "content": "plain reply"},
                    {"role": "user", "content": "u2"},
                ],
                [],
            )
            assert reply == models.ModelReply(
                text="done",
                tool_calls=(),
                usage=models.Usage(10, 4),
                reasoning="",
                finish_reason="",
            )
            assert srv.requests[0]["json"]["messages"][2] == {
                "role": "assistant",
                "content": "plain reply",
            }

            with pytest.raises(models.ModelError) as exc_info:
                model.step([{"role": "developer", "content": "bad role"}], [])
            assert exc_info.value.retryable is False

    def test_empty_string_tool_call_id_gets_generated_id(self, tmp_path: Path) -> None:
        weights = _make_weights(tmp_path)

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": '{"expression": "1+1"}'},
                                    },
                                    {
                                        "id": "   ",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": '{"expression": "2+2"}'},
                                    },
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                }
            )

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url + "/",
                weights_path=weights,
                server="Magnitude 1.0",
            )
            reply = model.step(
                [
                    {"role": "user", "content": "São Paulo"},
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {"id": "t0", "name": "find_company", "arguments": {"query": "Ação"}}
                        ],
                    },
                    {"role": "tool", "tool_call_id": "t0", "content": "{}"},
                ],
                [],
            )
            assert len(reply.tool_calls) == 2
            assert reply.tool_calls[0].id != reply.tool_calls[1].id
            assert reply.tool_calls[0].id.startswith("call_")
            assert reply.tool_calls[1].id.startswith("call_")
            assert reply.usage == models.Usage(0, 0)
            assert srv.requests[0]["path"] == "/inference/v1/chat/completions"
            assert "São Paulo".encode("utf-8") in srv.requests[0]["raw_body"]
            assert "Ação".encode("utf-8") in srv.requests[0]["raw_body"]

            # Trailing tilde in path is preserved (not stripped by rstrip('/'))
            tilde_model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url + "~",
                weights_path=weights,
                server="Magnitude 1.0",
            )
            tilde_model.step([{"role": "user", "content": "hi"}], [])
            assert srv.requests[1]["path"] == "/inference/v1~/chat/completions"

            # Non-finite floats in arguments or message content are rejected (allow_nan=False)
            with pytest.raises(ValueError):
                model.step(
                    [
                        {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {"id": "t1", "name": "calculate", "arguments": {"x": float("nan")}}
                            ],
                        }
                    ],
                    [],
                )
            with pytest.raises(ValueError):
                model.step([{"role": "user", "content": float("nan")}], [])

    @pytest.mark.parametrize(
        "bad_args,expected_invalid_text",
        [
            ("{not valid json", "{not valid json"),
            ("[1, 2, 3]", "[1, 2, 3]"),
            ('"just a string"', '"just a string"'),
            ("42", "42"),
            ("null", "null"),
            ("", ""),
            (None, ""),
            (["São"], '["São"]'),
            ([1, 2], "[1, 2]"),
        ],
    )
    def test_invalid_tool_arguments_become_invalid_arguments_and_tool_rejects(
        self, tmp_path: Path, bad_args: Any, expected_invalid_text: str
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Calculate 2+2."}],
            real_store=True,
        )
        weights = _make_weights(tmp_path)
        replies = [
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "tc_bad",
                                        "type": "function",
                                        "function": {
                                            "name": "calculate",
                                            "arguments": bad_args,
                                        },
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                }
            ),
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "recovered",
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 5},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = replies[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="bad-args-run",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            assert summary["tool_calls"] == 1
            assert summary["tool_errors"] == 1
            assert summary["answered"] == 1

            # Request 2 sent back the tool error so the model can recover
            tool_msg = srv.requests[1]["json"]["messages"][-1]
            assert tool_msg["role"] == "tool"
            assert tool_msg["tool_call_id"] == "tc_bad"
            err_payload = json.loads(tool_msg["content"])
            assert "error" in err_payload

            # Verify recorded tool_call event has {"invalid_arguments": expected_invalid_text}
            events = _read_jsonl(ws["root"] / "runs" / "bad-args-run" / "events.jsonl")
            tc_ev = next(ev for ev in events if ev["kind"] == "tool_call")
            assert tc_ev["content"]["arguments"] == {"invalid_arguments": expected_invalid_text}


# ------------------------------------------------------------------ error classification & retry count tests


class TestLocalModelErrorsAndRetries:
    @pytest.mark.parametrize(
        "status,body,expected_attempts,expected_exc_cls,expected_retryable",
        [
            (429, '{"error": "rate limited"}', 4, models.ModelError, True),
            (500, '{"error": "internal error"}', 4, models.ModelError, True),
            (502, "bad gateway", 4, models.ModelError, True),
            (503, "service unavailable", 4, models.ModelError, True),
            (504, "gateway timeout", 4, models.ModelError, True),
            (599, "custom 5xx", 4, models.ModelError, True),
            (500, '{"error": "context_length_exceeded"}', 4, models.ModelError, True),
            (400, '{"error": "invalid parameter"}', 1, models.ModelError, False),
            (400, '{"error": "failed to load model: could not create llama context (out of memory)"}', 1, models.ModelError, False),
            (400, '{"error": "context deadline exceeded"}', 1, models.ModelError, False),
            (400, '{"error": "Unexpected field context_length"}', 1, models.ModelError, False),
            (400, '{"error": "invalid context window"}', 1, models.ModelError, False),
            (400, '{"error": "prompt is too long"}', 1, models.ModelError, False),
            (400, '{"error": "request exceeds n_ctx limit"}', 1, models.ModelError, False),
            (400, '{"error": "too many tokens in prompt"}', 1, models.ModelError, False),
            (400, '{"error": "requested context size exceeds available VRAM"}', 1, models.ModelError, False),
            (400, '{"error": {"message": "maximum context length reached"}}', 1, models.ModelError, False),
            (400, '{"error": "input is too long for context window"}', 1, models.ModelError, False),
            (413, '{"error": "request EXCEEDS available CONTEXT SIZE"}', 1, models.ModelError, False),
            (
                400,
                '{"error":{"message":"Failed to deserialize the JSON body into the target type: messages[0].role: unknown variant","type":"invalid_request_error","code":"invalid_request"}}',
                1,
                models.ModelError,
                False,
            ),
            (401, '{"error": "unauthorized"}', 1, models.ModelError, False),
            (403, '{"error": "forbidden"}', 1, models.ModelError, False),
            (404, '{"error": "not found"}', 1, models.ModelError, False),
            (413, '{"error": "payload too large"}', 1, models.ModelError, False),
            (422, '{"error": "context_length_exceeded"}', 1, models.ModelError, False),
            (422, '{"error": "exceed_context_size"}', 1, models.ModelError, False),
            (499, "client closed", 1, models.ModelError, False),
            (600, "non-5xx", 1, models.ModelError, False),
            (204, "", 1, models.ModelError, False),
        ],
    )
    def test_http_status_retry_counts_and_error_format(
        self,
        tmp_path: Path,
        status: int,
        body: str,
        expected_attempts: int,
        expected_exc_cls: type[models.ModelError],
        expected_retryable: bool,
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        slept: list[float] = []

        def handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            return status, {"Content-Type": "text/plain"}, body.encode("utf-8")

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(expected_exc_cls) as exc_info:
                agent.run_agent(
                    root=ws["root"],
                    model=model,
                    split="dev",
                    store_path=ws["store"],
                    name="err-run",
                    toolbox=_DummyToolbox(),
                    sleep_fn=slept.append,
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            assert len(srv.requests) == expected_attempts
            assert exc_info.value.retryable is expected_retryable
            assert str(status) in str(exc_info.value)
            if body:
                assert body in str(exc_info.value)
            if expected_retryable:
                assert slept == [1.0, 2.0, 4.0]
            else:
                assert slept == []

    @pytest.mark.parametrize(
        "status,body",
        [
            (
                400,
                '{"error":{"message":"prompt is too long: 316188 tokens leave no generation capacity in a 262144-token context","type":"invalid_request_error","param":"messages","code":"context_length_exceeded"}}',
            ),
            (400, '{"error": "exceed_context_size_error"}'),
            (400, '{"error": "CONTEXT_LENGTH_EXCEEDED"}'),
            (413, '{"error": "EXCEED_CONTEXT_SIZE"}'),
            (413, "x" * 600 + " context_length_exceeded"),
        ],
    )
    def test_context_full_statuses_and_body_truncation(
        self, tmp_path: Path, status: int, body: str
    ) -> None:
        weights = _make_weights(tmp_path)

        def handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            return status, {"Content-Type": "application/json"}, body.encode("utf-8")

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(models.ContextFull) as exc_info:
                model.step([{"role": "user", "content": "hi"}], [])
            assert isinstance(exc_info.value, models.ModelError)
            assert exc_info.value.retryable is False
            msg = str(exc_info.value)
            assert str(status) in msg
            if len(body) > 500:
                assert body[:500] in msg
                assert body[:501] not in msg

    def test_error_body_truncated_to_500_chars(self, tmp_path: Path) -> None:
        weights = _make_weights(tmp_path)
        long_body = "A" * 500 + "B" * 200

        def handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            return 500, {"Content-Type": "text/plain"}, long_body.encode("utf-8")

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(models.ModelError) as exc_info:
                model.step([{"role": "user", "content": "hi"}], [])
            msg = str(exc_info.value)
            assert "500" in msg
            assert "A" * 500 in msg
            assert "B" not in msg

        # Also verify truncation on malformed 200 body and non-UTF-8 error body
        def bad_200_handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            return 200, {"Content-Type": "text/plain"}, long_body.encode("utf-8")

        with FakeHTTPServer(bad_200_handler) as srv2:
            model2 = local_model.LocalModel(
                model_id="m1",
                base_url=srv2.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(models.ModelError) as exc2:
                model2.step([{"role": "user", "content": "hi"}], [])
            assert exc2.value.retryable is False
            assert "200" in str(exc2.value)
            assert "A" * 500 in str(exc2.value)
            assert "B" not in str(exc2.value)

        def binary_500_handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            return 500, {"Content-Type": "application/octet-stream"}, b"\xff\xfe bad bytes"

        with FakeHTTPServer(binary_500_handler) as srv3:
            model3 = local_model.LocalModel(
                model_id="m1",
                base_url=srv3.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(models.ModelError) as exc3:
                model3.step([{"role": "user", "content": "hi"}], [])
            assert exc3.value.retryable is True
            assert "500" in str(exc3.value)
            assert "bad bytes" in str(exc3.value)

    @pytest.mark.parametrize(
        "bad_body,expected_substr",
        [
            (b"not json at all", "200"),
            (b"\xff\xfe", "200"),
            (b"[]", "200"),
            (("[" * 2000 + "]" * 2000).encode("utf-8"), "200"),
            (('{"choices":[{"message":{"content":"ok"}}],"usage":{"prompt_tokens":' + "9" * 4500 + ',"completion_tokens":1}}').encode("utf-8"), "usage"),
            (b'{"usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "choices"),
            (b'{"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "choices"),
            (b'{"choices": {"x": 1}, "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "choices"),
            (b'{"choices": ["not-a-dict"], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "choices"),
            (b'{"choices": [{}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "message"),
            (b'{"choices": [{"message": "not-a-dict"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "message"),
            (b'{"choices": [{"message": {"content": "ok"}}]}', "usage"),
            (b'{"choices": [{"message": {"content": "ok"}}], "usage": "bad"}', "usage"),
            (b'{"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 1}}', "usage"),
            (b'{"choices": [{"message": {"content": "ok"}}], "usage": {"completion_tokens": 1}}', "usage"),
            (b'{"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": true, "completion_tokens": 1}}', "usage"),
            (b'{"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": -1, "completion_tokens": 1}}', "usage"),
            (b'{"choices": [{"message": {"content": 123}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "content must"),
            (b'{"choices": [{"message": {"content": "ok", "reasoning_content": 123}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "reasoning_content must"),
            (b'{"choices": [{"message": {"content": "ok"}, "finish_reason": 123}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "finish_reason must"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": "bad"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "tool_calls"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": ""}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "tool_calls"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": 123}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "tool_calls"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": ["bad"]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "tool_call"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": [{"id": 123, "function": {"name": "calc"}}]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "id"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": [{"id": [], "function": {"name": "calc"}}]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "id"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": [{"id": "c1", "function": "bad"}]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "function"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": [{"id": "c1", "function": []}]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "function"),
            (b'{"choices": [{"message": {"content": "ok", "tool_calls": [{"id": "c1", "function": 123}]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}', "function"),
        ],
    )
    def test_malformed_200_responses_are_not_retried(
        self, tmp_path: Path, bad_body: bytes, expected_substr: str
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}])
        weights = _make_weights(tmp_path)
        slept: list[float] = []

        def handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            return 200, {"Content-Type": "application/json"}, bad_body

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(models.ModelError) as exc_info:
                agent.run_agent(
                    root=ws["root"],
                    model=model,
                    split="dev",
                    store_path=ws["store"],
                    name="bad-200",
                    toolbox=_DummyToolbox(),
                    sleep_fn=slept.append,
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )
            assert len(srv.requests) == 1
            assert slept == []
            assert exc_info.value.retryable is False
            assert "200" in str(exc_info.value)
            assert expected_substr in str(exc_info.value)

    def test_timeout_is_retried_and_succeeds_or_fails_after_4_attempts(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        slept: list[float] = []
        release = threading.Event()

        def slow_handler(path: str, headers: dict[str, str], req_body: bytes) -> tuple[int, dict[str, str], bytes]:
            release.wait(timeout=2.0)
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "late"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                }
            )

        with FakeHTTPServer(slow_handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
                timeout_s=0.05,
            )
            try:
                with pytest.raises(models.ModelError) as exc_info:
                    agent.run_agent(
                        root=ws["root"],
                        model=model,
                        split="dev",
                        store_path=ws["store"],
                        name="timeout-run",
                        toolbox=_DummyToolbox(),
                        sleep_fn=slept.append,
                        clock=_FakeClock(),
                        git_info_fn=_fake_git_info,
                    )
            finally:
                release.set()

            assert exc_info.value.retryable is True
            assert slept == [1.0, 2.0, 4.0]
            assert len(srv.requests) == 4

    def test_connection_refused_is_retried_4_times(self, tmp_path: Path) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        slept: list[float] = []

        # Allocate an unused port and immediately close it so connections are refused
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            closed_port = sock.getsockname()[1]

        model = local_model.LocalModel(
            model_id="m1",
            base_url=f"http://127.0.0.1:{closed_port}/inference/v1",
            weights_path=weights,
            server="Magnitude 1.0",
            timeout_s=1.0,
        )
        with pytest.raises(models.ModelError) as exc_info:
            agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="refused-run",
                toolbox=_DummyToolbox(),
                sleep_fn=slept.append,
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
        assert exc_info.value.retryable is True
        assert slept == [1.0, 2.0, 4.0]
        events = _read_jsonl(ws["root"] / "runs" / "refused-run" / "events.jsonl")
        assert [ev["kind"] for ev in events] == ["retry", "retry", "retry", "error"]


# ------------------------------------------------------------------ ContextFull mid-run & resume tests


class TestLocalModelContextFullAndResume:
    def test_context_full_mid_run_continues_and_resume_counts_as_answered(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[
                {"id": "q1", "question": "Q1 ok"},
                {"id": "q2", "question": "Q2 hits context full"},
                {"id": "q3", "question": "Q3 crashes then succeeds on resume"},
            ],
        )
        weights = _make_weights(tmp_path, "model.gguf", b"same-weights")
        slept: list[float] = []

        # Run 1:
        # - q1 -> ok ("A1")
        # - q2 -> 400 context full (no retry, recorded as context_full, response "", continues to q3!)
        # - q3 -> 401 non-retryable fatal error (stops run before answering q3)
        phase1_responses = [
            _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "A1"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                }
            ),
            (
                400,
                {"Content-Type": "application/json"},
                b'{"error": {"code": "context_length_exceeded", "message": "maximum context length exceeded"}}',
            ),
            (401, {"Content-Type": "application/json"}, b'{"error": "stop here"}'),
        ]
        idx1 = 0

        def handler1(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx1
            resp = phase1_responses[idx1]
            idx1 += 1
            return resp

        with FakeHTTPServer(handler1) as srv:
            model1 = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            with pytest.raises(models.ModelError, match="401"):
                agent.run_agent(
                    root=ws["root"],
                    model=model1,
                    split="dev",
                    store_path=ws["store"],
                    name="ctx-resume",
                    toolbox=_DummyToolbox(),
                    sleep_fn=slept.append,
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )
            assert slept == []
            assert len(srv.requests) == 3

            run_dir = ws["root"] / "runs" / "ctx-resume"
            resp_after_p1 = _read_jsonl(run_dir / "responses.jsonl")
            assert resp_after_p1 == [
                {"id": "q1", "response": "A1"},
                {"id": "q2", "response": ""},
            ]
            events_p1 = _read_jsonl(run_dir / "events.jsonl")
            assert [ev["kind"] for ev in events_p1] == [
                "model_reply",
                "final",
                "context_full",
                "error",
            ]
            ctx_ev = events_p1[2]
            assert ctx_ev["question_id"] == "q2"
            assert ctx_ev["step"] == 1
            assert "400" in ctx_ev["content"]["error"]
            assert "context" in ctx_ev["content"]["error"]

            # Now resume on the SAME server (same base_url, weights, server):
            # q1 and q2 (context_full!) must be skipped; only q3 runs.
            phase1_responses.append(
                _json_response(
                    {
                        "choices": [{"message": {"role": "assistant", "content": "A3"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 12, "completion_tokens": 6},
                    }
                )
            )
            meta_done = agent.run_agent(
                root=ws["root"],
                model=model1,
                split="dev",
                store_path=ws["store"],
                name="ctx-resume",
                resume=True,
                toolbox=_DummyToolbox(),
                sleep_fn=slept.append,
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert len(srv.requests) == 4
            assert srv.requests[3]["json"]["messages"][1] == {
                "role": "user",
                "content": "Q3 crashes then succeeds on resume",
            }
            assert meta_done["answered"] == 3
            assert _read_jsonl(run_dir / "responses.jsonl") == [
                {"id": "q1", "response": "A1"},
                {"id": "q2", "response": ""},
                {"id": "q3", "response": "A3"},
            ]

    def test_resume_rejects_changed_weights_or_server_or_base_url(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )
        weights1 = _make_weights(tmp_path, "model-a.gguf", b"weights-content-A")
        weights2_same_name_dir = tmp_path / "weights_other"
        weights2_same_name_dir.mkdir(parents=True)
        weights2 = weights2_same_name_dir / "model-a.gguf"
        weights2.write_bytes(b"weights-content-B")
        weights3 = _make_weights(tmp_path, "model-b.gguf", b"weights-content-A")

        def ok_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                }
            )

        with FakeHTTPServer(ok_handler) as srv:
            base_model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights1,
                server="Magnitude 1.0",
            )
            agent.run_agent(
                root=ws["root"],
                model=base_model,
                split="dev",
                store_path=ws["store"],
                name="settings-check",
                limit=1,
                toolbox=_DummyToolbox(),
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            run_dir = ws["root"] / "runs" / "settings-check"
            orig_meta = (run_dir / "run.json").read_bytes()

            # 1) Different weights content (different sha256)
            diff_sha_model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights2,
                server="Magnitude 1.0",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=diff_sha_model,
                    split="dev",
                    store_path=ws["store"],
                    name="settings-check",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )
            assert (run_dir / "run.json").read_bytes() == orig_meta

            # 2) Different weights filename
            diff_file_model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights3,
                server="Magnitude 1.0",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=diff_file_model,
                    split="dev",
                    store_path=ws["store"],
                    name="settings-check",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            # 3) Different server version
            diff_server_model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights1,
                server="Magnitude 1.1",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=diff_server_model,
                    split="dev",
                    store_path=ws["store"],
                    name="settings-check",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            # 4) Different base_url
            diff_url_model = local_model.LocalModel(
                model_id="m1",
                base_url=f"http://localhost:{srv.port}/inference/v1",
                weights_path=weights1,
                server="Magnitude 1.0",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=diff_url_model,
                    split="dev",
                    store_path=ws["store"],
                    name="settings-check",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            # 5) Same settings resumes cleanly
            resumed = agent.run_agent(
                root=ws["root"],
                model=base_model,
                split="dev",
                store_path=ws["store"],
                name="settings-check",
                resume=True,
                toolbox=_DummyToolbox(),
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert resumed["answered"] == 2


# ------------------------------------------------------------------ CLI tests for local:<id>


class TestLocalModelCLI:
    def test_cli_local_model_end_to_end_and_missing_options_fail_before_creating_run_dir(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path, "cli-model.gguf", b"cli-weights")

        def ok_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "cli-ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 7, "completion_tokens": 3},
                }
            )

        with FakeHTTPServer(ok_handler) as srv:
            rc = agent.main(
                [
                    "run",
                    "--model",
                    "local:qwen3-8b",
                    "--base-url",
                    srv.base_url,
                    "--weights",
                    str(weights),
                    "--server",
                    "Magnitude 1.4.0",
                    "--split",
                    "dev",
                    "--store",
                    str(ws["store"]),
                    "--name",
                    "cli-local-ok",
                ],
                root=ws["root"],
            )
            assert rc == 0
            out = capsys.readouterr().out
            assert "cli-local-ok" in out
            run_meta = json.loads(
                (ws["root"] / "runs" / "cli-local-ok" / "run.json").read_text(encoding="utf-8")
            )
            assert run_meta["model"] == "local:qwen3-8b"
            assert run_meta["model_settings"]["weights"] == [
                {
                    "file": "cli-model.gguf",
                    "bytes": len(b"cli-weights"),
                    "sha256": hashlib.sha256(b"cli-weights").hexdigest(),
                }
            ]
            assert run_meta["model_settings"]["server"] == "Magnitude 1.4.0"

        # Every missing/invalid option fails with rc=1 and does NOT create runs/<name>
        bad_cases: list[tuple[str, list[str]]] = [
            (
                "missing-weights",
                ["--model", "local:m1", "--server", "Magnitude 1.0"],
            ),
            (
                "empty-weights",
                ["--model", "local:m1", "--weights", "   ", "--server", "Magnitude 1.0"],
            ),
            (
                "nonexistent-weights",
                ["--model", "local:m1", "--weights", str(tmp_path / "nope.gguf"), "--server", "Magnitude 1.0"],
            ),
            (
                "missing-server",
                ["--model", "local:m1", "--weights", str(weights)],
            ),
            (
                "empty-server",
                ["--model", "local:m1", "--weights", str(weights), "--server", "   "],
            ),
            (
                "empty-model-id",
                ["--model", "local:", "--weights", str(weights), "--server", "Magnitude 1.0"],
            ),
            (
                "blank-model-id",
                ["--model", "local:   ", "--weights", str(weights), "--server", "Magnitude 1.0"],
            ),
            (
                "bad-base-url",
                [
                    "--model",
                    "local:m1",
                    "--base-url",
                    "https://example.com/v1",
                    "--weights",
                    str(weights),
                    "--server",
                    "Magnitude 1.0",
                ],
            ),
            (
                "non-ascii-base-url",
                [
                    "--model",
                    "local:m1",
                    "--base-url",
                    "http://127.0.0.1:10100/v1/ação",
                    "--weights",
                    str(weights),
                    "--server",
                    "Magnitude 1.0",
                ],
            ),
            (
                "empty-base-url",
                [
                    "--model",
                    "local:m1",
                    "--base-url",
                    "",
                    "--weights",
                    str(weights),
                    "--server",
                    "Magnitude 1.0",
                ],
            ),
            (
                "no-answer-with-weights",
                ["--model", "no-answer", "--weights", str(weights)],
            ),
            (
                "no-answer-with-empty-weights",
                ["--model", "no-answer", "--weights", ""],
            ),
            (
                "no-answer-with-server",
                ["--model", "no-answer", "--server", "Magnitude 1.0"],
            ),
            (
                "no-answer-with-empty-server",
                ["--model", "no-answer", "--server", ""],
            ),
        ]

        for run_name, extra_args in bad_cases:
            rc = agent.main(
                [
                    "run",
                    *extra_args,
                    "--split",
                    "dev",
                    "--store",
                    str(ws["store"]),
                    "--name",
                    run_name,
                ],
                root=ws["root"],
            )
            assert rc == 1, f"expected failure for {run_name}"
            assert "ERROR:" in capsys.readouterr().err
            assert not (ws["root"] / "runs" / run_name).exists(), (
                f"run dir must not be created for {run_name}"
            )

    def test_build_model_direct_validation(self, tmp_path: Path) -> None:
        weights = _make_weights(tmp_path, "direct.gguf", b"bytes")
        built = agent.build_model(
            "local:qwen3-8b",
            weights=weights,
            server="Magnitude 1.0",
        )
        assert isinstance(built, local_model.LocalModel)
        assert built.name == "local:qwen3-8b"

        # Unknown model name fails even when --weights and --server are provided
        with pytest.raises(agent.AgentError, match="unknown model"):
            agent.build_model("unknown", weights=weights, server="Magnitude 1.0")

        # Missing weights raises AgentError naming --weights
        with pytest.raises(agent.AgentError, match="--weights"):
            agent.build_model("local:m1", weights=None, server="Magnitude 1.0")

        # Missing server raises AgentError naming --server
        with pytest.raises(agent.AgentError, match="--server"):
            agent.build_model("local:m1", weights=weights, server=None)

        # Invalid local model arguments raise AgentError with underlying reason (not 'unknown model')
        with pytest.raises(agent.AgentError, match="weights file not found"):
            agent.build_model(
                "local:m1",
                weights=tmp_path / "missing.gguf",
                server="Magnitude 1.0",
            )


# ------------------------------------------------------------------ E8 correction round tests (items 1-5)


def _nested_dict_json(depth: int) -> str:
    return '{"a":' * depth + "1" + "}" * depth


def _nested_dict_obj(depth: int) -> dict[str, Any]:
    obj: Any = 1
    for _ in range(depth):
        obj = {"a": obj}
    return obj


class TestE8Corrections:
    @pytest.mark.parametrize(
        "bad_args_str",
        [
            '{"x": NaN}',
            '{"x": Infinity}',
            '{"x": -Infinity}',
            '{"x": 1e309}',
            '{"a": 1, "a": 2}',
            '{"outer": {"k": 1, "k": 2}}',
            '{"n": ' + "9" * 4500 + "}",
            _nested_dict_json(101),
            '{"a": ' + "[" * 100 + "1" + "]" * 100 + "}",
            "[" * 5000,
            "[" * 5000 + "]" * 5000,
            _nested_dict_json(2000),
        ],
    )
    def test_1a_strict_json_string_arguments_rejected_without_crashing(
        self, tmp_path: Path, bad_args_str: str
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        replies = [
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "tc1",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": bad_args_str},
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                }
            ),
            _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 2},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = replies[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="strict-args",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert summary["tool_errors"] == 1
            assert summary["answered"] == 1
            events = _read_jsonl(ws["root"] / "runs" / "strict-args" / "events.jsonl")
            tc_ev = next(ev for ev in events if ev["kind"] == "tool_call")
            assert tc_ev["content"]["arguments"] == {"invalid_arguments": bad_args_str}

    def test_1a_and_1c_depth_100_allowed_and_object_arguments_accepted_with_same_limits(
        self, tmp_path: Path
    ) -> None:
        weights = _make_weights(tmp_path)
        valid_100_str = _nested_dict_json(100)
        valid_100_obj = _nested_dict_obj(100)

        # String at exact depth 100 is accepted as a dict
        raw_responses: list[bytes] = [
            json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "c1",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": valid_100_str},
                                    },
                                    {
                                        "id": "c2",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": {"expression": "2+2"}},
                                    },
                                    {
                                        "id": "c3",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": valid_100_obj},
                                    },
                                    {
                                        "id": "c4",
                                        "type": "function",
                                        "function": {
                                            "name": "calculate",
                                            "arguments": '{"rate": 1.5, "nested": ' + "[" * 99 + "1" + "]" * 99 + "}",
                                        },
                                    },
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5},
                }
            ).encode("utf-8"),
            # Object arguments violating 1a limits: NaN, Infinity, duplicate key, >4300-digit int, depth 101 (dict & list)
            (
                '{"choices":[{"message":{"role":"assistant","content":"","tool_calls":['
                '{"id":"b1","function":{"name":"calculate","arguments":{"x":NaN}}},'
                '{"id":"b2","function":{"name":"calculate","arguments":{"x":Infinity}}},'
                '{"id":"b3","function":{"name":"calculate","arguments":{"a":1,"a":2}}},'
                '{"id":"b4","function":{"name":"calculate","arguments":{"n":' + "9" * 4500 + '}}},'
                '{"id":"b5","function":{"name":"calculate","arguments":' + _nested_dict_json(101) + '}},'
                '{"id":"b6","function":{"name":"calculate","arguments":{"a":' + "[" * 100 + "1" + "]" * 100 + '}}}'
                ']},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":5,"completion_tokens":5}}'
            ).encode("utf-8"),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            body_bytes = raw_responses[idx]
            idx += 1
            return 200, {"Content-Type": "application/json"}, body_bytes

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            r1 = model.step([{"role": "user", "content": "hi"}], [])
            assert r1.tool_calls[0].arguments == valid_100_obj
            assert r1.tool_calls[1].arguments == {"expression": "2+2"}
            assert r1.tool_calls[2].arguments == valid_100_obj
            assert r1.tool_calls[3].arguments["rate"] == 1.5

            r2 = model.step([{"role": "user", "content": "hi"}], [])
            assert len(r2.tool_calls) == 6
            for tc in r2.tool_calls:
                assert list(tc.arguments.keys()) == ["invalid_arguments"]
                assert isinstance(tc.arguments["invalid_arguments"], str)

    def test_1b_lone_surrogates_replaced_with_fffd_on_wire_but_preserved_in_logs(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Surrogate test"}])
        weights = _make_weights(tmp_path)

        # Turn 1 returns surrogates in content, reasoning, id, name, argument key & value
        turn1_body = (
            '{"choices":[{"message":{"role":"assistant",'
            '"content":"txt\\ud800end",'
            '"reasoning_content":"rsn\\ud801end",'
            '"tool_calls":[{"id":"id\\ud802end","type":"function",'
            '"function":{"name":"tool\\ud803end","arguments":"{\\"k\\\\ud804\\": \\"v\\\\ud805\\"}"}}]},'
            '"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":10,"completion_tokens":5}}'
        ).encode("utf-8")
        turn2_body = (
            '{"choices":[{"message":{"role":"assistant","content":"final\\ud806end"},'
            '"finish_reason":"stop"}],"usage":{"prompt_tokens":20,"completion_tokens":4}}'
        ).encode("utf-8")
        responses = [turn1_body, turn2_body]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = responses[idx]
            idx += 1
            return 200, {"Content-Type": "application/json"}, resp

        class _SurrogateToolbox:
            def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                return {"res": "out\ud807end"}

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="surrogate-wire",
                toolbox=_SurrogateToolbox(),
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert summary["answered"] == 1

            # Request 2 sent to server has U+FFFD everywhere (no UnicodeEncodeError)
            req2_msgs = srv.requests[1]["json"]["messages"]
            assistant_msg = req2_msgs[2]
            assert assistant_msg["content"] == "txt\ufffdend"
            assert assistant_msg["reasoning_content"] == "rsn\ufffdend"
            assert assistant_msg["tool_calls"][0]["id"] == "id\ufffdend"
            assert assistant_msg["tool_calls"][0]["function"]["name"] == "tool\ufffdend"
            assert json.loads(assistant_msg["tool_calls"][0]["function"]["arguments"]) == {
                "k\ufffd": "v\ufffd"
            }
            tool_msg = req2_msgs[3]
            assert tool_msg["tool_call_id"] == "id\ufffdend"

            # Direct step with raw surrogate in tool result content also replaces with U+FFFD
            responses.append(turn2_body)
            model.step(
                [
                    {"role": "user", "content": "u\ud808"},
                    {
                        "role": "assistant",
                        "content": "a\ud809",
                        "reasoning": "r\ud80a",
                        "tool_calls": [
                            {
                                "id": "c\ud80b",
                                "name": "n\ud80c",
                                "arguments": {"k\ud80d": ["v\ud80e", ("t\ud80f",)]},
                            }
                        ],
                    },
                    {"role": "tool", "tool_call_id": "c\ud80b", "content": "toolres\ud810end"},
                ],
                [],
            )
            req3_msgs = srv.requests[2]["json"]["messages"]
            assert req3_msgs[0]["content"] == "u\ufffd"
            assert req3_msgs[1]["content"] == "a\ufffd"
            assert req3_msgs[1]["reasoning_content"] == "r\ufffd"
            assert req3_msgs[1]["tool_calls"][0]["id"] == "c\ufffd"
            assert req3_msgs[1]["tool_calls"][0]["function"]["name"] == "n\ufffd"
            assert json.loads(req3_msgs[1]["tool_calls"][0]["function"]["arguments"]) == {
                "k\ufffd": ["v\ufffd", ["t\ufffd"]]
            }
            assert req3_msgs[2] == {
                "role": "tool",
                "tool_call_id": "c\ufffd",
                "content": "toolres\ufffdend",
            }

        # Logs preserve the original surrogates
        run_dir = ws["root"] / "runs" / "surrogate-wire"
        events = _read_jsonl(run_dir / "events.jsonl")
        assert events[0]["content"]["text"] == "txt\ud800end"
        assert events[0]["content"]["reasoning"] == "rsn\ud801end"
        assert events[0]["content"]["tool_calls"][0]["id"] == "id\ud802end"
        assert events[0]["content"]["tool_calls"][0]["name"] == "tool\ud803end"
        assert events[0]["content"]["tool_calls"][0]["arguments"] == {"k\ud804": "v\ud805"}
        assert events[2]["content"]["result"] == {"res": "out\ud807end"}
        responses_rows = _read_jsonl(run_dir / "responses.jsonl")
        assert responses_rows == [{"id": "q1", "response": "final\ud806end"}]

    def test_2_length_finish_reason_without_tools_clears_response_but_keeps_model_reply(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[
                {"id": "q1", "question": "Truncated final"},
                {"id": "q2", "question": "Length with tool call continues"},
            ],
            real_store=True,
        )
        weights = _make_weights(tmp_path)
        cut_json = '{"status": "answered", "value": "5", "company": null, "evidence": []}'
        responses = [
            # q1: finish_reason == "length" with no tool_calls -> response must be ""
            _json_response(
                {
                    "choices": [
                        {
                            "message": {"role": "assistant", "content": cut_json},
                            "finish_reason": "length",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 8192},
                }
            ),
            # q2 step 1: finish_reason == "length" WITH tool_calls -> continues normally
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "partial thought",
                                "tool_calls": [
                                    {
                                        "id": "tc1",
                                        "type": "function",
                                        "function": {
                                            "name": "calculate",
                                            "arguments": '{"expression": "2+2"}',
                                        },
                                    }
                                ],
                            },
                            "finish_reason": "length",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                }
            ),
            # q2 step 2: finish_reason == "stop" -> saved normally
            _json_response(
                {
                    "choices": [
                        {
                            "message": {"role": "assistant", "content": "4"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 5},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = responses[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="length-cut",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert summary["answered"] == 2

        run_dir = ws["root"] / "runs" / "length-cut"
        assert _read_jsonl(run_dir / "responses.jsonl") == [
            {"id": "q1", "response": ""},
            {"id": "q2", "response": "4"},
        ]
        events = _read_jsonl(run_dir / "events.jsonl")
        q1_events = [ev for ev in events if ev["question_id"] == "q1"]
        assert [ev["kind"] for ev in q1_events] == ["model_reply", "final"]
        assert q1_events[0]["content"]["text"] == cut_json
        assert q1_events[0]["content"]["finish_reason"] == "length"
        assert q1_events[1]["content"] == ""

    def test_5_generated_tool_call_ids_never_collide_with_reply_or_conversation(
        self, tmp_path: Path
    ) -> None:
        weights = _make_weights(tmp_path)
        responses = [
            # Reply has missing id FIRST, then explicit "call_1" SECOND -> generated id must skip "call_1"
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": '{"expression": "1+1"}'},
                                    },
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": '{"expression": "2+2"}'},
                                    },
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5},
                }
            ),
            # Fresh model instance receives conversation with call_1 (assistant) and call_2 (tool);
            # missing id must skip both!
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": '{"expression": "3+3"}'},
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = responses[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            m1 = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            r1 = m1.step([{"role": "user", "content": "hi"}], [])
            ids1 = [tc.id for tc in r1.tool_calls]
            assert len(set(ids1)) == 2
            assert ids1[1] == "call_1"
            assert ids1[0] != "call_1"

            m2 = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            r2 = m2.step(
                [
                    {"role": "user", "content": "hi"},
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{"id": "call_1", "name": "calculate", "arguments": {"expression": "1"}}],
                    },
                    {"role": "tool", "tool_call_id": "call_2", "content": "{}"},
                ],
                [],
            )
            assert r2.tool_calls[0].id not in {"call_1", "call_2"}


# ------------------------------------------------------------------ E9 tests: multi-weights, P41, P42, v2 HTTP format retry


class TestE9LocalModel:
    def test_multi_weights_order_bytes_sha_deepcopy_and_resume_checks(
        self, tmp_path: Path
    ) -> None:
        w1 = _make_weights(tmp_path, "part1-weights.gguf", b"main-weights-bytes")
        w2_dir = tmp_path / "other_folder"
        w2_dir.mkdir(parents=True)
        w2 = w2_dir / "ngram.bin"
        w2.write_bytes(b"ngram-table")
        w3 = _make_weights(tmp_path, "mmproj.gguf", b"")
        w4 = _make_weights(tmp_path, "draft.gguf", b"draft-accelerator-123456")

        expected_entries = [
            {
                "file": "part1-weights.gguf",
                "bytes": len(b"main-weights-bytes"),
                "sha256": hashlib.sha256(b"main-weights-bytes").hexdigest(),
            },
            {
                "file": "ngram.bin",
                "bytes": len(b"ngram-table"),
                "sha256": hashlib.sha256(b"ngram-table").hexdigest(),
            },
            {
                "file": "mmproj.gguf",
                "bytes": 0,
                "sha256": hashlib.sha256(b"").hexdigest(),
            },
            {
                "file": "draft.gguf",
                "bytes": len(b"draft-accelerator-123456"),
                "sha256": hashlib.sha256(b"draft-accelerator-123456").hexdigest(),
            },
        ]

        # Accepts list of Path/str, tuple, and single str
        m_list = local_model.LocalModel(
            model_id="qwen4",
            weights_path=[w1, str(w2), w3, w4],
            server="Magnitude 0.3.34",
        )
        assert m_list.settings["weights"] == expected_entries
        assert "weights_file" not in m_list.settings
        assert "weights_sha256" not in m_list.settings

        m_tuple = local_model.LocalModel(
            model_id="qwen4",
            weights_path=(w1, w2),
            server="Magnitude 0.3.34",
        )
        assert m_tuple.settings["weights"] == expected_entries[:2]

        m_str = local_model.LocalModel(
            model_id="qwen4",
            weights_path=str(w1),
            server="Magnitude 0.3.34",
        )
        assert m_str.settings["weights"] == [expected_entries[0]]

        # Deep copy: mutating outer dict, list, and inner dicts does not affect model
        snap = m_list.settings
        snap["server"] = "mutated"
        snap["weights"][0]["file"] = "hacked"
        snap["weights"][1]["bytes"] = 999
        snap["weights"].pop()
        snap["weights"].append({"file": "x", "bytes": 0, "sha256": "0" * 64})
        assert m_list.settings["server"] == "Magnitude 0.3.34"
        assert m_list.settings["weights"] == expected_entries

        # Two distinct files in different folders with the same basename are distinct files
        same_name_other = w2_dir / "part1-weights.gguf"
        same_name_other.write_bytes(b"different-part")
        m_same_basename = local_model.LocalModel(
            model_id="qwen4",
            weights_path=[w1, same_name_other],
            server="Magnitude 0.3.34",
        )
        assert len(m_same_basename.settings["weights"]) == 2
        assert m_same_basename.settings["weights"][0]["sha256"] != m_same_basename.settings["weights"][1]["sha256"]

        # Resume refuses reordered weights or changed second file
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "Q1"}, {"id": "q2", "question": "Q2"}],
        )

        def ok_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                }
            )

        with FakeHTTPServer(ok_handler) as srv:
            m_run = local_model.LocalModel(
                model_id="qwen4",
                base_url=srv.base_url,
                weights_path=[w1, w2],
                server="Magnitude 0.3.34",
            )
            agent.run_agent(
                root=ws["root"],
                model=m_run,
                split="dev",
                store_path=ws["store"],
                name="multi-w-resume",
                limit=1,
                toolbox=_DummyToolbox(),
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            # Reordered list -> refused
            m_reordered = local_model.LocalModel(
                model_id="qwen4",
                base_url=srv.base_url,
                weights_path=[w2, w1],
                server="Magnitude 0.3.34",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=m_reordered,
                    split="dev",
                    store_path=ws["store"],
                    name="multi-w-resume",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            # Subset of weights -> refused
            m_subset = local_model.LocalModel(
                model_id="qwen4",
                base_url=srv.base_url,
                weights_path=[w1],
                server="Magnitude 0.3.34",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=m_subset,
                    split="dev",
                    store_path=ws["store"],
                    name="multi-w-resume",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

            # Changing second file bytes -> refused
            w2.write_bytes(b"ngram-table-modified")
            m_modified = local_model.LocalModel(
                model_id="qwen4",
                base_url=srv.base_url,
                weights_path=[w1, w2],
                server="Magnitude 0.3.34",
            )
            with pytest.raises(agent.AgentError, match="model_settings"):
                agent.run_agent(
                    root=ws["root"],
                    model=m_modified,
                    split="dev",
                    store_path=ws["store"],
                    name="multi-w-resume",
                    resume=True,
                    toolbox=_DummyToolbox(),
                    clock=_FakeClock(),
                    git_info_fn=_fake_git_info,
                )

    def test_weights_validation_errors_empty_missing_duplicate_and_bad_types(
        self, tmp_path: Path
    ) -> None:
        w1 = _make_weights(tmp_path, "first.gguf", b"aaa")
        w2 = _make_weights(tmp_path, "second.gguf", b"bbb")
        sub = tmp_path / "weights" / "nested"
        sub.mkdir(parents=True, exist_ok=True)
        missing = tmp_path / "weights" / "ghost-part.gguf"

        # Empty list / tuple
        for empty in ([], ()):
            with pytest.raises(ValueError):
                local_model.LocalModel(model_id="m1", weights_path=empty, server="Magnitude 1.0")

        # Missing single file or missing in list names the missing file
        with pytest.raises(ValueError, match="ghost-part.gguf"):
            local_model.LocalModel(model_id="m1", weights_path=missing, server="Magnitude 1.0")
        with pytest.raises(ValueError, match="ghost-part.gguf"):
            local_model.LocalModel(model_id="m1", weights_path=[w1, missing, w2], server="Magnitude 1.0")

        # Directory in list names the directory
        with pytest.raises(ValueError, match="nested"):
            local_model.LocalModel(model_id="m1", weights_path=[w1, sub], server="Magnitude 1.0")

        # Repeated exact path or equivalent path via '..' checks full message
        with pytest.raises(ValueError) as dup_exc:
            local_model.LocalModel(model_id="m1", weights_path=[w1, w1], server="Magnitude 1.0")
        assert str(dup_exc.value) == f"repeated weights file: {w1}"
        equiv_w1 = sub / ".." / "first.gguf"
        with pytest.raises(ValueError) as equiv_exc:
            local_model.LocalModel(model_id="m1", weights_path=[w1, w2, equiv_w1], server="Magnitude 1.0")
        assert str(equiv_exc.value) == f"repeated weights file: {equiv_w1}"

        # Bad types or blank strings
        for bad_weights in (123, None, {w1}, [w1, 123], [w1, None], [""], ["   "]):
            with pytest.raises(ValueError):
                local_model.LocalModel(
                    model_id="m1",
                    weights_path=bad_weights,  # type: ignore[arg-type]
                    server="Magnitude 1.0",
                )

    def test_cli_multi_weights_and_errors(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        w1 = _make_weights(tmp_path, "part1.gguf", b"part-one")
        w2 = _make_weights(tmp_path, "part2.gguf", b"part-two-longer")

        def ok_handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return _json_response(
                {
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                }
            )

        with FakeHTTPServer(ok_handler) as srv:
            rc = agent.main(
                [
                    "run",
                    "--model",
                    "local:qwen4",
                    "--base-url",
                    srv.base_url,
                    "--weights",
                    str(w1),
                    str(w2),
                    "--server",
                    "Magnitude 0.3.34",
                    "--split",
                    "dev",
                    "--store",
                    str(ws["store"]),
                    "--name",
                    "cli-multi-w",
                ],
                root=ws["root"],
            )
            assert rc == 0
            capsys.readouterr()
            meta = json.loads(
                (ws["root"] / "runs" / "cli-multi-w" / "run.json").read_text(encoding="utf-8")
            )
            assert meta["model_settings"]["weights"] == [
                {
                    "file": "part1.gguf",
                    "bytes": len(b"part-one"),
                    "sha256": hashlib.sha256(b"part-one").hexdigest(),
                },
                {
                    "file": "part2.gguf",
                    "bytes": len(b"part-two-longer"),
                    "sha256": hashlib.sha256(b"part-two-longer").hexdigest(),
                },
            ]

            # Repeated --weights flag also collects all paths in order
            rc_rep = agent.main(
                [
                    "run",
                    "--model",
                    "local:qwen4",
                    "--base-url",
                    srv.base_url,
                    "--weights",
                    str(w1),
                    "--weights",
                    str(w2),
                    "--server",
                    "Magnitude 0.3.34",
                    "--split",
                    "dev",
                    "--store",
                    str(ws["store"]),
                    "--name",
                    "cli-multi-w-rep",
                ],
                root=ws["root"],
            )
            assert rc_rep == 0
            capsys.readouterr()
            meta_rep = json.loads(
                (ws["root"] / "runs" / "cli-multi-w-rep" / "run.json").read_text(encoding="utf-8")
            )
            assert meta_rep["model_settings"]["weights"] == meta["model_settings"]["weights"]

        # Repeated --weights fails before creating run dir
        rc_dup = agent.main(
            [
                "run",
                "--model",
                "local:qwen4",
                "--weights",
                str(w1),
                str(w1),
                "--server",
                "Magnitude 0.3.34",
                "--split",
                "dev",
                "--store",
                str(ws["store"]),
                "--name",
                "cli-dup-w",
            ],
            root=ws["root"],
        )
        assert rc_dup == 1
        assert capsys.readouterr().err.strip() == f"ERROR: repeated weights file: {w1}"
        assert not (ws["root"] / "runs" / "cli-dup-w").exists()

        # Missing second file fails and names it
        rc_miss = agent.main(
            [
                "run",
                "--model",
                "local:qwen4",
                "--weights",
                str(w1),
                str(tmp_path / "missing-second.gguf"),
                "--server",
                "Magnitude 0.3.34",
                "--split",
                "dev",
                "--store",
                str(ws["store"]),
                "--name",
                "cli-miss-w",
            ],
            root=ws["root"],
        )
        assert rc_miss == 1
        assert "missing-second.gguf" in capsys.readouterr().err
        assert not (ws["root"] / "runs" / "cli-miss-w").exists()

        # Empty weights list via build_model raises AgentError
        with pytest.raises(agent.AgentError):
            agent.build_model("local:qwen4", weights=[], server="Magnitude 0.3.34")

    @pytest.mark.parametrize(
        "raw_tc",
        [
            {"id": "c1", "type": "function"},
            {"id": "c1", "type": "function", "function": None},
        ],
    )
    def test_p41_missing_or_null_function_continues_with_unnamed_tool_and_recovers(
        self, tmp_path: Path, raw_tc: dict[str, Any]
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        replies = [
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [raw_tc],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                }
            ),
            _json_response(
                {
                    "choices": [
                        {
                            "message": {"role": "assistant", "content": "recovered-missing-func"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 25, "completion_tokens": 4},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = replies[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="missing-func-run",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            assert summary["answered"] == 1
            assert summary["tool_calls"] == 1
            assert summary["tool_errors"] == 1
            assert len(srv.requests) == 2

            req2_msgs = srv.requests[1]["json"]["messages"]
            assert req2_msgs[2]["tool_calls"] == [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "unnamed_tool",
                        "arguments": '{"invalid_arguments": ""}',
                    },
                }
            ]
            assert req2_msgs[3]["role"] == "tool"
            assert req2_msgs[3]["tool_call_id"] == "c1"
            assert "unnamed_tool" in json.loads(req2_msgs[3]["content"])["error"]

        events = _read_jsonl(ws["root"] / "runs" / "missing-func-run" / "events.jsonl")
        assert [ev["kind"] for ev in events] == [
            "model_reply",
            "tool_call",
            "tool_error",
            "model_reply",
            "final",
        ]
        assert events[1]["content"] == {
            "id": "c1",
            "name": "unnamed_tool",
            "arguments": {"invalid_arguments": ""},
        }
        assert events[2]["content"]["name"] == "unnamed_tool"
        assert "unnamed_tool" in events[2]["content"]["error"]
        assert _read_jsonl(ws["root"] / "runs" / "missing-func-run" / "responses.jsonl") == [
            {"id": "q1", "response": "recovered-missing-func"}
        ]

    @pytest.mark.parametrize(
        "func_obj",
        [
            {"arguments": '{"expression": "1+1"}'},
            {"name": None, "arguments": '{"expression": "1+1"}'},
            {"name": "", "arguments": '{"expression": "1+1"}'},
            {"name": "   \t\n", "arguments": '{"expression": "1+1"}'},
            {"name": 123, "arguments": '{"expression": "1+1"}'},
            {"name": True, "arguments": '{"expression": "1+1"}'},
            {"name": [], "arguments": '{"expression": "1+1"}'},
            {"name": {}, "arguments": '{"expression": "1+1"}'},
        ],
    )
    def test_p41_unnamed_tool_continues_with_unnamed_tool_and_recovers(
        self, tmp_path: Path, func_obj: dict[str, Any]
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        replies = [
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {"id": "tc_anon", "type": "function", "function": func_obj}
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                }
            ),
            _json_response(
                {
                    "choices": [
                        {
                            "message": {"role": "assistant", "content": "recovered-from-unnamed"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 25, "completion_tokens": 4},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = replies[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="unnamed-tool-run",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            assert summary["answered"] == 1
            assert summary["tool_calls"] == 1
            assert summary["tool_errors"] == 1
            assert len(srv.requests) == 2

            # Request 2 carries assistant tool_call with name "unnamed_tool" and the tool error
            req2_msgs = srv.requests[1]["json"]["messages"]
            assert req2_msgs[2]["tool_calls"][0]["function"]["name"] == "unnamed_tool"
            assert req2_msgs[3]["role"] == "tool"
            assert req2_msgs[3]["tool_call_id"] == "tc_anon"
            err_obj = json.loads(req2_msgs[3]["content"])
            assert "unnamed_tool" in err_obj["error"]

        events = _read_jsonl(ws["root"] / "runs" / "unnamed-tool-run" / "events.jsonl")
        assert [ev["kind"] for ev in events] == [
            "model_reply",
            "tool_call",
            "tool_error",
            "model_reply",
            "final",
        ]
        assert events[1]["content"]["name"] == "unnamed_tool"
        assert events[2]["content"]["name"] == "unnamed_tool"
        assert "unnamed_tool" in events[2]["content"]["error"]
        assert _read_jsonl(ws["root"] / "runs" / "unnamed-tool-run" / "responses.jsonl") == [
            {"id": "q1", "response": "recovered-from-unnamed"}
        ]

    @pytest.mark.parametrize(
        "depth,as_string,container",
        [
            (9600, False, "dict"),
            (20000, False, "dict"),
            (9600, False, "list"),
            (20000, False, "list"),
            (9600, True, "dict"),
            (20000, True, "dict"),
            (9600, True, "list"),
            (20000, True, "list"),
        ],
    )
    def test_p41_deeply_nested_arguments_never_raise_recursion_error(
        self, tmp_path: Path, depth: int, as_string: bool, container: str
    ) -> None:
        weights = _make_weights(tmp_path)
        nested = (
            ('{"a":' * depth + "1" + "}" * depth)
            if container == "dict"
            else ("[" * depth + "1" + "]" * depth)
        )
        if as_string:
            args_json = json.dumps(nested)
        else:
            args_json = nested
        raw_body = (
            '{"choices":[{"message":{"role":"assistant","content":"","tool_calls":['
            '{"id":"tc_deep","type":"function","function":{"name":"calculate","arguments":'
            + args_json
            + '}}]},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":10,"completion_tokens":5}}'
        ).encode("utf-8")

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            return 200, {"Content-Type": "application/json"}, raw_body

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            try:
                reply = model.step([{"role": "user", "content": "hi"}], [])
            except models.ModelError as exc:
                assert exc.retryable is False
                assert "200" in str(exc)
            else:
                assert len(reply.tool_calls) == 1
                args = reply.tool_calls[0].arguments
                assert list(args.keys()) == ["invalid_arguments"]
                assert isinstance(args["invalid_arguments"], str)
                assert len(args["invalid_arguments"]) > 0

    def test_p41_deep_dict_object_9600_recovers_end_to_end_via_invalid_arguments(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
        weights = _make_weights(tmp_path)
        deep_obj = '{"a":' * 9600 + "1" + "}" * 9600
        try:
            json.loads(deep_obj)
        except RecursionError:
            pytest.skip("this Python cannot read 9,600 nested levels")
        body1 = (
            '{"choices":[{"message":{"role":"assistant","content":"","tool_calls":['
            '{"id":"tc_deep","type":"function","function":{"name":"calculate","arguments":'
            + deep_obj
            + '}}]},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":10,"completion_tokens":5}}'
        ).encode("utf-8")
        body2 = json.dumps(
            {
                "choices": [{"message": {"role": "assistant", "content": "recovered"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 3},
            }
        ).encode("utf-8")
        bodies = [body1, body2]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            out = bodies[idx]
            idx += 1
            return 200, {"Content-Type": "application/json"}, out

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="m1",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 1.0",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="deep-9600",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )
            assert summary["answered"] == 1
            assert summary["tool_calls"] == 1
            assert summary["tool_errors"] == 1
            events = _read_jsonl(ws["root"] / "runs" / "deep-9600" / "events.jsonl")
            tc_ev = next(ev for ev in events if ev["kind"] == "tool_call")
            assert list(tc_ev["content"]["arguments"].keys()) == ["invalid_arguments"]
            assert tc_ev["content"]["arguments"]["invalid_arguments"] != ""

    def test_v2_format_retry_exact_http_wire_request_and_events(
        self, tmp_path: Path
    ) -> None:
        ws = _setup_workspace(
            tmp_path,
            questions=[{"id": "q1", "question": "What is 2+3?"}],
            real_store=True,
        )
        # Set up v2 files
        v2_q = tmp_path / "benchmark" / "v2" / "dev" / "questions.jsonl"
        v2_q.parent.mkdir(parents=True, exist_ok=True)
        v2_q.write_text(json.dumps({"id": "q1", "question": "What is 2+3?"}) + "\n", encoding="utf-8", newline="\n")
        (tmp_path / "prompts" / "agent_v2.md").write_text("V2 base prompt.", encoding="utf-8", newline="\n")
        (tmp_path / "prompts" / "house_rules.md").write_text("House rules.", encoding="utf-8", newline="\n")
        retry_text = (ROOT / "prompts" / "format_retry.md").read_text(encoding="utf-8")
        (tmp_path / "prompts" / "format_retry.md").write_text(retry_text, encoding="utf-8", newline="\n")

        weights = _make_weights(tmp_path, "qwen4.gguf", b"q4-weights")
        bad_first = '{"status": "answered", "value": "5", "company": null, "evidence": []}\nExtra text!'
        good_second = '{"status": "answered", "value": "5", "company": null, "evidence": []}'

        responses_queue = [
            # Step 1: tool call
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "c1",
                                        "type": "function",
                                        "function": {"name": "calculate", "arguments": '{"expression": "2+3"}'},
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20},
                }
            ),
            # Step 2: bad format reply with reasoning
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": bad_first,
                                "reasoning_content": "Computed 5, answering now.",
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 150, "completion_tokens": 30},
                }
            ),
            # Step 3: format retry reply -> clean JSON
            _json_response(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": good_second,
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 210, "completion_tokens": 18},
                }
            ),
        ]
        idx = 0

        def handler(path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, str], bytes]:
            nonlocal idx
            resp = responses_queue[idx]
            idx += 1
            return resp

        with FakeHTTPServer(handler) as srv:
            model = local_model.LocalModel(
                model_id="qwen4",
                base_url=srv.base_url,
                weights_path=weights,
                server="Magnitude 0.3.34",
            )
            summary = agent.run_agent(
                root=ws["root"],
                model=model,
                split="dev",
                store_path=ws["store"],
                name="v2-http-retry",
                benchmark="v2",
                clock=_FakeClock(),
                git_info_fn=_fake_git_info,
            )

            expected_wire_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools.TOOLS
            ]

            assert len(srv.requests) == 3
            # Exact HTTP request body of the format_retry call (request 3)
            assert srv.requests[2]["json"] == {
                "model": "qwen4",
                "messages": [
                    {"role": "system", "content": "V2 base prompt.\n\nHouse rules."},
                    {"role": "user", "content": "What is 2+3?"},
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "c1",
                                "type": "function",
                                "function": {
                                    "name": "calculate",
                                    "arguments": '{"expression": "2+3"}',
                                },
                            }
                        ],
                    },
                    {"role": "tool", "tool_call_id": "c1", "content": '{"result": "5"}'},
                    {
                        "role": "assistant",
                        "content": bad_first,
                        "reasoning_content": "Computed 5, answering now.",
                    },
                    {"role": "user", "content": retry_text},
                ],
                "tools": expected_wire_tools,
                "temperature": 0,
                "seed": 2027,
                "max_tokens": 8192,
                "stream": False,
            }

        run_dir = ws["root"] / "runs" / "v2-http-retry"
        assert summary["steps"] == 3
        assert summary["tool_calls"] == 1
        assert summary["input_tokens"] == 460
        assert summary["output_tokens"] == 68
        assert _read_jsonl(run_dir / "responses.jsonl") == [{"id": "q1", "response": good_second}]

        events = _read_jsonl(run_dir / "events.jsonl")
        assert [(ev["step"], ev["kind"]) for ev in events] == [
            (1, "model_reply"),
            (1, "tool_call"),
            (1, "tool_result"),
            (2, "model_reply"),
            (2, "format_retry"),
            (3, "model_reply"),
            (3, "final"),
        ]
        assert events[4]["content"] == {"text": bad_first}
        assert events[4]["ms"] == 0
        assert events[6]["content"] == good_second
        assert events[6]["ms"] == 0


