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
    """Build a synthetic store covering SEC and CVM edge cases, pagination, and boundaries."""
    sub_lines = ["\t".join(SEC_SUB_HEADER)]
    # SEC company with multiple filings, rename, and empty period on 8-K
    sub_lines.append(
        "0001-26-000001\t1439725\tBIODESIX OLD INC\t2835\t10-Q\t20250930\t2025\tQ3\t20251110\t2025-11-10\t0\t1\t1"
    )
    sub_lines.append(
        "0001-26-000002\t1439725\tBIODESIX INC\t2835\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26\t0\t1\t1"
    )
    sub_lines.append(
        "0001-26-000003\t1439725\tBIODESIX INC\t2835\t8-K\t\t\t\t20260301\t2026-03-01\t0\t1\t1"
    )
    # SEC company with quotes, %, single quote, accents, and trailing spaces
    sub_lines.append(
        '0002-26-000001\t2000001\t"CAFÉ 100% ""O\'Brien"" INC"\t7370\t10-K\t20251231\t2025\tFY\t20260220\t2026-02-20\t0\t1\t1'
    )
    # SEC company with German eszett (ß)
    sub_lines.append(
        "0003-26-000001\t3000001\tStraße SA\t7370\t10-K\t20251231\t2025\tFY\t20260220\t2026-02-20\t0\t1\t1"
    )
    # 55 SEC companies sharing "BULKSEC" (first 50 also share "EXACTSEC50")
    for idx in range(1, 56):
        marker = " EXACTSEC50" if idx <= 50 else ""
        sub_lines.append(
            f"0099-26-{idx:06d}\t{9000000 + idx}\tBULKSEC{marker} {idx:02d} INC\t1000\t10-K\t20251231\t2025\tFY\t20260201\t2026-02-01\t0\t1\t1"
        )

    tag_lines = [
        "\t".join(SEC_TAG_HEADER),
        # Same tag with TWO versions and DIFFERENT tlabels to catch tag-only join bugs
        "AssetsCurrent\tus-gaap/2024\t0\t0\tmonetary\tI\tD\tOld 2024 Label\t",
        "AssetsCurrent\tus-gaap/2025\t0\t0\tmonetary\tI\tD\t\t",
        "VersionedMetric\tus-gaap/2024\t0\t0\tmonetary\tI\tD\tLabel From 2024\t",
        "VersionedMetric\tus-gaap/2025\t0\t0\tmonetary\tI\tD\tLabel From 2025\t",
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
        # Raw SEC values with trailing zeros (.0000), duplicates, segment, coreg, EUR, qtrs=8, empty value
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t50000.0000\t",
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\t\t\t50000.0000\t",
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t0\tUSD\tSegment=US\tSubCo\t12000.5000\t",
        "0001-26-000002\tAssetsCurrent\tus-gaap/2025\t20251231\t8\tEUR\t\t\t45000.00\t",
        "0001-26-000001\tAssetsCurrent\tus-gaap/2025\t20250930\t0\tUSD\t\t\t\t",
        "0001-26-000002\tVersionedMetric\tus-gaap/2025\t20251231\t4\tUSD\t\t\t10.0000\t",
        "0001-26-000002\tCashAndCashEquivalentsAtCarryingValue\tus-gaap/2025\t20251231\t0\tUSD\t\t\t1000.0000\t",
        "0001-26-000002\tSpecialPctTag\tus-gaap/2025\t20251231\t0\tUSD\t\t\t77.00\t",
        "0001-26-000002\tOrphanTagNoLabel\t0001-26-000002\t20251231\t0\tUSD\t\t\t5.00\t",
        # Other company's tag (must not leak into 1439725)
        "0002-26-000001\tUnreportedTag\tus-gaap/2025\t20251231\t0\tUSD\t\t\t999.00\t",
    ]
    # 55 distinct accounts for SEC company 9000001
    for idx in range(1, 56):
        num_lines.append(
            f"0099-26-000001\tMetricTag{idx:02d}\tus-gaap/2025\t20251231\t0\tUSD\t\t\t{idx}.00\t"
        )
    # 105 value rows for MetricTag01 on SEC company 9000002 (multi-page offset test)
    for idx in range(1, 106):
        num_lines.append(
            f"0099-26-000002\tMetricTag01\tus-gaap/2025\t20251231\t0\tUSD\tSeg={idx:03d}\t\t{idx * 10}.00\t"
        )
    # Exactly 50 value rows for MetricTag02 on SEC company 9000002
    for idx in range(1, 51):
        num_lines.append(
            f"0099-26-000002\tMetricTag02\tus-gaap/2025\t20251231\t0\tUSD\tSeg={idx:03d}\t\t{idx * 10}.00\t"
        )
    # Exactly 100 value rows for MetricTag03 on SEC company 9000002 (exact page multiple)
    for idx in range(1, 101):
        num_lines.append(
            f"0099-26-000002\tMetricTag03\tus-gaap/2025\t20251231\t0\tUSD\tSeg={idx:03d}\t\t{idx}.00\t"
        )

    # CVM data: B3 company + 55 bulk CVM companies + 55 CVM accounts + 105 & 50 CVM value rows
    cvm_bpa_con_2024 = [
        ";".join(CVM_BS_HEADER),
        "09.346.601/0001-25;2024-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;MIL;ÚLTIMO;2024-12-31;1.01;Ativo Circulante;12345.0000;S",
    ]
    cvm_bpa_con_2025 = [
        ";".join(CVM_BS_HEADER),
        "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.01;Ativo Circulante;20000.0000;S",
        "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;MIL;PENÚLTIMO;2024-12-31;1.01;Ativo Circulante;12345.0000;S",
        '09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPA;REAL;UNIDADE;ÚLTIMO;2025-12-31;1.99;Participação 100% "A" O\'Brien;42.0000;N',
    ]
    # 55 bulk CVM companies (first 50 also match EXACTCVM50)
    for idx in range(1, 56):
        marker = " EXACTCVM50" if idx <= 50 else ""
        cnpj = f"55.000.{idx:03d}/0001-00"
        cvm_bpa_con_2025.append(
            f"{cnpj};2025-12-31;1;BULKCVM{marker} {idx:02d} S.A.;050{idx:03d};DF con - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1;Ativo Total;{idx}.00;S"
        )
    # 55 distinct CVM accounts for company 66.000.001/0001-00 (first 50 also match ExactCvm50)
    for idx in range(1, 56):
        marker = " ExactCvm50" if idx <= 50 else ""
        cvm_bpa_con_2025.append(
            f"66.000.001/0001-00;2025-12-31;1;CVM MANY ACCOUNTS S.A.;060001;DF con - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.{idx:02d};Conta Bulk{marker} {idx:02d};{idx}.00;S"
        )
    # 105 value rows for CVM account 1.88 and exactly 50 value rows for CVM account 1.89 on company 77.000.001/0001-00
    for idx in range(1, 106):
        cvm_bpa_con_2025.append(
            f"77.000.001/0001-00;2025-12-31;1;CVM MANY VALUES S.A.;070001;DF con - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.88;Linha {idx:03d};{idx:04d}.00;S"
        )
    for idx in range(1, 51):
        cvm_bpa_con_2025.append(
            f"77.000.001/0001-00;2025-12-31;1;CVM MANY VALUES S.A.;070001;DF con - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.89;Exata {idx:03d};{idx:04d}.00;S"
        )

    cvm_overrides = {
        ("cvm-dfp-2024", "BPA", "con"): cvm_bpa_con_2024,
        ("cvm-dfp-2025", "BPA", "con"): cvm_bpa_con_2025,
        ("cvm-dfp-2025", "BPA", "ind"): [
            ";".join(CVM_BS_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF ind - BPA;REAL;MIL;ÚLTIMO;2025-12-31;1.01;Ativo Circulante;18000.0000;S",
        ],
        ("cvm-dfp-2025", "BPP", "con"): [
            ";".join(CVM_BS_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - BPP;REAL;MIL;ÚLTIMO;2025-12-31;2.03;Patrimônio Líquido Consolidado;30000.0000;S",
        ],
        ("cvm-dfp-2025", "DRE", "con"): [
            ";".join(CVM_FLOW_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - DRE;REAL;MIL;ÚLTIMO;2025-01-01;2025-12-31;3.11;Lucro/Prejuízo Consolidado do Período;4500.0000;S",
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - DRE;REAL;MIL;ÚLTIMO;2025-01-01;2025-12-31;3.11;Lucro/Prejuízo Consolidado do Período;4500.0000;S",
        ],
        ("cvm-dfp-2025", "DFC_MI", "con"): [
            ";".join(CVM_FLOW_HEADER),
            "09.346.601/0001-25;2025-12-31;1;B3 S.A. - Brasil, Bolsa, Balcão;021610;DF con - DFC_MI;REAL;MIL;ÚLTIMO;2025-01-01;2025-12-31;6.01;Caixa Líquido Atividades Operacionais;9000.0000;S",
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

def test_tools_definitions_and_accurate_neutral_descriptions() -> None:
    names = [t["name"] for t in tools.TOOLS]
    assert names == ["find_company", "search_accounts", "get_values", "calculate"]
    assert isinstance(json.dumps(tools.TOOLS), str)

    forbidden_hints = (
        "warning", "be careful", "remember to", "multiply", "duplicate",
        "trap", "tip:", "choose", "watch out", "in the unit indicated by scale",
        "'1' to '4'", "1 to 4",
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
            assert word not in lower_desc, f"Tool {item['name']} description has disallowed text: {word!r}"

    # K5 schema check: offset is optional integer >= 0 ONLY on get_values
    gv_schema = by_name["get_values"]["input_schema"]
    assert "offset" in gv_schema["properties"]
    assert gv_schema["properties"]["offset"]["type"] == "integer"
    assert gv_schema["properties"]["offset"]["minimum"] == 0
    assert "offset" not in gv_schema["required"]
    for other in ("find_company", "search_accounts", "calculate"):
        assert "offset" not in by_name[other]["input_schema"]["properties"]

    fc_desc = by_name["find_company"]["description"]
    for token in ("fiscal_year", "period", "filed", "YYYY-MM-DD", "DFP", "accession"):
        assert token in fc_desc, f"find_company description missing explanation for {token!r}"

    sa_desc = by_name["search_accounts"]["description"]
    for token in ("label", "version", "statement", "BPA", "BPP", "DRE", "DFC_MD", "DFC_MI", "scope", "consolidated", "individual"):
        assert token in sa_desc, f"search_accounts description missing explanation for {token!r}"

    gv_desc = by_name["get_values"]["description"]
    for token in (
        "source_id", "offset", "period", "quarters", "unit", "segments", "coreg", "co-registrant",
        "version", "statement", "scope", "label", "filing_period", "order",
        "ÚLTIMO", "PENÚLTIMO", "period_start", "period_end", "scale", "MIL",
        "UNIDADE", "currency", "REAL",
    ):
        assert token in gv_desc, f"get_values description missing explanation for {token!r}"
    # K6: tools.py must not hardcode the SEC source archive id
    tools_source = (REPO / "scripts" / "tools.py").read_text(encoding="utf-8")
    assert "sec-fsds-2026q1" not in tools_source


# ---- Argument and dispatch validation

@pytest.mark.parametrize(
    "name,args",
    [
        ("unknown_tool", {}),
        (123, {}),
        ("\ud800", {}),
        ("find_company", None),
        ("find_company", []),
        ("find_company", {}),
        ("find_company", {"query": "1439725", "extra": "x"}),
        ("find_company", {"query": "1439725", "extra": None}),
        ("find_company", {"query": "1439725", "offset": 0}),
        ("find_company", {"query": 1439725}),
        ("find_company", {"query": True}),
        ("find_company", {"query": ""}),
        ("find_company", {"query": "   "}),
        ("find_company", {"query": "\u0301"}),
        ("find_company", {"query": " \u0300\u0301 "}),
        ("find_company", {"query": "\ud800"}),
        ("search_accounts", {"source": "sec", "company_id": "1439725"}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": "", "extra": "x"}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": "", "extra": None}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": "", "offset": 0}),
        ("search_accounts", {"source": "sec", "company_id": 1439725, "text": ""}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": None}),
        ("search_accounts", {"source": "br", "company_id": "1439725", "text": ""}),
        ("search_accounts", {"source": "SEC", "company_id": "1439725", "text": ""}),
        ("search_accounts", {"source": "sec", "company_id": "\ud800", "text": ""}),
        ("search_accounts", {"source": "sec", "company_id": "1439725", "text": "\ud800"}),
        ("get_values", {"source": "sec", "company_id": "1439725"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "Assets", "extra": 1}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "Assets", "extra": None}),
        ("get_values", {"source": "invalid", "company_id": "1439725", "account": "Assets"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": 123}),
        ("get_values", {"source": "sec", "company_id": "\ud800", "account": "Assets"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "\ud800"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": "0"}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": 1.5}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": 0.0}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": True}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": False}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": None}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": -1}),
        ("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent", "offset": -100}),
        ("calculate", {}),
        ("calculate", {"expression": "1+1", "extra": "x"}),
        ("calculate", {"expression": "1+1", "extra": None}),
        ("calculate", {"expression": "1+1", "offset": 0}),
        ("calculate", {"expression": 42}),
        ("calculate", {"expression": False}),
        ("calculate", {"expression": "1+\ud800"}),
    ],
)
def test_invalid_calls_raise_tool_error(box: tools.Toolbox, name: object, args: object) -> None:
    with pytest.raises(tools.ToolError) as exc_info:
        box.call(name, args)  # type: ignore[arg-type]
    assert str(exc_info.value).strip() != ""


# ---- find_company

def test_find_company_sec_by_exact_id_with_multiple_filings(box: tools.Toolbox) -> None:
    res = box.call("find_company", {"query": "1439725"})
    assert json.dumps(res)
    assert res == {
        "companies": [
            {
                "source": "sec",
                "company_id": "1439725",
                "name": "BIODESIX INC",
                "filings": [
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
                ],
            }
        ],
        "total": 1,
        "truncated": False,
    }


@pytest.mark.parametrize("partial_id", ["14397", "439725", "0001439725", "09.346.601", "0001-25", "09346601000125"])
def test_find_company_rejects_partial_id_matches(box: tools.Toolbox, partial_id: str) -> None:
    res = box.call("find_company", {"query": partial_id})
    assert res == {"companies": [], "total": 0, "truncated": False}


def test_find_company_matches_former_name_on_multi_filing_company(box: tools.Toolbox) -> None:
    res = box.call("find_company", {"query": "biodesix old"})
    assert res["total"] == 1
    assert res["companies"][0]["company_id"] == "1439725"
    assert len(res["companies"][0]["filings"]) == 3


def test_find_company_cvm_by_id_and_accent_insensitive_name(box: tools.Toolbox) -> None:
    by_id = box.call("find_company", {"query": "09.346.601/0001-25"})
    assert by_id == {
        "companies": [
            {
                "source": "cvm",
                "company_id": "09.346.601/0001-25",
                "name": "B3 S.A. - Brasil, Bolsa, Balcão",
                "filings": [
                    {"filing_id": "cvm-dfp-2024", "form": "DFP", "period": "2024-12-31"},
                    {"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2025-12-31"},
                ],
            }
        ],
        "total": 1,
        "truncated": False,
    }
    assert box.call("find_company", {"query": "BALCAO"}) == by_id


def test_find_company_special_characters_quotes_and_percent(box: tools.Toolbox) -> None:
    pct = box.call("find_company", {"query": "%"})
    assert pct["total"] == 1
    assert pct["companies"][0]["company_id"] == "2000001"

    combo = box.call("find_company", {"query": 'cafe 100% "o\'brien"'})
    assert combo["total"] == 1
    assert combo["companies"][0]["company_id"] == "2000001"

    inj = box.call("find_company", {"query": "' OR '1'='1"})
    assert inj == {"companies": [], "total": 0, "truncated": False}


@pytest.mark.parametrize(
    "query,exact_query,expected_source,first_id,last_50_id",
    [
        ("BULKSEC", "EXACTSEC50", "sec", "9000001", "9000050"),
        ("BULKCVM", "EXACTCVM50", "cvm", "55.000.001/0001-00", "55.000.050/0001-00"),
    ],
)
def test_find_company_truncation_and_exact_50_in_both_sources(
    box: tools.Toolbox,
    query: str,
    exact_query: str,
    expected_source: str,
    first_id: str,
    last_50_id: str,
) -> None:
    over = box.call("find_company", {"query": query})
    assert over == box.call("find_company", {"query": query})
    assert over["total"] == 55
    assert over["truncated"] is True
    assert len(over["companies"]) == 50
    assert all(c["source"] == expected_source for c in over["companies"])
    ids = [c["company_id"] for c in over["companies"]]
    assert ids == sorted(ids)
    assert ids[0] == first_id
    assert ids[-1] == last_50_id

    exact = box.call("find_company", {"query": exact_query})
    assert exact["total"] == 50
    assert exact["truncated"] is False
    assert len(exact["companies"]) == 50
    assert [c["company_id"] for c in exact["companies"]] == ids


@pytest.mark.parametrize("query", ["Straße", "straße", "Strasse", "STRASSE"])
def test_find_company_normalizes_query_and_data_identically(
    box: tools.Toolbox, query: str
) -> None:
    res = box.call("find_company", {"query": query})
    assert res["total"] == 1
    assert res["truncated"] is False
    assert res["companies"][0]["company_id"] == "3000001"
    assert res["companies"][0]["name"] == "Straße SA"


def test_find_company_orders_cvm_and_sec_deterministically(box: tools.Toolbox) -> None:
    res = box.call("find_company", {"query": "r"})
    pairs = [(c["source"], c["company_id"]) for c in res["companies"]]
    assert any(src == "cvm" for src, _ in pairs)
    assert any(src == "sec" for src, _ in pairs)
    assert pairs == sorted(pairs)


# ---- search_accounts

def test_search_accounts_sec_versioned_join_camel_split_and_all_words(box: tools.Toolbox) -> None:
    # AssetsCurrent has us-gaap/2024 ("Old 2024 Label") and us-gaap/2025 ("") in sec_tag;
    # company 1439725 reports us-gaap/2025 only, so join MUST use both tag AND version.
    r_cur = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "current assets"})
    assert r_cur == {
        "accounts": [{"account": "AssetsCurrent", "label": "", "version": "us-gaap/2025"}],
        "total": 1,
        "truncated": False,
    }

    r_ver = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "versioned metric"})
    assert r_ver == {
        "accounts": [{"account": "VersionedMetric", "label": "Label From 2025", "version": "us-gaap/2025"}],
        "total": 1,
        "truncated": False,
    }

    # Exact tag name also matches
    assert box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "AssetsCurrent"}) == r_cur

    # Cross-word substring "hand" (Cas[hAnd]Cash) must NOT match CashAndCashEquivalents
    assert box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "hand"}) == {
        "accounts": [],
        "total": 0,
        "truncated": False,
    }

    # Must require ALL words, not ANY
    assert box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": "assets missingword"}) == {
        "accounts": [],
        "total": 0,
        "truncated": False,
    }

    # Empty text lists all accounts reported by this company in exact deterministic order
    # (including OrphanTagNoLabel which has no row in sec_tag -> label "")
    r_all = box.call("search_accounts", {"source": "sec", "company_id": "1439725", "text": ""})
    assert r_all == {
        "accounts": [
            {"account": "AssetsCurrent", "label": "", "version": "us-gaap/2025"},
            {
                "account": "CashAndCashEquivalentsAtCarryingValue",
                "label": "Cash and Cash Equivalents",
                "version": "us-gaap/2025",
            },
            {
                "account": "OrphanTagNoLabel",
                "label": "",
                "version": "0001-26-000002",
            },
            {
                "account": "SpecialPctTag",
                "label": 'Tax 100% "Core" O\'Brien',
                "version": "us-gaap/2025",
            },
            {
                "account": "VersionedMetric",
                "label": "Label From 2025",
                "version": "us-gaap/2025",
            },
        ],
        "total": 5,
        "truncated": False,
    }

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


