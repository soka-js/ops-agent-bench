"""Tests for scripts/baseline.py using mocked tools and synthetic data."""
from __future__ import annotations

import builtins
from dataclasses import FrozenInstanceError
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import duckdb
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))

import baseline  # noqa: E402
import grade  # noqa: E402
import tools  # noqa: E402


class FakeToolbox:
    """In-memory mock of tools.Toolbox supporting pagination and call logging."""

    def __init__(
        self,
        companies: dict[str, list[dict[str, Any]]] | None = None,
        accounts: dict[tuple[str, str], list[dict[str, str]]] | None = None,
        values: dict[tuple[str, str, str], list[dict[str, str]]] | None = None,
        page_size: int = 50,
    ) -> None:
        self._companies = companies or {}
        self._accounts = accounts or {}
        self._values = values or {}
        self._page_size = page_size
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, dict(arguments)))
        if name == "find_company":
            query = arguments["query"].strip()
            found = self._companies.get(query, [])
            page = found[: self._page_size]
            return {
                "companies": page,
                "total": len(found),
                "truncated": len(found) > self._page_size,
            }
        if name == "search_accounts":
            source = arguments["source"]
            company_id = arguments["company_id"]
            raw_text = arguments["text"]
            words = tools.normalize_text(raw_text).split()
            exact_norm = tools.normalize_text(raw_text.strip())
            all_accts = self._accounts.get((source, company_id), [])
            matched: list[dict[str, str]] = []
            for acct in all_accts:
                if source == "sec":
                    hay = tools.normalize_text(
                        f"{tools.split_camel_case(acct['account'])} {acct['label']}"
                    )
                    ok = (
                        not words
                        or exact_norm == tools.normalize_text(acct["account"])
                        or all(w in hay for w in words)
                    )
                else:
                    hay = tools.normalize_text(f"{acct['account']} {acct['label']}")
                    ok = not words or all(w in hay for w in words)
                if ok:
                    matched.append(acct)
            page = matched[: self._page_size]
            return {
                "accounts": page,
                "total": len(matched),
                "truncated": len(matched) > self._page_size,
            }
        if name == "get_values":
            source = arguments["source"]
            company_id = arguments["company_id"]
            account = arguments["account"]
            offset = arguments.get("offset", 0)
            all_rows = self._values.get((source, company_id, account), [])
            page = all_rows[offset : offset + self._page_size]
            return {
                "values": page,
                "total": len(all_rows),
                "truncated": (offset + len(page)) < len(all_rows),
            }
        if name == "calculate":
            return {"result": tools.calculate_expression(arguments["expression"])}
        raise tools.ToolError(f"unknown tool: {name!r}")


def _build_tiny_store(db_path: Path) -> None:
    """Create a minimal synthetic DuckDB store with SEC and CVM tables."""
    con = duckdb.connect(str(db_path))
    try:
        con.execute(
            """
            CREATE TABLE sec_sub (
                source_id VARCHAR, adsh VARCHAR, cik VARCHAR, name VARCHAR, sic VARCHAR,
                form VARCHAR, period VARCHAR, fy VARCHAR, fp VARCHAR,
                filed VARCHAR, accepted VARCHAR, prevrpt VARCHAR,
                detail VARCHAR, instance VARCHAR
            )
            """
        )
        con.execute(
            """
            CREATE TABLE sec_tag (
                tag VARCHAR, version VARCHAR, custom VARCHAR, abstract VARCHAR,
                datatype VARCHAR, iord VARCHAR, crdr VARCHAR, tlabel VARCHAR, doc VARCHAR
            )
            """
        )
        con.execute(
            """
            CREATE TABLE sec_num (
                adsh VARCHAR, tag VARCHAR, version VARCHAR, ddate VARCHAR,
                qtrs VARCHAR, uom VARCHAR, segments VARCHAR, coreg VARCHAR,
                value VARCHAR, footnote VARCHAR
            )
            """
        )
        con.execute(
            """
            CREATE TABLE cvm_line (
                source_id VARCHAR, statement VARCHAR, scope VARCHAR,
                CNPJ_CIA VARCHAR, DT_REFER VARCHAR, VERSAO VARCHAR,
                DENOM_CIA VARCHAR, CD_CVM VARCHAR, GRUPO_DFP VARCHAR,
                MOEDA VARCHAR, ESCALA_MOEDA VARCHAR, ORDEM_EXERC VARCHAR,
                DT_INI_EXERC VARCHAR, DT_FIM_EXERC VARCHAR, CD_CONTA VARCHAR,
                DS_CONTA VARCHAR, VL_CONTA VARCHAR, ST_CONTA_FIXA VARCHAR
            )
            """
        )
        con.execute(
            """
            INSERT INTO sec_sub VALUES
            ('sec-fsds-2026q1','0001-26-000001','1001','ACME INC','1000','10-K','20251231','2025','FY','20260220','2026-02-20','0','1','x')
            """
        )
        con.execute(
            """
            INSERT INTO sec_tag VALUES
            ('Assets','us-gaap/2025','0','0','monetary','I','D','Assets','')
            """
        )
        con.execute(
            """
            INSERT INTO sec_num VALUES
            ('0001-26-000001','Assets','us-gaap/2025','20251231','0','USD','','','5000.0000','')
            """
        )
        con.execute(
            """
            INSERT INTO cvm_line VALUES
            ('cvm-dfp-2025','BPA','con','11.111.111/0001-11','2025-12-31','1',
             'BETA S.A.','0001','DF con - BPA','REAL','MIL','ÚLTIMO',
             '','2025-12-31','1.01','Ativo Circulante','250.0000','S')
            """
        )
    finally:
        con.close()


# ------------------------------------------------------------------ Step 1: extraction


def test_extract_identifiers_sec_cvm_dedup_and_invalid() -> None:
    src, ids = baseline.extract_identifiers(
        "ALPHA (CIK 123456) and again (CIK 123456) and BETA (CIK 999)."
    )
    assert src == "sec"
    assert ids == ("123456", "999")

    src2, ids2 = baseline.extract_identifiers(
        "Compare ALPHA (CNPJ 01.234.567/0001-89); BETA (CNPJ 98.765.432/0001-10)."
    )
    assert src2 == "cvm"
    assert ids2 == ("01.234.567/0001-89", "98.765.432/0001-10")

    assert baseline.extract_identifiers("No company identifier here.") == (None, ())
    assert baseline.extract_identifiers(
        "Mixed CIK 111 and CNPJ 01.234.567/0001-89."
    ) == (None, ())


def test_extract_dates_finds_and_deduplicates_iso_dates() -> None:
    assert baseline.extract_dates("At 2025-12-31, 2024-12-31, and 2025-12-31.") == (
        "2025-12-31",
        "2024-12-31",
    )
    assert baseline.extract_dates("No ISO date here.") == ()


# ------------------------------------------------------------------ Step 2: quantity parsing


def test_parse_question_direct_instant_annual_and_fallback() -> None:
    q_inst = (
        "According to the 10-K filing of ACME INC (CIK 1001), WHAT WERE ITS total "
        "current assets at 2025-12-31? Give the exact amount in USD?"
    )
    parsed = baseline.parse_question(q_inst)
    assert parsed is not None
    assert parsed.source == "sec"
    assert parsed.company_ids == ("1001",)
    assert parsed.is_comparison is False
    assert parsed.subtract_one is False
    assert len(parsed.quantities) == 1
    assert parsed.quantities[0].target_date == "2025-12-31"
    assert parsed.quantities[0].duration == "instant"
    assert parsed.quantities[0].phrase == "total current assets"

    q_ann = (
        "According to the consolidated 2025 annual statements (DFP) of BETA S.A. "
        "(CNPJ 11.111.111/0001-11), what was its net cash from operating activities "
        "for the fiscal year ended 2025-12-31?"
    )
    parsed_ann = baseline.parse_question(q_ann)
    assert parsed_ann is not None
    assert parsed_ann.source == "cvm"
    assert parsed_ann.filing_year == "2025"
    assert parsed_ann.consolidated is True
    assert parsed_ann.quantities[0].duration == "annual"
    assert parsed_ann.quantities[0].target_date == "2025-12-31"
    assert parsed_ann.quantities[0].phrase == "net cash from operating activities"

    # Fallback without "defined as", "highest", or "what was its" (including trailing comma)
    q_fallback = "Total assets at 2025-12-31, ? ACME (CIK 1001)."
    parsed_fb = baseline.parse_question(q_fallback)
    assert parsed_fb is not None
    assert parsed_fb.quantities[0].phrase == "Total assets"

    # Comma before 'divided by' and trailing punctuation in clauses must still strip date clauses
    q_comma_div = (
        "According to the 10-K filing of ACME (CIK 1001), what was its growth for the fiscal "
        "year ended 2025-12-31, defined as total assets at year end, divided by total assets "
        "one year earlier, ?"
    )
    parsed_cd = baseline.parse_question(q_comma_div)
    assert parsed_cd is not None
    assert parsed_cd.quantities[0].phrase == "total assets"
    assert parsed_cd.quantities[1].phrase == "total assets"

    q_trail_what = "What were its total assets at 2025-12-31. ? (CIK 1001)"
    assert baseline.parse_question(q_trail_what).quantities[0].phrase == "total assets"

    q_trail_high = "Which had the highest total assets at 2025-12-31. ? A (CIK 101); B (CIK 102)."
    assert baseline.parse_question(q_trail_high).quantities[0].phrase == "total assets"

    q_trail_def = "What was its metric at 2025-12-31, defined as total assets at year end. ? (CIK 1001)"
    assert baseline.parse_question(q_trail_def).quantities[0].phrase == "total assets"


