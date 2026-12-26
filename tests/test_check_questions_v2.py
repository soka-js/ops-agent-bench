"""Unit and integration tests for scripts/check_questions_v2.py (synthetic data only)."""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import build_briefs_v2  # noqa: E402
import check_questions_v2  # noqa: E402

FORBIDDEN_PHRASES = [
    "according to the 10-K filing of",
    "according to the consolidated 2025 annual statements",
    "according to their",
    "which of these five companies had the highest",
    "defined as",
    "divided by",
    "for the fiscal year ended",
    "in units, not thousands",
    "give a decimal rounded to 4 places",
    "give the exact amount in",
    "answer with the CIK",
    "answer with the CNPJ",
]

ALL_READER_ASKS = [
    "value",
    "highest",
    "lowest",
    "highest_then_value",
    "how_many",
    "change_between_filings",
    "total",
    "other",
]

ALL_READER_METRICS = [
    "total_assets",
    "current_assets",
    "noncurrent_assets",
    "total_liabilities",
    "current_liabilities",
    "equity",
    "cash",
    "net_income",
    "operating_income",
    "gross_profit",
    "revenue",
    "operating_cash_flow",
    "free_cash_flow",
    "current_ratio",
    "quick_ratio",
    "return_on_assets",
    "return_on_equity",
    "equity_ratio",
    "debt_to_equity",
    "asset_growth",
    "revenue_growth",
    "net_margin",
    "operating_margin",
    "other",
]


def _make_spec(
    qid: str = "q-001",
    *,
    block: str = "R",
    qtype: str = "direct",
    source: str = "sec",
    metric: str = "total_assets",
    first_metric: str | None = None,
    condition: str | None = None,
    date: str = "2025-12-31",
    companies: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    if companies is None:
        companies = [
            {
                "source": "sec" if source != "cvm" else "cvm",
                "company_id": "12345" if source != "cvm" else "12.345.678/0001-90",
                "name": "ALPHA CORP",
            }
        ]
    return {
        "id": qid,
        "block": block,
        "type": qtype,
        "source": source,
        "metric": metric,
        "first_metric": first_metric,
        "condition": condition,
        "date": date,
        "companies": companies,
    }


def _make_reading(
    qid: str = "q-001",
    *,
    asks: str = "value",
    metric: str = "total_assets",
    first_metric: str | None = None,
    condition: str | None = None,
    date: str | None = "2025-12-31",
    companies: list[str] | None = None,
    doubt: str | None = None,
) -> dict[str, Any]:
    return {
        "id": qid,
        "asks": asks,
        "metric": metric,
        "first_metric": first_metric,
        "condition": condition,
        "date": date,
        "companies": ["ALPHA CORP"] if companies is None else companies,
        "doubt": doubt,
    }


def _make_brief(
    qid: str = "q-001",
    *,
    words: str = "usual",
    style: str = "chat",
    style_text: str = "A short chat message to a coworker. Informal. Two sentences are fine.",
    words_text: str = "Use one of the usual names of the figure.",
    ask: str = "The total assets of the company.",
    when: str = "31 December 2025",
    companies: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": qid,
        "style": style,
        "style_text": style_text,
        "words": words,
        "words_text": words_text,
        "ask": ask,
        "when": when,
        "companies": ["ALPHA CORP"] if companies is None else companies,
    }


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> Path:
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in records)
    if text:
        text += "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _run_text(
    tmp_path: Path,
    specs: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    briefs: list[dict[str, Any]] | None = None,
    *,
    words_by_id: dict[str, str] | None = None,
) -> tuple[int, list[dict[str, Any]], Path]:
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", specs)
    q_path = _write_jsonl(tmp_path / "questions.jsonl", questions)
    if briefs is None:
        wmap = words_by_id or {}
        briefs = [_make_brief(s["id"], words=wmap.get(s["id"], "usual")) for s in specs]
    b_path = _write_jsonl(tmp_path / "briefs.jsonl", briefs)
    out_path = tmp_path / "out.jsonl"
    rc = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_path),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_path),
        ]
    )
    problems: list[dict[str, Any]] = []
    if out_path.exists():
        raw = out_path.read_bytes()
        assert b"\r" not in raw
        text = raw.decode("utf-8")
        if text:
            assert text.endswith("\n")
            problems = [json.loads(line) for line in text.splitlines()]
    return rc, problems, out_path


def _run_reading(
    tmp_path: Path,
    specs: list[dict[str, Any]],
    readings: list[dict[str, Any]],
) -> tuple[int, list[dict[str, Any]], Path]:
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", specs)
    r_path = _write_jsonl(tmp_path / "readings.jsonl", readings)
    out_path = tmp_path / "out.jsonl"
    rc = check_questions_v2.main(
        ["reading", "--specs", str(specs_path), "--readings", str(r_path), "--out", str(out_path)]
    )
    problems: list[dict[str, Any]] = []
    if out_path.exists():
        raw = out_path.read_bytes()
        assert b"\r" not in raw
        text = raw.decode("utf-8")
        if text:
            assert text.endswith("\n")
            problems = [json.loads(line) for line in text.splitlines()]
    return rc, problems, out_path


# ================================================================== TEXT MODE


def test_text_clean_questions_exit_0_and_empty_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    specs = [
        _make_spec(
            "q-002",
            block="R",
            source="cvm",
            companies=[
                {
                    "source": "cvm",
                    "company_id": "01.027.058/0001-91",
                    "name": "CIELO S.A. -  INSTITUIÇÃO DE PAGAMENTO",
                }
            ],
        ),
        _make_spec(
            "q-001",
            block="D",
            qtype="cross",
            source="both",
            metric="asset_growth",
            companies=[
                {"source": "sec", "company_id": "1513363", "name": "FIDUS INVESTMENT CORP"},
                {"source": "cvm", "company_id": "43.948.405/0001-69", "name": "LUPO S.A."},
            ],
        ),
    ]
    # Deliberately reversed order relative to specs, mixed case and extra spaces
    questions = [
        {
            "id": "q-001",
            "question": "Between fidus investment corp and lupo s.a., which had higher balance sheet growth in 2025?",
        },
        {
            "id": "q-002",
            "question": "Please pull 2025 total assets for cielo s.a. - instituição de pagamento (CNPJ 01.027.058/0001-91).",
        },
    ]
    rc, problems, out_path = _run_text(
        tmp_path,
        specs,
        questions,
        words_by_id={"q-001": "other_name", "q-002": "usual"},
    )
    assert rc == 0
    assert problems == []
    assert out_path.exists()
    assert out_path.read_bytes() == b""

    captured = capsys.readouterr()
    assert captured.out == "OK  checked 2: 0 problems\n"
    assert captured.err == ""
    for forbidden in ("CIELO", "cielo", "FIDUS", "fidus", "LUPO", "lupo", "balance sheet", "Please pull"):
        assert forbidden not in captured.out


def test_text_code_name_alone_and_nested_company_names(tmp_path: Path) -> None:
    spec_nested = _make_spec(
        "q-001",
        block="D",
        qtype="cross",
        source="both",
        metric="current_ratio",
        companies=[
            {"source": "sec", "company_id": "111", "name": "ACME CORP"},
            {"source": "sec", "company_id": "222", "name": "ACME CORP HOLDINGS"},
        ],
    )
    # Only the longer name appears -> shorter name is missing!
    rc1, probs1, _ = _run_text(
        tmp_path,
        [spec_nested],
        [{"id": "q-001", "question": "Check the 2025 current ratio for ACME CORP HOLDINGS and BETA INC."}],
    )
    assert rc1 == 1
    assert probs1 == [{"id": "q-001", "codes": ["name"]}]

    # Both names appear -> clean!
    sub = tmp_path / "sub_ok"
    sub.mkdir()
    rc2, probs2, _ = _run_text(
        sub,
        [spec_nested],
        [{"id": "q-001", "question": "Which of ACME CORP HOLDINGS or ACME CORP had a higher 2025 current ratio?"}],
    )
    assert rc2 == 0
    assert probs2 == []


def test_text_code_company_id_r_and_d_and_nested_numbers(tmp_path: Path) -> None:
    # Block R: missing company_id; "912345" and "123456" contain "12345" attached to a digit -> must NOT count
    spec_r = _make_spec(
        "q-r1",
        block="R",
        companies=[{"source": "sec", "company_id": "12345", "name": "ALPHA CORP"}],
    )
    rc, probs, _ = _run_text(
        tmp_path,
        [spec_r],
        [{"id": "q-r1", "question": "What were 2025 total assets for ALPHA CORP with reference 912345 and 123456?"}],
    )
    assert rc == 1
    assert probs == [{"id": "q-r1", "codes": ["company_id"]}]

    # Block R with two companies whose IDs are nested ("12345" inside "123456")
    sub_r2 = tmp_path / "r2"
    sub_r2.mkdir()
    spec_r2 = _make_spec(
        "q-r2",
        block="R",
        qtype="comparison",
        companies=[
            {"source": "sec", "company_id": "12345", "name": "ALPHA CORP"},
            {"source": "sec", "company_id": "123456", "name": "BETA CORP"},
        ],
    )
    rc_r2, probs_r2, _ = _run_text(
        sub_r2,
        [spec_r2],
        [{"id": "q-r2", "question": "Compare 2025 total assets of ALPHA CORP and BETA CORP (CIK 123456)."}],
    )
    assert rc_r2 == 1
    assert probs_r2 == [{"id": "q-r2", "codes": ["company_id"]}]

    # Block R with hyphenated nested IDs ("123" inside "123-45") and mixed case/spacing
    sub_r3 = tmp_path / "r3"
    sub_r3.mkdir()
    spec_r3 = _make_spec(
        "q-r3",
        block="R",
        qtype="comparison",
        companies=[
            {"source": "sec", "company_id": "123", "name": "ALPHA CORP"},
            {"source": "sec", "company_id": "123-45", "name": "BETA CORP"},
        ],
    )
    rc_r3, probs_r3, _ = _run_text(
        sub_r3,
        [spec_r3],
        [{"id": "q-r3", "question": "Compare 2025 total assets of ALPHA CORP and BETA CORP (CIK 123-45)."}],
    )
    assert rc_r3 == 1
    assert probs_r3 == [{"id": "q-r3", "codes": ["company_id"]}]

    # When both "123" and "123-45" appear, masking longer id first prevents corrupting "123-45"
    sub_r3_ok = tmp_path / "r3_ok"
    sub_r3_ok.mkdir()
    rc_r3_ok, probs_r3_ok, _ = _run_text(
        sub_r3_ok,
        [spec_r3],
        [{"id": "q-r3", "question": "Compare 2025 total assets of ALPHA CORP (CIK 123) and BETA CORP (CIK 123-45)."}],
    )
    assert rc_r3_ok == 0
    assert probs_r3_ok == []

    sub_r4 = tmp_path / "r4"
    sub_r4.mkdir()
    spec_r4 = _make_spec(
        "q-r4",
        block="R",
        companies=[{"source": "sec", "company_id": "AB  12", "name": "ALPHA CORP"}],
    )
    rc_r4, probs_r4, _ = _run_text(
        sub_r4,
        [spec_r4],
        [{"id": "q-r4", "question": "What were 2025 total assets of ALPHA CORP (ab 12)?"}],
    )
    assert rc_r4 == 0
    assert probs_r4 == []

    # Block D: company_id appears standalone -> fails
    sub_d1 = tmp_path / "d1"
    sub_d1.mkdir()
    spec_d = _make_spec(
        "q-d1",
        block="D",
        companies=[{"source": "sec", "company_id": "12345", "name": "ALPHA CORP"}],
    )
    rc_d1, probs_d1, _ = _run_text(
        sub_d1,
        [spec_d],
        [{"id": "q-d1", "question": "What were 2025 total assets for ALPHA CORP (12345)?"}],
    )
    assert rc_d1 == 1
    assert probs_d1 == [{"id": "q-d1", "codes": ["company_id"]}]

    # Block D: company_id only appears inside a longer number -> does NOT count -> passes!
    sub_d2 = tmp_path / "d2"
    sub_d2.mkdir()
    rc_d2, probs_d2, _ = _run_text(
        sub_d2,
        [spec_d],
        [{"id": "q-d1", "question": "What were 2025 total assets for ALPHA CORP under ticket 9123450?"}],
    )
    assert rc_d2 == 0
    assert probs_d2 == []

    # Block D: word "cik" or "cnpj" in MASK -> fails; inside company name -> passes; inside another word -> passes
    sub_d3 = tmp_path / "d3"
    sub_d3.mkdir()
    rc_d3, probs_d3, _ = _run_text(
        sub_d3,
        [spec_d],
        [{"id": "q-d1", "question": "Please give the CIK and 2025 total assets of ALPHA CORP."}],
    )
    assert rc_d3 == 1
    assert probs_d3 == [{"id": "q-d1", "codes": ["company_id"]}]

    sub_d4 = tmp_path / "d4"
    sub_d4.mkdir()
    rc_d4, probs_d4, _ = _run_text(
        sub_d4,
        [spec_d],
        [{"id": "q-d1", "question": "Please give the CNPJ and 2025 total assets of ALPHA CORP."}],
    )
    assert rc_d4 == 1
    assert probs_d4 == [{"id": "q-d1", "codes": ["company_id"]}]

    sub_d5 = tmp_path / "d5"
    sub_d5.mkdir()
    spec_d_cik_name = _make_spec(
        "q-d5",
        block="D",
        companies=[{"source": "sec", "company_id": "99999", "name": "CIK CAPITAL CORP"}],
    )
    rc_d5, probs_d5, _ = _run_text(
        sub_d5,
        [spec_d_cik_name],
        [{"id": "q-d5", "question": "Share the specific 2025 total assets figure for CIK CAPITAL CORP."}],
    )
    assert rc_d5 == 0
    assert probs_d5 == []


