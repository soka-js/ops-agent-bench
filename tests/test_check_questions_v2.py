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
) -> tuple[int, list[dict[str, Any]], Path]:
    specs_path = _write_jsonl(tmp_path / "specs.jsonl", specs)
    q_path = _write_jsonl(tmp_path / "questions.jsonl", questions)
    out_path = tmp_path / "out.jsonl"
    rc = check_questions_v2.main(
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(out_path)]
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
            "question": "Between fidus investment corp and lupo s.a., which grew assets faster in 2025?",
        },
        {
            "id": "q-002",
            "question": "Please pull 2025 total assets for cielo s.a. - instituição de pagamento (CNPJ 01.027.058/0001-91).",
        },
    ]
    rc, problems, out_path = _run_text(tmp_path, specs, questions)
    assert rc == 0
    assert problems == []
    assert out_path.exists()
    assert out_path.read_bytes() == b""

    captured = capsys.readouterr()
    assert captured.out == "OK  checked 2: 0 problems\n"
    assert captured.err == ""
    for forbidden in ("CIELO", "cielo", "FIDUS", "fidus", "LUPO", "lupo", "grew assets", "Please pull"):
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
        [{"id": "q-p", "question": f"Check ALPHA CORP for 2025, {styled_phrase}, thanks."}],
    )
    assert rc == 1
    # Note: "answer with the CIK/CNPJ" in block D also triggers company_id because of word cik/cnpj
    assert "phrase" in probs[0]["codes"]
    if "cik" not in phrase.lower() and "cnpj" not in phrase.lower():
        assert probs == [{"id": "q-p", "codes": ["phrase"]}]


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
    # Mask: "# (#) assets in 2025 aaaa" -> len 25; with 1 char less -> 24
    sub_r25 = tmp_path / "len_r25"
    sub_r25.mkdir()
    rc_r25, probs_r25, _ = _run_text(
        sub_r25,
        [spec_r],
        [{"id": "q-len-r", "question": "ALPHA CORP (987654321) assets in 2025 aaaa"}],
    )
    assert rc_r25 == 0 and probs_r25 == []

    sub_r24 = tmp_path / "len_r24"
    sub_r24.mkdir()
    rc_r24, probs_r24, _ = _run_text(
        sub_r24,
        [spec_r],
        [{"id": "q-len-r", "question": "ALPHA CORP (987654321) assets in 2025 aaa"}],
    )
    assert rc_r24 == 1 and probs_r24 == [{"id": "q-len-r", "codes": ["length"]}]

    sub_r600 = tmp_path / "len_r600"
    sub_r600.mkdir()
    base_r = "ALPHA CORP (987654321) assets in 2025 "
    base_r_mask_len = len("# (#) assets in 2025 ")
    rc_r600, probs_r600, _ = _run_text(
        sub_r600,
        [spec_r],
        [{"id": "q-len-r", "question": base_r + ("a" * (600 - base_r_mask_len))}],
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
        {"id": "q-3", "question": "Could you check the 2025 equity balance for GAMMA LLC today?"},
    ]
    rc, probs, _ = _run_text(tmp_path, specs, questions)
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
                qtext = f"Please pull the 2025 balance sheet figure tag-{tag} for CO {i} INC."
            else:
                qtext = f"Opening-{tag} distinct wording checks 2025 total assets for CO {i} INC."
            questions.append({"id": f"q-{i:03d}", "question": qtext})
        rc, probs, _ = _run_text(sub, specs, questions)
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
    # q-a: short (<25), missing name, missing company_id, missing year, missing month, forbidden phrase "defined as"
    # q-b: has company_id in D, iso_date, missing month, missing name
    questions = [
        {"id": "q-b", "question": "Check 12345 assets on 2025-06-30 please."},
        {"id": "q-a", "question": "Defined as short."},
    ]
    rc, probs, _ = _run_text(tmp_path, specs, questions)
    assert rc == 1
    assert probs == [
        {"id": "q-a", "codes": ["company_id", "length", "month", "name", "phrase", "year"]},
        {"id": "q-b", "codes": ["company_id", "iso_date", "month", "name"]},
    ]
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == (
        "PROBLEMS  2/2\n"
        "  q-a: company_id, length, month, name, phrase, year\n"
        "  q-b: company_id, iso_date, month, name\n"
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
    q_path = tmp_path / "questions.jsonl"
    q_path.write_text(raw_questions, encoding="utf-8", newline="\n")
    out_path = tmp_path / "out.jsonl"

    rc = check_questions_v2.main(
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(out_path)]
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
    out_path = tmp_path / "out.jsonl"
    rc = check_questions_v2.main(
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(out_path)]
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
    r_path = _write_jsonl(tmp_path / "readings.jsonl", [_make_reading("q-001")])
    existing_out = tmp_path / "existing.jsonl"
    existing_out.write_text("KEEP ME\n", encoding="utf-8", newline="\n")
    with pytest.raises(check_questions_v2.CheckInputError, match="already exists"):
        check_questions_v2.run_text(tmp_path / "missing.jsonl", q_path, existing_out)
    with pytest.raises(check_questions_v2.CheckInputError, match="already exists"):
        check_questions_v2.run_reading(tmp_path / "missing.jsonl", r_path, existing_out)
    rc = check_questions_v2.main(
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(existing_out)]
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
        ["text", "--specs", str(tmp_path / "missing.jsonl"), "--questions", str(q_path), "--out", str(out_bad)]
    )
    assert rc_miss == 2
    assert not out_bad.exists()

    # Writing to a multi-level new directory (parents=True) and again to existing dir (exist_ok=True)
    nested_dir = tmp_path / "nested_ok" / "deep"
    assert check_questions_v2.main(["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(nested_dir / "a.jsonl")]) == 0
    assert check_questions_v2.main(["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(nested_dir / "b.jsonl")]) == 0

    # CLI required arguments
    for bad_argv in (
        [],
        ["text", "--questions", str(q_path), "--out", str(out_bad)],
        ["text", "--specs", str(specs_path), "--out", str(out_bad)],
        ["text", "--specs", str(specs_path), "--questions", str(q_path)],
        ["reading", "--readings", str(r_path), "--out", str(out_bad)],
        ["reading", "--specs", str(specs_path), "--out", str(out_bad)],
        ["reading", "--specs", str(specs_path), "--readings", str(r_path)],
    ):
        with pytest.raises(SystemExit) as exc_cli:
            check_questions_v2.main(bad_argv)
        assert exc_cli.value.code == 2

    # Subprocess entry point test
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_questions_v2.py"), "text", "--specs", str(tmp_path / "missing.jsonl"), "--questions", str(q_path), "--out", str(out_bad)],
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
        ["text", "--specs", str(specs_path), "--questions", str(q_path), "--out", str(out_fail)]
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
        check_questions_v2.run_text(specs_path, q_path, tmp_path / "fail_ntf" / "out.jsonl")

    # Failed cleanup adds note
    monkeypatch.undo()
    real_unlink = Path.unlink
    monkeypatch.setattr(Path, "rename", boom_rename)
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(OSError("unlink boom")))
    out_note = tmp_path / "fail_note" / "out.jsonl"
    with pytest.raises(OSError, match="rename failed") as exc_note:
        check_questions_v2.run_text(specs_path, q_path, out_note)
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
        ["text", "--specs", str(specs_p), "--questions", str(q_dup), "--out", str(out2)]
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
            ["text", "--specs", str(sp), "--questions", str(q_ok), "--out", str(out_i)]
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
            ["text", "--specs", str(specs_p), "--questions", str(q_bad), "--out", str(out_b)]
        )
        assert rc_b == 2
        assert not out_b.exists()
        err_b = capsys.readouterr().err
        assert "FAIL" in err_b and str(q_bad) in err_b and "2" in err_b

    # 5. Duplicate id must NOT leak the id text to stderr (specs, questions, readings)
    secret_id = "SECRET-DUP-ID-TEXT"
    sp_dup_id = _write_jsonl(tmp_path / "sp_dup_id.jsonl", [_make_spec(secret_id), _make_spec(secret_id)])
    rc_sd = check_questions_v2.main(
        ["text", "--specs", str(sp_dup_id), "--questions", str(q_ok), "--out", str(tmp_path / "o_sd.jsonl")]
    )
    assert rc_sd == 2
    err_sd = capsys.readouterr().err
    assert "FAIL" in err_sd and str(sp_dup_id) in err_sd and "2" in err_sd and secret_id not in err_sd

    sp_sec = _write_jsonl(tmp_path / "sp_sec.jsonl", [_make_spec(secret_id)])
    q_dup_id = _write_jsonl(
        tmp_path / "q_dup_id.jsonl",
        [
            {"id": secret_id, "question": "What were 2025 total assets for ALPHA CORP (12345)?"},
            {"id": secret_id, "question": "Another 2025 total assets for ALPHA CORP (12345)?"},
        ],
    )
    rc_qd = check_questions_v2.main(
        ["text", "--specs", str(sp_sec), "--questions", str(q_dup_id), "--out", str(tmp_path / "o_qd.jsonl")]
    )
    assert rc_qd == 2
    err_qd = capsys.readouterr().err
    assert "FAIL" in err_qd and str(q_dup_id) in err_qd and "2" in err_qd and secret_id not in err_qd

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
    out_p = tmp_path / "out_u.jsonl"
    rc = check_questions_v2.main(
        ["text", "--specs", str(specs_p), "--questions", str(q_p), "--out", str(out_p)]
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
            ["text", "--specs", str(specs_p), "--questions", str(bad_q), "--out", str(out_b)]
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
        {"id": "s-2", "question": "GLOBAL ASSET MANAGEMENT CORP BETA shows total cash in 2025."},
        {"id": "s-3", "question": "GLOBAL ASSET MANAGEMENT CORP GAMMA lists equity balances for 2025."},
    ]
    rc_ok, probs_ok, _ = _run_text(sub_ok, specs_ok, qs_ok)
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
