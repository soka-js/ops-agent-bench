"""Rules of the v2 brief and question programs that no other test noticed (task 20). Invented data only."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))
import build_briefs_v2 as briefs  # noqa: E402
import check_questions_v2 as check  # noqa: E402

SPEC = {
    "id": "v2-dev-901",
    "block": "D",
    "type": "restated",
    "source": "cvm",
    "metric": "equity",
    "first_metric": None,
    "condition": None,
    "date": "2024-12-31",
    "companies": [{"source": "cvm", "company_id": "11.111.111/0001-11", "name": "ALFA S.A."}],
}
BRIEF = {
    "id": "v2-dev-901",
    "style": "chat",
    "style_text": "A short chat message to a coworker. Informal. Two sentences are fine.",
    "words": "usual",
    "words_text": "Use one of the usual names of the figure.",
    "ask": "By how much the equity for 2024 changed between the 2024 filing and the 2025 filing.",
    "when": "31 December 2024",
    "companies": ["ALFA S.A."],
}
QUESTION = {
    "id": "v2-dev-901",
    "question": "How far did equity at ALFA S.A. for 2024 move between the 2024 and 2025 filings?",
}


def _write_with_lone_cr(path: Path, record: dict[str, object]) -> Path:
    """One JSON object with a lone carriage return between two keys: valid JSON, and a single line."""
    text = json.dumps(record, ensure_ascii=False).replace(", ", ",\r", 1)
    assert text.count("\r") == 1
    path.write_bytes(text.encode("utf-8") + b"\n")
    return path


def test_check_does_not_split_a_line_at_a_lone_carriage_return(tmp_path: Path) -> None:
    specs = _write_with_lone_cr(tmp_path / "specs.jsonl", SPEC)
    questions = _write_with_lone_cr(tmp_path / "questions.jsonl", QUESTION)
    briefs_path = _write_with_lone_cr(tmp_path / "briefs.jsonl", BRIEF)
    out = tmp_path / "out.jsonl"
    code = check.main(
        [
            "text",
            "--specs",
            str(specs),
            "--questions",
            str(questions),
            "--briefs",
            str(briefs_path),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.read_bytes() == b""


def test_briefs_do_not_split_a_line_at_a_lone_carriage_return(tmp_path: Path) -> None:
    specs = _write_with_lone_cr(tmp_path / "specs.jsonl", SPEC)
    items = briefs.load_specs(specs)
    assert [item.id for item in items] == ["v2-dev-901"]