def test_text_code_year_alone_including_restated_and_masked_company_year(
    tmp_path: Path,
) -> None:
    # Missing year (only attached to digits 12025, or inside company name "2025 CAPITAL CORP")
    spec = _make_spec(
        "q-y1",
        block="D",
        date="2025-12-31",
        companies=[{"source": "sec", "company_id": "777", "name": "2025 CAPITAL CORP"}],
    )
    rc, probs, _ = _run_text(
        tmp_path,
        [spec],
        [{"id": "q-y1", "question": "What were total assets for 2025 CAPITAL CORP under code 120250?"}],
    )
    assert rc == 1
    assert probs == [{"id": "q-y1", "codes": ["year"]}]

    # Restated requires BOTH 2024 and 2025
    spec_rest = _make_spec(
        "q-r",
        block="D",
        qtype="restated",
        source="cvm",
        date="2024-12-31",
        companies=[{"source": "cvm", "company_id": "12.345.678/0001-90", "name": "ALPHA S.A."}],
    )
    for label, qtext, expected_rc in [
        ("only_2024", "How much did ALPHA S.A. change its 2024 total assets in the next filing?", 1),
        ("only_2025", "How much did ALPHA S.A. restate prior total assets in the 2025 filing?", 1),
        ("both", "How much did ALPHA S.A. change its 2024 total assets between the 2024 and 2025 filings?", 0),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        rc_i, probs_i, _ = _run_text(sub, [spec_rest], [{"id": "q-r", "question": qtext}])
        assert rc_i == expected_rc
        if expected_rc == 1:
            assert probs_i == [{"id": "q-r", "codes": ["year"]}]
        else:
            assert probs_i == []


@pytest.mark.parametrize(
    "date_iso,full_month,abbr_month,decoy",
    [
        ("2025-01-31", "January", "Jan", "janitor"),
        ("2025-02-28", "February", "Feb", "febrile"),
        ("2025-03-31", "March", "Mar", "margin"),
        ("2025-04-30", "April", "Apr", "apron"),
        ("2025-05-31", "May", "May", "maybe"),
        ("2025-06-30", "June", "Jun", "junior"),
        ("2025-07-31", "July", "Jul", "julep"),
        ("2025-08-31", "August", "Aug", "augment"),
        ("2025-09-30", "September", "Sep", "separate"),
        ("2025-10-31", "October", "Oct", "octagon"),
        ("2025-11-30", "November", "Nov", "novel"),
        ("2025-12-28", "December", "Dec", "decimal"),
    ],
)
def test_text_code_month_non_dec31_full_abbr_and_decoy(
    tmp_path: Path, date_iso: str, full_month: str, abbr_month: str, decoy: str
) -> None:
    spec = _make_spec("q-m", block="D", date=date_iso)

    # Decoy substring must NOT satisfy month
    sub_fail = tmp_path / "fail"
    sub_fail.mkdir()
    rc_f, probs_f, _ = _run_text(
        sub_fail,
        [spec],
        [{"id": "q-m", "question": f"Please inspect the {decoy} total assets of ALPHA CORP for 2025."}],
    )
    assert rc_f == 1
    assert probs_f == [{"id": "q-m", "codes": ["month"]}]

    # Full English month passes
    sub_full = tmp_path / "full"
    sub_full.mkdir()
    rc_full, probs_full, _ = _run_text(
        sub_full,
        [spec],
        [{"id": "q-m", "question": f"What were total assets of ALPHA CORP as of {full_month} 2025?"}],
    )
    assert rc_full == 0
    assert probs_full == []

    # 3-letter abbreviation passes
    sub_abbr = tmp_path / "abbr"
    sub_abbr.mkdir()
    rc_abbr, probs_abbr, _ = _run_text(
        sub_abbr,
        [spec],
        [{"id": "q-m", "question": f"What were total assets of ALPHA CORP as of {abbr_month}. 2025?"}],
    )
    assert rc_abbr == 0
    assert probs_abbr == []


@pytest.mark.parametrize("phrase", FORBIDDEN_PHRASES)
def test_text_code_phrase_detects_every_forbidden_phrase(
    tmp_path: Path, phrase: str
) -> None:
    spec = _make_spec("q-p", block="D")
    # Insert uppercase and extra spaces to confirm normalized matching
    styled_phrase = phrase.upper().replace(" ", "  ")
    rc, probs, _ = _run_text(
        tmp_path,
        [spec],
        [{"id": "q-p", "question": f"Check ALPHA CORP 2025 balance sheet total, {styled_phrase}, thanks."}],
        words_by_id={"q-p": "other_name"},
    )
    assert rc == 1
    expected_codes = ["phrase"]
    lower_phrase = phrase.lower()
    if "cik" in lower_phrase or "cnpj" in lower_phrase:
        expected_codes.append("company_id")
    if "filing" in lower_phrase or "annual statement" in lower_phrase:
        expected_codes.append("filing")
    assert probs == [{"id": "q-p", "codes": sorted(expected_codes)}]


def test_text_code_phrase_cik_cnpj_alone_in_block_r(tmp_path: Path) -> None:
    for idx, phrase in enumerate(("answer with the CIK", "answer with the CNPJ")):
        sub = tmp_path / f"p{idx}"
        sub.mkdir()
        spec = _make_spec(f"q-p{idx}", block="R")
        rc, probs, _ = _run_text(
            sub,
            [spec],
            [
                {
                    "id": f"q-p{idx}",
                    "question": f"Please report 2025 total assets of ALPHA CORP (12345); {phrase}.",
                }
            ],
        )
        assert rc == 1
        assert probs == [{"id": f"q-p{idx}", "codes": ["phrase"]}]


def test_text_code_iso_date_alone(tmp_path: Path) -> None:
    spec = _make_spec("q-iso", block="D")
    rc, probs, _ = _run_text(
        tmp_path,
        [spec],
        [{"id": "q-iso", "question": "Tell me ALPHA CORP total assets as of 2025-12-31 please."}],
    )
    assert rc == 1
    assert probs == [{"id": "q-iso", "codes": ["iso_date"]}]


def test_text_code_length_exact_boundaries_on_mask(tmp_path: Path) -> None:
    long_name = "VERY LONG COMPANY NAME " * 30 + "INC."
    spec = _make_spec(
        "q-len",
        block="D",
        companies=[{"source": "sec", "company_id": "12345", "name": long_name}],
    )

    def build_question_with_mask_len(target_len: int) -> str:
        # Base mask: "# total assets in 2025 " (23 chars) -> pad with 'a' to exact target_len
        prefix = f"{long_name} total assets in 2025 "
        base_mask_len = len("# total assets in 2025 ")
        assert target_len >= base_mask_len
        return prefix + ("a" * (target_len - base_mask_len))

    for mask_len, expect_fail in [(24, True), (25, False), (600, False), (601, True)]:
        sub = tmp_path / f"len_{mask_len}"
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [spec],
            [{"id": "q-len", "question": build_question_with_mask_len(mask_len)}],
        )
        if expect_fail:
            assert rc == 1
            assert probs == [{"id": "q-len", "codes": ["length"]}]
        else:
            assert rc == 0
            assert probs == []

    # Block R: company_id also shrinks to single "#" character in MASK length
    spec_r = _make_spec(
        "q-len-r",
        block="R",
        companies=[{"source": "sec", "company_id": "987654321", "name": "ALPHA CORP"}],
    )
    # Mask: "# (#) owned in 2025 aaaaa" -> len 25; with 1 char less -> 24
    sub_r25 = tmp_path / "len_r25"
    sub_r25.mkdir()
    rc_r25, probs_r25, _ = _run_text(
        sub_r25,
        [spec_r],
        [{"id": "q-len-r", "question": "ALPHA CORP (987654321) owned in 2025 aaaaa"}],
        words_by_id={"q-len-r": "described"},
    )
    assert rc_r25 == 0 and probs_r25 == []

    sub_r24 = tmp_path / "len_r24"
    sub_r24.mkdir()
    rc_r24, probs_r24, _ = _run_text(
        sub_r24,
        [spec_r],
        [{"id": "q-len-r", "question": "ALPHA CORP (987654321) owned in 2025 aaaa"}],
        words_by_id={"q-len-r": "described"},
    )
    assert rc_r24 == 1 and probs_r24 == [{"id": "q-len-r", "codes": ["length"]}]

    sub_r600 = tmp_path / "len_r600"
    sub_r600.mkdir()
    base_r = "ALPHA CORP (987654321) owned in 2025 "
    base_r_mask_len = len("# (#) owned in 2025 ")
    rc_r600, probs_r600, _ = _run_text(
        sub_r600,
        [spec_r],
        [{"id": "q-len-r", "question": base_r + ("a" * (600 - base_r_mask_len))}],
        words_by_id={"q-len-r": "described"},
    )
    assert rc_r600 == 0 and probs_r600 == []


def test_text_code_skeleton_alone(tmp_path: Path) -> None:
    specs = [
        _make_spec(
            "q-1",
            block="D",
            date="2025-12-31",
            companies=[{"source": "sec", "company_id": "111", "name": "ALPHA CORP"}],
        ),
        _make_spec(
            "q-2",
            block="D",
            date="2024-12-31",
            companies=[{"source": "sec", "company_id": "222", "name": "BETA INC"}],
        ),
        _make_spec(
            "q-3",
            block="D",
            date="2025-12-31",
            companies=[{"source": "sec", "company_id": "333", "name": "GAMMA LLC"}],
        ),
    ]
    # q-1 and q-2 have identical skeleton after masking names and replacing numbers with "0"
    questions = [
        {"id": "q-1", "question": "Look up total assets of ALPHA CORP at 31 December 2025."},
        {"id": "q-2", "question": "Look up total assets of BETA INC at 5 December 2024."},
        {"id": "q-3", "question": "Could you check the 2025 balance sheet total for GAMMA LLC today?"},
    ]
    rc, probs, _ = _run_text(tmp_path, specs, questions, words_by_id={"q-3": "other_name"})
    assert rc == 1
    assert probs == [
        {"id": "q-1", "codes": ["skeleton"]},
        {"id": "q-2", "codes": ["skeleton"]},
    ]


def test_text_code_start_exact_boundaries_small_89_and_90(tmp_path: Path) -> None:
    def run_start_case(total: int, shared_count: int, label: str) -> tuple[int, list[dict[str, Any]]]:
        sub = tmp_path / label
        sub.mkdir()
        specs = [
            _make_spec(
                f"q-{i:03d}",
                block="D",
                companies=[{"source": "sec", "company_id": str(1000 + i), "name": f"CO {i} INC"}],
            )
            for i in range(total)
        ]
        questions = []
        for i in range(total):
            tag = f"{chr(97 + (i // 26))}{chr(97 + (i % 26))}"
            if i < shared_count:
                # Same first 5 words on skeleton ("please pull the 0 balance"), distinct non-digit tail
                qtext = f"Please pull the 2025 balance sheet total tag-{tag} for CO {i} INC."
            else:
                qtext = f"Opening-{tag} distinct wording checks 2025 total assets for CO {i} INC."
            questions.append({"id": f"q-{i:03d}", "question": qtext})
        words_map = {
            f"q-{i:03d}": "other_name" if i < shared_count else "usual"
            for i in range(total)
        }
        rc, probs, _ = _run_text(sub, specs, questions, words_by_id=words_map)
        return rc, probs

    # Small file (5 questions): max(2, 5 // 30) = 2 -> 2 passes, 3 fails
    rc_ok5, probs_ok5 = run_start_case(5, 2, "n5_ok")
    assert rc_ok5 == 0 and probs_ok5 == []
    rc_bad5, probs_bad5 = run_start_case(5, 3, "n5_bad")
    assert rc_bad5 == 1
    assert probs_bad5 == [
        {"id": "q-000", "codes": ["start"]},
        {"id": "q-001", "codes": ["start"]},
        {"id": "q-002", "codes": ["start"]},
    ]

    # 89 questions: max(2, 89 // 30) = 2 -> 2 passes, 3 fails
    rc_ok89, probs_ok89 = run_start_case(89, 2, "n89_ok")
    assert rc_ok89 == 0 and probs_ok89 == []
    rc_bad89, probs_bad89 = run_start_case(89, 3, "n89_bad")
    assert rc_bad89 == 1
    assert len(probs_bad89) == 3
    assert all(p["codes"] == ["start"] for p in probs_bad89)

    # 90 questions: max(2, 90 // 30) = 3 -> 3 passes, 4 fails
    rc_ok90, probs_ok90 = run_start_case(90, 3, "n90_ok")
    assert rc_ok90 == 0 and probs_ok90 == []
    rc_bad90, probs_bad90 = run_start_case(90, 4, "n90_bad")
    assert rc_bad90 == 1
    assert len(probs_bad90) == 4
    assert all(p["codes"] == ["start"] for p in probs_bad90)

    # Exact 5-word boundary: 4 shared words pass, 5 shared words (differing at word 6) fail
    sub_4w = tmp_path / "words4"
    sub_4w.mkdir()
    specs_4w = [_make_spec(f"w4-{i}", block="D", companies=[{"source": "sec", "company_id": str(i + 1), "name": f"CO {i}"}]) for i in range(3)]
    qs_4w = [
        {"id": "w4-0", "question": "One two three four alpha total assets 2025 for CO 0."},
        {"id": "w4-1", "question": "One two three four beta total assets 2025 for CO 1."},
        {"id": "w4-2", "question": "One two three four gamma total assets 2025 for CO 2."},
    ]
    rc_4w, probs_4w, _ = _run_text(sub_4w, specs_4w, qs_4w)
    assert rc_4w == 0 and probs_4w == []

    sub_5w = tmp_path / "words5"
    sub_5w.mkdir()
    qs_5w = [
        {"id": "w4-0", "question": "One two three four five alpha total assets 2025 for CO 0."},
        {"id": "w4-1", "question": "One two three four five beta total assets 2025 for CO 1."},
        {"id": "w4-2", "question": "One two three four five gamma total assets 2025 for CO 2."},
    ]
    rc_5w, probs_5w, _ = _run_text(sub_5w, specs_4w, qs_5w)
    assert rc_5w == 1
    assert probs_5w == [
        {"id": "w4-0", "codes": ["start"]},
        {"id": "w4-1", "codes": ["start"]},
        {"id": "w4-2", "codes": ["start"]},
    ]


def test_text_combined_codes_sorted_alphabetically_and_ids_sorted_and_screen_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    specs = [
        _make_spec("q-b", block="D", date="2025-06-30", companies=[{"source": "sec", "company_id": "12345", "name": "SECRET BETA CORP"}]),
        _make_spec("q-a", block="R", date="2025-06-30", companies=[{"source": "sec", "company_id": "99999", "name": "SECRET ALPHA CORP"}]),
    ]
    # q-a: short (<25), missing name, missing company_id, missing year, missing month, forbidden phrase "defined as", missing other_name
    # q-b: has company_id in D, iso_date, missing month, missing name, missing other_name
    questions = [
        {"id": "q-b", "question": "Check 12345 assets on 2025-06-30 please."},
        {"id": "q-a", "question": "Defined as short."},
    ]
    rc, probs, _ = _run_text(
        tmp_path,
        specs,
        questions,
        words_by_id={"q-a": "other_name", "q-b": "other_name"},
    )
    assert rc == 1
    assert probs == [
        {"id": "q-a", "codes": ["company_id", "length", "month", "name", "phrase", "words", "year"]},
        {"id": "q-b", "codes": ["company_id", "iso_date", "month", "name", "words"]},
    ]
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == (
        "PROBLEMS  2/2\n"
        "  q-a: company_id, length, month, name, phrase, words, year\n"
        "  q-b: company_id, iso_date, month, name, words\n"
    )
    for forbidden in ("SECRET", "Defined as", "Check 12345", "assets"):
        assert forbidden not in captured.out

    # Ensure non-ASCII ids are preserved unescaped (ensure_ascii=False)
    sub_u = tmp_path / "unicode_id"
    sub_u.mkdir()
    rc_u, probs_u, out_u = _run_text(
        sub_u,
        [_make_spec("q-açúcar-1", block="D")],
        [{"id": "q-açúcar-1", "question": "Short bad."}],
        words_by_id={"q-açúcar-1": "other_name"},
    )
    assert rc_u == 1
    assert probs_u[0]["id"] == "q-açúcar-1"
    raw_u = out_u.read_text(encoding="utf-8")
    assert "q-açúcar-1" in raw_u
    assert "\\u00e7" not in raw_u