def test_parse_question_ratio_growth_leap_year_and_case_insensitivity() -> None:
    q_ratio = (
        "According to the 10-K filing of ACME INC (CIK 1001), what was its return on "
        "assets for the fiscal year ended 2025-12-31, DEFINED AS net income attributable "
        "to the parent DIVIDED BY total assets AT YEAR END? Give a decimal."
    )
    parsed = baseline.parse_question(q_ratio)
    assert parsed is not None
    assert parsed.subtract_one is False
    assert len(parsed.quantities) == 2
    assert parsed.quantities[0].duration == "annual"
    assert parsed.quantities[0].phrase == "net income attributable to the parent"
    assert parsed.quantities[1].duration == "instant"
    assert parsed.quantities[1].phrase == "total assets"

    q_growth = (
        "According to the consolidated 2025 annual statements (DFP) of BETA S.A. "
        "(CNPJ 11.111.111/0001-11), what was its total asset growth for the fiscal year "
        "ended 2025-02-28, defined as total assets at year end divided by total assets "
        "ONE YEAR EARLIER, minus one, both as reported in that filing?"
    )
    parsed_g = baseline.parse_question(q_growth)
    assert parsed_g is not None
    assert parsed_g.subtract_one is True
    assert parsed_g.quantities[0].target_date == "2025-02-28"
    assert parsed_g.quantities[0].duration == "instant"
    assert parsed_g.quantities[1].target_date == "2024-02-29"
    assert parsed_g.quantities[1].duration == "instant"
    assert parsed_g.quantities[1].phrase == "total assets"


def test_parse_question_comparison_parentheticals_and_invalid_inputs() -> None:
    q_cmp = (
        "According to their 10-K filings, which of these companies had the HIGHEST "
        "equity ratio at 2025-12-31, defined as stockholders' equity attributable to the "
        "parent (excluding non-controlling interests) divided by total assets? "
        "A (CIK 101); B (CIK 102). Answer with the CIK."
    )
    parsed = baseline.parse_question(q_cmp)
    assert parsed is not None
    assert parsed.is_comparison is True
    assert parsed.company_ids == ("101", "102")
    assert parsed.quantities[0].phrase == "stockholders' equity attributable to the parent"

    q_cmp_direct = (
        "Which company had the highest total assets at 2025-12-31? A (CIK 101); B (CIK 102)."
    )
    parsed_d = baseline.parse_question(q_cmp_direct)
    assert parsed_d is not None
    assert parsed_d.is_comparison is True
    assert parsed_d.quantities[0].phrase == "total assets"

    # Words after '?' (e.g. 'highest', 'consolidated', 'fiscal year') do not affect main clause
    q_after_qmark = (
        "What were its total assets at 2025-12-31? (CIK 101) Do not pick highest consolidated fiscal year."
    )
    parsed_aq = baseline.parse_question(q_after_qmark)
    assert parsed_aq is not None
    assert parsed_aq.is_comparison is False
    assert parsed_aq.consolidated is False
    assert parsed_aq.quantities[0].duration == "instant"

    # Trailing ', both ...' stripped even without 'minus one'
    q_both = (
        "What was its ratio at 2025-12-31, defined as total assets divided by total liabilities, "
        "both as reported in that filing? (CIK 101)"
    )
    parsed_both = baseline.parse_question(q_both)
    assert parsed_both is not None
    assert parsed_both.quantities[1].phrase == "total liabilities"

    # Missing id, missing date, empty quantity phrase, or empty ratio side -> None
    assert baseline.parse_question("What were total assets at 2025-12-31?") is None
    assert baseline.parse_question("What were total assets of A (CIK 1)?") is None
    assert baseline.parse_question("What was its (note) at 2025-12-31? (CIK 1)") is None
    assert (
        baseline.parse_question("What was its ratio at 2025-12-31, defined as divided by assets? (CIK 1)")
        is None
    )
    assert (
        baseline.parse_question("What was its ratio at 2025-12-31, defined as assets divided by ? (CIK 1)")
        is None
    )


# ------------------------------------------------------------------ Step 3: glossary & matching


def test_glossary_rules_single_words_and_limit() -> None:
    assert 0 < len(baseline.EN_PT_GLOSSARY) <= 60
    for en, pt in baseline.EN_PT_GLOSSARY.items():
        assert isinstance(en, str) and en.isalpha() and en == en.lower()
        assert isinstance(pt, str) and pt.isalpha() and pt == pt.lower()


def test_no_glossary_leaves_cvm_query_in_english() -> None:
    with_gloss = baseline.prepare_query_words("total current assets", "cvm", use_glossary=True)
    without_gloss = baseline.prepare_query_words("total current assets", "cvm", use_glossary=False)
    assert with_gloss == ("circulante", "ativo")
    assert without_gloss == ("current", "assets")


def test_score_account_exact_fbeta_and_edge_cases() -> None:
    assert baseline.score_account((), ("assets",), {}, 1.0) == 0.0
    assert baseline.score_account(("assets",), (), {}, 1.0) == 0.0
    assert baseline.score_account(("assets",), ("liabilities",), {}, 1.0) == 0.0

    # Recall = 2/3, Precision = 2/5, beta = 2.0 => 5 * (2/5) * (2/3) / (4*(2/5) + 2/3)
    word_idf = {"a": 2.0, "b": 1.0, "c": 3.0}
    got = baseline.score_account(("a", "b"), ("a", "c"), word_idf, default_idf=1.0)
    recall = 2.0 / 3.0
    precision = 2.0 / 5.0
    expected = (5.0 * precision * recall) / (4.0 * precision + recall)
    assert math.isclose(got, expected, rel_tol=1e-12)


