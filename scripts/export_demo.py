"""Turn the log of the v2 exam into the data files of the demo page (ADR 0023).

Usage:
    python scripts/export_demo.py --out docs/demo/data
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXAM = Path("benchmark/v2/exam")
RESULTS = Path("results/examen_v2")
CAUSES = Path("docs/exam-v2-causes.json")
SYSTEMS = {"agent": "agente", "program": "lexical_v2"}
NOTES = frozenset({"format_retry", "max_steps", "error"})
TRACES_PER_FILE = 10


class ExportError(Exception):
    """Raised when the log or the causes do not match the graded exam."""


def _rows(raw: bytes) -> list[dict[str, Any]]:
    return [json.loads(line) for line in raw.decode("utf-8").splitlines()]


def _by_id(path: Path) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in _rows(path.read_bytes())}


def read_log(folder: Path) -> list[dict[str, Any]]:
    """Read the compressed log and check it against the hash saved with the results."""
    raw = gzip.decompress((folder / "events.jsonl.gz").read_bytes())
    expected = (folder / "events.sha256").read_text(encoding="utf-8").split()[0]
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ExportError("events.jsonl.gz does not match events.sha256")
    return _rows(raw)


def turns(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One item per reply of the model, with its tool calls and their results."""
    out: list[dict[str, Any]] = []
    waiting: dict[str, dict[str, Any]] = {}
    for event in events:
        kind, content = event["kind"], event["content"]
        if kind == "model_reply":
            calls = [{"name": c["name"], "args": c["arguments"], "result": None} for c in content["tool_calls"]]
            waiting.update(zip((c["id"] for c in content["tool_calls"]), calls))
            out.append({
                "sec": round(event["ms"] / 1000, 1),
                "think": content.get("reasoning", ""),
                "text": content["text"],
                "cut": content.get("finish_reason") == "length",
                "calls": calls,
            })
        elif kind == "tool_result":
            waiting[content["id"]]["result"] = content["result"]
        elif kind in NOTES:
            out.append({"note": kind})
    return out


def _said(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    answer = json.loads(raw)
    return {key: answer[key] for key in ("status", "value", "company")}


def build(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return the index of questions and their conversations, both in exam order."""
    answers, briefs, specs = (_by_id(root / EXAM / f"{n}.jsonl") for n in ("answers", "briefs", "specs"))
    grades = {k: _by_id(root / RESULTS / folder / "graded.jsonl") for k, folder in SYSTEMS.items()}
    said = {k: _by_id(root / RESULTS / folder / "responses.jsonl") for k, folder in SYSTEMS.items()}
    causes = json.loads((root / CAUSES).read_text(encoding="utf-8"))
    if set(causes) != {i for i, g in grades["agent"].items() if g["outcome"] != "correct"}:
        raise ExportError("the causes do not match the questions the agent failed")
    events: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in read_log(root / RESULTS / SYSTEMS["agent"]):
        events[event["question_id"]].append(event)

    index, traces = [], []
    for row in _rows((root / EXAM / "questions.jsonl").read_bytes()):
        qid, answer = row["id"], answers[row["id"]]
        short = qid.rsplit("-", 1)[1]
        index.append({
            "id": short,
            "q": row["question"],
            "type": answer["type"],
            "country": answer["source"],
            "words": briefs[qid]["words"],
            "agent": grades["agent"][qid]["outcome"],
            "program": grades["program"][qid]["outcome"],
            "cause": causes.get(qid),
            "right": {key: answer[key] for key in ("status", "value", "company")},
            "agent_said": _said(said["agent"][qid]["response"]),
            "program_said": _said(said["program"][qid]["response"]),
            "names": {c["company_id"]: c["name"] for c in specs[qid]["companies"]},
            "sec": round(sum(e["ms"] for e in events[qid]) / 1000),
            "steps": sum(e["kind"] == "model_reply" for e in events[qid]),
        })
        traces.append({"id": short, "turns": turns(events[qid])})
    return index, traces


def _write(path: Path, items: list[dict[str, Any]]) -> None:
    lines = ",\n".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in items)
    path.write_text(f"[\n{lines}\n]\n", encoding="utf-8", newline="\n")


def export(root: Path, out: Path) -> int:
    """Write index.json and the conversations, ten per file."""
    index, traces = build(root)
    out.mkdir(parents=True, exist_ok=True)
    _write(out / "index.json", index)
    for start in range(0, len(traces), TRACES_PER_FILE):
        _write(out / f"t{start // TRACES_PER_FILE:02d}.json", traces[start:start + TRACES_PER_FILE])
    return len(index)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Export the v2 exam log for the demo page.")
    parser.add_argument("--out", required=True, help="Folder for the data files.")
    args = parser.parse_args(argv)
    try:
        count = export(root, Path(args.out))
    except (ExportError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {count} questions to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