# ================================================================== READING MODE


def test_reading_clean_all_types_and_company_normalization(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    specs = [
        _make_spec("r-01", qtype="direct", metric="total_assets_prev", date="2024-12-31"),
        _make_spec("r-02", qtype="calculation", metric="current_ratio"),
        _make_spec("r-03", qtype="no_answer", metric="current_ratio"),
        _make_spec(
            "r-04",
            qtype="comparison",
            metric="net_income",
            companies=[
                {"source": "sec", "company_id": "1", "name": "ALPHA  CORP"},
                {"source": "sec", "company_id": "2", "name": "BETA  S.A."},
            ],
        ),
        _make_spec(
            "r-05",
            block="D",
            qtype="cross",
            source="both",
            metric="asset_growth",
            companies=[
                {"source": "sec", "company_id": "1", "name": "ALPHA CORP"},
                {"source": "cvm", "company_id": "2", "name": "CAFÉ S.A."},
            ],
        ),
        _make_spec("r-06", block="D", qtype="two_step", metric="current_ratio", first_metric="total_assets"),
        _make_spec("r-07", block="D", qtype="trap", metric="current_ratio", first_metric="equity"),
        _make_spec("r-08", block="D", qtype="count", metric="net_income", condition="negative"),
        _make_spec("r-09", block="D", qtype="restated", source="cvm", metric="revenue", date="2024-12-31"),
    ]
    readings = [
        _make_reading("r-09", asks="change_between_filings", metric="revenue", date="2024-12-31"),
        _make_reading("r-08", asks="how_many", metric="net_income", condition="negative"),
        _make_reading("r-07", asks="highest_then_value", metric="current_ratio", first_metric="equity"),
        _make_reading("r-06", asks="highest_then_value", metric="current_ratio", first_metric="total_assets"),
        _make_reading("r-05", asks="highest", metric="asset_growth", companies=["café s.a.", "alpha   corp"]),
        _make_reading("r-04", asks="highest", metric="net_income", companies=["beta s.a.", "ALPHA CORP"]),
        _make_reading("r-03", asks="value", metric="current_ratio"),
        _make_reading("r-02", asks="value", metric="current_ratio"),
        _make_reading("r-01", asks="value", metric="total_assets", date="2024-12-31"),
    ]
    rc, probs, out_path = _run_reading(tmp_path, specs, readings)
    assert rc == 0
    assert probs == []
    assert out_path.read_bytes() == b""
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "ALPHA" not in captured.out
    assert "CAFÉ" not in captured.out


@pytest.mark.parametrize(
    "spec_kw,reading_kw,expected_code",
    [
        ({}, {"asks": "lowest"}, "asks"),
        ({}, {"metric": "cash"}, "metric"),
        ({"qtype": "direct", "metric": "total_assets_prev"}, {"metric": "equity"}, "metric"),
        ({"block": "D", "qtype": "two_step", "metric": "current_ratio", "first_metric": "total_assets"}, {"asks": "highest_then_value", "metric": "current_ratio", "first_metric": "net_income"}, "first_metric"),
        ({"block": "D", "qtype": "two_step", "metric": "current_ratio", "first_metric": "total_assets"}, {"asks": "highest_then_value", "metric": "current_ratio", "first_metric": None}, "first_metric"),
        ({"block": "D", "qtype": "count", "metric": "net_income", "condition": "negative"}, {"asks": "how_many", "metric": "net_income", "condition": "positive"}, "condition"),
        ({"block": "D", "qtype": "count", "metric": "net_income", "condition": "negative"}, {"asks": "how_many", "metric": "net_income", "condition": None}, "condition"),
        ({}, {"date": "2024-12-31"}, "date"),
        ({}, {"date": None}, "date"),
        ({}, {"companies": ["OTHER CORP"]}, "companies"),
        ({}, {"companies": ["ALPHA CORP", "ALPHA CORP"]}, "companies"),
        ({}, {"companies": []}, "companies"),
        ({}, {"doubt": "The question is ambiguous."}, "doubt"),
    ],
)
def test_reading_each_code_alone(
    tmp_path: Path,
    spec_kw: dict[str, Any],
    reading_kw: dict[str, Any],
    expected_code: str,
) -> None:
    spec = _make_spec("q-1", **spec_kw)
    reading = _make_reading("q-1", **reading_kw)
    rc, probs, _ = _run_reading(tmp_path, [spec], [reading])
    assert rc == 1
    assert probs == [{"id": "q-1", "codes": [expected_code]}]


def test_reading_combined_codes_and_all_valid_reader_enums(tmp_path: Path) -> None:
    # Verify every allowed asks and metric in v2_reader.md is accepted (not exit code 2)
    specs = [_make_spec(f"m-{i:02d}") for i in range(len(ALL_READER_METRICS))]
    readings = [
        _make_reading(
            f"m-{i:02d}",
            asks=ALL_READER_ASKS[i % len(ALL_READER_ASKS)],
            metric=metric,
            first_metric=metric if i % 2 == 0 else None,
        )
        for i, metric in enumerate(ALL_READER_METRICS)
    ]
    rc, probs, _ = _run_reading(tmp_path, specs, readings)
    assert rc == 1
    assert len(probs) >= len(ALL_READER_METRICS) - 1
    assert [p["id"] for p in probs] == sorted(p["id"] for p in probs)

    # All 7 reading codes combined on one item, plus reverse input order -> sorted by id
    sub = tmp_path / "all7"
    sub.mkdir()
    spec_z = _make_spec("q-z", block="D", qtype="direct", metric="total_assets")
    spec_all = _make_spec(
        "q-a",
        block="D",
        qtype="count",
        metric="net_income",
        condition="negative",
    )
    reading_z = _make_reading("q-z", doubt="Check me.")
    reading_all = _make_reading(
        "q-a",
        asks="total",
        metric="gross_profit",
        first_metric="quick_ratio",
        condition="positive",
        date="2023-12-31",
        companies=["WRONG CO"],
        doubt="Unclear period.",
    )
    rc_all, probs_all, _ = _run_reading(sub, [spec_z, spec_all], [reading_z, reading_all])
    assert rc_all == 1
    assert probs_all == [
        {
            "id": "q-a",
            "codes": [
                "asks",
                "companies",
                "condition",
                "date",
                "doubt",
                "first_metric",
                "metric",
            ],
        },
        {"id": "q-z", "codes": ["doubt"]},
    ]


# ================================================================== BAD INPUTS (EXIT CODE 2)


@pytest.mark.parametrize(
    "raw_questions",
    [
        "",
        "not json\n",
        "[]\n",
        json.dumps({"id": "q-001"}) + "\n",
        json.dumps({"id": "q-001", "question": "Hello 2025", "extra": 1}) + "\n",
        json.dumps({"id": "q-001", "question": ""}) + "\n",
        json.dumps({"id": "q-001", "question": "   "}) + "\n",
        json.dumps({"id": "q-001", "question": 123}) + "\n",
        json.dumps({"id": "", "question": "Hello 2025"}) + "\n",
        json.dumps({"id": "   ", "question": "Hello 2025"}) + "\n",
        json.dumps({"id": 123, "question": "Hello 2025"}) + "\n",
        json.dumps({"id": "q-other", "question": "Hello 2025"}) + "\n",
        json.dumps({"id": "q-001", "question": "Hello 2025"})
        + "\n"
        + json.dumps({"id": "q-001", "question": "Duplicate 2025"})
        + "\n",
        json.dumps({"id": "q-001", "question": "Hello 2025"})
        + "\n"
        + json.dumps({"id": "q-extra", "question": "Extra 2025"})
        + "\n",
    ],
)
def test_text_bad_questions_exit_2_and_no_out(
    tmp_path: Path, raw_questions: str, capsys: pytest.CaptureFixture[str]
) -> None:
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", [_make_spec("q-001")])
    b_path = _write_jsonl(tmp_path / "briefs.jsonl", [_make_brief("q-001")])
    q_path = tmp_path / "questions.jsonl"
    q_path.write_text(raw_questions, encoding="utf-8", newline="\n")
    out_path = tmp_path / "out.jsonl"

    rc = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_path),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_path),
        ]
    )
    assert rc == 2
    assert not out_path.exists()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "ALPHA CORP" not in captured.err
    assert "Hello 2025" not in captured.err


def test_text_missing_id_exit_2_and_no_out(tmp_path: Path) -> None:
    specs = [_make_spec("q-001"), _make_spec("q-002")]
    questions = [{"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"}]
    rc, _, out_path = _run_text(tmp_path, specs, questions)
    assert rc == 2
    assert not out_path.exists()


@pytest.mark.parametrize(
    "raw_readings",
    [
        "",
        "{invalid\n",
        "123\n",
        json.dumps({"id": "q-001", "asks": "value"}) + "\n",
        json.dumps({**_make_reading("q-001"), "extra": True}) + "\n",
        json.dumps(_make_reading("q-001", asks="not_in_list")) + "\n",
        json.dumps(_make_reading("q-001", asks=[])) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", asks=None)) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", metric="total_assets_prev")) + "\n",
        json.dumps(_make_reading("q-001", metric="bad_metric")) + "\n",
        json.dumps(_make_reading("q-001", metric=[])) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", first_metric="bad_first")) + "\n",
        json.dumps(_make_reading("q-001", first_metric=[])) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", first_metric=123)) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", condition="zero")) + "\n",
        json.dumps(_make_reading("q-001", condition=[])) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", condition="")) + "\n",
        json.dumps(_make_reading("q-001", date="")) + "\n",
        json.dumps(_make_reading("q-001", date="   ")) + "\n",
        json.dumps(_make_reading("q-001", date=2025)) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", companies="ALPHA")) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", companies="ALPHA CORP")) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("q-001", companies=[""])) + "\n",
        json.dumps(_make_reading("q-001", companies=["   "])) + "\n",
        json.dumps(_make_reading("q-001", companies=[123])) + "\n",  # type: ignore[list-item]
        json.dumps(_make_reading("q-001", doubt="")) + "\n",
        json.dumps(_make_reading("q-001", doubt="   ")) + "\n",
        json.dumps(_make_reading("q-001", doubt=True)) + "\n",  # type: ignore[arg-type]
        json.dumps(_make_reading("")) + "\n",
        json.dumps(_make_reading("   ")) + "\n",
        json.dumps({**_make_reading("q-001"), "id": 123}) + "\n",
        json.dumps(_make_reading("q-other")) + "\n",
        json.dumps(_make_reading("q-001")) + "\n" + json.dumps(_make_reading("q-001")) + "\n",
    ],
)
def test_reading_bad_inputs_exit_2_and_no_out(
    tmp_path: Path, raw_readings: str, capsys: pytest.CaptureFixture[str]
) -> None:
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", [_make_spec("q-001")])
    r_path = tmp_path / "readings.jsonl"
    r_path.write_text(raw_readings, encoding="utf-8", newline="\n")
    out_path = tmp_path / "out.jsonl"

    rc = check_questions_v2.main(
        ["reading", "--specs", str(specs_path), "--readings", str(r_path), "--out", str(out_path)]
    )
    assert rc == 2
    assert not out_path.exists()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "ALPHA CORP" not in captured.err


@pytest.mark.parametrize(
    "raw_specs",
    [
        "",
        "not json\n",
        "[]\n",
        json.dumps({"id": "q-001"}) + "\n",
        json.dumps({**_make_spec(), "extra": 1}) + "\n",
        json.dumps(_make_spec(qid="")) + "\n",
        json.dumps(_make_spec(qid="   ")) + "\n",
        json.dumps({**_make_spec(), "id": 123}) + "\n",
        json.dumps(_make_spec("q-001")) + "\n" + json.dumps(_make_spec("q-001")) + "\n",
        json.dumps(_make_spec(block="Z")) + "\n",
        json.dumps(_make_spec(qtype="bad_type")) + "\n",
        json.dumps({**_make_spec(), "type": []}) + "\n",
        json.dumps({**_make_spec(), "source": 123}) + "\n",
        json.dumps({**_make_spec(), "metric": 123}) + "\n",
        json.dumps({**_make_spec(), "first_metric": 123}) + "\n",
        json.dumps({**_make_spec(), "condition": 123}) + "\n",
        json.dumps(_make_spec(date="2025-13-01")) + "\n",
        json.dumps(_make_spec(date="20251231")) + "\n",
        json.dumps({**_make_spec(), "date": 20251231}) + "\n",
        json.dumps(_make_spec(companies=[])) + "\n",
        json.dumps({**_make_spec(), "companies": "not-list"}) + "\n",
        json.dumps({**_make_spec(), "companies": 123}) + "\n",
        json.dumps({**_make_spec(), "companies": ["not-dict"]}) + "\n",
        json.dumps({**_make_spec(), "companies": [["source", "company_id", "name"]]}) + "\n",
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": "1"}])) + "\n",
        json.dumps(_make_spec(companies=[{"source": "bad", "company_id": "1", "name": "CO"}])) + "\n",
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": "", "name": "CO"}])) + "\n",
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": "   ", "name": "CO"}])) + "\n",
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": 123, "name": "CO"}])) + "\n",  # type: ignore[list-item]
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": "1", "name": ""}])) + "\n",
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": "1", "name": "   "}])) + "\n",
        json.dumps(_make_spec(companies=[{"source": "sec", "company_id": "1", "name": 123}])) + "\n",  # type: ignore[list-item]
    ],
)
def test_bad_specs_all_cases_exit_2_and_no_out(tmp_path: Path, raw_specs: str) -> None:
    specs_path = tmp_path / "specs.jsonl"
    specs_path.write_text(raw_specs, encoding="utf-8", newline="\n")
    q_path = _write_jsonl(
        tmp_path / "questions.jsonl",
        [{"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"}],
    )
    b_path = _write_jsonl(tmp_path / "briefs.jsonl", [_make_brief("q-001")])
    out_path = tmp_path / "out.jsonl"
    rc = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_path),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_path),
        ]
    )
    assert rc == 2
    assert not out_path.exists()