def test_match_account_sec_cvm_duration_scope_pagination_and_ties() -> None:
    # Empty company -> None
    empty_tb = FakeToolbox(accounts={})
    assert (
        baseline.match_account(empty_tb, "sec", "999", "total assets", True, True) is None
    )
    # Stopwords-only phrase -> None
    assert (
        baseline.match_account(empty_tb, "sec", "999", "the total of", True, True) is None
    )

    # SEC: us-gaap filtering, tag-only matching (empty label), threshold boundary, tie-breaking
    tb_sec = FakeToolbox(
        accounts={
            ("sec", "1001"): [
                {"account": "Assets", "label": "Assets", "version": "us-gaap/2025"},
                {"account": "AssetsCurrent", "label": "", "version": "us-gaap/2025"},
                {
                    "account": "DeferredIncomeTaxAssetsNet",
                    "label": "Deferred Income Tax Assets, Net",
                    "version": "us-gaap/2025",
                },
                {
                    "account": "CustomCurrentAssets",
                    "label": "Total Current Assets",
                    "version": "0001001-26-000001",
                },
            ]
        }
    )
    m_cur = baseline.match_account(tb_sec, "sec", "1001", "total current assets", True, True)
    assert m_cur is not None
    assert m_cur.account == "AssetsCurrent"
    assert m_cur.version == "us-gaap/2025"
    assert m_cur.statement == ""
    assert m_cur.scope == ""

    # Exact threshold boundary: score == threshold accepted, slightly higher rejected
    m_eq = baseline.match_account(
        tb_sec, "sec", "1001", "total current assets", True, True, threshold=m_cur.score
    )
    assert m_eq is not None
    assert (
        baseline.match_account(
            tb_sec, "sec", "1001", "total current assets", True, True, threshold=m_cur.score + 1e-9
        )
        is None
    )

    # Deterministic tie-breaking by (score, account, label, statement, scope, version)
    # and higher score beating alphabetically earlier account
    tb_tie = FakeToolbox(
        accounts={
            ("sec", "1002"): [
                {"account": "ZetaCash", "label": "Cash", "version": "us-gaap/2025"},
                {"account": "AlphaCash", "label": "Cash", "version": "us-gaap/2025"},
            ],
            ("sec", "1003"): [
                {"account": "Cash", "label": "Cash Zebra", "version": "us-gaap/2025"},
                {"account": "Cash", "label": "Cash Beta", "version": "us-gaap/2025"},
            ],
            ("sec", "1004"): [
                {"account": "Cash", "label": "Cash", "version": "us-gaap/2025"},
                {"account": "Cash", "label": "Cash", "version": "us-gaap/2024"},
            ],
            ("sec", "1006"): [
                {"account": "AACashExtra", "label": "Cash Extra", "version": "us-gaap/2025"},
                {"account": "ZZCash", "label": "Cash", "version": "us-gaap/2025"},
            ],
            ("sec", "1007"): [
                {"account": "ZetaAcc", "label": "Cash Beta", "version": "us-gaap/2025"},
                {"account": "AlphaAcc", "label": "Cash Zebra", "version": "us-gaap/2025"},
            ],
        }
    )
    assert baseline.match_account(tb_tie, "sec", "1002", "cash", True, True).account == "AlphaCash"
    m_1003 = baseline.match_account(tb_tie, "sec", "1003", "cash", True, True, threshold=0.2)
    assert m_1003 is not None and m_1003.label == "Cash Beta"
    # Verify 1003 candidates genuinely tied in similarity score
    _, idf_1003, def_1003 = baseline._collect_candidates_and_idf(tb_tie, "sec", "1003", ("cash",))
    assert math.isclose(
        baseline.score_account(("cash",), baseline.tokenize_words("Cash Cash Zebra"), idf_1003, def_1003),
        baseline.score_account(("cash",), baseline.tokenize_words("Cash Cash Beta"), idf_1003, def_1003),
        rel_tol=1e-12,
    )
    assert baseline.match_account(tb_tie, "sec", "1004", "cash", True, True).version == "us-gaap/2024"
    # Higher score beats alphabetically earlier account when both exceed threshold
    assert baseline.match_account(tb_tie, "sec", "1006", "cash", True, True, threshold=0.2).account == "ZZCash"
    # Account tie-breaker precedes label tie-breaker when scores are genuinely equal
    m_1007 = baseline.match_account(tb_tie, "sec", "1007", "cash", True, True, threshold=0.2)
    assert m_1007 is not None and m_1007.account == "AlphaAcc"
    _, idf_1007, def_1007 = baseline._collect_candidates_and_idf(tb_tie, "sec", "1007", ("cash",))
    assert math.isclose(
        baseline.score_account(("cash",), baseline.tokenize_words("ZetaAcc Cash Beta"), idf_1007, def_1007),
        baseline.score_account(("cash",), baseline.tokenize_words("AlphaAcc Cash Zebra"), idf_1007, def_1007),
        rel_tol=1e-12,
    )

    # Rarity weights (IDF): rarer query word beats commoner query word, and common extra word hurts less than rare extra word
    tb_idf = FakeToolbox(
        accounts={
            ("sec", "3001"): [
                {"account": "AAAlpha", "label": "Alpha", "version": "us-gaap/2025"},
                {"account": "ZZBeta", "label": "Beta", "version": "us-gaap/2025"},
                *[
                    {"account": f"CommonAlpha{i}", "label": f"Alpha Filler{i}", "version": "us-gaap/2025"}
                    for i in range(6)
                ],
            ],
            ("sec", "3002"): [
                {"account": "TargetAlpha", "label": "Target Alpha", "version": "us-gaap/2025"},
                {"account": "TargetShared", "label": "Target Shared", "version": "us-gaap/2025"},
                *[
                    {"account": f"TargetSharedFiller{i}", "label": f"Target Shared Filler{i} Noise{i}", "version": "us-gaap/2025"}
                    for i in range(6)
                ],
            ],
        }
    )
    assert (
        baseline.match_account(tb_idf, "sec", "3001", "alpha beta", True, True, threshold=0.2).account
        == "ZZBeta"
    )
    assert (
        baseline.match_account(tb_idf, "sec", "3002", "target", True, True, threshold=0.2).account
        == "TargetShared"
    )

    # CVM _account_words ignores code text and uses label only
    assert baseline._account_words("cvm", {"account": "CodeAlpha", "label": "Ativo"}) == ("ativo",)

    # Pair query recovers 2-word target when BOTH single-word queries are truncated
    tb_pair_trunc = FakeToolbox(
        accounts={
            ("sec", "2001"): [
                {"account": "AA1", "label": "Alpha NoiseOne", "version": "us-gaap/2025"},
                {"account": "AA2", "label": "Alpha NoiseTwo", "version": "us-gaap/2025"},
                {"account": "AB1", "label": "Beta NoiseThree", "version": "us-gaap/2025"},
                {"account": "AB2", "label": "Beta NoiseFour", "version": "us-gaap/2025"},
                {"account": "ZZTarget", "label": "Alpha Beta", "version": "us-gaap/2025"},
            ]
        },
        page_size=2,
    )
    m_2w = baseline.match_account(tb_pair_trunc, "sec", "2001", "alpha beta", True, True)
    assert m_2w is not None and m_2w.account == "ZZTarget"

    # 3-word query recovers target when ALL single-word AND pair queries are truncated
    tb_3w_trunc = FakeToolbox(
        accounts={
            ("sec", "2002"): [
                {"account": "AA1", "label": "Alpha Beta Extra1", "version": "us-gaap/2025"},
                {"account": "AA2", "label": "Alpha Beta Extra2", "version": "us-gaap/2025"},
                {"account": "AB1", "label": "Alpha Delta Extra3", "version": "us-gaap/2025"},
                {"account": "AB2", "label": "Alpha Delta Extra4", "version": "us-gaap/2025"},
                {"account": "AC1", "label": "Beta Delta Extra5", "version": "us-gaap/2025"},
                {"account": "AC2", "label": "Beta Delta Extra6", "version": "us-gaap/2025"},
                {"account": "ZZTarget3", "label": "Alpha Beta Delta", "version": "us-gaap/2025"},
            ]
        },
        page_size=2,
    )
    m_3w = baseline.match_account(tb_3w_trunc, "sec", "2002", "alpha beta delta", True, True)
    assert m_3w is not None and m_3w.account == "ZZTarget3"

    # CVM: statement duration filter (BPA/BPP vs DRE/DFC_MD/DFC_MI), consolidated filter, glossary off
    tb_cvm = FakeToolbox(
        accounts={
            ("cvm", "11.111.111/0001-11"): [
                {"account": "1", "label": "Ativo Total", "statement": "BPA", "scope": "con"},
                {"account": "1.01", "label": "Ativo Circulante", "statement": "BPA", "scope": "ind"},
                {"account": "2.01", "label": "Passivo Circulante", "statement": "BPP", "scope": "con"},
                {"account": "3.11", "label": "Lucro Consolidado", "statement": "DRE", "scope": "con"},
                {"account": "6.01", "label": "Caixa Operacionais", "statement": "DFC_MD", "scope": "con"},
                {"account": "6.01", "label": "Caixa Operacionais", "statement": "DFC_MI", "scope": "con"},
            ]
        }
    )
    # Consolidated=True blocks ind-only Ativo Circulante; Consolidated=False allows it
    assert (
        baseline.match_account(
            tb_cvm, "cvm", "11.111.111/0001-11", "current assets", True, True, duration="instant"
        )
        is None
    )
    m_ind = baseline.match_account(
        tb_cvm, "cvm", "11.111.111/0001-11", "current assets", False, True, duration="instant"
    )
    assert m_ind is not None and m_ind.scope == "ind" and m_ind.statement == "BPA" and m_ind.version == ""

    # BPP allowed for instant, rejected for annual
    assert (
        baseline.match_account(
            tb_cvm, "cvm", "11.111.111/0001-11", "current liabilities", True, True, duration="instant"
        )
        is not None
    )
    assert (
        baseline.match_account(
            tb_cvm, "cvm", "11.111.111/0001-11", "current liabilities", True, True, duration="annual"
        )
        is None
    )

    # DRE allowed for annual, rejected for instant
    assert (
        baseline.match_account(
            tb_cvm, "cvm", "11.111.111/0001-11", "consolidated income", True, True, duration="annual"
        )
        is not None
    )
    assert (
        baseline.match_account(
            tb_cvm, "cvm", "11.111.111/0001-11", "consolidated income", True, True, duration="instant"
        )
        is None
    )

    # DFC_MD / DFC_MI tie-breaking on statement, allowed for annual
    m_dfc = baseline.match_account(
        tb_cvm, "cvm", "11.111.111/0001-11", "operating cash", True, True, duration="annual"
    )
    assert m_dfc is not None and m_dfc.statement == "DFC_MD"

    # DFC_MI alone also allowed for annual
    tb_mi = FakeToolbox(
        accounts={
            ("cvm", "11.111.111/0001-11"): [
                {"account": "6.01", "label": "Caixa Operacionais", "statement": "DFC_MI", "scope": "con"}
            ]
        }
    )
    m_mi = baseline.match_account(
        tb_mi, "cvm", "11.111.111/0001-11", "operating cash", True, True, duration="annual"
    )
    assert m_mi is not None and m_mi.statement == "DFC_MI"

    # duration=None allows any CVM statement
    m_any = baseline.match_account(
        tb_cvm, "cvm", "11.111.111/0001-11", "consolidated income", True, True, duration=None
    )
    assert m_any is not None and m_any.statement == "DRE"

    # Tie-break order on CVM: label < statement < scope
    tb_scope = FakeToolbox(
        accounts={
            ("cvm", "11.111.111/0001-11"): [
                {"account": "1", "label": "Ativo Total", "statement": "BPA", "scope": "ind"},
                {"account": "1", "label": "Ativo Total", "statement": "BPA", "scope": "con"},
            ],
            ("cvm", "22.222.222/0001-22"): [
                {"account": "1", "label": "Ativo Zebra", "statement": "BPA", "scope": "con"},
                {"account": "1", "label": "Ativo Beta", "statement": "BPP", "scope": "con"},
            ],
            ("cvm", "33.333.333/0001-33"): [
                {"account": "1", "label": "Ativo Total", "statement": "BPP", "scope": "con"},
                {"account": "1", "label": "Ativo Total", "statement": "BPA", "scope": "ind"},
            ],
        }
    )
    m_sc = baseline.match_account(tb_scope, "cvm", "11.111.111/0001-11", "total assets", False, True)
    assert m_sc is not None and m_sc.scope == "con"
    m_lbl = baseline.match_account(tb_scope, "cvm", "22.222.222/0001-22", "total assets", True, True, threshold=0.2)
    assert m_lbl is not None and m_lbl.label == "Ativo Beta"
    _, idf_cvm22, def_cvm22 = baseline._collect_candidates_and_idf(tb_scope, "cvm", "22.222.222/0001-22", ("ativo",))
    assert math.isclose(
        baseline.score_account(("ativo",), baseline.tokenize_words("Ativo Zebra"), idf_cvm22, def_cvm22),
        baseline.score_account(("ativo",), baseline.tokenize_words("Ativo Beta"), idf_cvm22, def_cvm22),
        rel_tol=1e-12,
    )
    m_stmt = baseline.match_account(tb_scope, "cvm", "33.333.333/0001-33", "total assets", False, True)
    assert m_stmt is not None and m_stmt.statement == "BPA"

    # No-glossary fails on Portuguese CVM accounts
    assert (
        baseline.match_account(
            tb_cvm, "cvm", "11.111.111/0001-11", "current liabilities", True, False, duration="instant"
        )
        is None
    )