def test_search_accounts_cvm_accents_quotes_percent_scopes_and_all(box: tools.Toolbox) -> None:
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

    # Both con and ind scopes returned in deterministic order
    r_cur = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": "ativo circulante"})
    assert r_cur == {
        "accounts": [
            {"account": "1.01", "label": "Ativo Circulante", "statement": "BPA", "scope": "con"},
            {"account": "1.01", "label": "Ativo Circulante", "statement": "BPA", "scope": "ind"},
        ],
        "total": 2,
        "truncated": False,
    }

    # Quotes and '%' treated literally
    r_pct = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": '% "a" o\'brien'})
    assert r_pct == {
        "accounts": [
            {
                "account": "1.99",
                "label": 'Participação 100% "A" O\'Brien',
                "statement": "BPA",
                "scope": "con",
            }
        ],
        "total": 1,
        "truncated": False,
    }

    # Search by code
    r_code = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": "6.01"})
    assert r_code == {
        "accounts": [
            {
                "account": "6.01",
                "label": "Caixa Líquido Atividades Operacionais",
                "statement": "DFC_MI",
                "scope": "con",
            }
        ],
        "total": 1,
        "truncated": False,
    }

    # Empty text lists all accounts in exact deterministic order
    r_all = box.call("search_accounts", {"source": "cvm", "company_id": "09.346.601/0001-25", "text": ""})
    assert r_all["total"] == 6
    assert r_all["truncated"] is False
    assert [(a["statement"], a["scope"], a["account"]) for a in r_all["accounts"]] == [
        ("BPA", "con", "1.01"),
        ("BPA", "con", "1.99"),
        ("BPA", "ind", "1.01"),
        ("BPP", "con", "2.03"),
        ("DFC_MI", "con", "6.01"),
        ("DRE", "con", "3.11"),
    ]