def test_bad_specs_existing_out_dataclasses_cli_and_failed_write_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Existing --out stops with CheckInputError / exit code 2 without modifying file
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", [_make_spec("q-001")])
    q_path = _write_jsonl(
        tmp_path / "questions.jsonl",
        [{"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"}],
    )
    b_path = _write_jsonl(tmp_path / "briefs.jsonl", [_make_brief("q-001")])
    r_path = _write_jsonl(tmp_path / "readings.jsonl", [_make_reading("q-001")])
    existing_out = tmp_path / "existing.jsonl"
    existing_out.write_text("KEEP ME\n", encoding="utf-8", newline="\n")
    with pytest.raises(check_questions_v2.CheckInputError, match="already exists"):
        check_questions_v2.run_text(tmp_path / "missing.jsonl", q_path, b_path, existing_out)
    with pytest.raises(check_questions_v2.CheckInputError, match="already exists"):
        check_questions_v2.run_reading(tmp_path / "missing.jsonl", r_path, existing_out)
    rc = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_path),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(existing_out),
        ]
    )
    assert rc == 2
    assert existing_out.read_text(encoding="utf-8") == "KEEP ME\n"

    # Non-UTF-8 and directory inputs raise CheckInputError
    bad_utf8 = tmp_path / "bad_utf8.jsonl"
    bad_utf8.write_bytes(b"\xff\xfe")
    with pytest.raises(check_questions_v2.CheckInputError, match="UTF-8"):
        check_questions_v2.load_specs(bad_utf8)
    with pytest.raises(check_questions_v2.CheckInputError, match="missing specs"):
        check_questions_v2.load_specs(tmp_path)

    # Empty files and invalid spec ids raise CheckInputError directly inside load_specs
    empty_file = tmp_path / "empty.jsonl"
    empty_file.write_text("", encoding="utf-8")
    with pytest.raises(check_questions_v2.CheckInputError, match="empty"):
        check_questions_v2.load_specs(empty_file)
    for bad_id in ("", "   ", 123):
        bad_id_path = tmp_path / f"spec_id_{type(bad_id).__name__}_{len(str(bad_id))}.jsonl"
        bad_id_path.write_text(json.dumps({**_make_spec(), "id": bad_id}) + "\n", encoding="utf-8")
        with pytest.raises(check_questions_v2.CheckInputError, match="invalid id"):
            check_questions_v2.load_specs(bad_id_path)

    # Empty id / spaces id in load_questions and load_readings caught before id-set check
    q_empty_id = _write_jsonl(tmp_path / "q_empty.jsonl", [{"id": "   ", "question": "Hello 2025"}])
    with pytest.raises(check_questions_v2.CheckInputError, match="invalid id"):
        check_questions_v2.load_questions(q_empty_id, {"   "})
    r_empty_id = _write_jsonl(tmp_path / "r_empty.jsonl", [_make_reading("   ")])
    with pytest.raises(check_questions_v2.CheckInputError, match="invalid id"):
        check_questions_v2.load_readings(r_empty_id, {"   "})

    # Dataclasses are immutable (frozen=True)
    loaded_specs = check_questions_v2.load_specs(specs_path)
    loaded_readings = check_questions_v2.load_readings(r_path, {"q-001"})
    with pytest.raises(FrozenInstanceError):
        loaded_specs["q-001"].block = "D"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        loaded_specs["q-001"].companies[0].name = "X"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        loaded_readings["q-001"].asks = "other"  # type: ignore[misc]

    # Missing file -> exit code 2, no out
    out_bad = tmp_path / "out_bad.jsonl"
    rc_miss = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(tmp_path / "missing.jsonl"),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_bad),
        ]
    )
    assert rc_miss == 2
    assert not out_bad.exists()

    # Writing to a multi-level new directory (parents=True) and again to existing dir (exist_ok=True)
    nested_dir = tmp_path / "nested_ok" / "deep"
    assert (
        check_questions_v2.main(
            [
                "text",
                "--specs",
                str(specs_path),
                "--questions",
                str(q_path),
                "--briefs",
                str(b_path),
                "--out",
                str(nested_dir / "a.jsonl"),
            ]
        )
        == 0
    )
    assert (
        check_questions_v2.main(
            [
                "text",
                "--specs",
                str(specs_path),
                "--questions",
                str(q_path),
                "--briefs",
                str(b_path),
                "--out",
                str(nested_dir / "b.jsonl"),
            ]
        )
        == 0
    )

    # CLI required arguments (and reading does NOT accept --briefs)
    for bad_argv in (
        [],
        ["text", "--questions", str(q_path), "--briefs", str(b_path), "--out", str(out_bad)],
        ["text", "--specs", str(specs_path), "--briefs", str(b_path), "--out", str(out_bad)],
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(out_bad)],
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--briefs", str(b_path)],
        ["reading", "--readings", str(r_path), "--out", str(out_bad)],
        ["reading", "--specs", str(specs_path), "--out", str(out_bad)],
        ["reading", "--specs", str(specs_path), "--readings", str(r_path)],
        [
            "reading",
            "--specs",
            str(specs_path),
            "--readings",
            str(r_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_bad),
        ],
    ):
        with pytest.raises(SystemExit) as exc_cli:
            check_questions_v2.main(bad_argv)
        assert exc_cli.value.code == 2

    # Subprocess entry point test
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "check_questions_v2.py"),
            "text",
            "--specs",
            str(tmp_path / "missing.jsonl"),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_bad),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 2
    assert "FAIL" in proc.stderr

    # Failed write (rename raises OSError) -> exit code 2, no out and no temp files
    out_dir = tmp_path / "fail_dir"
    out_fail = out_dir / "out.jsonl"

    def boom_rename(self: Path, target: Path) -> Path:
        raise OSError("rename failed")

    monkeypatch.setattr(Path, "rename", boom_rename)
    rc_fail = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_path),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_fail),
        ]
    )
    assert rc_fail == 2
    assert not out_fail.exists()
    assert list(out_dir.iterdir()) == []
    assert "FAIL" in capsys.readouterr().err

    # Failed temp file creation before tmp_path is set
    monkeypatch.undo()
    def boom_ntf(*args: Any, **kwargs: Any) -> Any:
        raise OSError("cannot open temp")
    monkeypatch.setattr(check_questions_v2.tempfile, "NamedTemporaryFile", boom_ntf)
    with pytest.raises(OSError, match="cannot open temp"):
        check_questions_v2.run_text(specs_path, q_path, b_path, tmp_path / "fail_ntf" / "out.jsonl")

    # Failed cleanup adds note
    monkeypatch.undo()
    real_unlink = Path.unlink
    monkeypatch.setattr(Path, "rename", boom_rename)
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(OSError("unlink boom")))
    out_note = tmp_path / "fail_note" / "out.jsonl"
    with pytest.raises(OSError, match="rename failed") as exc_note:
        check_questions_v2.run_text(specs_path, q_path, b_path, out_note)
    assert any("cleanup failed" in note for note in getattr(exc_note.value, "__notes__", []))
    monkeypatch.setattr(Path, "unlink", real_unlink)
    for leftover in out_note.parent.iterdir():
        leftover.unlink()


def test_duplicate_json_keys_in_specs_questions_readings_and_nested_companies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    valid_spec = json.dumps(_make_spec("q-001"), ensure_ascii=False)
    valid_q = json.dumps(
        {"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"},
        ensure_ascii=False,
    )
    valid_r = json.dumps(_make_reading("q-001"), ensure_ascii=False)
    b_ok = _write_jsonl(tmp_path / "briefs_ok.jsonl", [_make_brief("q-001")])

    # 1a. Duplicate key in reading ("doubt": "two readings", ..., "doubt": null)
    specs_p = tmp_path / "f0.jsonl"
    specs_p.write_text(valid_spec + "\n", encoding="utf-8", newline="\n")
    r_dup = tmp_path / "f1.jsonl"
    r_dup.write_text(
        '{"id": "q-001", "asks": "value", "metric": "total_assets", "first_metric": null, '
        '"condition": null, "date": "2025-12-31", "companies": ["ALPHA CORP"], '
        '"doubt": "two readings", "doubt": null}\n',
        encoding="utf-8",
        newline="\n",
    )
    out1 = tmp_path / "out1.jsonl"
    rc1 = check_questions_v2.main(
        ["reading", "--specs", str(specs_p), "--readings", str(r_dup), "--out", str(out1)]
    )
    assert rc1 == 2
    assert not out1.exists()
    err1 = capsys.readouterr().err
    assert "FAIL" in err1 and str(r_dup) in err1 and "1" in err1
    for secret in ("doubt", "two readings", "ALPHA CORP"):
        assert secret not in err1

    # 1b. Duplicate "question" key in questions
    q_dup = tmp_path / "f2.jsonl"
    q_dup.write_text(
        '{"id": "q-001", "question": "FIRST SECRET QUESTION", '
        '"question": "What were 2025 total assets for ALPHA CORP (12345)?"}\n',
        encoding="utf-8",
        newline="\n",
    )
    out2 = tmp_path / "out2.jsonl"
    rc2 = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_p),
            "--questions",
            str(q_dup),
            "--briefs",
            str(b_ok),
            "--out",
            str(out2),
        ]
    )
    assert rc2 == 2
    assert not out2.exists()
    err2 = capsys.readouterr().err
    assert "FAIL" in err2 and str(q_dup) in err2 and "1" in err2
    for secret in ("question", "FIRST SECRET QUESTION", "ALPHA CORP"):
        assert secret not in err2

    # 1c. Duplicate "metric" key in specs, and duplicate "name" inside companies
    q_ok = tmp_path / "f_qok.jsonl"
    q_ok.write_text(valid_q + "\n", encoding="utf-8", newline="\n")
    for label, raw_spec, secrets in [
        (
            "f3",
            '{"id": "q-001", "block": "R", "type": "direct", "source": "sec", '
            '"metric": "cash", "metric": "total_assets", "first_metric": null, '
            '"condition": null, "date": "2025-12-31", '
            '"companies": [{"source": "sec", "company_id": "12345", "name": "ALPHA CORP"}]}\n',
            ("metric", "cash", "total_assets"),
        ),
        (
            "f4",
            '{"id": "q-001", "block": "R", "type": "direct", "source": "sec", '
            '"metric": "total_assets", "first_metric": null, "condition": null, "date": "2025-12-31", '
            '"companies": [{"source": "sec", "company_id": "12345", "name": "HIDDEN ONE", "name": "ALPHA CORP"}]}\n',
            ("name", "HIDDEN ONE", "ALPHA CORP"),
        ),
    ]:
        sp = tmp_path / f"{label}.jsonl"
        sp.write_text(raw_spec, encoding="utf-8", newline="\n")
        out_i = tmp_path / f"{label}_out.jsonl"
        rc_i = check_questions_v2.main(
            [
                "text",
                "--specs",
                str(sp),
                "--questions",
                str(q_ok),
                "--briefs",
                str(b_ok),
                "--out",
                str(out_i),
            ]
        )
        assert rc_i == 2
        assert not out_i.exists()
        err_i = capsys.readouterr().err
        assert "FAIL" in err_i and str(sp) in err_i and "1" in err_i
        for secret in secrets:
            assert secret not in err_i

    # 2. Huge integer (5,000 digits -> ValueError) and 200,000 open brackets (-> RecursionError)
    r_ok = tmp_path / "readings_ok.jsonl"
    r_ok.write_text(valid_r + "\n", encoding="utf-8", newline="\n")
    for label, bad_line in [
        ("huge_int", '{"id": "q-002", "val": ' + ("9" * 5000) + "}"),
        ("deep_brackets", "[" * 200_000),
    ]:
        q_bad = tmp_path / f"q_{label}.jsonl"
        q_bad.write_text(valid_q + "\n" + bad_line + "\n", encoding="utf-8", newline="\n")
        out_b = tmp_path / f"out_{label}.jsonl"
        rc_b = check_questions_v2.main(
            [
                "text",
                "--specs",
                str(specs_p),
                "--questions",
                str(q_bad),
                "--briefs",
                str(b_ok),
                "--out",
                str(out_b),
            ]
        )
        assert rc_b == 2
        assert not out_b.exists()
        err_b = capsys.readouterr().err
        assert "FAIL" in err_b and str(q_bad) in err_b and "2" in err_b

    # 5. Duplicate id must NOT leak the id text to stderr (specs, questions, readings, briefs)
    secret_id = "SECRET-DUP-ID-TEXT"
    sp_dup_id = _write_jsonl(tmp_path / "sp_dup_id.jsonl", [_make_spec(secret_id), _make_spec(secret_id)])
    rc_sd = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(sp_dup_id),
            "--questions",
            str(q_ok),
            "--briefs",
            str(b_ok),
            "--out",
            str(tmp_path / "o_sd.jsonl"),
        ]
    )
    assert rc_sd == 2
    err_sd = capsys.readouterr().err
    assert "FAIL" in err_sd and str(sp_dup_id) in err_sd and "2" in err_sd and secret_id not in err_sd

    sp_sec = _write_jsonl(tmp_path / "sp_sec.jsonl", [_make_spec(secret_id)])
    b_sec = _write_jsonl(tmp_path / "b_sec.jsonl", [_make_brief(secret_id)])
    q_dup_id = _write_jsonl(
        tmp_path / "q_dup_id.jsonl",
        [
            {"id": secret_id, "question": "What were 2025 total assets for ALPHA CORP (12345)?"},
            {"id": secret_id, "question": "Another 2025 total assets for ALPHA CORP (12345)?"},
        ],
    )
    rc_qd = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(sp_sec),
            "--questions",
            str(q_dup_id),
            "--briefs",
            str(b_sec),
            "--out",
            str(tmp_path / "o_qd.jsonl"),
        ]
    )
    assert rc_qd == 2
    err_qd = capsys.readouterr().err
    assert "FAIL" in err_qd and str(q_dup_id) in err_qd and "2" in err_qd and secret_id not in err_qd

    q_sec = _write_jsonl(
        tmp_path / "q_sec.jsonl",
        [{"id": secret_id, "question": "What were 2025 total assets for ALPHA CORP (12345)?"}],
    )
    b_dup_id = _write_jsonl(tmp_path / "b_dup_id.jsonl", [_make_brief(secret_id), _make_brief(secret_id)])
    rc_bd = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(sp_sec),
            "--questions",
            str(q_sec),
            "--briefs",
            str(b_dup_id),
            "--out",
            str(tmp_path / "o_bd.jsonl"),
        ]
    )
    assert rc_bd == 2
    err_bd = capsys.readouterr().err
    assert "FAIL" in err_bd and str(b_dup_id) in err_bd and "2" in err_bd and secret_id not in err_bd

    r_dup_id = _write_jsonl(tmp_path / "r_dup_id.jsonl", [_make_reading(secret_id), _make_reading(secret_id)])
    rc_rd = check_questions_v2.main(
        ["reading", "--specs", str(sp_sec), "--readings", str(r_dup_id), "--out", str(tmp_path / "o_rd.jsonl")]
    )
    assert rc_rd == 2
    err_rd = capsys.readouterr().err
    assert "FAIL" in err_rd and str(r_dup_id) in err_rd and "2" in err_rd and secret_id not in err_rd