# ------------------------------------------------------------------ Step 4: row selection & scale


def test_months_inclusive_and_find_filing_id_edge_cases() -> None:
    assert baseline._months_inclusive("", "2025-12-31") is None
    assert baseline._months_inclusive("2025-01-01", "") is None
    with pytest.raises(baseline.BaselineError, match="2025-13-99"):
        baseline._months_inclusive("2025-13-99", "2025-12-31")
    with pytest.raises(baseline.BaselineError, match="2025-99-99"):
        baseline._months_inclusive("2025-01-01", "2025-99-99")
    assert baseline._months_inclusive("2025-01-01", "2025-12-31") == 12
    assert baseline._months_inclusive("2024-04-01", "2025-03-31") == 12
    assert baseline._months_inclusive("2025-02-01", "2025-12-31") == 11
    assert baseline._months_inclusive("2024-12-01", "2025-12-31") == 13

    tb = FakeToolbox(
        companies={
            "1001": [
                {
                    "source": "cvm",
                    "company_id": "1001",
                    "name": "WRONG SOURCE",
                    "filings": [{"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2025-12-31"}],
                },
                {
                    "source": "sec",
                    "company_id": "9999",
                    "name": "WRONG ID",
                    "filings": [{"filing_id": "f-wrong", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-03-01"}],
                },
                {
                    "source": "sec",
                    "company_id": "1001",
                    "name": "ACME",
                    "filings": [
                        {"filing_id": "f-10q", "form": "10-Q", "fiscal_year": "2025", "period": "2025-09-30", "filed": "2025-11-01"},
                        {"filing_id": "f-2024", "form": "10-K", "fiscal_year": "2024", "period": "2024-12-31", "filed": "2026-05-01"},
                        {"filing_id": "f-2025-a", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-02-20"},
                        {"filing_id": "f-2025-b", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-02-20"},
                        {"filing_id": "f-2025-early", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-02-10"},
                    ],
                },
            ],
            "1002": [
                {
                    "source": "sec",
                    "company_id": "1002",
                    "name": "NO 10K",
                    "filings": [
                        {"filing_id": "f-10q", "form": "10-Q", "fiscal_year": "2025", "period": "2025-09-30", "filed": "2025-11-01"}
                    ],
                }
            ],
            "11.111.111/0001-11": [
                {
                    "source": "cvm",
                    "company_id": "11.111.111/0001-11",
                    "name": "BETA",
                    "filings": [
                        {"filing_id": "z-dfp-2024", "form": "DFP", "period": "2024-12-31"},
                        {"filing_id": "a-dfp-2025", "form": "DFP", "period": "2025-12-31"},
                        {"filing_id": "custom-2023", "form": "DFP", "period": "2022-12-31"},
                        {"filing_id": "custom-other", "form": "DFP", "period": "2021-12-31"},
                    ],
                }
            ],
            "22.222.222/0001-22": [
                {
                    "source": "cvm",
                    "company_id": "22.222.222/0001-22",
                    "name": "NO DFP",
                    "filings": [{"filing_id": "cvm-itr-2025", "form": "ITR", "period": "2025-09-30"}],
                }
            ],
        }
    )
    with pytest.raises(baseline.BaselineError, match="missing"):
        baseline._find_filing_id(tb, "sec", "missing", None)
    assert baseline._find_filing_id(tb, "sec", "1002", None) is None
    assert baseline._find_filing_id(tb, "sec", "1001", None) == "f-2025-b"
    assert baseline._find_filing_id(tb, "sec", "1001", "2024") == "f-2024"
    assert baseline._find_filing_id(tb, "sec", "1001", "2020") is None

    assert baseline._find_filing_id(tb, "cvm", "22.222.222/0001-22", "2025") is None
    assert baseline._find_filing_id(tb, "cvm", "22.222.222/0001-22", None) is None
    assert baseline._find_filing_id(tb, "cvm", "11.111.111/0001-11", "2025") == "a-dfp-2025"
    assert baseline._find_filing_id(tb, "cvm", "11.111.111/0001-11", "2024") == "z-dfp-2024"
    assert baseline._find_filing_id(tb, "cvm", "11.111.111/0001-11", "2023") == "custom-2023"
    assert baseline._find_filing_id(tb, "cvm", "11.111.111/0001-11", "2021") == "custom-other"
    assert baseline._find_filing_id(tb, "cvm", "11.111.111/0001-11", "2020") is None
    assert baseline._find_filing_id(tb, "cvm", "11.111.111/0001-11", None) == "a-dfp-2025"


def test_select_and_scale_cvm_filters_scale_duration_and_conflicts() -> None:
    cid = "11.111.111/0001-11"
    base_row = {
        "source_id": "cvm-dfp-2025",
        "statement": "BPA",
        "scope": "con",
        "label": "Ativo Total",
        "filing_period": "2025-12-31",
        "order": "ÚLTIMO",
        "period_start": "",
        "period_end": "2025-12-31",
        "scale": "MIL",
        "currency": "REAL",
        "value": " 1234.5000 ",
    }
    tb = FakeToolbox(
        companies={
            cid: [
                {
                    "source": "cvm",
                    "company_id": cid,
                    "name": "BETA S.A.",
                    "filings": [
                        {"filing_id": "cvm-dfp-2024", "form": "DFP", "period": "2024-12-31"},
                        {"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2025-12-31"},
                    ],
                }
            ]
        },
        values={
            ("cvm", cid, "1"): [
                {**base_row, "source_id": "cvm-dfp-2024", "value": "999"},
                {**base_row, "statement": "BPP", "value": "888"},
                {**base_row, "scope": "ind", "value": "777"},
                {**base_row, "label": "Outro", "value": "666"},
                {**base_row, "period_start": "2025-01-01", "value": "555"},
                {**base_row, "value": "   "},
                base_row,
                # Exact duplicate value is fine
                dict(base_row),
                # Prior year UNIDADE
                {
                    **base_row,
                    "order": "PENÚLTIMO",
                    "period_end": "2024-12-31",
                    "scale": "UNIDADE",
                    "value": "880000.0000",
                },
                # Unknown scale on another date
                {
                    **base_row,
                    "period_end": "2023-12-31",
                    "scale": "BILHAO",
                    "value": "10",
                },
            ],
            ("cvm", cid, "3.11"): [
                {
                    **base_row,
                    "statement": "DRE",
                    "label": "Lucro",
                    "period_start": "2025-02-01",
                    "period_end": "2025-12-31",
                    "value": "11",
                },
                {
                    **base_row,
                    "statement": "DRE",
                    "label": "Lucro",
                    "period_start": "2024-12-01",
                    "period_end": "2025-12-31",
                    "value": "13",
                },
                {
                    **base_row,
                    "statement": "DRE",
                    "label": "Lucro",
                    "period_start": "2025-01-01",
                    "period_end": "2025-12-31",
                    "value": "50.0000",
                },
            ],
            ("cvm", cid, "9.99"): [
                {**base_row, "label": "Conflicting", "value": "10"},
                {**base_row, "label": "Conflicting", "value": "20"},
            ],
        },
    )
    match_assets = baseline.AccountMatch("1", "Ativo Total", 1.0, "BPA", "con", "")
    res_mil = baseline.select_and_scale_value(tb, "cvm", cid, match_assets, "2025-12-31", "instant", "2025")
    assert res_mil is not None
    assert res_mil.value == "1234500"
    assert res_mil.evidence == (("cvm-dfp-2025", "1", "2025-12-31"),)

    res_uni = baseline.select_and_scale_value(tb, "cvm", cid, match_assets, "2024-12-31", "instant", "2025")
    assert res_uni is not None and res_uni.value == "880000"

    # Unknown scale raises BaselineError naming the scale; missing company raises BaselineError
    with pytest.raises(baseline.BaselineError, match="BILHAO"):
        baseline.select_and_scale_value(tb, "cvm", cid, match_assets, "2023-12-31", "instant", "2025")
    assert baseline.select_and_scale_value(tb, "cvm", cid, match_assets, "2022-12-31", "instant", "2025") is None
    with pytest.raises(baseline.BaselineError, match="unknown"):
        baseline.select_and_scale_value(tb, "cvm", "unknown", match_assets, "2025-12-31", "instant", "2025")

    # Annual 12-month accepted, 11-month and 13-month rejected
    match_ni = baseline.AccountMatch("3.11", "Lucro", 0.9, "DRE", "con", "")
    res_12m = baseline.select_and_scale_value(tb, "cvm", cid, match_ni, "2025-12-31", "annual", "2025")
    assert res_12m is not None and res_12m.value == "50000"

    # Conflicting distinct values -> None
    match_conflict = baseline.AccountMatch("9.99", "Conflicting", 1.0, "BPA", "con", "")
    assert baseline.select_and_scale_value(tb, "cvm", cid, match_conflict, "2025-12-31", "instant", "2025") is None


def test_select_sec_paginates_and_filters_every_dimension() -> None:
    good_inst = {
        "filing_id": "f1",
        "version": "us-gaap/2025",
        "period": "2025-12-31",
        "quarters": "0",
        "unit": "USD",
        "segments": "",
        "coreg": "",
        "value": " 750000.0000 ",
    }
    good_ann = {**good_inst, "quarters": "4", "value": "90000.0000"}
    distractors = [
        {**good_inst, "filing_id": "f-other", "value": "1"},
        {**good_inst, "version": "0001-26-000001", "value": "2"},
        {**good_inst, "segments": "Seg=US", "value": "3"},
        {**good_inst, "coreg": "SubCo", "value": "4"},
        {**good_inst, "unit": "EUR", "value": "5"},
        {**good_inst, "period": "2024-12-31", "value": "6"},
        {**good_inst, "quarters": "1", "value": "7"},
        {**good_inst, "value": "   "},
    ]
    tb = FakeToolbox(
        companies={
            "1001": [
                {
                    "source": "sec",
                    "company_id": "1001",
                    "name": "ACME INC",
                    "filings": [
                        {
                            "filing_id": "f1",
                            "form": "10-K",
                            "fiscal_year": "2025",
                            "period": "2025-12-31",
                            "filed": "2026-02-20",
                        }
                    ],
                }
            ]
        },
        values={
            ("sec", "1001", "Assets"): distractors + [good_inst],
            ("sec", "1001", "NetIncomeLoss"): [good_inst, good_ann],
        },
        page_size=3,
    )
    m_inst = baseline.AccountMatch("Assets", "Assets", 1.0, "", "", "us-gaap/2025")
    res = baseline.select_and_scale_value(tb, "sec", "1001", m_inst, "2025-12-31", "instant", None)
    assert res is not None
    assert res.value == "750000"
    assert res.evidence == (("sec-fsds-2026q1", "Assets", "2025-12-31"),)
    offsets = [args.get("offset", 0) for name, args in tb.calls if name == "get_values"]
    assert offsets == [0, 3, 6]

    m_ann = baseline.AccountMatch("NetIncomeLoss", "Net Income", 1.0, "", "", "us-gaap/2025")
    res_ann = baseline.select_and_scale_value(tb, "sec", "1001", m_ann, "2025-12-31", "annual", None)
    assert res_ann is not None and res_ann.value == "90000"


# ------------------------------------------------------------------ Step 5: compute & answer


def test_answer_lexical_ratio_growth_and_guards() -> None:
    tb = FakeToolbox(
        companies={
            "1001": [
                {
                    "source": "sec",
                    "company_id": "1001",
                    "name": "ACME INC",
                    "filings": [
                        {
                            "filing_id": "f1",
                            "form": "10-K",
                            "fiscal_year": "2025",
                            "period": "2025-12-31",
                            "filed": "2026-02-20",
                        }
                    ],
                }
            ]
        },
        accounts={
            ("sec", "1001"): [
                {"account": "Assets", "label": "Assets", "version": "us-gaap/2025"},
                {"account": "AssetsCurrent", "label": "Assets, Current", "version": "us-gaap/2025"},
                {
                    "account": "LiabilitiesCurrent",
                    "label": "Liabilities, Current",
                    "version": "us-gaap/2025",
                },
            ]
        },
        values={
            ("sec", "1001", "Assets"): [
                {
                    "filing_id": "f1",
                    "version": "us-gaap/2025",
                    "period": "2025-12-31",
                    "quarters": "0",
                    "unit": "USD",
                    "segments": "",
                    "coreg": "",
                    "value": "250",
                },
                {
                    "filing_id": "f1",
                    "version": "us-gaap/2025",
                    "period": "2024-12-31",
                    "quarters": "0",
                    "unit": "USD",
                    "segments": "",
                    "coreg": "",
                    "value": "200",
                },
            ],
            ("sec", "1001", "AssetsCurrent"): [
                {
                    "filing_id": "f1",
                    "version": "us-gaap/2025",
                    "period": "2025-12-31",
                    "quarters": "0",
                    "unit": "USD",
                    "segments": "",
                    "coreg": "",
                    "value": "300",
                }
            ],
            ("sec", "1001", "LiabilitiesCurrent"): [
                {
                    "filing_id": "f1",
                    "version": "us-gaap/2025",
                    "period": "2025-12-31",
                    "quarters": "0",
                    "unit": "USD",
                    "segments": "",
                    "coreg": "",
                    "value": "120",
                }
            ],
        },
    )
    q_ratio = (
        "According to the 10-K filing of ACME INC (CIK 1001), what was its current ratio "
        "at 2025-12-31, defined as total current assets divided by total current liabilities?"
    )
    resp = baseline.answer_lexical(tb, q_ratio, use_glossary=True)
    assert resp["status"] == "answered"
    assert resp["value"] == "2.5"
    assert resp["company"] is None
    assert resp["evidence"] == [
        {"source": "sec-fsds-2026q1", "account": "AssetsCurrent", "period": "2025-12-31"},
        {"source": "sec-fsds-2026q1", "account": "LiabilitiesCurrent", "period": "2025-12-31"},
    ]
    assert grade.parse_response(json.dumps(resp)) is not None

    # Asset growth (minus one)
    q_growth = (
        "According to the 10-K filing of ACME INC (CIK 1001), what was its total asset growth "
        "for the fiscal year ended 2025-12-31, defined as total assets at year end divided by "
        "total assets one year earlier, minus one?"
    )
    resp_g = baseline.answer_lexical(tb, q_growth)
    assert resp_g["status"] == "answered"
    assert resp_g["value"] == "0.25"
    assert resp_g["evidence"] == [
        {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2024-12-31"},
        {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"},
    ]

    # Small positive divisor (0.5) succeeds; zero and negative divisors return no_answer
    tb._values[("sec", "1001", "LiabilitiesCurrent")][0]["value"] = "0.5"
    assert baseline.answer_lexical(tb, q_ratio)["value"] == "600"

    tb._values[("sec", "1001", "LiabilitiesCurrent")][0]["value"] = "0"
    assert baseline.answer_lexical(tb, q_ratio) == baseline.answer_floor()

    tb._values[("sec", "1001", "LiabilitiesCurrent")][0]["value"] = "-5"
    assert baseline.answer_lexical(tb, q_ratio) == baseline.answer_floor()

    # Company missing from store raises BaselineError naming the identifier
    with pytest.raises(baseline.BaselineError, match="99999999"):
        baseline.answer_lexical(
            tb, "What were total assets of GHOST (CIK 99999999) at 2025-12-31?"
        )

    # Company in store with no 10-K filing still returns no_answer
    tb._companies["1009"] = [
        {
            "source": "sec",
            "company_id": "1009",
            "name": "NO10K",
            "filings": [
                {"filing_id": "fq", "form": "10-Q", "fiscal_year": "2025", "period": "2025-09-30", "filed": "2025-11-01"}
            ],
        }
    ]
    tb._accounts[("sec", "1009")] = [{"account": "Assets", "label": "Assets", "version": "us-gaap/2025"}]
    assert (
        baseline.answer_lexical(tb, "What were total assets of NO10K (CIK 1009) at 2025-12-31?")
        == baseline.answer_floor()
    )

    # Unparseable, missing account, missing row, or wrong company count -> no_answer
    assert baseline.answer_lexical(tb, "No ids or dates") == baseline.answer_floor()
    assert (
        baseline.answer_lexical(
            tb, "What were total assets at 2025-12-31? A (CIK 1001); B (CIK 1002)."
        )
        == baseline.answer_floor()
    )
    assert (
        baseline.answer_lexical(
            tb, "What were total assets of ACME (CIK 1001) at 2022-12-31?"
        )
        == baseline.answer_floor()
    )
    assert (
        baseline.answer_lexical(
            tb, "What was goodwill of ACME (CIK 1001) at 2025-12-31?"
        )
        == baseline.answer_floor()
    )

    # Missing numerator row in ratio (while denominator exists at 2024-12-31) -> no_answer
    q_miss_num = (
        "According to the 10-K filing of ACME INC (CIK 1001), what was its ratio "
        "at 2024-12-31, defined as total current assets divided by total assets?"
    )
    assert baseline.answer_lexical(tb, q_miss_num) == baseline.answer_floor()

    # Default use_glossary=True works on Portuguese CVM accounts
    tb_cvm = FakeToolbox(
        companies={
            "11.111.111/0001-11": [
                {
                    "source": "cvm",
                    "company_id": "11.111.111/0001-11",
                    "name": "BETA",
                    "filings": [{"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2025-12-31"}],
                }
            ]
        },
        accounts={
            ("cvm", "11.111.111/0001-11"): [
                {"account": "1.01", "label": "Ativo Circulante", "statement": "BPA", "scope": "con"}
            ]
        },
        values={
            ("cvm", "11.111.111/0001-11", "1.01"): [
                {
                    "source_id": "cvm-dfp-2025",
                    "statement": "BPA",
                    "scope": "con",
                    "label": "Ativo Circulante",
                    "filing_period": "2025-12-31",
                    "order": "ÚLTIMO",
                    "period_start": "",
                    "period_end": "2025-12-31",
                    "scale": "UNIDADE",
                    "currency": "REAL",
                    "value": "42",
                }
            ]
        },
    )
    q_cvm = (
        "According to the consolidated 2025 annual statements (DFP) of BETA "
        "(CNPJ 11.111.111/0001-11), what were its total current assets at 2025-12-31?"
    )
    assert baseline.answer_lexical(tb_cvm, q_cvm)["value"] == "42"

    with pytest.raises(baseline.BaselineError):
        baseline._parse_decimal("not-a-number")


def test_answer_lexical_comparison_winner_tie_missing_and_single_company() -> None:
    tb = FakeToolbox(
        companies={
            "101": [
                {
                    "source": "sec",
                    "company_id": "101",
                    "name": "A",
                    "filings": [
                        {"filing_id": "fa", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-02-20"}
                    ],
                }
            ],
            "102": [
                {
                    "source": "sec",
                    "company_id": "102",
                    "name": "B",
                    "filings": [
                        {"filing_id": "fb", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-02-20"}
                    ],
                }
            ],
        },
        accounts={
            ("sec", "101"): [{"account": "Assets", "label": "Assets", "version": "us-gaap/2025"}],
            ("sec", "102"): [{"account": "Assets", "label": "Assets", "version": "us-gaap/2025"}],
        },
        values={
            ("sec", "101", "Assets"): [
                {"filing_id": "fa", "version": "us-gaap/2025", "period": "2025-12-31", "quarters": "0", "unit": "USD", "segments": "", "coreg": "", "value": "500"}
            ],
            ("sec", "102", "Assets"): [
                {"filing_id": "fb", "version": "us-gaap/2025", "period": "2025-12-31", "quarters": "0", "unit": "USD", "segments": "", "coreg": "", "value": "1200"}
            ],
        },
    )
    q = (
        "According to their 10-K filings, which of these companies had the highest total "
        "assets at 2025-12-31? A (CIK 101); B (CIK 102). Answer with the CIK."
    )
    resp = baseline.answer_lexical(tb, q, use_glossary=True)
    assert resp["status"] == "answered"
    assert resp["company"] == "102"
    assert resp["value"] is None
    assert resp["evidence"] == [{"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"}]
    assert grade.parse_response(json.dumps(resp)) is not None

    # Only 1 company in comparison -> no_answer
    q_one = "Which had the highest total assets at 2025-12-31? A (CIK 101)."
    assert baseline.answer_lexical(tb, q_one) == baseline.answer_floor()

    # Tie -> no_answer
    tb._values[("sec", "102", "Assets")][0]["value"] = "500"
    assert baseline.answer_lexical(tb, q) == baseline.answer_floor()

    # Missing company in store -> BaselineError naming the identifier (even if first company lacks account)
    q_miss_store = "Which had the highest total assets at 2025-12-31? A (CIK 101); C (CIK 999)."
    with pytest.raises(baseline.BaselineError, match="999"):
        baseline.answer_lexical(tb, q_miss_store)

    # Company present in store but missing account -> no_answer
    tb._companies["103"] = [
        {
            "source": "sec",
            "company_id": "103",
            "name": "C",
            "filings": [
                {"filing_id": "fc", "form": "10-K", "fiscal_year": "2025", "period": "2025-12-31", "filed": "2026-02-20"}
            ],
        }
    ]
    q_miss_acct = "Which had the highest total assets at 2025-12-31? A (CIK 101); C (CIK 103)."
    assert baseline.answer_lexical(tb, q_miss_acct) == baseline.answer_floor()


# ------------------------------------------------------------------ load_questions validation


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json\n",
        '{"id": "q1", "question": NaN}\n',
        '{"id": "q1", "id": "q2", "question": "x"}\n',
        '["not", "dict"]\n',
        '{"id": "q1", "question": "x", "extra": 1}\n',
        '{"id": 123, "question": "x"}\n',
        '{"id": "   ", "question": "x"}\n',
        '{"id": "q1", "question": 123}\n',
        '{"id": "q1", "question": "   "}\n',
        '{"id": "q1", "question": "a"}\n{"id": "q1", "question": "b"}\n',
    ],
)
def test_load_questions_rejects_invalid_files(tmp_path: Path, content: str) -> None:
    p = tmp_path / "questions.jsonl"
    p.write_text(content, encoding="utf-8", newline="\n")
    with pytest.raises(baseline.BaselineError):
        baseline.load_questions(p)


def test_load_questions_missing_file_and_strict_json_and_immutability(tmp_path: Path) -> None:
    assert baseline.ROOT == REPO
    with pytest.raises(baseline.BaselineError):
        baseline.load_questions(tmp_path / "does-not-exist.jsonl")
    with pytest.raises(ValueError):
        baseline._strict_json_loads('{"x": NaN}')

    qty = baseline.QuantitySpec("assets", "2025-12-31", "instant")
    pq = baseline.ParsedQuestion("sec", ("1",), None, True, False, (qty,), False)
    am = baseline.AccountMatch("Assets", "Assets", 1.0, "", "", "us-gaap/2025")
    vr = baseline.ValueResult("1", (("sec-fsds-2026q1", "Assets", "2025-12-31"),))
    for obj, field in ((qty, "phrase"), (pq, "source"), (am, "account"), (vr, "value")):
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, "mutated")


# ------------------------------------------------------------------ CLI, runner & file access rules


def test_run_baseline_validation_and_end_to_end_lexical_and_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dev_dir = tmp_path / "benchmark" / "v1" / "dev"
    dev_dir.mkdir(parents=True)
    questions = [
        {"id": "q1-ç", "question": "According to the 10-K filing of ACME (CIK 1001), what were its total assets at 2025-12-31?"},
        {"id": "q2", "question": "According to the consolidated 2025 annual statements (DFP) of BETA S.A. (CNPJ 11.111.111/0001-11), what were its total current assets at 2025-12-31?"},
    ]
    (dev_dir / "questions.jsonl").write_text(
        "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in questions),
        encoding="utf-8",
        newline="\n",
    )
    (dev_dir / "answers.jsonl").write_text("MUST NOT BE OPENED\n", encoding="utf-8", newline="\n")
    inputs_dir = tmp_path / "benchmark" / "v1" / "inputs"
    inputs_dir.mkdir(parents=True)
    (inputs_dir / "facts.csv").write_text("MUST NOT BE OPENED\n", encoding="utf-8", newline="\n")

    # Synthetic exam dir inside tmp_path ONLY (never touches real benchmark/v1/exam)
    exam_dir = tmp_path / "benchmark" / "v1" / "exam"
    exam_dir.mkdir(parents=True)
    (exam_dir / "questions.jsonl").write_text(
        json.dumps({"id": "e1", "question": "Total assets of X (CIK 1) at 2025-12-31?"}) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    db_path = tmp_path / "store.duckdb"
    _build_tiny_store(db_path)

    # Track ALL file opens (builtins.open, io.open, Path.read_text, Path.open, etc.) via audit hook
    opened: list[str] = []
    audit_active = True

    def audit_hook(event: str, args: tuple[Any, ...]) -> None:
        if not audit_active or event != "open":
            return
        path_arg = args[0]
        if isinstance(path_arg, (str, Path)):
            path_str = str(path_arg)
            opened.append(path_str)
            if "answers.jsonl" in path_str or "inputs" in Path(path_str).parts:
                raise AssertionError(f"forbidden file opened: {path_str}")

    sys.addaudithook(audit_hook)
    try:
        # Prove the audit hook catches Path.read_text on forbidden files
        with pytest.raises(AssertionError, match="forbidden file opened"):
            (dev_dir / "answers.jsonl").read_text(encoding="utf-8")
        opened.clear()

        # Direct validation errors (including invalid split even when its folder exists)
        bad_dir = tmp_path / "benchmark" / "v1" / "bad"
        bad_dir.mkdir(parents=True)
        (bad_dir / "questions.jsonl").write_text(
            json.dumps({"id": "b1", "question": "Total assets of X (CIK 1) at 2025-12-31?"}) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        with pytest.raises(baseline.BaselineError):
            baseline.run_baseline(tmp_path, "bad", "dev", db_path, tmp_path / "x.jsonl", False, False)
        with pytest.raises(baseline.BaselineError):
            baseline.run_baseline(tmp_path, "floor", "bad", db_path, tmp_path / "x.jsonl", False, False)
        with pytest.raises(baseline.BaselineError):
            baseline.run_baseline(tmp_path, "lexical", "dev", tmp_path / "missing.duckdb", tmp_path / "x.jsonl", False, False)

        # exam without --confirm-exam refused; with --confirm-exam allowed on synthetic tmp_path
        rc_exam = baseline.main(
            ["--system", "floor", "--split", "exam", "--store", str(db_path), "--out", str(tmp_path / "ex.jsonl")],
            root=tmp_path,
        )
        assert rc_exam == 1
        assert "ERROR:" in capsys.readouterr().err
        assert not (tmp_path / "ex.jsonl").exists()

        rc_exam_ok = baseline.main(
            ["--system", "floor", "--split", "exam", "--confirm-exam", "--store", str(db_path), "--out", str(tmp_path / "ex_ok.jsonl")],
            root=tmp_path,
        )
        assert rc_exam_ok == 0
        assert "Wrote 1 responses" in capsys.readouterr().out

        # floor with --no-glossary refused
        rc_ng = baseline.main(
            ["--system", "floor", "--no-glossary", "--split", "dev", "--store", str(db_path), "--out", str(tmp_path / "ng.jsonl")],
            root=tmp_path,
        )
        assert rc_ng == 1
        capsys.readouterr()

        # floor succeeds without opening store, creates multi-level nested parent directory, preserves UTF-8
        out_floor = tmp_path / "nested" / "sub" / "floor.jsonl"
        rc_floor = baseline.main(
            ["--system", "floor", "--split", "dev", "--store", str(tmp_path / "nonexistent.duckdb"), "--out", str(out_floor)],
            root=tmp_path,
        )
        assert rc_floor == 0
        assert "Wrote 2 responses" in capsys.readouterr().out
        raw_floor = out_floor.read_text(encoding="utf-8")
        assert "q1-ç" in raw_floor
        floor_lines = [json.loads(line) for line in raw_floor.splitlines()]
        assert [r["id"] for r in floor_lines] == ["q1-ç", "q2"]
        assert all(grade.parse_response(r["response"]).status == "no_answer" for r in floor_lines)

        # existing --out refused early with BaselineError (even before reading questions.jsonl)
        with pytest.raises(baseline.BaselineError, match="already exists"):
            baseline.run_baseline(tmp_path / "empty_root", "floor", "dev", db_path, out_floor, False, False)
        with pytest.raises(baseline.BaselineError, match="already exists"):
            baseline.run_baseline(tmp_path, "lexical", "dev", db_path, out_floor, False, False)
        assert (
            baseline.main(
                ["--system", "floor", "--split", "dev", "--store", str(db_path), "--out", str(out_floor)],
                root=tmp_path,
            )
            == 1
        )
        capsys.readouterr()

        # lexical with glossary answers BOTH SEC and CVM
        out_lex1 = tmp_path / "lex1.jsonl"
        out_lex2 = tmp_path / "lex2.jsonl"
        assert (
            baseline.main(
                ["--system", "lexical", "--split", "dev", "--store", str(db_path), "--out", str(out_lex1)],
                root=tmp_path,
            )
            == 0
        )
        assert (
            baseline.main(
                ["--system", "lexical", "--split", "dev", "--store", str(db_path), "--out", str(out_lex2)],
                root=tmp_path,
            )
            == 0
        )
        assert out_lex1.read_bytes() == out_lex2.read_bytes()
        assert "q1-ç" in out_lex1.read_text(encoding="utf-8")
        lex_rows = {
            json.loads(line)["id"]: grade.parse_response(json.loads(line)["response"])
            for line in out_lex1.read_text(encoding="utf-8").splitlines()
        }
        assert lex_rows["q1-ç"].status == "answered" and lex_rows["q1-ç"].value == "5000"
        assert lex_rows["q2"].status == "answered" and lex_rows["q2"].value == "250000"

        # lexical --no-glossary answers SEC (q1-ç) and gives no_answer on Portuguese CVM (q2)
        out_lex_ng = tmp_path / "lex_ng.jsonl"
        assert (
            baseline.main(
                ["--system", "lexical", "--no-glossary", "--split", "dev", "--store", str(db_path), "--out", str(out_lex_ng)],
                root=tmp_path,
            )
            == 0
        )
        ng_rows = {
            json.loads(line)["id"]: grade.parse_response(json.loads(line)["response"])
            for line in out_lex_ng.read_text(encoding="utf-8").splitlines()
        }
        assert ng_rows["q1-ç"].status == "answered" and ng_rows["q1-ç"].value == "5000"
        assert ng_rows["q2"].status == "no_answer"

        assert any("questions.jsonl" in p for p in opened)
        assert not any("answers.jsonl" in p or "facts.csv" in p for p in opened)
    finally:
        audit_active = False


def test_write_failure_and_mid_run_collision_leave_no_partial_or_temp_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dev_dir = tmp_path / "benchmark" / "v1" / "dev"
    dev_dir.mkdir(parents=True)
    questions = [
        {"id": f"q{i:02d}", "question": f"Total assets of X (CIK {i}) at 2025-12-31?"}
        for i in range(1, 21)
    ]
    (dev_dir / "questions.jsonl").write_text(
        "".join(json.dumps(q) + "\n" for q in questions),
        encoding="utf-8",
        newline="\n",
    )

    # 1) Partial write raising OSError(28): rc=1 and ZERO files left (neither --out nor temp)
    out_dir = tmp_path / "out_fail"
    out_path = out_dir / "floor.jsonl"
    real_open = builtins.open

    class PartialFailWriter:
        def __init__(self, inner: Any) -> None:
            self._inner = inner

        def __enter__(self) -> PartialFailWriter:
            return self

        def __exit__(self, *args: Any) -> None:
            self._inner.close()

        def write(self, data: str) -> int:
            self._inner.write(data[: len(data) // 3])
            self._inner.flush()
            raise OSError(28, "No space left on device")

    def failing_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        handle = real_open(file, mode, *args, **kwargs)
        if any(m in mode for m in ("w", "x")) and Path(file).parent == out_dir:
            return PartialFailWriter(handle)
        return handle

    monkeypatch.setattr(builtins, "open", failing_open)
    rc = baseline.main(
        ["--system", "floor", "--split", "dev", "--store", str(tmp_path / "unused.duckdb"), "--out", str(out_path)],
        root=tmp_path,
    )
    assert rc == 1
    assert "No space left on device" in capsys.readouterr().err
    assert not out_path.exists()
    assert list(out_dir.iterdir()) == []
    monkeypatch.undo()

    # 2) Pre-existing --out appearing during the run: never overwritten, no temp files left
    race_dir = tmp_path / "out_race"
    race_out = race_dir / "floor.jsonl"
    orig_answer_floor = baseline.answer_floor

    def racing_answer_floor() -> dict[str, Any]:
        if not race_out.exists():
            race_dir.mkdir(parents=True, exist_ok=True)
            race_out.write_text("KEEP_ME\n", encoding="utf-8", newline="\n")
        return orig_answer_floor()

    monkeypatch.setattr(baseline, "answer_floor", racing_answer_floor)
    rc_race = baseline.main(
        ["--system", "floor", "--split", "dev", "--store", str(tmp_path / "unused.duckdb"), "--out", str(race_out)],
        root=tmp_path,
    )
    assert rc_race == 1
    assert "already exists" in capsys.readouterr().err
    assert race_out.read_text(encoding="utf-8") == "KEEP_ME\n"
    assert list(race_dir.iterdir()) == [race_out]


def test_corrupted_scale_date_or_missing_company_aborts_run_without_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dev_dir = tmp_path / "benchmark" / "v1" / "dev"
    dev_dir.mkdir(parents=True)

    # 1) Unknown CVM scale 'MILHAO' stops run with rc=1 and no --out
    db_scale = tmp_path / "bad_scale.duckdb"
    _build_tiny_store(db_scale)
    con = duckdb.connect(str(db_scale))
    con.execute("UPDATE cvm_line SET ESCALA_MOEDA = 'MILHAO'")
    con.close()
    (dev_dir / "questions.jsonl").write_text(
        json.dumps(
            {
                "id": "q_scale",
                "question": "According to the consolidated 2025 annual statements (DFP) of BETA S.A. (CNPJ 11.111.111/0001-11), what were its total current assets at 2025-12-31?",
            }
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    out_scale = tmp_path / "out_scale.jsonl"
    rc_scale = baseline.main(
        ["--system", "lexical", "--split", "dev", "--store", str(db_scale), "--out", str(out_scale)],
        root=tmp_path,
    )
    assert rc_scale == 1
    assert "MILHAO" in capsys.readouterr().err
    assert not out_scale.exists()

    # 2) Invalid period_start '2025-13-99' stops run with rc=1 and no --out
    db_date = tmp_path / "bad_date.duckdb"
    _build_tiny_store(db_date)
    con = duckdb.connect(str(db_date))
    con.execute(
        """
        INSERT INTO cvm_line VALUES
        ('cvm-dfp-2025','DRE','con','11.111.111/0001-11','2025-12-31','1',
         'BETA S.A.','0001','DF con - DRE','REAL','MIL','ÚLTIMO',
         '2025-13-99','2025-12-31','3.11','Lucro Consolidado','100.0000','S')
        """
    )
    con.close()
    (dev_dir / "questions.jsonl").write_text(
        json.dumps(
            {
                "id": "q_date",
                "question": "According to the consolidated 2025 annual statements (DFP) of BETA S.A. (CNPJ 11.111.111/0001-11), what was its consolidated income for the fiscal year ended 2025-12-31?",
            }
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    out_date = tmp_path / "out_date.jsonl"
    rc_date = baseline.main(
        ["--system", "lexical", "--split", "dev", "--store", str(db_date), "--out", str(out_date)],
        root=tmp_path,
    )
    assert rc_date == 1
    assert "2025-13-99" in capsys.readouterr().err
    assert not out_date.exists()

    # 3) Company absent from store stops run with rc=1 and no --out
    (dev_dir / "questions.jsonl").write_text(
        json.dumps(
            {
                "id": "q_missing_co",
                "question": "According to the 10-K filing of GHOST (CIK 99999999), what were its total assets at 2025-12-31?",
            }
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    out_missing = tmp_path / "out_missing.jsonl"
    rc_missing = baseline.main(
        ["--system", "lexical", "--split", "dev", "--store", str(db_date), "--out", str(out_missing)],
        root=tmp_path,
    )
    assert rc_missing == 1
    assert "99999999" in capsys.readouterr().err
    assert not out_missing.exists()


@pytest.mark.parametrize("omitted", ["--system", "--split", "--store", "--out"])
def test_main_requires_each_mandatory_flag(omitted: str) -> None:
    pairs = [
        ("--system", "floor"),
        ("--split", "dev"),
        ("--store", "s.duckdb"),
        ("--out", "o.jsonl"),
    ]
    argv = [tok for flag, val in pairs if flag != omitted for tok in (flag, val)]
    with pytest.raises(SystemExit) as exc:
        baseline.main(argv)
    assert exc.value.code == 2


def test_cli_script_entrypoint_refuses_missing_required_args() -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "baseline.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2


def test_benchmark_v1_v2_default_and_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    v1_dir = tmp_path / "benchmark" / "v1" / "dev"
    v2_dir = tmp_path / "benchmark" / "v2" / "dev"
    v3_dir = tmp_path / "benchmark" / "v3" / "dev"
    for d in (v1_dir, v2_dir, v3_dir):
        d.mkdir(parents=True)

    q_v1 = [
        {
            "id": "v1-q1",
            "question": "According to the 10-K filing of ACME (CIK 1001), what were its total assets at 2025-12-31?",
        }
    ]
    q_v2 = [
        {
            "id": "v2-q1",
            "question": "According to the consolidated 2025 annual statements (DFP) of BETA S.A. (CNPJ 11.111.111/0001-11), what were its total current assets at 2025-12-31?",
        },
        {
            "id": "v2-q2",
            "question": "Unparseable v2 phrasing for ACME.",
        },
    ]
    (v1_dir / "questions.jsonl").write_text(
        "".join(json.dumps(q) + "\n" for q in q_v1), encoding="utf-8", newline="\n"
    )
    (v2_dir / "questions.jsonl").write_text(
        "".join(json.dumps(q) + "\n" for q in q_v2), encoding="utf-8", newline="\n"
    )
    (v3_dir / "questions.jsonl").write_text(
        json.dumps({"id": "v3-q1", "question": "Total assets of ACME (CIK 1001) at 2025-12-31?"}) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    db_path = tmp_path / "store.duckdb"
    _build_tiny_store(db_path)

    # Default (omitted --benchmark) matches --benchmark v1 byte-for-byte
    out_def = tmp_path / "lex_default.jsonl"
    out_v1 = tmp_path / "lex_v1.jsonl"
    assert (
        baseline.main(
            ["--system", "lexical", "--split", "dev", "--store", str(db_path), "--out", str(out_def)],
            root=tmp_path,
        )
        == 0
    )
    assert (
        baseline.main(
            [
                "--benchmark",
                "v1",
                "--system",
                "lexical",
                "--split",
                "dev",
                "--store",
                str(db_path),
                "--out",
                str(out_v1),
            ],
            root=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert out_def.read_bytes() == out_v1.read_bytes()
    v1_rows = [json.loads(ln) for ln in out_v1.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in v1_rows] == ["v1-q1"]
    assert grade.parse_response(v1_rows[0]["response"]).value == "5000"

    # --benchmark v2 reads benchmark/v2/dev/questions.jsonl for both floor and lexical
    out_v2_floor = tmp_path / "floor_v2.jsonl"
    assert (
        baseline.main(
            [
                "--benchmark",
                "v2",
                "--system",
                "floor",
                "--split",
                "dev",
                "--store",
                str(tmp_path / "unused.duckdb"),
                "--out",
                str(out_v2_floor),
            ],
            root=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    v2_floor_rows = [json.loads(ln) for ln in out_v2_floor.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in v2_floor_rows] == ["v2-q1", "v2-q2"]
    assert all(grade.parse_response(r["response"]).status == "no_answer" for r in v2_floor_rows)

    out_v2_lex = tmp_path / "lex_v2.jsonl"
    assert (
        baseline.main(
            [
                "--benchmark",
                "v2",
                "--system",
                "lexical",
                "--split",
                "dev",
                "--store",
                str(db_path),
                "--out",
                str(out_v2_lex),
            ],
            root=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    v2_lex_rows = {
        json.loads(ln)["id"]: grade.parse_response(json.loads(ln)["response"])
        for ln in out_v2_lex.read_text(encoding="utf-8").splitlines()
    }
    assert v2_lex_rows["v2-q1"].status == "answered" and v2_lex_rows["v2-q1"].value == "250000"
    assert v2_lex_rows["v2-q2"].status == "no_answer"

    # Direct run_baseline default and benchmark="v2"
    out_api_v2 = tmp_path / "api_v2.jsonl"
    assert baseline.run_baseline(tmp_path, "floor", "dev", db_path, out_api_v2, False, False, benchmark="v2") == 2
    assert out_api_v2.read_bytes() == out_v2_floor.read_bytes()

    # Invalid benchmark raises BaselineError even when benchmark/v3 folder exists on disk
    for bad_bench in ("v3", "", "v0"):
        with pytest.raises(baseline.BaselineError):
            baseline.run_baseline(
                tmp_path, "floor", "dev", db_path, tmp_path / f"bad_{bad_bench}.jsonl", False, False, benchmark=bad_bench
            )
    assert not (tmp_path / "bad_v3.jsonl").exists()

    # CLI rejects invalid --benchmark
    with pytest.raises(SystemExit) as exc:
        baseline.main(
            [
                "--benchmark",
                "v3",
                "--system",
                "floor",
                "--split",
                "dev",
                "--store",
                str(db_path),
                "--out",
                str(tmp_path / "cli_v3.jsonl"),
            ],
            root=tmp_path,
        )
    assert exc.value.code == 2