@pytest.mark.parametrize(
    "source,company_id,over_text,exact_text,expected_first,expected_50th",
    [
        ("sec", "9000001", "bulk metric", "exactfifty", "MetricTag01", "MetricTag50"),
        ("cvm", "66.000.001/0001-00", "conta bulk", "exactcvm50", "1.01", "1.50"),
    ],
)
def test_search_accounts_truncation_and_exact_50_in_both_sources(
    box: tools.Toolbox,
    source: str,
    company_id: str,
    over_text: str,
    exact_text: str,
    expected_first: str,
    expected_50th: str,
) -> None:
    over = box.call("search_accounts", {"source": source, "company_id": company_id, "text": over_text})
    assert over["total"] == 55
    assert over["truncated"] is True
    assert len(over["accounts"]) == 50
    assert over["accounts"][0]["account"] == expected_first
    assert over["accounts"][-1]["account"] == expected_50th

    exact = box.call("search_accounts", {"source": source, "company_id": company_id, "text": exact_text})
    assert exact["total"] == 50
    assert exact["truncated"] is False
    assert len(exact["accounts"]) == 50
    assert exact["accounts"][0]["account"] == expected_first
    assert exact["accounts"][-1]["account"] == expected_50th


# ---- get_values (including K5 offset)

def test_get_values_sec_returns_raw_rows_with_trailing_zeros_and_iso_dates(box: tools.Toolbox) -> None:
    res = box.call("get_values", {"source": "sec", "company_id": "1439725", "account": "AssetsCurrent"})
    assert json.dumps(res)
    assert res == {
        "values": [
            {
                "source_id": "sec-fsds-2026q1",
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
                "source_id": "sec-fsds-2026q1",
                "filing_id": "0001-26-000002",
                "version": "us-gaap/2025",
                "period": "2025-12-31",
                "quarters": "0",
                "unit": "USD",
                "segments": "",
                "coreg": "",
                "value": "50000.0000",
            },
            {
                "source_id": "sec-fsds-2026q1",
                "filing_id": "0001-26-000002",
                "version": "us-gaap/2025",
                "period": "2025-12-31",
                "quarters": "0",
                "unit": "USD",
                "segments": "",
                "coreg": "",
                "value": "50000.0000",
            },
            {
                "source_id": "sec-fsds-2026q1",
                "filing_id": "0001-26-000002",
                "version": "us-gaap/2025",
                "period": "2025-12-31",
                "quarters": "0",
                "unit": "USD",
                "segments": "Segment=US",
                "coreg": "SubCo",
                "value": "12000.5000",
            },
            {
                "source_id": "sec-fsds-2026q1",
                "filing_id": "0001-26-000002",
                "version": "us-gaap/2025",
                "period": "2025-12-31",
                "quarters": "8",
                "unit": "EUR",
                "segments": "",
                "coreg": "",
                "value": "45000.00",
            },
        ],
        "total": 5,
        "truncated": False,
    }