def test_line_splitting_allows_u2028_u0085_crlf_and_rejects_blank_lines(
    tmp_path: Path,
) -> None:
    specs = [_make_spec("q-u1", block="D"), _make_spec("q-u2", block="D")]
    specs_p = tmp_path / "specs_crlf.jsonl"
    specs_p.write_bytes(
        (json.dumps(specs[0]) + "\r\n" + json.dumps(specs[1]) + "\r\n").encode("utf-8")
    )
    # Valid questions containing U+2028 and U+0085 inside the JSON string
    q_p = tmp_path / "questions_u.jsonl"
    q1 = {"id": "q-u1", "question": "What were 2025\u2028total assets for ALPHA CORP?"}
    q2 = {"id": "q-u2", "question": "Please report 2025\u0085total assets for ALPHA CORP."}
    q_p.write_bytes(
        (json.dumps(q1, ensure_ascii=False) + "\r\n" + json.dumps(q2, ensure_ascii=False) + "\r\n").encode("utf-8")
    )
    b_p = tmp_path / "briefs_u.jsonl"
    b1 = _make_brief("q-u1", ask="The total\u2028assets.")
    b2 = _make_brief("q-u2", ask="The total\u0085assets.")
    b_p.write_bytes(
        (json.dumps(b1, ensure_ascii=False) + "\r\n" + json.dumps(b2, ensure_ascii=False) + "\r\n").encode("utf-8")
    )
    out_p = tmp_path / "out_u.jsonl"
    rc = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_p),
            "--questions",
            str(q_p),
            "--briefs",
            str(b_p),
            "--out",
            str(out_p),
        ]
    )
    assert rc == 0
    assert out_p.read_bytes() == b""

    # Blank lines (trailing, middle, or newline-only) must be rejected with exit code 2
    for label, content in [
        ("trailing_blank", json.dumps(q1, ensure_ascii=False) + "\n" + json.dumps(q2, ensure_ascii=False) + "\n\n"),
        ("middle_blank", json.dumps(q1, ensure_ascii=False) + "\n\n" + json.dumps(q2, ensure_ascii=False) + "\n"),
        ("only_nl", "\n"),
        ("only_crlf", "\r\n"),
    ]:
        bad_q = tmp_path / f"bad_{label}.jsonl"
        bad_q.write_bytes(content.encode("utf-8"))
        out_b = tmp_path / f"out_{label}.jsonl"
        rc_b = check_questions_v2.main(
            [
                "text",
                "--specs",
                str(specs_p),
                "--questions",
                str(bad_q),
                "--briefs",
                str(b_p),
                "--out",
                str(out_b),
            ]
        )
        assert rc_b == 2
        assert not out_b.exists()

    # Valid file without trailing newline, empty check, and exact CRLF stripping
    no_nl_s = tmp_path / "no_nl_s.jsonl"
    no_nl_s.write_bytes(json.dumps(specs[0], ensure_ascii=False).encode("utf-8"))
    assert list(check_questions_v2.load_specs(no_nl_s)) == ["q-u1"]
    assert check_questions_v2._split_jsonl_lines("") == []
    assert check_questions_v2._split_jsonl_lines("a\r\nb\r\n") == ["a", "b"]


def test_start_and_month_use_mask_not_raw_text(tmp_path: Path) -> None:
    # 7a. start must be computed on masked skeleton, not unmasked text
    sub_hit = tmp_path / "start_hit"
    sub_hit.mkdir()
    specs_hit = [
        _make_spec("s-1", block="D", companies=[{"source": "sec", "company_id": "1", "name": "ALPHA CORP"}]),
        _make_spec("s-2", block="D", companies=[{"source": "sec", "company_id": "2", "name": "BETA HOLDINGS INC"}]),
        _make_spec("s-3", block="D", companies=[{"source": "sec", "company_id": "3", "name": "GAMMA S.A."}]),
    ]
    qs_hit = [
        {"id": "s-1", "question": "ALPHA CORP total assets for 2025 summary alpha."},
        {"id": "s-2", "question": "BETA HOLDINGS INC total assets for 2025 summary beta."},
        {"id": "s-3", "question": "GAMMA S.A. total assets for 2025 summary gamma."},
    ]
    rc_hit, probs_hit, _ = _run_text(sub_hit, specs_hit, qs_hit)
    assert rc_hit == 1
    assert probs_hit == [
        {"id": "s-1", "codes": ["start"]},
        {"id": "s-2", "codes": ["start"]},
        {"id": "s-3", "codes": ["start"]},
    ]

    # Shared 5-word prefix only inside distinct company names must NOT trigger start
    sub_ok = tmp_path / "start_ok"
    sub_ok.mkdir()
    specs_ok = [
        _make_spec("s-1", block="D", companies=[{"source": "sec", "company_id": "1", "name": "GLOBAL ASSET MANAGEMENT CORP ALPHA"}]),
        _make_spec("s-2", block="D", companies=[{"source": "sec", "company_id": "2", "name": "GLOBAL ASSET MANAGEMENT CORP BETA"}]),
        _make_spec("s-3", block="D", companies=[{"source": "sec", "company_id": "3", "name": "GLOBAL ASSET MANAGEMENT CORP GAMMA"}]),
    ]
    qs_ok = [
        {"id": "s-1", "question": "GLOBAL ASSET MANAGEMENT CORP ALPHA reports total assets for 2025."},
        {"id": "s-2", "question": "GLOBAL ASSET MANAGEMENT CORP BETA shows balance sheet total in 2025."},
        {"id": "s-3", "question": "GLOBAL ASSET MANAGEMENT CORP GAMMA lists everything owned in 2025."},
    ]
    rc_ok, probs_ok, _ = _run_text(
        sub_ok,
        specs_ok,
        qs_ok,
        words_by_id={"s-1": "usual", "s-2": "other_name", "s-3": "described"},
    )
    assert rc_ok == 0 and probs_ok == []

    # 7b. month must be checked on MASK, not raw text (company named JUNE ENERGY CORP)
    sub_m = tmp_path / "month_mask"
    sub_m.mkdir()
    spec_june = _make_spec(
        "m-june",
        block="D",
        date="2025-06-30",
        companies=[{"source": "sec", "company_id": "10", "name": "JUNE ENERGY CORP"}],
    )
    rc_m, probs_m, _ = _run_text(
        sub_m,
        [spec_june],
        [{"id": "m-june", "question": "What were the 2025 total assets of JUNE ENERGY CORP?"}],
    )
    assert rc_m == 1
    assert probs_m == [{"id": "m-june", "codes": ["month"]}]


def test_company_id_and_year_delimited_by_digits_not_word_boundary(tmp_path: Path) -> None:
    # 8a. FY2025 counts as year 2025 (digit boundary, not \b)
    sub_y = tmp_path / "fy2025"
    sub_y.mkdir()
    rc_y, probs_y, _ = _run_text(
        sub_y,
        [_make_spec("y-1", block="D", date="2025-12-31")],
        [{"id": "y-1", "question": "What were FY2025 total assets of ALPHA CORP?"}],
    )
    assert rc_y == 0 and probs_y == []

    # 8b. CIK12345 counts as company_id 12345 in Block R
    sub_r = tmp_path / "cik12345"
    sub_r.mkdir()
    rc_r, probs_r, _ = _run_text(
        sub_r,
        [_make_spec("r-1", block="R")],
        [{"id": "r-1", "question": "What were 2025 total assets of ALPHA CORP (CIK12345)?"}],
    )
    assert rc_r == 0 and probs_r == []

    # 8c. X12345 counts as company_id 12345 in Block D (must fail with company_id)
    sub_d = tmp_path / "x12345"
    sub_d.mkdir()
    rc_d, probs_d, _ = _run_text(
        sub_d,
        [_make_spec("d-1", block="D")],
        [{"id": "d-1", "question": "What were 2025 total assets of ALPHA CORP under ref X12345?"}],
    )
    assert rc_d == 1
    assert probs_d == [{"id": "d-1", "codes": ["company_id"]}]


def test_casefold_matches_sharp_s_against_ss_in_text_and_reading(tmp_path: Path) -> None:
    spec_ss = _make_spec(
        "cf-1",
        block="D",
        companies=[{"source": "sec", "company_id": "555", "name": "STRAßE HOLDINGS S.A."}],
    )

    sub_t = tmp_path / "text_cf"
    sub_t.mkdir()
    rc_t, probs_t, _ = _run_text(
        sub_t,
        [spec_ss],
        [{"id": "cf-1", "question": "What were 2025 total assets for STRASSE HOLDINGS S.A.?"}],
    )
    assert rc_t == 0 and probs_t == []

    sub_r = tmp_path / "reading_cf"
    sub_r.mkdir()
    rc_r, probs_r, _ = _run_reading(
        sub_r,
        [spec_ss],
        [_make_reading("cf-1", companies=["STRASSE HOLDINGS S.A."])],
    )
    assert rc_r == 0 and probs_r == []


def test_phrase_and_iso_date_checked_on_text_not_mask(tmp_path: Path) -> None:
    # 10a. Forbidden phrase inside company name must still trigger 'phrase'
    sub_p = tmp_path / "phrase_in_name"
    sub_p.mkdir()
    spec_p = _make_spec(
        "p-1",
        block="D",
        companies=[{"source": "sec", "company_id": "777", "name": "DEFINED AS CAPITAL INC."}],
    )
    rc_p, probs_p, _ = _run_text(
        sub_p,
        [spec_p],
        [{"id": "p-1", "question": "What were 2025 total assets for DEFINED AS CAPITAL INC.?"}],
    )
    assert rc_p == 1
    assert probs_p == [{"id": "p-1", "codes": ["phrase"]}]

    # 10b. ISO date inside company name must still trigger 'iso_date'
    sub_d = tmp_path / "isodate_in_name"
    sub_d.mkdir()
    spec_d = _make_spec(
        "d-1",
        block="D",
        companies=[{"source": "sec", "company_id": "888", "name": "FUND 2025-12-31 HOLDINGS"}],
    )
    rc_d, probs_d, _ = _run_text(
        sub_d,
        [spec_d],
        [{"id": "d-1", "question": "What were 2025 total assets for FUND 2025-12-31 HOLDINGS?"}],
    )
    assert rc_d == 1
    assert probs_d == [{"id": "d-1", "codes": ["iso_date"]}]


# ================================================================== WORDS, STEPS & BRIEFS (E3)

EXPECTED_USUAL_BY_METRIC: dict[str, tuple[str, ...]] = {
    "total_assets": ("total assets",),
    "total_assets_prev": ("total assets",),
    "current_assets": ("current assets",),
    "current_liabilities": ("current liabilities",),
    "equity": ("equity",),
    "cash": ("cash and cash equivalents",),
    "net_income": ("net income",),
    "revenue": ("revenue",),
    "operating_cash_flow": (
        "operating cash flow",
        "cash from operating activities",
        "cash flow from operating activities",
        "cash flows from operating activities",
        "cash provided by operating activities",
    ),
    "current_ratio": ("current ratio",),
    "return_on_assets": ("return on assets", "roa"),
    "equity_ratio": ("equity ratio",),
    "asset_growth": ("total assets", "asset growth"),
    "net_margin": ("net margin",),
}

EXPECTED_OTHER_BY_METRIC: dict[str, tuple[str, ...]] = {
    "total_assets": ("balance sheet total",),
    "total_assets_prev": ("balance sheet total",),
    "current_assets": ("short term assets",),
    "current_liabilities": ("short term liabilities",),
    "equity": ("net worth", "shareholders funds"),
    "cash": ("cash and equivalents",),
    "net_income": ("net profit", "net earnings", "net loss", "bottom line"),
    "revenue": ("net sales", "turnover"),
    "operating_cash_flow": ("cash flow from operations", "cash from operations"),
    "current_ratio": ("working capital ratio", "current assets to current liabilities"),
    "return_on_assets": (
        "net income to assets",
        "net income to total assets",
        "net profit to assets",
        "net profit to total assets",
    ),
    "equity_ratio": (
        "equity to assets",
        "equity to total assets",
        "net worth to assets",
        "net worth to total assets",
    ),
    "asset_growth": (
        "balance sheet growth",
        "balance sheet total growth",
        "growth in balance sheet total",
        "growth in the balance sheet total",
        "growth of the balance sheet total",
    ),
    "net_margin": ("net profit margin",),
}

ALL_DESCRIBED_TERMS: tuple[str, ...] = (
    "asset",
    "liability",
    "liabilities",
    "equity",
    "ratio",
    "margin",
    "income",
    "revenue",
    "balance sheet",
    "cash flow",
    "net worth",
    "liquidity",
    "solvency",
    "leverage",
    "roa",
)

ALL_FILING_TERMS: tuple[str, ...] = (
    "filing",
    "annual report",
    "annual statement",
    "financial statement",
    "10 k",
    "dfp",
)


@pytest.mark.parametrize(
    "metric,usual_name",
    [
        (metric, name)
        for metric, names in EXPECTED_USUAL_BY_METRIC.items()
        for name in names
    ],
)
def test_words_each_group_with_every_metric_and_usual_name(
    tmp_path: Path, metric: str, usual_name: str
) -> None:
    spec = _make_spec("q-w", block="D", metric=metric)
    q_with_usual = f"For ALPHA CORP in 2025, please report the {usual_name} figure."
    q_everyday = "For ALPHA CORP in 2025, how much money did the business own in total?"
    other_name = EXPECTED_OTHER_BY_METRIC[metric][0]
    q_with_other = f"For ALPHA CORP in 2025, please report the {other_name} figure."

    # 1. usual: passes with usual_name, fails without it
    sub_u_ok = tmp_path / "u_ok"
    sub_u_ok.mkdir()
    rc, probs, _ = _run_text(
        sub_u_ok, [spec], [{"id": "q-w", "question": q_with_usual}], words_by_id={"q-w": "usual"}
    )
    assert rc == 0 and probs == []

    sub_u_bad = tmp_path / "u_bad"
    sub_u_bad.mkdir()
    rc, probs, _ = _run_text(
        sub_u_bad, [spec], [{"id": "q-w", "question": q_everyday}], words_by_id={"q-w": "usual"}
    )
    assert rc == 1 and probs == [{"id": "q-w", "codes": ["words"]}]

    # 2. other_name: fails with usual_name, fails without any other_name, passes with listed other_name
    sub_o_bad = tmp_path / "o_bad"
    sub_o_bad.mkdir()
    rc, probs, _ = _run_text(
        sub_o_bad,
        [spec],
        [{"id": "q-w", "question": q_with_usual}],
        words_by_id={"q-w": "other_name"},
    )
    assert rc == 1 and probs == [{"id": "q-w", "codes": ["words"]}]

    sub_o_missing = tmp_path / "o_missing"
    sub_o_missing.mkdir()
    rc, probs, _ = _run_text(
        sub_o_missing,
        [spec],
        [{"id": "q-w", "question": q_everyday}],
        words_by_id={"q-w": "other_name"},
    )
    assert rc == 1 and probs == [{"id": "q-w", "codes": ["words"]}]

    sub_o_ok = tmp_path / "o_ok"
    sub_o_ok.mkdir()
    rc, probs, _ = _run_text(
        sub_o_ok,
        [spec],
        [{"id": "q-w", "question": q_with_other}],
        words_by_id={"q-w": "other_name"},
    )
    assert rc == 0 and probs == []

    # 3. described: fails with usual_name (including cash which has no term from DESCRIBED_TERMS),
    # passes with everyday wording
    sub_d_bad_usual = tmp_path / "d_bad_usual"
    sub_d_bad_usual.mkdir()
    rc, probs, _ = _run_text(
        sub_d_bad_usual,
        [spec],
        [{"id": "q-w", "question": q_with_usual}],
        words_by_id={"q-w": "described"},
    )
    assert rc == 1 and probs == [{"id": "q-w", "codes": ["words"]}]

    sub_d_ok = tmp_path / "d_ok"
    sub_d_ok.mkdir()
    rc, probs, _ = _run_text(
        sub_d_ok,
        [spec],
        [{"id": "q-w", "question": q_everyday}],
        words_by_id={"q-w": "described"},
    )
    assert rc == 0 and probs == []


