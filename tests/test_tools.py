"""Tests for scripts/tools.py using synthetic DuckDB stores."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import duckdb
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))
import store  # noqa: E402
import tools  # noqa: E402
from test_store import (  # noqa: E402
    CVM_BS_HEADER,
    CVM_FLOW_HEADER,
    SEC_NUM_HEADER,
    SEC_SUB_HEADER,
    SEC_TAG_HEADER,
    build_synthetic_repo,
)


def _make_rich_store(tmp_path: Path) -> Path:
    """Build a synthetic store covering SEC/CVM filings, accents, quotes, %, con/ind, >50 items."""
    sub_lines = ["\t".join(SEC_SUB_HEADER)]
    # Company with multiple filings AND a name change between filings + empty period on one filing
    sub_lines.append(
        "0001-26-000001\t1439725\tBIODESIX OLD INC\t2835\t10-Q\t20250930\t2025\tQ3\t20251110\t2025-11-10\t0\t1\t1"
    )
    sub_lines.append(
        "0001-26-000002\t1439725\tBIODESIX INC\t2835\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26\t0\t1\t1"
    )
    sub_lines.append(
        "0001-26-000003\t1439725\tBIODESIX INC\t2835\t8-K\t\t\t\t20260301\t2026-03-01\t0\t1\t1"
    )
    # Company with quotes, %, single quote, and accents in name
    sub_lines.append(
        '0002-26-000001\t2000001\t"CAFÉ 100% ""O\'Brien"" INC"\t7370\t10-K\t20251231\t2025\tFY\t20260220\t2026-02-20\t0\t1\t1'
    )
    # Company with German eszett (ß) to verify identical normalization of query and stored data
    sub_lines.append(
        "0003-26-000001\t3000001\tStraße SA\t7370\t10-K\t20251231\t2025\tFY\t20260220\t2026-02-20\t0\t1\t1"
    )
    # 55 companies sharing "BULKCORP" for >50 truncation tests;
    # first 50 also share "EXACTFIFTY" for exact-50 boundary tests.
    for idx in range(1, 56):
        marker = " EXACTFIFTY" if idx <= 50 else ""
        sub_lines.append(
            f"0099-26-{idx:06d}\t{9000000 + idx}\tBULKCORP{marker} {idx:02d} INC\t1000\t10-K\t20251231\t2025\tFY\t20260201\t2026-02-01\t0\t1\t1"
        )

    tag_lines = [
        "\t".join(SEC_TAG_HEADER),
        "AssetsCurrent\tus-gaap/2025\t0\t0\tmonetary\tI\tD\t\t",
        "CashAndCashEquivalentsAtCarryingValue\tus-gaap/2025\t0\t0\tmonetary\tI\tD\tCash and Cash Equivalents\t",
        'SpecialPctTag\tus-gaap/2025\t0\t0\tmonetary\tI\tD\t"Tax 100% ""Core"" O\'Brien"\t',
        "UnreportedTag\tus-gaap/2025\t0\t0\tmonetary\tI\tD\tAssets Current Unreported\t",
    ]
    for idx in range(1, 56):
        marker = " ExactFifty" if idx <= 50 else ""
        tag_lines.append(
            f"MetricTag{idx:02d}\tus-gaap/2025\t0\t0\tmonetary\tI\tD\tBulk{marker} Metric {idx:02d}\t"
        )

    num_lines = [
        "\t".join(SEC_NUM_HEADER),
        # Multiple rows for AssetsCurrent: USD, EUR, segment, coreg, empty value, duplicate row, different filing
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t50000\t",
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t50000\t",
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\tSegment=US\tSubCo\t12000\t",
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tEUR\t\t\t45000\t",
        "0001-26-000001\tAssetsCurrent\tus-gaap/2025\t20250930\t0\tUSD\t\t\t\t",
        "0001-26-000002\tCashAndCashEquivalentsAtCarryingValue\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000\t",
        "0001-26-000002\tSpecialPctTag\tus-gaap/2025\t20251231\t0\tUSD\t\t\t77\t",
        # Other company's tag (must not leak into 1439725)
        "0002-26-000001\tUnreportedTag\tus-gaap/2025\t20251231\t0\tUSD\t\t\t999\t",
    ]
    # 55 distinct accounts for company 9000001 (>50 accounts test)
    for idx in range(1, 56):
        num_lines.append(
            f"0099-26-000001\tMetricTag{idx:02d}\tus-gaap/2025\t20251231\t0\tUSD\t\t\t{idx}\t"
        )
    # 55 value rows for MetricTag01 on company 9000002 (>50 values test)
    for idx in range(1, 56):
        num_lines.append(
            f"0099-26-000002\tMetricTag01\tus-gaap/2025\t20251231\t0\tUSD\tSeg={idx:02d}\t\t{idx * 10}\t"
        )
    # Exactly 50 value rows for MetricTag02 on company 9000002 (exact-50 boundary test)
    for idx in range(1, 51):
        num_lines.append(
            f"0099-26-000002\tMetricTag02\tus-gaap/2025\t20251231\t0\tUSD\tSeg={idx:02d}\t\t{idx * 10}\t"
        )

    cvm_overrides = {
        ("cvm-dfp-2024", "BPA", "con"): [
            ";".join(CVM_BS_HEADER),
            "09.346.601/0001-25;2024-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;MIL;ÚLTIMO;2024-12-31;1.01;Ativo Circulante;12345.00;S",
        ],
        ("cvm-dfp-2025", "BPA", "con"): [
            ";".join(CVM_BS_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.01;Ativo Circulante;20000.00;S",
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;MIL;PENÚLTIMO;2024-12-31;1.01;Ativo Circulante;12345.00;S",
            '09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;UNIDADE;ÚLTIMO;2025-12-31;1.99;Participação 100% "A" O\'Brien;42.00;N',
        ],
        ("cvm-dfp-2025", "BPA", "ind"): [
            ";".join(CVM_BS_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF ind - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.01;Ativo Circulante;18000.00;S",
        ],
        ("cvm-dfp-2025", "BPP", "con"): [
            ";".join(CVM_BS_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPP;REAL;MIL;ÚLTIMO;2025-12-31;2.03;Patrimônio Líquido Consolidado;30000.00;S",
        ],
        ("cvm-dfp-2025", "DRE", "con"): [
            ";".join(CVM_FLOW_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - DRE;REAL;MIL;ÚLTIMO;2025-01-01;2025-12-31;3.11;Lucro/Prejuízo Consolidado do Período;4500.00;S",
        ],
    }

    root = build_synthetic_repo(
        tmp_path,
        sec_sub_lines=sub_lines,
        sec_num_lines=num_lines,
        sec_tag_lines=tag_lines,
        cvm_overrides=cvm_overrides,
    )
    db_path = root / "build" / "store.duckdb"
    assert store.main(["--out", str(db_path)], root=root) == 0
    return db_path


@pytest.fixture(scope="module")
def rich_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _make_rich_store(tmp_path_factory.mktemp("tools_repo"))


@pytest.fixture
def box(rich_db: Path) -> tools.Toolbox:
    tb = tools.Toolbox(rich_db)
    yield tb
    tb.close()


# ---- TOOLS specification

def test_tools_definitions_and_neutral_descriptions() -> None:
    names = [t["name"] for t in tools.TOOLS]
    assert names == ["find_company", "search_accounts", "get_values", "calculate"]
    # Must be JSON-serializable
    serialized = json.dumps(tools.TOOLS)
    assert isinstance(serialized, str)

    forbidden_hints = (
        "warning", "be careful", "remember to", "multiply", "duplicate",
        "trap", "tip:", "choose", "watch out",
    )
    by_name = {t["name"]: t for t in tools.TOOLS}
    for item in tools.TOOLS:
        assert set(item.keys()) == {"name", "description", "input_schema"}
        assert isinstance(item["description"], str) and len(item["description"]) > 20
        schema = item["input_schema"]
        assert schema["type"] == "object"
        assert schema.get("additionalProperties") is False
        assert "required" in schema and "properties" in schema
        lower_desc = item["description"].lower()
        for word in forbidden_hints:
            assert word not in lower_desc, f"Tool {item['name']} description leaks advice: {word!r}"

    # Descriptions must explain each field and its possible values, not merely list names
    fc_desc = by_name["find_company"]["description"]
    for token in ("fiscal_year", "period", "filed", "YYYY-MM-DD", "DFP", "accession"):
        assert token in fc_desc, f"find_company description missing explanation for {token!r}"

    sa_desc = by_name["search_accounts"]["description"]
    for token in ("label", "version", "statement", "BPA", "BPP", "DRE", "DFC_MD", "DFC_MI", "scope", "consolidated", "individual"):
        assert token in sa_desc, f"search_accounts description missing explanation for {token!r}"

    gv_desc = by_name["get_values"]["description"]
    for token in (
        "period", "quarters", "unit", "segments", "coreg", "co-registrant",
        "version", "statement", "scope", "label", "filing_period", "order",
        "ÚLTIMO", "PENÚLTIMO", "period_start", "period_end", "scale", "MIL",
        "UNIDADE", "currency", "REAL",
    ):
        assert token in gv_desc, f"get_values description missing explanation for {token!r}"


# ---- Argument and dispatch validation

@pytest.mark.parametrize(
    "name,args",
    [
        ("unknown_tool", {}),
        ("find_company", None),
        ("find_company", []),
        ("find_company", {}),
        ("find_company", {"query": "1439725", "extra": "x"}),
        ("find_company", {"query": 1439725}),
        ("find_company", {"query": True}),
        ("find_company", {"query": ""}),
        ("find_company", {"query": "   "}),
        ("find_company", {"query": "\u0301"}),
        ("find_company", {"query": " \u0300\u0301 "}),
        ("find_company", {"query": "\ud800"}),
        ("search_accounts", {"source": "sec", "company_id": "1439725"}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": "", "extra": "x"}),
        ("search_accounts", {"source": "sec", "company_id": 1439725, "text": ""}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": None}),
        ("search_accounts", {"source": "br", "company_id": "1439725", "text": ""}),
        ("search_accounts", {"source": "SEC", "company_id": "1439725", "text": ""}),
        ("search_accounts", {"source": "sec", "company_id": "\ud800", "text": ""}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": "\ud800"}),
        ("get_values", {"source": "sec", "company_id": "1439725"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "Assets", "extra": 1}),
        ("get_values", {"source": "invalid", "company_id": "1439725", "account": "Assets"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": 123}),
        ("get_values", {"source": "sec", "company_id": "\ud800", "account": "Assets"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "\ud800"}),
        ("calculate", {}),
        ("calculate", {"expression": "1+1", "extra": "x"}),
        ("calculate", {"expression": 42}),
        ("calculate", {"expression": False}),
        ("calculate", {"expression": "1+\ud800"}),
    ],
)
def test_invalid_calls_raise_tool_error(box: tools.Toolbox, name: str, args: object) -> None:
    with pytest.raises(tools.ToolError) as exc_info:
        box.call(name, args)  # type: ignore[arg-type]
    assert str(exc_info.value).strip() != ""


# ---- find_company

def test_find_company_sec_by_exact_id_with_multiple_filings(box: tools.Toolbox) -> None:
    res = box.call("find_company", {"query": "1439725"})
    assert json.dumps(res)
    assert res["total"] == 1
    assert res["truncated"] is False
    assert len(res["companies"]) == 1

    comp = res["companies"][0]
    assert comp["source"] == "sec"
    assert comp["company_id"] == "1439725"
    assert comp["name"] == "BIODESIX INC"
    assert comp["filings"] == [
        {
            "filing_id": "0001-26-000003",
            "form": "8-K",
            "fiscal_year": "",
            "period": "",
            "filed": "2026-03-01",
        },
        {
            "filing_id": "0001-26-000001",
            "form": "10-Q",
            "fiscal_year": "2025",
            "period": "2025-09-30",
            "filed": "2025-11-10",
        },
        {
            "filing_id": "0001-26-000002",
            "form": "10-K",
            "fiscal_year": "2025",
            "period": "2025-12-31",
            "filed": "2026-02-26",
        },
    ]


def test_find_company_matches_former_name_on_multi_filing_company(box: tools.Toolbox) -> None:
    res = box.call("find_company", {"query": "biodesix old"})
    assert res["total"] == 1
    assert res["companies"][0]["company_id"] == "1439725"
    assert len(res["companies"][0]["filings"]) == 3


def test_find_company_cvm_by_id_and_accent_insensitive_name(box: tools.Toolbox) -> None:
    by_id = box.call("find_company", {"query": "09.346.601/0001-25"})
    assert by_id["total"] == 1
    assert by_id["truncated"] is False
    comp = by_id["companies"][0]
    assert comp == {
        "source": "cvm",
        "company_id": "09.346.601/0001-25",
        "name": "B3 S.A. - Brasil, Bolsa, Balcão",
        "filings": [
            {"filing_id": "cvm-dfp-2024", "form": "DFP", "period": "2024-12-31"},
            {"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2025-12-31"},
        ],
    }

    by_name = box.call("find_company", {"query": "BALCAO"})
    assert by_name == by_id


def test_find_company_special_characters_quotes_and_percent(box: tools.Toolbox) -> None:
    # '%' must NOT behave as a SQL LIKE wildcard
    pct = box.call("find_company", {"query": "%"})
    assert pct["total"] == 1
    assert pct["companies"][0]["company_id"] == "2000001"

    # Accents + quotes + single quote + percent
    combo = box.call("find_company", {"query": 'cafe 100% "o\'brien"'})
    assert combo["total"] == 1
    assert combo["companies"][0]["company_id"] == "2000001"

    # SQL injection payload returns 0 matches cleanly
    inj = box.call("find_company", {"query": "' OR '1'='1"})
    assert inj == {"companies": [], "total": 0, "truncated": False}


def test_find_company_truncates_at_50_with_deterministic_order(box: tools.Toolbox) -> None:
    r1 = box.call("find_company", {"query": "BULKCORP"})
    r2 = box.call("find_company", {"query": "BULKCORP"})
    assert r1 == r2
    assert r1["total"] == 55
    assert r1["truncated"] is True
    assert len(r1["companies"]) == 50
    ids = [c["company_id"] for c in r1["companies"]]
    assert ids == sorted(ids)


def test_find_company_exactly_50_is_not_truncated(box: tools.Toolbox) -> None:
    res = box.call("find_company", {"query": "EXACTFIFTY"})
    assert res["total"] == 50
    assert res["truncated"] is False
    assert len(res["companies"]) == 50


@pytest.mark.parametrize("query", ["Straße", "straße", "Strasse", "STRASSE"])
def test_find_company_normalizes_query_and_data_identically(
    box: tools.Toolbox, query: str
) -> None:
    res = box.call("find_company", {"query": query})
    assert res["total"] == 1
    assert res["truncated"] is False
    assert res["companies"][0]["company_id"] == "3000001"
    assert res["companies"][0]["name"] == "Straße SA"


# ---- search_accounts

def test_search_accounts_sec_splits_camel_case_and_requires_all_words(box: tools.Toolbox) -> None:
    # AssetsCurrent has empty tlabel; must still match via CamelCase split in any word order
    r1 = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "current assets"})
    assert r1 == {
        "accounts": [{"account": "AssetsCurrent", "label": "", "version": "us-gaap/2025"}],
        "total": 1,
        "truncated": False,
    }

    # Exact tag name also matches
    r_exact = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "AssetsCurrent"})
    assert r_exact == r1

    # Cross-word substring "hand" (Cas[hAnd]Cash) must NOT match CashAndCashEquivalents
    r_cross = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "hand"})
    assert r_cross == {"accounts": [], "total": 0, "truncated": False}

    # Must require ALL words, not ANY
    r_missing = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "assets missingword"})
    assert r_missing == {"accounts": [], "total": 0, "truncated": False}

    # Empty text lists all accounts reported by this company (excluding UnreportedTag)
    r_all = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": ""})
    assert r_all["total"] == 3
    assert r_all["truncated"] is False
    assert [a["account"] for a in r_all["accounts"]] == [
        "AssetsCurrent",
        "CashAndCashEquivalentsAtCarryingValue",
        "SpecialPctTag",
    ]

    # Quotes and '%' in SEC label are matched literally
    r_sec_pct = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": '100% "core" o\'brien'})
    assert r_sec_pct == {
        "accounts": [
            {
                "account": "SpecialPctTag",
                "label": 'Tax 100% "Core" O\'Brien',
                "version": "us-gaap/2025",
            }
        ],
        "total": 1,
        "truncated": False,
    }


def test_search_accounts_cvm_accents_quotes_percent_and_scopes(box: tools.Toolbox) -> None:
    # Accent-insensitive and case-insensitive multi-word match
    r_eq = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": "patrimonio liquido"})
    assert r_eq == {
        "accounts": [
            {
                "account": "2.03",
                "label": "Patrimônio Líquido Consolidado",
                "statement": "BPP",
                "scope": "con",
            }
        ],
        "total": 1,
        "truncated": False,
    }

    # Both con and ind scopes returned for 1.01
    r_cur = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": "ativo circulante"})
    assert r_cur["total"] == 2
    assert [(a["statement"], a["scope"]) for a in r_cur["accounts"]] == [("BPA", "con"), ("BPA", "ind")]

    # Quotes and '%' treated literally
    r_pct = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": '% "a" o\'brien'})
    assert r_pct["total"] == 1
    assert r_pct["accounts"][0]["account"] == "1.99"

    # Empty text lists all accounts of that company
    r_all = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": ""})
    assert r_all["total"] == 5
    assert r_all["truncated"] is False


def test_search_accounts_truncates_at_50(box: tools.Toolbox) -> None:
    res = box.call("search_accounts", {"source": "sec", "company_id": "9000001", "text": "bulk metric"})
    assert res["total"] == 55
    assert res["truncated"] is True
    assert len(res["accounts"]) == 50
    assert [a["account"] for a in res["accounts"]] == [f"MetricTag{i:02d}" for i in range(1, 51)]


def test_search_accounts_exactly_50_is_not_truncated(box: tools.Toolbox) -> None:
    res = box.call("search_accounts", {"source": "sec", "company_id": "9000001", "text": "exactfifty"})
    assert res["total"] == 50
    assert res["truncated"] is False
    assert len(res["accounts"]) == 50


# ---- get_values

def test_get_values_sec_returns_raw_rows_with_iso_dates(box: tools.Toolbox) -> None:
    res = box.call("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent"})
    assert json.dumps(res)
    assert res["total"] == 5
    assert res["truncated"] is False
    # Includes duplicate row, segment/coreg row, EUR row, and empty value row — NO filtering
    assert res["values"] == [
        {
            "filing_id": "0001-26-000001",
            "version": "us-gaap/2025",
            "period": "2025-09-30",
            "quarters": "0",
            "unit": "USD",
            "segments": "",
            "coreg": "",
            "value": "",
        },
        {
            "filing_id": "0001-26-000002",
            "version": "us-gaap/2025",
            "period": "2025-12-31",
            "quarters": "0",
            "unit": "EUR",
            "segments": "",
            "coreg": "",
            "value": "45000",
        },
        {
            "filing_id": "0001-26-000002",
            "version": "us-gaap/2025",
            "period": "2025-12-31",
            "quarters": "0",
            "unit": "USD",
            "segments": "",
            "coreg": "",
            "value": "50000",
        },
        {
            "filing_id": "0001-26-000002",
            "version": "us-gaap/2025",
            "period": "2025-12-31",
            "quarters": "0",
            "unit": "USD",
            "segments": "",
            "coreg": "",
            "value": "50000",
        },
        {
            "filing_id": "0001-26-000002",
            "version": "us-gaap/2025",
            "period": "2025-12-31",
            "quarters": "0",
            "unit": "USD",
            "segments": "Segment=US",
            "coreg": "SubCo",
            "value": "12000",
        },
    ]


def test_get_values_cvm_returns_raw_rows_without_scaling_or_filtering(box: tools.Toolbox) -> None:
    res = box.call("get_values", {"source": "cvm", "company_id": "09.346.601/0001-25", "account": "1.01"})
    assert res["total"] == 4
    assert res["truncated"] is False
    # Includes 2024 & 2025, con & ind, ÚLTIMO & PENÚLTIMO; MIL values NOT multiplied by 1000
    assert res["values"] == [
        {
            "source_id": "cvm-dfp-2024",
            "statement": "BPA",
            "scope": "con",
            "label": "Ativo Circulante",
            "filing_period": "2024-12-31",
            "order": "ÚLTIMO",
            "period_start": "",
            "period_end": "2024-12-31",
            "scale": "MIL",
            "currency": "REAL",
            "value": "12345.00",
        },
        {
            "source_id": "cvm-dfp-2025",
            "statement": "BPA",
            "scope": "con",
            "label": "Ativo Circulante",
            "filing_period": "2025-12-31",
            "order": "PENÚLTIMO",
            "period_start": "",
            "period_end": "2024-12-31",
            "scale": "MIL",
            "currency": "REAL",
            "value": "12345.00",
        },
        {
            "source_id": "cvm-dfp-2025",
            "statement": "BPA",
            "scope": "con",
            "label": "Ativo Circulante",
            "filing_period": "2025-12-31",
            "order": "ÚLTIMO",
            "period_start": "",
            "period_end": "2025-12-31",
            "scale": "MIL",
            "currency": "REAL",
            "value": "20000.00",
        },
        {
            "source_id": "cvm-dfp-2025",
            "statement": "BPA",
            "scope": "ind",
            "label": "Ativo Circulante",
            "filing_period": "2025-12-31",
            "order": "ÚLTIMO",
            "period_start": "",
            "period_end": "2025-12-31",
            "scale": "MIL",
            "currency": "REAL",
            "value": "18000.00",
        },
    ]

    # DRE row has period_start populated
    dre = box.call("get_values", {"source": "cvm", "company_id": "09.346.601/0001-25", "account": "3.11"})
    assert dre["total"] == 1
    assert dre["values"][0]["period_start"] == "2025-01-01"
    assert dre["values"][0]["period_end"] == "2025-12-31"


def test_get_values_truncates_at_50(box: tools.Toolbox) -> None:
    res = box.call("get_values", {"source": "sec", "company_id": "9000002", "account": "MetricTag01"})
    assert res["total"] == 55
    assert res["truncated"] is True
    assert len(res["values"]) == 50


def test_get_values_exactly_50_is_not_truncated(box: tools.Toolbox) -> None:
    res = box.call("get_values", {"source": "sec", "company_id": "9000002", "account": "MetricTag02"})
    assert res["total"] == 50
    assert res["truncated"] is False
    assert len(res["values"]) == 50


# ---- calculate

@pytest.mark.parametrize(
    "expr,expected",
    [
        ("2 + 3 * 4", "14"),
        (" 1+1", "2"),
        ("\t2", "2"),
        ("   ( 3 + 4 ) * 2  ", "14"),
        ("1e38", "1" + "0" * 38),
        ("1e49", "1" + "0" * 49),
        ("1e38 + 0.5", "1" + "0" * 38 + ".5"),
        ("(2 + 3) * 4", "20"),
        ("-5 + +2", "-3"),
        ("0.1 + 0.2", "0.3"),
        ("10 / 4", "2.5"),
        ("10 / 2", "5"),
        ("1 / 3", "0.333333333333"),
        ("1000000 * 1", "1000000"),
        ("-1 / 100000000000000", "0"),
        ("(1000000000000000000000000000000 + 1) - 1000000000000000000000000000000", "1"),
        ("123456789012345678901234567890 + 0.123456789012", "123456789012345678901234567890.123456789012"),
        ("0", "0"),
        ("1+" * 249 + "1+1", "251"),  # exactly 500 characters (249*2 + 3 = 501? Wait: 248*2 + 3 = 499; let's test 500 below)
    ],
)
def test_calculate_valid_expressions(box: tools.Toolbox, expr: str, expected: str) -> None:
    if len(expr) > 500:
        expr = "1+" * 248 + "10+1"  # 496 + 4 = 500 chars -> 248 + 11 = 259
        expected = "259"
    assert len(expr) <= 500
    assert box.call("calculate", {"expression": expr}) == {"result": expected}


def test_calculate_accepts_exact_500_chars_and_rejects_501(box: tools.Toolbox) -> None:
    expr_500 = "1" + "+0" * 249 + " "  # 1 + 498 + 1 = 500
    assert len(expr_500) == 500
    assert box.call("calculate", {"expression": expr_500}) == {"result": "1"}

    expr_501 = expr_500 + " "
    assert len(expr_501) == 501
    with pytest.raises(tools.ToolError):
        box.call("calculate", {"expression": expr_501})


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "   ",
        "1 / 0",
        "10 / (5 - 5)",
        "2 ** 3",
        "x + 1",
        "abs(-1)",
        "__import__('os').system('echo hi')",
        "5 // 2",
        "5 % 2",
        "1 | 2",
        "~1",
        "True + 1",
        "False",
        "None",
        "'1' + '2'",
        "1 +",
        "()",
        "1, 2",
        "0x10",
        "1+1 # hi",
        "1+\\\n2",
        "1_000*2",
        "1e999999",
    ],
)
def test_calculate_rejects_disallowed_or_invalid_expressions(box: tools.Toolbox, expr: str) -> None:
    with pytest.raises(tools.ToolError):
        box.call("calculate", {"expression": expr})


# ---- Read-only guarantee

def test_toolbox_opens_read_only_and_never_modifies_store(tmp_path: Path) -> None:
    db_path = _make_rich_store(tmp_path)
    before_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()

    with tools.Toolbox(db_path) as tb:
        tb.call("find_company", {"query": "1439725"})
        tb.call("find_company", {"query": "'; DROP TABLE sec_sub; --"})
        tb.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "assets"})
        tb.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": "ativo"})
        tb.call("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent"})
        tb.call("get_values", {"source": "cvm", "company_id": "09.346.601/0001-25", "account": "1.01"})
        tb.call("calculate", {"expression": "10 / 2"})

        with pytest.raises(duckdb.InvalidInputException):
            tb._con.execute("CREATE TABLE hacked (x VARCHAR)")

    after_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()
    assert after_sha == before_sha
    assert not db_path.with_suffix(".duckdb.wal").exists()


def test_toolbox_fails_loudly_on_missing_database(tmp_path: Path) -> None:
    with pytest.raises(duckdb.IOException):
        tools.Toolbox(tmp_path / "does_not_exist.duckdb")


def test_find_company_orders_cvm_and_sec_deterministically(box: tools.Toolbox) -> None:
    # Matches both CVM ('EMPRESA "AÇÚCAR" S.A.' / 'B3 S.A.') and SEC ('BIODESIX INC' / 'CAFÉ ... INC')
    res = box.call("find_company", {"query": "a"})
    pairs = [(c["source"], c["company_id"]) for c in res["companies"]]
    assert any(src == "cvm" for src, _ in pairs)
    assert any(src == "sec" for src, _ in pairs)
    assert pairs == sorted(pairs)