def test_get_values_cvm_returns_raw_rows_without_scaling_or_filtering(box: tools.Toolbox) -> None:
    res = box.call("get_values", {"source": "cvm", "company_id": "09.346.601/0001-25", "account": "1.01"})
    assert res == {
        "values": [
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
                "value": "12345.0000",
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
                "value": "12345.0000",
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
                "value": "20000.0000",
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
                "value": "18000.0000",
            },
        ],
        "total": 4,
        "truncated": False,
    }

    dre = box.call("get_values", {"source": "cvm", "company_id": "09.346.601/0001-25", "account": "3.11"})
    dre_row = {
        "source_id": "cvm-dfp-2025",
        "statement": "DRE",
        "scope": "con",
        "label": "Lucro/Prejuízo Consolidado do Período",
        "filing_period": "2025-12-31",
        "order": "ÚLTIMO",
        "period_start": "2025-01-01",
        "period_end": "2025-12-31",
        "scale": "MIL",
        "currency": "REAL",
        "value": "4500.0000",
    }
    # Duplicate identical CVM rows must NOT be deduplicated
    assert dre == {
        "values": [dre_row, dre_row],
        "total": 2,
        "truncated": False,
    }


@pytest.mark.parametrize(
    "source,company_id,account_105,account_50,id_key,expected_items",
    [
        (
            "sec",
            "9000002",
            "MetricTag01",
            "MetricTag02",
            "segments",
            [f"Seg={i:03d}" for i in range(1, 106)],
        ),
        (
            "cvm",
            "77.000.001/0001-00",
            "1.88",
            "1.89",
            "label",
            [f"Linha {i:03d}" for i in range(1, 106)],
        ),
    ],
)
def test_get_values_pagination_offset_and_exact_50_in_both_sources(
    box: tools.Toolbox,
    source: str,
    company_id: str,
    account_105: str,
    account_50: str,
    id_key: str,
    expected_items: list[str],
) -> None:
    # Default (no offset) == offset 0
    p0_default = box.call("get_values", {"source": source, "company_id": company_id, "account": account_105})
    p0 = box.call("get_values", {"source": source, "company_id": company_id, "account": account_105, "offset": 0})
    assert p0 == p0_default
    assert p0["total"] == 105
    assert p0["truncated"] is True
    assert len(p0["values"]) == 50

    # Page 2 (offset=50): 50 rows, still 5 remaining -> truncated True
    p1 = box.call("get_values", {"source": source, "company_id": company_id, "account": account_105, "offset": 50})
    assert p1["total"] == 105
    assert p1["truncated"] is True
    assert len(p1["values"]) == 50

    # Page 3 (offset=100): final 5 rows -> truncated False
    p2 = box.call("get_values", {"source": source, "company_id": company_id, "account": account_105, "offset": 100})
    assert p2["total"] == 105
    assert p2["truncated"] is False
    assert len(p2["values"]) == 5

    # Concatenating pages 0, 50, 100 yields every row once in exact order
    collected = [row[id_key] for page in (p0, p1, p2) for row in page["values"]]
    assert collected == expected_items

    # offset >= total (including exact total and huge integer): empty values, real total, truncated False
    for past_end in (105, 106, 10**30):
        empty = box.call(
            "get_values",
            {"source": source, "company_id": company_id, "account": account_105, "offset": past_end},
        )
        assert empty == {"values": [], "total": 105, "truncated": False}

    # Exact 50 rows: truncated False
    exact50 = box.call("get_values", {"source": source, "company_id": company_id, "account": account_50})
    assert exact50["total"] == 50
    assert exact50["truncated"] is False
    assert len(exact50["values"]) == 50