@pytest.mark.parametrize(
    "metric,other_name",
    [
        (metric, name)
        for metric, names in EXPECTED_OTHER_BY_METRIC.items()
        for name in names
    ],
)
def test_words_each_metric_with_every_other_name(
    tmp_path: Path, metric: str, other_name: str
) -> None:
    spec = _make_spec("q-on", block="D", metric=metric)
    q_other = f"For ALPHA CORP in 2025, please report the {other_name} figure."
    usual_name = EXPECTED_USUAL_BY_METRIC[metric][0]
    q_both = f"For ALPHA CORP in 2025, report {usual_name} (also called {other_name})."

    # other_name passes when using any of its listed other names alone
    sub_o_ok = tmp_path / "o_ok"
    sub_o_ok.mkdir()
    rc, probs, _ = _run_text(
        sub_o_ok,
        [spec],
        [{"id": "q-on", "question": q_other}],
        words_by_id={"q-on": "other_name"},
    )
    assert rc == 0 and probs == []

    # other_name fails when a usual name appears alongside the other name
    sub_o_both = tmp_path / "o_both"
    sub_o_both.mkdir()
    rc, probs, _ = _run_text(
        sub_o_both,
        [spec],
        [{"id": "q-on", "question": q_both}],
        words_by_id={"q-on": "other_name"},
    )
    assert rc == 1 and probs == [{"id": "q-on", "codes": ["words"]}]

    # usual fails when only an other_name appears
    sub_u_bad = tmp_path / "u_bad"
    sub_u_bad.mkdir()
    rc, probs, _ = _run_text(
        sub_u_bad,
        [spec],
        [{"id": "q-on", "question": q_other}],
        words_by_id={"q-on": "usual"},
    )
    assert rc == 1 and probs == [{"id": "q-on", "codes": ["words"]}]

    # described fails when any other_name appears (including ones with no DESCRIBED_TERMS)
    sub_d_bad = tmp_path / "d_bad"
    sub_d_bad.mkdir()
    rc, probs, _ = _run_text(
        sub_d_bad,
        [spec],
        [{"id": "q-on", "question": q_other}],
        words_by_id={"q-on": "described"},
    )
    assert rc == 1 and probs == [{"id": "q-on", "codes": ["words"]}]


def test_words_other_name_hyphens_apostrophes_plurals_and_return_on_total_assets(
    tmp_path: Path,
) -> None:
    # Hyphens, straight/curly apostrophes, and plurals match in other_name and fail in described
    valid_other_cases = [
        ("hyphen_short_term_assets", "current_assets", "Report 2025 short-term assets for ALPHA CORP."),
        ("hyphen_short_term_liab", "current_liabilities", "Report 2025 short-term liabilities for ALPHA CORP."),
        ("straight_apostrophe", "equity", "What were ALPHA CORP shareholders' funds in 2025?"),
        ("curly_apostrophe", "equity", "What were ALPHA CORP shareholders\u2019 funds in 2025?"),
        ("hyphen_equity_to_assets", "equity_ratio", "Check ALPHA CORP equity-to-assets in 2025."),
        ("plural_balance_sheet_total", "total_assets", "Compare 2025 balance sheet totals for ALPHA CORP."),
        ("plural_working_capital_ratio", "current_ratio", "Compare 2025 working capital ratios for ALPHA CORP."),
        ("plural_bottom_line", "net_income", "Compare 2025 bottom lines for ALPHA CORP."),
        ("plural_turnover", "revenue", "Compare 2025 turnovers for ALPHA CORP."),
        ("plural_net_profit_margin", "net_margin", "Compare 2025 net profit margins for ALPHA CORP."),
        ("plural_balance_sheet_growth", "asset_growth", "Compare 2025 balance sheet growths for ALPHA CORP."),
    ]
    for label, metric, qtext in valid_other_cases:
        spec = _make_spec("q-var", block="D", metric=metric)
        sub_o = tmp_path / f"{label}_o"
        sub_o.mkdir()
        rc_o, probs_o, _ = _run_text(
            sub_o, [spec], [{"id": "q-var", "question": qtext}], words_by_id={"q-var": "other_name"}
        )
        assert rc_o == 0 and probs_o == [], label

        sub_d = tmp_path / f"{label}_d"
        sub_d.mkdir()
        rc_d, probs_d, _ = _run_text(
            sub_d, [spec], [{"id": "q-var", "question": qtext}], words_by_id={"q-var": "described"}
        )
        assert rc_d == 1 and probs_d == [{"id": "q-var", "codes": ["words"]}], label

    # "return on total assets" must NOT count as usual or other_name for return_on_assets (and fails described)
    spec_roa = _make_spec("q-roa", block="D", metric="return_on_assets")
    q_rota = "What was the 2025 return on total assets for ALPHA CORP?"
    for group in ("usual", "other_name", "described"):
        sub = tmp_path / f"rota_{group}"
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub, [spec_roa], [{"id": "q-roa", "question": q_rota}], words_by_id={"q-roa": group}
        )
        assert rc == 1 and probs == [{"id": "q-roa", "codes": ["words"]}], group


def test_words_two_figures_one_named_across_all_groups(tmp_path: Path) -> None:
    spec = _make_spec(
        "q-two",
        block="D",
        qtype="two_step",
        metric="current_ratio",
        first_metric="cash",
    )

    q_both = "Find ALPHA CORP with the largest cash and cash equivalents in 2025, then give its current ratio."
    q_only_metric = "Find ALPHA CORP with the largest bank balance in 2025, then give its current ratio."
    q_only_first = "Find ALPHA CORP with the largest cash and cash equivalents in 2025, then give its quick coverage."
    q_both_other = "Find ALPHA CORP with the largest cash and equivalents in 2025, then give its working capital ratio."
    q_only_metric_other = "Find ALPHA CORP with the largest bank balance in 2025, then give its working capital ratio."
    q_only_first_other = "Find ALPHA CORP with the largest cash and equivalents in 2025, then give its quick coverage."
    q_usual_and_other = "Find ALPHA CORP with the largest cash and cash equivalents in 2025, then give its working capital ratio."
    q_other_and_usual = "Find ALPHA CORP with the largest cash and equivalents in 2025, then give its current ratio."
    q_neither = "Find ALPHA CORP with the largest bank balance in 2025, then give what it can pay soon."

    cases = [
        ("usual_both", "usual", q_both, 0),
        ("usual_only_metric", "usual", q_only_metric, 1),
        ("usual_only_first", "usual", q_only_first, 1),
        ("usual_both_other", "usual", q_both_other, 1),
        ("usual_neither", "usual", q_neither, 1),
        ("other_both_usual", "other_name", q_both, 1),
        ("other_only_metric_usual", "other_name", q_only_metric, 1),
        ("other_only_first_usual", "other_name", q_only_first, 1),
        ("other_both_other", "other_name", q_both_other, 0),
        ("other_only_metric_other", "other_name", q_only_metric_other, 1),
        ("other_only_first_other", "other_name", q_only_first_other, 1),
        ("other_usual_and_other", "other_name", q_usual_and_other, 1),
        ("other_other_and_usual", "other_name", q_other_and_usual, 1),
        ("other_neither", "other_name", q_neither, 1),
        ("desc_both_usual", "described", q_both, 1),
        ("desc_only_metric_usual", "described", q_only_metric, 1),
        ("desc_only_first_usual", "described", q_only_first, 1),
        ("desc_both_other", "described", q_both_other, 1),
        ("desc_only_metric_other", "described", q_only_metric_other, 1),
        ("desc_only_first_other", "described", q_only_first_other, 1),
        ("desc_neither", "described", q_neither, 0),
    ]
    for label, group, qtext, expected_rc in cases:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [spec],
            [{"id": "q-two", "question": qtext}],
            words_by_id={"q-two": group},
        )
        assert rc == expected_rc, label
        if expected_rc == 1:
            assert probs == [{"id": "q-two", "codes": ["words"]}], label
        else:
            assert probs == [], label


def test_words_usual_name_and_term_inside_company_name_are_masked(tmp_path: Path) -> None:
    spec = _make_spec(
        "q-co",
        block="D",
        metric="total_assets",
        companies=[{"source": "sec", "company_id": "123", "name": "TOTAL ASSETS EQUITY CORP"}],
    )
    qtext = "How much did TOTAL ASSETS EQUITY CORP own in total at the end of 2025?"

    # usual: "total assets" only inside company name -> fails words!
    sub_u = tmp_path / "u"
    sub_u.mkdir()
    rc_u, probs_u, _ = _run_text(
        sub_u, [spec], [{"id": "q-co", "question": qtext}], words_by_id={"q-co": "usual"}
    )
    assert rc_u == 1 and probs_u == [{"id": "q-co", "codes": ["words"]}]

    # other_name: "total assets" inside company name does not trigger usual violation when other_name is present
    sub_o = tmp_path / "o"
    sub_o.mkdir()
    q_o = "What was the 2025 balance sheet total of TOTAL ASSETS EQUITY CORP?"
    rc_o, probs_o, _ = _run_text(
        sub_o, [spec], [{"id": "q-co", "question": q_o}], words_by_id={"q-co": "other_name"}
    )
    assert rc_o == 0 and probs_o == []

    # other_name: other_name only inside company name does NOT count -> fails words!
    spec_o_co = _make_spec(
        "q-co-o",
        block="D",
        metric="total_assets",
        companies=[{"source": "sec", "company_id": "123", "name": "BALANCE SHEET TOTAL CORP"}],
    )
    sub_o_fail = tmp_path / "o_fail"
    sub_o_fail.mkdir()
    rc_of, probs_of, _ = _run_text(
        sub_o_fail,
        [spec_o_co],
        [{"id": "q-co-o", "question": "How much did BALANCE SHEET TOTAL CORP own in 2025?"}],
        words_by_id={"q-co-o": "other_name"},
    )
    assert rc_of == 1 and probs_of == [{"id": "q-co-o", "codes": ["words"]}]

    # described: "asset", "equity", and other_name only inside company name -> passes!
    sub_d = tmp_path / "d"
    sub_d.mkdir()
    rc_d, probs_d, _ = _run_text(
        sub_d, [spec], [{"id": "q-co", "question": qtext}], words_by_id={"q-co": "described"}
    )
    assert rc_d == 0 and probs_d == []

    sub_d_o = tmp_path / "d_o"
    sub_d_o.mkdir()
    rc_do, probs_do, _ = _run_text(
        sub_d_o,
        [spec_o_co],
        [{"id": "q-co-o", "question": "How much did BALANCE SHEET TOTAL CORP own in 2025?"}],
        words_by_id={"q-co-o": "described"},
    )
    assert rc_do == 0 and probs_do == []


def test_words_plurals_hyphens_underscores_newlines_and_case(tmp_path: Path) -> None:
    # Positive matches in PLANO: trailing 's', hyphens, underscores, newlines, uppercase
    match_cases = [
        ("plural_ratio", "current_ratio", "Compare the 2025 current ratios of ALPHA CORP."),
        ("hyphen_income", "net_income", "Please report the 2025 net-income of ALPHA CORP."),
        ("underscore_income", "net_income", "Please report the 2025 net_income of ALPHA CORP."),
        ("newline_income", "net_income", "Please report the 2025 net\nincome of ALPHA CORP."),
        ("upper_roa", "return_on_assets", "What was the 2025 ROA for ALPHA CORP?"),
        ("plural_roa", "return_on_assets", "Please compare the 2025 ROAs for ALPHA CORP."),
        ("plural_revenue", "revenue", "What were the 2025 revenues for ALPHA CORP?"),
        ("hyphen_plural", "current_ratio", "Check the 2025 CURRENT-RATIOS for ALPHA CORP."),
        ("underscore_ocf", "operating_cash_flow", "Check 2025 operating_cash_flows for ALPHA CORP."),
    ]
    for label, metric, qtext in match_cases:
        spec = _make_spec("q-m", block="D", metric=metric)
        sub_u = tmp_path / f"{label}_u"
        sub_u.mkdir()
        rc_u, probs_u, _ = _run_text(
            sub_u, [spec], [{"id": "q-m", "question": qtext}], words_by_id={"q-m": "usual"}
        )
        assert rc_u == 0 and probs_u == [], label

        sub_o = tmp_path / f"{label}_o"
        sub_o.mkdir()
        rc_o, probs_o, _ = _run_text(
            sub_o, [spec], [{"id": "q-m", "question": qtext}], words_by_id={"q-m": "other_name"}
        )
        assert rc_o == 1 and probs_o == [{"id": "q-m", "codes": ["words"]}], label

    # Non-matches: "equities" does NOT match "equity", "ration" does NOT match "ratio",
    # "approach" does NOT match "roa", "revenueship" does NOT match "revenue"
    non_match_cases = [
        ("equities_vs_equity", "equity", "What were the 2025 equities of ALPHA CORP?"),
        ("ration_vs_ratio", "current_ratio", "Check the 2025 current ration of ALPHA CORP."),
        ("approach_vs_roa", "return_on_assets", "Check the 2025 approach figure of ALPHA CORP."),
        ("broad_vs_roa", "return_on_assets", "Check the 2025 broad figure of ALPHA CORP."),
    ]
    for label, metric, qtext in non_match_cases:
        spec = _make_spec("q-nm", block="D", metric=metric)
        sub_u = tmp_path / f"{label}_u"
        sub_u.mkdir()
        rc_u, probs_u, _ = _run_text(
            sub_u, [spec], [{"id": "q-nm", "question": qtext}], words_by_id={"q-nm": "usual"}
        )
        assert rc_u == 1 and probs_u == [{"id": "q-nm", "codes": ["words"]}], label

        sub_d = tmp_path / f"{label}_d"
        sub_d.mkdir()
        rc_d, probs_d, _ = _run_text(
            sub_d, [spec], [{"id": "q-nm", "question": qtext}], words_by_id={"q-nm": "described"}
        )
        assert rc_d == 0 and probs_d == [], label


@pytest.mark.parametrize("term", ALL_DESCRIBED_TERMS)
def test_words_described_detects_every_forbidden_term(tmp_path: Path, term: str) -> None:
    spec = _make_spec("q-t", block="D", metric="cash")
    # Also test uppercase/hyphenated/newline formatting of the term
    styled = term.upper().replace(" ", "-")
    rc, probs, _ = _run_text(
        tmp_path,
        [spec],
        [{"id": "q-t", "question": f"For ALPHA CORP in 2025, check the {styled} number please."}],
        words_by_id={"q-t": "described"},
    )
    assert rc == 1
    assert probs == [{"id": "q-t", "codes": ["words"]}]

    # Plural with trailing 's' also fails described (e.g., "assets", "balance sheets", "cash flows")
    sub_pl = tmp_path / "plural"
    sub_pl.mkdir()
    rc_pl, probs_pl, _ = _run_text(
        sub_pl,
        [spec],
        [{"id": "q-t", "question": f"For ALPHA CORP in 2025, check the {term}s number please."}],
        words_by_id={"q-t": "described"},
    )
    assert rc_pl == 1
    assert probs_pl == [{"id": "q-t", "codes": ["words"]}]


@pytest.mark.parametrize(
    "label,qtext",
    [
        ("word_step", "Follow this step to get 2025 total assets of ALPHA CORP."),
        ("word_steps", "Follow two steps to get 2025 total assets of ALPHA CORP."),
        ("upper_step", "First STEP: check 2025 total assets of ALPHA CORP."),
        ("hyphen_step", "Run a two-step check on 2025 total assets of ALPHA CORP."),
        ("underscore_step", "Check step_one for 2025 total assets of ALPHA CORP."),
        ("newline_step", "Do one\nstep for 2025 total assets of ALPHA CORP."),
        ("dot_start_1", "1. Find 2025 total assets of ALPHA CORP."),
        ("dot_mid_2", "Check ALPHA CORP: 2. get 2025 total assets."),
        ("dot_newline_3", "ALPHA CORP 2025 total assets 3.\nconfirm now."),
        ("dot_4", "4. Check 2025 total assets of ALPHA CORP."),
        ("dot_5", "5. Check 2025 total assets of ALPHA CORP."),
        ("dot_6", "6. Check 2025 total assets of ALPHA CORP."),
        ("dot_7", "7. Check 2025 total assets of ALPHA CORP."),
        ("dot_8", "8. Check 2025 total assets of ALPHA CORP."),
        ("dot_9", "9. Check 2025 total assets of ALPHA CORP."),
        ("paren_start_1", "1) Find 2025 total assets of ALPHA CORP."),
        ("paren_wrapped", "(1) Find 2025 total assets of ALPHA CORP."),
        ("paren_mid_2", "Check ALPHA CORP 2) get 2025 total assets."),
        ("paren_9", "9) Check 2025 total assets of ALPHA CORP."),
    ],
)
def test_steps_code_detects_all_forbidden_forms(
    tmp_path: Path, label: str, qtext: str
) -> None:
    spec = _make_spec("q-s", block="D", metric="total_assets")
    rc, probs, _ = _run_text(tmp_path, [spec], [{"id": "q-s", "question": qtext}])
    assert rc == 1, label
    assert probs == [{"id": "q-s", "codes": ["steps"]}], label


@pytest.mark.parametrize(
    "label,qtext",
    [
        ("stepped", "ALPHA CORP stepped up its 2025 total assets nicely."),
        ("stepping", "ALPHA CORP is stepping into higher 2025 total assets."),
        ("footstep", "Following a footstep, check 2025 total assets of ALPHA CORP."),
        ("zero_dot", "0. Check 2025 total assets of ALPHA CORP."),
        ("zero_paren", "0) Check 2025 total assets of ALPHA CORP."),
        ("ten_dot", "10. Check 2025 total assets of ALPHA CORP."),
        ("twelve_paren", "12) Check 2025 total assets of ALPHA CORP."),
        ("year_dot", "In 2025. Check total assets of ALPHA CORP."),
        ("year_paren", "In (2025) check total assets of ALPHA CORP."),
        ("letter_before_dot", "In Q1. check 2025 total assets of ALPHA CORP."),
        ("letter_before_paren", "In A2) check 2025 total assets of ALPHA CORP."),
        ("unicode_letter_before", "In café1. check 2025 total assets of ALPHA CORP."),
        ("underscore_before_dot", "See item_1. check 2025 total assets of ALPHA CORP."),
        ("underscore_before_paren", "See _2) check 2025 total assets of ALPHA CORP."),
        ("dot_before_dot", "Version 3.5. check 2025 total assets of ALPHA CORP."),
        ("dot_before_paren", "Version .5) check 2025 total assets of ALPHA CORP."),
        ("decimal_no_space", "Over 1.5 billion in 2025 total assets for ALPHA CORP?"),
        ("paren_no_space", "See (1), then check 2025 total assets of ALPHA CORP."),
        ("end_of_string_no_space", "Check 2025 total assets of ALPHA CORP ref 1."),
        ("colon_not_dot", "1: Check 2025 total assets of ALPHA CORP."),
        ("dash_not_dot", "1- Check 2025 total assets of ALPHA CORP."),
    ],
)
def test_steps_code_ignores_non_step_patterns(
    tmp_path: Path, label: str, qtext: str
) -> None:
    spec = _make_spec("q-ns", block="D", metric="total_assets")
    rc, probs, _ = _run_text(tmp_path, [spec], [{"id": "q-ns", "question": qtext}])
    assert rc == 0, label
    assert probs == [], label


def test_steps_ignores_patterns_inside_masked_company_name_and_company_id(
    tmp_path: Path,
) -> None:
    spec_d = _make_spec(
        "q-mask-d",
        block="D",
        metric="total_assets",
        companies=[{"source": "sec", "company_id": "999", "name": "STEP 1. HOLDINGS CORP"}],
    )
    sub_d = tmp_path / "d"
    sub_d.mkdir()
    rc_d, probs_d, _ = _run_text(
        sub_d,
        [spec_d],
        [{"id": "q-mask-d", "question": "What were 2025 total assets for STEP 1. HOLDINGS CORP?"}],
    )
    assert rc_d == 0 and probs_d == []

    spec_r = _make_spec(
        "q-mask-r",
        block="R",
        metric="total_assets",
        companies=[{"source": "sec", "company_id": "1", "name": "ALPHA CORP"}],
    )
    sub_r = tmp_path / "r"
    sub_r.mkdir()
    rc_r, probs_r, _ = _run_text(
        sub_r,
        [spec_r],
        [{"id": "q-mask-r", "question": "What were 2025 total assets for ALPHA CORP (1) right now?"}],
    )
    assert rc_r == 0 and probs_r == []


@pytest.mark.parametrize(
    "raw_briefs",
    [
        "",
        "not json\n",
        "[]\n",
        json.dumps({"id": "q-001", "words": "usual"}) + "\n",
        json.dumps({k: v for k, v in _make_brief("q-001").items() if k != "style"}) + "\n",
        json.dumps({k: v for k, v in _make_brief("q-001").items() if k != "words"}) + "\n",
        json.dumps({**_make_brief("q-001"), "extra": 1}) + "\n",
        json.dumps(_make_brief("q-001", words="plain")) + "\n",
        json.dumps(_make_brief("q-001", words="USUAL")) + "\n",
        json.dumps(_make_brief("q-001", words="")) + "\n",
        json.dumps({**_make_brief("q-001"), "words": None}) + "\n",
        json.dumps({**_make_brief("q-001"), "words": 123}) + "\n",
        json.dumps({**_make_brief("q-001"), "words": ["usual"]}) + "\n",
        json.dumps(_make_brief("")) + "\n",
        json.dumps(_make_brief("   ")) + "\n",
        json.dumps({**_make_brief("q-001"), "id": 123}) + "\n",
        json.dumps(_make_brief("q-other")) + "\n",
        json.dumps(_make_brief("q-001")) + "\n" + json.dumps(_make_brief("q-001")) + "\n",
        json.dumps(_make_brief("q-001")) + "\n" + json.dumps(_make_brief("q-extra")) + "\n",
        (
            '{"id": "q-001", "style": "chat", "style_text": "x", "words": "usual", '
            '"words": "described", "words_text": "y", "ask": "z", "when": "31 December 2025", '
            '"companies": ["ALPHA CORP"]}\n'
        ),
        json.dumps(_make_brief("q-001")) + "\n\n",
    ],
)
def test_text_bad_briefs_exit_2_and_no_out(
    tmp_path: Path, raw_briefs: str, capsys: pytest.CaptureFixture[str]
) -> None:
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", [_make_spec("q-001")])
    q_path = _write_jsonl(
        tmp_path / "questions.jsonl",
        [{"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"}],
    )
    b_path = tmp_path / "briefs.jsonl"
    b_path.write_text(raw_briefs, encoding="utf-8", newline="\n")
    out_path = tmp_path / "out.jsonl"

    rc = check_questions_v2.main(
        [
            "text",
            "--specs",
            str(specs_path),
            "--questions",
            str(q_path),
            "--briefs",
            str(b_path),
            "--out",
            str(out_path),
        ]
    )
    assert rc == 2
    assert not out_path.exists()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "FAIL" in captured.err
    assert "ALPHA CORP" not in captured.err


def test_text_briefs_missing_id_non_utf8_dir_empty_id_and_unknown_spec_metrics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing brief id (2 specs, 1 brief) -> exit 2, no out
    sub_miss = tmp_path / "miss_id"
    sub_miss.mkdir()
    specs2 = [_make_spec("q-001"), _make_spec("q-002")]
    qs2 = [
        {"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"},
        {"id": "q-002", "question": "Please give 2025 total assets for ALPHA CORP (12345)."},
    ]
    rc_m, _, out_m = _run_text(sub_miss, specs2, qs2, briefs=[_make_brief("q-001")])
    assert rc_m == 2 and not out_m.exists()

    # Empty id / spaces id in load_briefs caught before id-set check
    b_empty_id = _write_jsonl(tmp_path / "b_empty_id.jsonl", [_make_brief("   ")])
    with pytest.raises(check_questions_v2.CheckInputError, match="invalid id"):
        check_questions_v2.load_briefs(b_empty_id, {"   "})

    # Non-UTF-8 and directory passed as --briefs
    bad_utf8 = tmp_path / "bad_briefs_utf8.jsonl"
    bad_utf8.write_bytes(b"\xff\xfe")
    with pytest.raises(check_questions_v2.CheckInputError, match="UTF-8"):
        check_questions_v2.load_briefs(bad_utf8, {"q-001"})
    with pytest.raises(check_questions_v2.CheckInputError, match="missing briefs"):
        check_questions_v2.load_briefs(tmp_path, {"q-001"})

    # Unknown spec metric -> exit 2, no out
    sub_bad_m = tmp_path / "bad_metric"
    sub_bad_m.mkdir()
    rc_bm, _, out_bm = _run_text(
        sub_bad_m,
        [_make_spec("q-001", metric="ebitda")],
        [{"id": "q-001", "question": "What were 2025 total assets for ALPHA CORP (12345)?"}],
    )
    assert rc_bm == 2 and not out_bm.exists()
    assert "FAIL" in capsys.readouterr().err

    # Unknown spec first_metric -> exit 2, no out
    sub_bad_fm = tmp_path / "bad_first_metric"
    sub_bad_fm.mkdir()
    rc_bfm, _, out_bfm = _run_text(
        sub_bad_fm,
        [_make_spec("q-001", block="D", qtype="two_step", metric="current_ratio", first_metric="ebitda")],
        [{"id": "q-001", "question": "What were 2025 current ratio for ALPHA CORP?"}],
    )
    assert rc_bfm == 2 and not out_bfm.exists()
    assert "FAIL" in capsys.readouterr().err

    # load_specs itself must still reject non-string metric / first_metric (used by reading mode too)
    bad_metric_type = tmp_path / "bad_metric_type.jsonl"
    bad_metric_type.write_text(json.dumps({**_make_spec(), "metric": 123}) + "\n", encoding="utf-8")
    with pytest.raises(check_questions_v2.CheckInputError, match="invalid string field"):
        check_questions_v2.load_specs(bad_metric_type)

    bad_fm_type = tmp_path / "bad_fm_type.jsonl"
    bad_fm_type.write_text(json.dumps({**_make_spec(), "first_metric": 123}) + "\n", encoding="utf-8")
    with pytest.raises(check_questions_v2.CheckInputError, match="invalid first_metric"):
        check_questions_v2.load_specs(bad_fm_type)


def _normalize_prompt_name(raw: str) -> str:
    return check_questions_v2.NON_ALNUM_RE.sub(" ", raw.strip().casefold()).strip()


def test_usual_names_and_terms_match_v2_writer_prompt() -> None:
    writer_text = (REPO / "prompts" / "v2_writer.md").read_text(encoding="utf-8")

    # Parse 3-column markdown table: | Figure in the brief | Usual names | Other names |
    writer_lines = writer_text.splitlines()
    header_idx = writer_lines.index("| Figure in the brief | Usual names | Other names |")
    assert writer_lines[header_idx + 1].strip() == "|---|---|---|"
    usual_by_figure: dict[str, tuple[str, ...]] = {}
    other_by_figure: dict[str, tuple[str, ...]] = {}
    for line in writer_lines[header_idx + 2 :]:
        if not line.startswith("|"):
            break
        parts = [cell.strip() for cell in line.strip().strip("|").split("|")]
        assert len(parts) == 3
        figure_label, usual_raw, other_raw = parts
        usual_names = tuple(_normalize_prompt_name(n) for n in usual_raw.split(","))
        other_names = tuple(_normalize_prompt_name(n) for n in other_raw.split(","))
        assert figure_label not in usual_by_figure
        usual_by_figure[figure_label] = usual_names
        other_by_figure[figure_label] = other_names

    # Every metric in build_briefs_v2.METRIC_NAMES maps to a row in the table, and vice versa
    assert set(usual_by_figure) == set(build_briefs_v2.METRIC_NAMES.values())
    expected_usual = {
        metric: usual_by_figure[figure_label]
        for metric, figure_label in build_briefs_v2.METRIC_NAMES.items()
    }
    expected_other = {
        metric: other_by_figure[figure_label]
        for metric, figure_label in build_briefs_v2.METRIC_NAMES.items()
    }
    assert check_questions_v2.USUAL_NAMES == expected_usual
    assert check_questions_v2.OTHER_NAMES == expected_other

    # Parse terms sentence: "Terms that `described` cannot use, in singular or plural: ... ."
    prefix = "Terms that `described` cannot use, in singular or plural:"
    start = writer_text.index(prefix) + len(prefix)
    end = writer_text.index(".", start)
    raw_terms = " ".join(writer_text[start:end].split())
    prompt_terms = [_normalize_prompt_name(t) for t in raw_terms.split(",")]
    assert len(prompt_terms) == len(set(prompt_terms))
    assert "liability" in prompt_terms

    # Program terms = prompt terms plus irregular plural "liabilities"
    program_terms = check_questions_v2.DESCRIBED_TERMS
    assert len(program_terms) == len(set(program_terms))
    assert set(program_terms) == set(prompt_terms) | {"liabilities"}

    # Parse 2-column table in prompts/v2_reader.md: | Figure | Names |
    reader_text = (REPO / "prompts" / "v2_reader.md").read_text(encoding="utf-8")
    reader_lines = reader_text.splitlines()
    r_header_idx = reader_lines.index("| Figure | Names |")
    assert reader_lines[r_header_idx + 1].strip() == "|---|---|"
    reader_table: dict[str, tuple[str, ...]] = {}
    for line in reader_lines[r_header_idx + 2 :]:
        if not line.startswith("|"):
            break
        parts = [cell.strip() for cell in line.strip().strip("|").split("|")]
        assert len(parts) == 2
        metric_cell, names_raw = parts
        assert metric_cell.startswith("`") and metric_cell.endswith("`")
        metric_key = metric_cell.strip("`")
        assert metric_key not in reader_table
        reader_table[metric_key] = tuple(
            _normalize_prompt_name(n) for n in names_raw.split(",")
        )

    expected_reader: dict[str, tuple[str, ...]] = {}
    for metric in check_questions_v2.USUAL_NAMES:
        if metric == "total_assets_prev":
            continue
        if metric == "asset_growth":
            assert check_questions_v2.USUAL_NAMES[metric][0] == "total assets"
            usual_for_reader = ("growth of total assets", *check_questions_v2.USUAL_NAMES[metric][1:])
        else:
            usual_for_reader = check_questions_v2.USUAL_NAMES[metric]
        expected_reader[metric] = usual_for_reader + check_questions_v2.OTHER_NAMES[metric]
    assert reader_table == expected_reader