def test_get_values_offset_exact_multiple_of_50(box: tools.Toolbox) -> None:
    p0 = box.call("get_values", {"source": "sec", "company_id": "9000002", "account": "MetricTag03", "offset": 0})
    assert p0["total"] == 100 and len(p0["values"]) == 50 and p0["truncated"] is True

    # At offset=50 on 100 rows, 0 rows remain after these 50 -> truncated must be False
    p1 = box.call("get_values", {"source": "sec", "company_id": "9000002", "account": "MetricTag03", "offset": 50})
    assert p1["total"] == 100 and len(p1["values"]) == 50 and p1["truncated"] is False

    p2 = box.call("get_values", {"source": "sec", "company_id": "9000002", "account": "MetricTag03", "offset": 100})
    assert p2 == {"values": [], "total": 100, "truncated": False}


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
        ("1.50 + 1", "2.5"),
        ("2.00 + 3.00", "5"),
        ("1.2500 * 1", "1.25"),
        ("0.10 + 0.20", "0.3"),
        ("10 / 4", "2.5"),
        ("10 / 2", "5"),
        ("1 / 3", "0.333333333333"),
        ("1000000 * 1", "1000000"),
        ("-1 / 100000000000000", "0"),
        ("-0.0", "0"),
        ("(1000000000000000000000000000000 + 1) - 1000000000000000000000000000000", "1"),
        ("123456789012345678901234567890 + 0.123456789012", "123456789012345678901234567890.123456789012"),
        ("12345678901234567.5", "12345678901234567.5"),
        ("123456789012345678.25 * 2", "246913578024691356.5"),
        ("0", "0"),
    ],
)
def test_calculate_valid_expressions(box: tools.Toolbox, expr: str, expected: str) -> None:
    assert box.call("calculate", {"expression": expr}) == {"result": expected}