# ================================================================== FILING CODE (E4)


@pytest.mark.parametrize(
    "label,phrase",
    [
        ("filing_sing", "filing"),
        ("filing_plur", "filings"),
        ("annual_report_sing", "annual report"),
        ("annual_report_plur", "annual reports"),
        ("annual_report_hyphen", "Annual-Report"),
        ("annual_statement_sing", "annual statement"),
        ("annual_statement_plur", "annual statements"),
        ("financial_statement_sing", "financial statement"),
        ("financial_statement_plur", "financial statements"),
        ("ten_k_hyphen", "10-K"),
        ("ten_k_plur", "10-Ks"),
        ("ten_k_space", "10 k"),
        ("ten_k_underscore", "10_K"),
        ("dfp_upper", "DFP"),
        ("dfp_plur", "DFPs"),
    ],
)
def test_filing_code_triggers_alone_allowed_in_restated_and_masked_in_company_name(
    tmp_path: Path, label: str, phrase: str
) -> None:
    # 1. Triggers alone on non-restated spec
    spec_dir = _make_spec("q-f", block="D", qtype="direct", metric="total_assets")
    sub_hit = tmp_path / f"{label}_hit"
    sub_hit.mkdir()
    rc_h, probs_h, _ = _run_text(
        sub_hit,
        [spec_dir],
        [{"id": "q-f", "question": f"Check 2025 total assets of ALPHA CORP in the {phrase}."}],
    )
    assert rc_h == 1 and probs_h == [{"id": "q-f", "codes": ["filing"]}], label

    # 2. Allowed in restated spec (with both 2024 and 2025)
    spec_rest = _make_spec(
        "q-fr",
        block="D",
        qtype="restated",
        source="cvm",
        metric="total_assets",
        date="2024-12-31",
        companies=[{"source": "cvm", "company_id": "12.345.678/0001-90", "name": "ALPHA S.A."}],
    )
    sub_rest = tmp_path / f"{label}_rest"
    sub_rest.mkdir()
    rc_r, probs_r, _ = _run_text(
        sub_rest,
        [spec_rest],
        [
            {
                "id": "q-fr",
                "question": f"How much did ALPHA S.A. change 2024 total assets in its 2025 {phrase}?",
            }
        ],
    )
    assert rc_r == 0 and probs_r == [], label

    # 3. Ignored when inside a company name
    comp_name = f"{phrase.upper()} HOLDINGS CORP"
    spec_co = _make_spec(
        "q-fc",
        block="D",
        qtype="direct",
        metric="total_assets",
        companies=[{"source": "sec", "company_id": "777", "name": comp_name}],
    )
    sub_co = tmp_path / f"{label}_co"
    sub_co.mkdir()
    rc_c, probs_c, _ = _run_text(
        sub_co,
        [spec_co],
        [{"id": "q-fc", "question": f"What were the 2025 total assets of {comp_name}?"}],
    )
    assert rc_c == 0 and probs_c == [], label


@pytest.mark.parametrize(
    "label,qtext",
    [
        ("filed", "When ALPHA CORP filed for 2025, what were its total assets?"),
        ("reporting", "In ALPHA CORP 2025 reporting, what were its total assets?"),
        ("annual_reporting", "In ALPHA CORP annual reporting for 2025, what were total assets?"),
        ("financial_reporting", "In ALPHA CORP financial reporting for 2025, what were total assets?"),
        ("ten_kilo", "Check 10 kilo total assets of ALPHA CORP in 2025."),
        ("dfpa", "Check DFPA total assets of ALPHA CORP in 2025."),
    ],
)
def test_filing_code_ignores_filed_reporting_and_non_matching_words(
    tmp_path: Path, label: str, qtext: str
) -> None:
    spec = _make_spec("q-nf", block="D", qtype="direct", metric="total_assets")
    rc, probs, _ = _run_text(tmp_path, [spec], [{"id": "q-nf", "question": qtext}])
    assert rc == 0 and probs == [], label


# ================================================================== P27 REGRESSION TESTS


def test_p27_described_terms_checked_on_two_figure_questions(tmp_path: Path) -> None:
    for qtype in ("two_step", "trap"):
        spec = _make_spec(
            f"q-p27-{qtype}",
            block="D",
            qtype=qtype,
            metric="current_ratio",
            first_metric="cash",
        )
        # Neither usual names nor other names of cash/current_ratio appear, only DESCRIBED_TERMS ("solvency")
        q_bad = (
            "Find ALPHA CORP with the biggest bank pile in 2025, "
            "then give its solvency measure."
        )
        q_ok = (
            "Find ALPHA CORP with the biggest bank pile in 2025, "
            "then tell how well it can pay bills due soon."
        )
        sub_bad = tmp_path / f"{qtype}_bad"
        sub_bad.mkdir()
        rc_b, probs_b, _ = _run_text(
            sub_bad,
            [spec],
            [{"id": spec["id"], "question": q_bad}],
            words_by_id={spec["id"]: "described"},
        )
        assert rc_b == 1 and probs_b == [{"id": spec["id"], "codes": ["words"]}]

        sub_ok = tmp_path / f"{qtype}_ok"
        sub_ok.mkdir()
        rc_o, probs_o, _ = _run_text(
            sub_ok,
            [spec],
            [{"id": spec["id"], "question": q_ok}],
            words_by_id={spec["id"]: "described"},
        )
        assert rc_o == 0 and probs_o == []


def test_p27_words_checked_on_count_questions_and_block_r(tmp_path: Path) -> None:
    # 1. count questions (all three words groups, passing and failing)
    spec_cnt = _make_spec(
        "q-cnt",
        block="D",
        qtype="count",
        metric="net_income",
        condition="negative",
    )
    count_cases = [
        ("cnt_usual_ok", "usual", "How many of ALPHA CORP had negative net income in 2025?", 0),
        ("cnt_usual_bad", "usual", "How many of ALPHA CORP lost money in 2025?", 1),
        ("cnt_other_ok", "other_name", "How many of ALPHA CORP had a negative bottom line in 2025?", 0),
        ("cnt_other_bad_usual", "other_name", "How many of ALPHA CORP had negative net income in 2025?", 1),
        ("cnt_other_bad_missing", "other_name", "How many of ALPHA CORP lost money in 2025?", 1),
        ("cnt_desc_ok", "described", "How many of ALPHA CORP ended 2025 in the red?", 0),
        ("cnt_desc_bad_usual", "described", "How many of ALPHA CORP had negative net income in 2025?", 1),
        ("cnt_desc_bad_other", "described", "How many of ALPHA CORP had a net loss in 2025?", 1),
        ("cnt_desc_bad_term", "described", "How many of ALPHA CORP had negative income in 2025?", 1),
    ]
    for label, group, qtext, exp_rc in count_cases:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [spec_cnt],
            [{"id": "q-cnt", "question": qtext}],
            words_by_id={"q-cnt": group},
        )
        assert rc == exp_rc, label
        assert probs == ([] if exp_rc == 0 else [{"id": "q-cnt", "codes": ["words"]}]), label

    # 2. Block R questions (all three words groups, passing and failing)
    spec_r = _make_spec(
        "q-blk-r",
        block="R",
        qtype="direct",
        metric="net_income",
        companies=[{"source": "sec", "company_id": "12345", "name": "ALPHA CORP"}],
    )
    block_r_cases = [
        ("r_usual_ok", "usual", "Give the 2025 net income of ALPHA CORP (CIK 12345).", 0),
        ("r_usual_bad", "usual", "How much did ALPHA CORP (CIK 12345) make or lose in 2025?", 1),
        ("r_other_ok", "other_name", "Give the 2025 net profit of ALPHA CORP (CIK 12345).", 0),
        ("r_other_bad_usual", "other_name", "Give the 2025 net income of ALPHA CORP (CIK 12345).", 1),
        ("r_other_bad_missing", "other_name", "How much did ALPHA CORP (CIK 12345) make or lose in 2025?", 1),
        ("r_desc_ok", "described", "How much did ALPHA CORP (CIK 12345) make or lose in 2025?", 0),
        ("r_desc_bad_usual", "described", "Give the 2025 net income of ALPHA CORP (CIK 12345).", 1),
        ("r_desc_bad_other", "described", "Give the 2025 bottom line of ALPHA CORP (CIK 12345).", 1),
        ("r_desc_bad_term", "described", "Give the 2025 solvency score of ALPHA CORP (CIK 12345).", 1),
    ]
    for label, group, qtext, exp_rc in block_r_cases:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [spec_r],
            [{"id": "q-blk-r", "question": qtext}],
            words_by_id={"q-blk-r": group},
        )
        assert rc == exp_rc, label
        assert probs == ([] if exp_rc == 0 else [{"id": "q-blk-r", "codes": ["words"]}]), label


def test_p27_plain_matching_boundaries_middle_s_es_accents_digits_and_hash(
    tmp_path: Path,
) -> None:
    # 1. 's' in the middle of a multi-word name does NOT match
    for label, metric, group, qtext, exp_rc in [
        ("mid_s_usual", "total_assets", "usual", "Check 2025 totals assets of ALPHA CORP.", 1),
        ("mid_s_other", "net_income", "other_name", "Check 2025 nets profit of ALPHA CORP.", 1),
        ("mid_s_desc", "net_income", "described", "Check 2025 nets profit of ALPHA CORP.", 0),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [_make_spec("q-p", block="D", metric=metric)],
            [{"id": "q-p", "question": qtext}],
            words_by_id={"q-p": group},
        )
        assert rc == exp_rc, label
        assert probs == ([] if exp_rc == 0 else [{"id": "q-p", "codes": ["words"]}]), label

    # 2. Trailing 'es' does NOT match (only optional trailing 's')
    for label, metric, group, qtext, exp_rc in [
        ("es_other_loss", "net_income", "other_name", "Check 2025 net losses of ALPHA CORP.", 1),
        ("es_desc_loss", "net_income", "described", "Check 2025 net losses of ALPHA CORP.", 0),
        ("es_usual_ratio", "current_ratio", "usual", "Check 2025 current ratioes of ALPHA CORP.", 1),
        ("es_desc_term", "cash", "described", "Check 2025 margines and roaes of ALPHA CORP.", 0),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [_make_spec("q-p", block="D", metric=metric)],
            [{"id": "q-p", "question": qtext}],
            words_by_id={"q-p": group},
        )
        assert rc == exp_rc, label
        assert probs == ([] if exp_rc == 0 else [{"id": "q-p", "codes": ["words"]}]), label

    # 3. Accented letters are NOT separators in PLANO
    for label, metric, group, qtext, exp_rc in [
        ("accent_usual", "net_income", "usual", "Check 2025 net\u00e9income of ALPHA CORP.", 1),
        ("accent_desc", "equity", "described", "Check 2025 \u00e9equity and asset\u00e9 of ALPHA CORP.", 0),
        ("accent_step", "total_assets", "usual", "Check 2025 \u00e9step total assets of ALPHA CORP.", 0),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [_make_spec("q-p", block="D", metric=metric)],
            [{"id": "q-p", "question": qtext}],
            words_by_id={"q-p": group},
        )
        assert rc == exp_rc, label
        assert probs == ([] if exp_rc == 0 else [{"id": "q-p", "codes": ["words"]}]), label

    # 4. Digits are NOT separators in PLANO
    for label, metric, group, qtext, exp_rc in [
        ("digit_usual", "net_income", "usual", "Check 2025 net2income of ALPHA CORP.", 1),
        ("digit_desc", "cash", "described", "Check 2025 2roa and asset2 of ALPHA CORP.", 0),
        ("digit_step", "total_assets", "usual", "Check 2025 1step total assets of ALPHA CORP.", 0),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [_make_spec("q-p", block="D", metric=metric)],
            [{"id": "q-p", "question": qtext}],
            words_by_id={"q-p": group},
        )
        assert rc == exp_rc, label
        assert probs == ([] if exp_rc == 0 else [{"id": "q-p", "codes": ["words"]}]), label

    # 5. '#' IS a separator in PLANO
    for label, metric, group, qtext, exp_codes in [
        ("hash_usual_ok", "total_assets", "usual", "Please check 2025 total#assets of ALPHA CORP.", []),
        ("hash_desc_bad", "equity", "described", "Please check 2025 #equity of ALPHA CORP.", ["words"]),
        ("hash_masked_co_adj", "equity", "described", "Please check 2025 ALPHA CORPequity figure.", ["words"]),
        ("hash_step_bad", "total_assets", "usual", "Please check 2025 #step total assets of ALPHA CORP.", ["steps"]),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        rc, probs, _ = _run_text(
            sub,
            [_make_spec("q-p", block="D", metric=metric)],
            [{"id": "q-p", "question": qtext}],
            words_by_id={"q-p": group},
        )
        assert rc == (0 if not exp_codes else 1), label
        assert probs == ([] if not exp_codes else [{"id": "q-p", "codes": exp_codes}]), label


@pytest.mark.parametrize(
    "label,qtext",
    [
        ("dash_dot", "Check ALPHA CORP-1. give 2025 total assets."),
        ("dash_paren", "Check ALPHA CORP-2) give 2025 total assets."),
        ("dollar_dot", "Over $5. Give 2025 total assets of ALPHA CORP."),
        ("dollar_paren", "Over $5) Give 2025 total assets of ALPHA CORP."),
        ("colon_dot", "Tasks:1. give 2025 total assets of ALPHA CORP."),
        ("colon_paren", "Tasks:2) give 2025 total assets of ALPHA CORP."),
    ],
)
def test_p27_steps_detects_dash_dollar_and_colon_before_numbered_step(
    tmp_path: Path, label: str, qtext: str
) -> None:
    spec = _make_spec("q-sp", block="D", metric="total_assets")
    rc, probs, _ = _run_text(tmp_path, [spec], [{"id": "q-sp", "question": qtext}])
    assert rc == 1, label
    assert probs == [{"id": "q-sp", "codes": ["steps"]}], label


def test_p27_reading_does_not_require_spec_metric_in_writer_table(tmp_path: Path) -> None:
    specs = [
        _make_spec("r-op", block="D", qtype="direct", metric="operating_income"),
        _make_spec(
            "r-two",
            block="D",
            qtype="two_step",
            metric="operating_income",
            first_metric="gross_profit",
        ),
        _make_spec("r-eb", block="D", qtype="direct", metric="ebitda"),
    ]
    readings = [
        _make_reading("r-op", asks="value", metric="operating_income"),
        _make_reading(
            "r-two",
            asks="highest_then_value",
            metric="operating_income",
            first_metric="gross_profit",
        ),
        _make_reading("r-eb", asks="value", metric="other"),
    ]
    rc, probs, _ = _run_reading(tmp_path, specs, readings)
    assert rc == 1
    assert probs == [{"id": "r-eb", "codes": ["metric"]}]