def test_calculate_accepts_exact_500_chars_and_rejects_501(box: tools.Toolbox) -> None:
    expr_500 = "1" + "+0" * 249 + " "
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
        tb.call("get_values", {"source": "cvm", "company_id": "09.346.601/0001-25", "account": "1.01", "offset": 0})
        tb.call("calculate", {"expression": "10 / 2"})

        with pytest.raises(duckdb.InvalidInputException):
            tb._con.execute("CREATE TABLE hacked (x VARCHAR)")

    after_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()
    assert after_sha == before_sha
    assert not db_path.with_suffix(".duckdb.wal").exists()


def test_toolbox_fails_loudly_on_missing_database(tmp_path: Path) -> None:
    with pytest.raises(duckdb.IOException):
        tools.Toolbox(tmp_path / "does_not_exist.duckdb")



def test_k6_get_values_sec_reads_source_id_from_store_and_fails_if_column_missing(
    tmp_path: Path,
) -> None:
    # 1) Custom source_id in sec_sub is returned verbatim (not hardcoded in tools.py)
    custom_db = tmp_path / "custom_sec.duckdb"
    con = duckdb.connect(str(custom_db))
    con.execute("CREATE TABLE sec_sub (source_id VARCHAR, adsh VARCHAR, cik VARCHAR, name VARCHAR, form VARCHAR, fy VARCHAR, period VARCHAR, filed VARCHAR)")
    con.execute("CREATE TABLE sec_num (adsh VARCHAR, tag VARCHAR, version VARCHAR, ddate VARCHAR, qtrs VARCHAR, uom VARCHAR, segments VARCHAR, coreg VARCHAR, value VARCHAR)")
    con.execute("CREATE TABLE sec_tag (tag VARCHAR, version VARCHAR, tlabel VARCHAR)")
    con.execute("CREATE TABLE cvm_line (source_id VARCHAR, statement VARCHAR, scope VARCHAR, CNPJ_CIA VARCHAR, DT_REFER VARCHAR, VERSAO VARCHAR, DENOM_CIA VARCHAR, CD_CVM VARCHAR, GRUPO_DFP VARCHAR, MOEDA VARCHAR, ESCALA_MOEDA VARCHAR, ORDEM_EXERC VARCHAR, DT_INI_EXERC VARCHAR, DT_FIM_EXERC VARCHAR, CD_CONTA VARCHAR, DS_CONTA VARCHAR, VL_CONTA VARCHAR, ST_CONTA_FIXA VARCHAR)")
    con.execute("INSERT INTO sec_sub VALUES ('sec-custom-2027q2', 'a-1', '123', 'ACME', '10-K', '2025', '20251231', '20260201')")
    con.execute("INSERT INTO sec_num VALUES ('a-1', 'Assets', 'us-gaap/2025', '20251231', '0', 'USD', '', '', '100')")
    con.close()

    with tools.Toolbox(custom_db) as tb:
        res = tb.call("get_values", {"source": "sec", "company_id": "123", "account": "Assets"})
    assert res["values"][0]["source_id"] == "sec-custom-2027q2"

    # 2) Store without source_id column in sec_sub MUST fail loudly (no silent default)
    old_db = tmp_path / "no_source_id.duckdb"
    con2 = duckdb.connect(str(old_db))
    con2.execute("CREATE TABLE sec_sub (adsh VARCHAR, cik VARCHAR, name VARCHAR, form VARCHAR, fy VARCHAR, period VARCHAR, filed VARCHAR)")
    con2.execute("CREATE TABLE sec_num (adsh VARCHAR, tag VARCHAR, version VARCHAR, ddate VARCHAR, qtrs VARCHAR, uom VARCHAR, segments VARCHAR, coreg VARCHAR, value VARCHAR)")
    con2.execute("CREATE TABLE sec_tag (tag VARCHAR, version VARCHAR, tlabel VARCHAR)")
    con2.execute("CREATE TABLE cvm_line (source_id VARCHAR, statement VARCHAR, scope VARCHAR, CNPJ_CIA VARCHAR, DT_REFER VARCHAR, VERSAO VARCHAR, DENOM_CIA VARCHAR, CD_CVM VARCHAR, GRUPO_DFP VARCHAR, MOEDA VARCHAR, ESCALA_MOEDA VARCHAR, ORDEM_EXERC VARCHAR, DT_INI_EXERC VARCHAR, DT_FIM_EXERC VARCHAR, CD_CONTA VARCHAR, DS_CONTA VARCHAR, VL_CONTA VARCHAR, ST_CONTA_FIXA VARCHAR)")
    con2.execute("INSERT INTO sec_sub VALUES ('a-1', '123', 'ACME', '10-K', '2025', '20251231', '20260201')")
    con2.execute("INSERT INTO sec_num VALUES ('a-1', 'Assets', 'us-gaap/2025', '20251231', '0', 'USD', '', '', '100')")
    con2.close()

    with tools.Toolbox(old_db) as tb2:
        with pytest.raises(duckdb.Error):
            tb2.call("get_values", {"source": "sec", "company_id": "123", "account": "Assets"})
