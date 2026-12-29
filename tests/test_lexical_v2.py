"""Unit and integration tests for scripts/lexical_v2.py (ADR 0014, ADR 0017)."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = str(ROOT / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import baseline  # noqa: E402
import lexical_v2  # noqa: E402
import tools  # noqa: E402


# ------------------------------------------------------------------ Fake toolbox & fixtures


class FakeToolbox:
    """In-memory synthetic toolbox implementing the four tool contracts."""

    def __init__(
        self,
        companies: list[dict[str, Any]],
        accounts: dict[tuple[str, str], list[dict[str, str]]],
        values: dict[tuple[str, str, str], list[dict[str, str]]],
        max_results: int = 50,
    ) -> None:
        self._companies = companies
        self._accounts = accounts
        self._values = values
        self._max_results = max_results
        self.find_company_queries: list[str] = []
        self.search_accounts_calls: list[tuple[str, str, str]] = []

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "find_company":
            return self._find_company(arguments["query"])
        if name == "search_accounts":
            return self._search_accounts(
                arguments["source"], arguments["company_id"], arguments["text"]
            )
        if name == "get_values":
            return self._get_values(
                arguments["source"],
                arguments["company_id"],
                arguments["account"],
                arguments.get("offset", 0),
            )
        if name == "calculate":
            return {"result": tools.calculate_expression(arguments["expression"])}
        raise tools.ToolError(f"unknown tool: {name!r}")

    def _find_company(self, query: str) -> dict[str, Any]:
        if not isinstance(query, str) or not tools.normalize_text(query.strip()):
            raise tools.ToolError("query must not be empty")
        try:
            query.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise tools.ToolError("query must be valid UTF-8") from exc
        self.find_company_queries.append(query)
        q_stripped = query.strip()
        q_norm = tools.normalize_text(q_stripped)
        matched = [
            c
            for c in self._companies
            if c["company_id"] == q_stripped
            or q_norm in tools.normalize_text(c["name"])
        ]
        matched.sort(key=lambda c: (c["source"], c["company_id"]))
        page = matched[: self._max_results]
        return {
            "companies": page,
            "total": len(matched),
            "truncated": len(matched) > self._max_results,
        }

    def _search_accounts(
        self, source: str, company_id: str, text: str
    ) -> dict[str, Any]:
        self.search_accounts_calls.append((source, company_id, text))
        rows = self._accounts.get((source, company_id), [])
        words = tools.normalize_text(text).split()
        exact = tools.normalize_text(text.strip())
        matched: list[dict[str, str]] = []
        for row in rows:
            if source == "sec":
                hay = tools.normalize_text(
                    f"{tools.split_camel_case(row['account'])} {row['label']}"
                )
                ok = (
                    not words
                    or exact == tools.normalize_text(row["account"])
                    or all(w in hay for w in words)
                )
            else:
                hay = tools.normalize_text(f"{row['account']} {row['label']}")
                ok = not words or all(w in hay for w in words)
            if ok:
                matched.append(row)
        return {
            "accounts": matched[: self._max_results],
            "total": len(matched),
            "truncated": len(matched) > self._max_results,
        }

    def _get_values(
        self, source: str, company_id: str, account: str, offset: int
    ) -> dict[str, Any]:
        rows = self._values.get((source, company_id, account), [])
        page = rows[offset : offset + self._max_results]
        return {
            "values": page,
            "total": len(rows),
            "truncated": (offset + len(page)) < len(rows),
        }


def _sec_company(
    cid: str,
    name: str,
    filings: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    if filings is None:
        filings = [
            {
                "filing_id": f"adsh-{cid}-2025",
                "form": "10-K",
                "fiscal_year": "2025",
                "period": "2025-12-31",
                "filed": "2026-02-20",
            }
        ]
    return {"source": "sec", "company_id": cid, "name": name, "filings": filings}


def _cvm_company(
    cid: str,
    name: str,
    filings: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    if filings is None:
        filings = [
            {"filing_id": "cvm-dfp-2024", "form": "DFP", "period": "2024-12-31"},
            {"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2025-12-31"},
        ]
    return {"source": "cvm", "company_id": cid, "name": name, "filings": filings}


def _sec_row(
    filing_id: str,
    period: str,
    quarters: str,
    value: str,
    version: str = "us-gaap/2025",
) -> dict[str, str]:
    return {
        "source_id": "sec-fsds-2026q1",
        "filing_id": filing_id,
        "version": version,
        "period": period,
        "quarters": quarters,
        "unit": "USD",
        "segments": "",
        "coreg": "",
        "value": value,
    }


def _cvm_row(
    source_id: str,
    statement: str,
    label: str,
    period_start: str,
    period_end: str,
    value: str,
    scale: str = "MIL",
    scope: str = "con",
) -> dict[str, str]:
    return {
        "source_id": source_id,
        "statement": statement,
        "scope": scope,
        "label": label,
        "filing_period": f"{source_id[-4:]}-12-31",
        "order": "ÚLTIMO",
        "period_start": period_start,
        "period_end": period_end,
        "scale": scale,
        "currency": "REAL",
        "value": value,
    }


def _standard_sec_accounts() -> list[dict[str, str]]:
    return [
        {"account": "Assets", "label": "Total Assets", "version": "us-gaap/2025"},
        {"account": "AssetsCurrent", "label": "Total Current Assets", "version": "us-gaap/2025"},
        {"account": "LiabilitiesCurrent", "label": "Total Current Liabilities", "version": "us-gaap/2025"},
        {
            "account": "StockholdersEquity",
            "label": "Stockholders' Equity Attributable to Parent",
            "version": "us-gaap/2025",
        },
        {
            "account": "NetIncomeLoss",
            "label": "Net Income (Loss) Attributable to Parent",
            "version": "us-gaap/2025",
        },
        {
            "account": "NetCashProvidedByUsedInOperatingActivities",
            "label": "Net Cash Provided by (Used in) Operating Activities",
            "version": "us-gaap/2025",
        },
        {
            "account": "Revenues",
            "label": "Net Revenue from Sales of Goods and Services",
            "version": "us-gaap/2025",
        },
        {
            "account": "CashAndCashEquivalentsAtCarryingValue",
            "label": "Cash and Cash Equivalents",
            "version": "us-gaap/2025",
        },
    ]


def _standard_cvm_accounts() -> list[dict[str, str]]:
    return [
        {"account": "1", "label": "Ativo Total", "statement": "BPA", "scope": "con"},
        {"account": "1.01", "label": "Ativo Circulante", "statement": "BPA", "scope": "con"},
        {"account": "2.01", "label": "Passivo Circulante", "statement": "BPP", "scope": "con"},
        {"account": "2.03", "label": "Patrimônio Líquido Consolidado", "statement": "BPP", "scope": "con"},
        {"account": "3.11", "label": "Lucro/Prejuízo Consolidado do Período", "statement": "DRE", "scope": "con"},
        {"account": "6.01", "label": "Caixa Líquido Atividades Operacionais", "statement": "DFC_MI", "scope": "con"},
        {"account": "3.01", "label": "Receita de Venda de Bens e/ou Serviços", "statement": "DRE", "scope": "con"},
        {"account": "1.01.01", "label": "Caixa e Equivalentes de Caixa", "statement": "BPA", "scope": "con"},
    ]


def _write_vocab(path: Path, overrides: dict[str, Any] | None = None) -> Path:
    data: dict[str, Any] = {
        "metrics": {
            "total_assets": [r"\btotal\s+assets\b", r"\bbalance\s+sheet\s+total\b"],
            "current_assets": [r"\bcurrent\s+assets\b", r"\bshort-term\s+assets\b"],
            "current_liabilities": [r"\bcurrent\s+liabilities\b", r"\bshort-term\s+liabilities\b"],
            "equity": [r"\bequity\b", r"\bnet\s+worth\b"],
            "net_income": [r"\bnet\s+income\b", r"\bnet\s+profit\b", r"\bfinal\s+loss\b"],
            "operating_cash_flow": [r"\boperating\s+cash\s+flow\b"],
            "cash": [r"\bcash\s+and\s+cash\s+equivalents\b", r"\bcash\s+balance\b"],
            "revenue": [r"\brevenue\b", r"\bnet\s+sales\b"],
            "current_ratio": [
                r"\bcurrent\s+ratio\b",
                r"\bworking\s+capital\s+ratio\b",
                r"\bratio\s+of\s+current\s+assets\s+to\s+current\s+liabilities\b",
            ],
            "return_on_assets": [r"\breturn\s+on\s+assets\b", r"\broa\b"],
            "equity_ratio": [r"\bequity\s+ratio\b", r"\bequity-to-assets\s+ratio\b"],
            "net_margin": [r"\bnet\s+margin\b", r"\bnet\s+profit\s+margin\b"],
            "asset_growth": [r"\basset\s+growth\b", r"\bgrowth\s+of\s+total\s+assets\b"],
        },
        "operations": {
            "highest": [r"\bhighest\b", r"\blargest\b", r"\bleader\b"],
            "count": [r"\bhow\s+many\b", r"\bcount\b"],
            "negative": [r"\bnegative\b", r"\bloss\b"],
            "decline": [r"\bshrank\b", r"\bfell\b", r"\bdropped\b"],
            "restated": [
                r"\bby\s+how\s+much\b[^;?.]{0,60}\brestate\b",
                r"\bchange\b[^;?.]{0,80}\b2024\s+filing\b[^;?.]{0,30}\b2025\s+filing\b",
                r"\bbetween\s+the\s+two\s+filings\b",
            ],
            "filing_ref": [r"\b(?:19|20)\d{2}\s+filing\b"],
            "two_step": [
                r"\bwhat\s+was\s+its\b",
                r"\bthen\s+(?:give|report)\b",
                r"\bof\s+the\s+company\s+with\b",
            ],
            "step_split": [
                r"[;.?]",
                r",\s+(?:and|then)\b",
                r"\bthen\b",
                r"(?=\bof\s+(?:the\s+(?:company|largest|highest)|whichever)\b)",
            ],
            "other_metric": [r"\btotal\s+liabilities\b"],
            "non_year_end": [r"\bq[1-4]\b", r"\bmid-20\d{2}\b"],
            "unsupported": [r"\bexcluding\b"],
            "non_restated_reject": [r"\boriginally\s+reported\b"],
            "restated_reject": [r"\bby\s+what\s+percentage\b"],
            "list_intro": [r"\b(?:among|between|of)\b"],
            "list_conj": [r"\b(?:and|or)\b"],
        },
    }
    if overrides:
        data.update(overrides)

    lines: list[str] = []
    for table_name, table_val in data.items():
        if not isinstance(table_val, dict):
            lines.append(f"{table_name} = {json.dumps(table_val)}")
            continue
        lines.append(f"[{table_name}]")
        for key, val in table_val.items():
            lines.append(f"{key} = {json.dumps(val)}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def synthetic_vocab(tmp_path: Path) -> lexical_v2.Vocabulary:
    vocab_path = _write_vocab(tmp_path / "vocab.toml")
    return lexical_v2.load_vocabulary(vocab_path)


@pytest.fixture
def synthetic_toolbox() -> FakeToolbox:
    c_alpha = _sec_company("1001", "ALPHA WIDGETS INC.")
    c_beta = _sec_company("1002", "BETA EQUITY CORP")
    c_gamma = _cvm_company("11.111.111/0001-01", "GAMA INDÚSTRIA S.A.")
    c_delta = _cvm_company("22.222.222/0001-02", "DELTA SERVIÇOS S.A.")

    accounts = {
        ("sec", "1001"): _standard_sec_accounts(),
        ("sec", "1002"): _standard_sec_accounts(),
        ("cvm", "11.111.111/0001-01"): _standard_cvm_accounts(),
        ("cvm", "22.222.222/0001-02"): _standard_cvm_accounts(),
    }

    values: dict[tuple[str, str, str], list[dict[str, str]]] = {
        # ALPHA (SEC 1001)
        ("sec", "1001", "Assets"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "0", "1000"),
            _sec_row("adsh-1001-2025", "2025-12-15", "0", "950"),
            _sec_row("adsh-1001-2025", "2025-12-13", "0", "940"),
            _sec_row("adsh-1001-2025", "2025-12-12", "0", "930"),
            _sec_row("adsh-1001-2025", "2025-11-12", "0", "910"),
            _sec_row("adsh-1001-2025", "2025-12-11", "0", "915"),
            _sec_row("adsh-1001-2025", "2025-09-30", "0", "925"),
            _sec_row("adsh-1001-2025", "2024-12-31", "0", "800"),
            _sec_row("adsh-1001-2025", "2025-06-30", "0", "900"),
            _sec_row("adsh-1001-2025", "2025-01-31", "0", "850"),
        ],
        ("sec", "1001", "AssetsCurrent"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "0", "300"),
        ],
        ("sec", "1001", "LiabilitiesCurrent"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "0", "200"),
        ],
        ("sec", "1001", "StockholdersEquity"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "0", "450"),
        ],
        ("sec", "1001", "NetIncomeLoss"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "4", "125"),
        ],
        ("sec", "1001", "NetCashProvidedByUsedInOperatingActivities"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "4", "180"),
        ],
        ("sec", "1001", "Revenues"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "4", "500"),
        ],
        ("sec", "1001", "CashAndCashEquivalentsAtCarryingValue"): [
            _sec_row("adsh-1001-2025", "2025-12-31", "0", "75"),
        ],
        # BETA (SEC 1002): negative net income, higher total assets, missing current liabilities
        ("sec", "1002", "Assets"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "0", "2000"),
            _sec_row("adsh-1002-2025", "2024-12-31", "0", "1000"),
        ],
        ("sec", "1002", "AssetsCurrent"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "0", "400"),
        ],
        ("sec", "1002", "StockholdersEquity"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "0", "600"),
        ],
        ("sec", "1002", "NetIncomeLoss"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "4", "-50"),
        ],
        ("sec", "1002", "NetCashProvidedByUsedInOperatingActivities"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "4", "-20"),
        ],
        ("sec", "1002", "Revenues"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "4", "400"),
        ],
        ("sec", "1002", "CashAndCashEquivalentsAtCarryingValue"): [
            _sec_row("adsh-1002-2025", "2025-12-31", "0", "90"),
        ],
        # GAMA (CVM 11.111.111/0001-01): MIL scale, has restated 2024 values
        ("cvm", "11.111.111/0001-01", "1"): [
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "500"),
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2024-12-31", "400"),
            _cvm_row("cvm-dfp-2024", "BPA", "Ativo Total", "", "2024-12-31", "390"),
        ],
        ("cvm", "11.111.111/0001-01", "1.01"): [
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Circulante", "", "2025-12-31", "210"),
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Circulante", "", "2024-12-31", "180"),
            _cvm_row("cvm-dfp-2024", "BPA", "Ativo Circulante", "", "2024-12-31", "200"),
        ],
        ("cvm", "11.111.111/0001-01", "2.01"): [
            _cvm_row("cvm-dfp-2025", "BPP", "Passivo Circulante", "", "2025-12-31", "100"),
            _cvm_row("cvm-dfp-2025", "BPP", "Passivo Circulante", "", "2024-12-31", "125"),
            _cvm_row("cvm-dfp-2024", "BPP", "Passivo Circulante", "", "2024-12-31", "100"),
        ],
        ("cvm", "11.111.111/0001-01", "2.03"): [
            _cvm_row("cvm-dfp-2025", "BPP", "Patrimônio Líquido Consolidado", "", "2025-12-31", "250"),
        ],
        ("cvm", "11.111.111/0001-01", "3.11"): [
            _cvm_row("cvm-dfp-2025", "DRE", "Lucro/Prejuízo Consolidado do Período", "2025-01-01", "2025-12-31", "60"),
        ],
        ("cvm", "11.111.111/0001-01", "6.01"): [
            _cvm_row("cvm-dfp-2025", "DFC_MI", "Caixa Líquido Atividades Operacionais", "2025-01-01", "2025-12-31", "80"),
        ],
        ("cvm", "11.111.111/0001-01", "3.01"): [
            _cvm_row("cvm-dfp-2025", "DRE", "Receita de Venda de Bens e/ou Serviços", "2025-01-01", "2025-12-31", "300"),
        ],
        ("cvm", "11.111.111/0001-01", "1.01.01"): [
            _cvm_row("cvm-dfp-2025", "BPA", "Caixa e Equivalentes de Caixa", "", "2025-12-31", "45"),
        ],
        # DELTA (CVM 22.222.222/0001-02): negative net income, UNIDADE scale
        ("cvm", "22.222.222/0001-02", "1"): [
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "900000", scale="UNIDADE"),
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2024-12-31", "600000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "1.01"): [
            _cvm_row("cvm-dfp-2025", "BPA", "Ativo Circulante", "", "2025-12-31", "360000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "2.01"): [
            _cvm_row("cvm-dfp-2025", "BPP", "Passivo Circulante", "", "2025-12-31", "120000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "2.03"): [
            _cvm_row("cvm-dfp-2025", "BPP", "Patrimônio Líquido Consolidado", "", "2025-12-31", "450000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "3.11"): [
            _cvm_row("cvm-dfp-2025", "DRE", "Lucro/Prejuízo Consolidado do Período", "2025-01-01", "2025-12-31", "-10000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "6.01"): [
            _cvm_row("cvm-dfp-2025", "DFC_MI", "Caixa Líquido Atividades Operacionais", "2025-01-01", "2025-12-31", "-5000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "3.01"): [
            _cvm_row("cvm-dfp-2025", "DRE", "Receita de Venda de Bens e/ou Serviços", "2025-01-01", "2025-12-31", "200000", scale="UNIDADE"),
        ],
        ("cvm", "22.222.222/0001-02", "1.01.01"): [
            _cvm_row("cvm-dfp-2025", "BPA", "Caixa e Equivalentes de Caixa", "", "2025-12-31", "30000", scale="UNIDADE"),
        ],
    }

    return FakeToolbox([c_alpha, c_beta, c_gamma, c_delta], accounts, values)


# ------------------------------------------------------------------ 1. Vocabulary validation


class TestVocabularyValidation:
    def test_real_vocabulary_loads(self) -> None:
        assert lexical_v2.ROOT == ROOT
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        assert set(vocab.metrics.keys()) == set(lexical_v2.METRIC_NAMES)
        assert set(vocab.operations.keys()) == set(lexical_v2.OPERATION_NAMES)
        for patterns in vocab.metrics.values():
            assert len(patterns) > 0
        for patterns in vocab.operations.values():
            assert len(patterns) > 0
        with pytest.raises(FrozenInstanceError):
            vocab.metrics = {}  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            lexical_v2.CompanyRef("sec", "1", "A").name = "B"  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            lexical_v2.TextSpan(0, 1, "x").name = "y"  # type: ignore[misc]

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(lexical_v2.LexicalV2Error, match="missing vocabulary file"):
            lexical_v2.load_vocabulary(tmp_path / "does_not_exist.toml")

    def test_invalid_toml_raises(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.toml"
        bad.write_text("[metrics\nbroken = [", encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error, match="TOML"):
            lexical_v2.load_vocabulary(bad)

    def test_missing_table_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "missing_ops.toml"
        path.write_text('[metrics]\ntotal_assets = ["a"]\n', encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_extra_table_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "extra.toml", overrides={"extra": {"x": ["a"]}})
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_non_table_top_level_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "bad_table.toml"
        path.write_text('metrics = "nope"\n[operations]\nhighest = ["a"]\n', encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error, match="must be a TOML table"):
            lexical_v2.load_vocabulary(path)

    def test_missing_metric_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8")
        lines = [line for line in text.splitlines() if not line.startswith("cash =")]
        path.write_text("\n".join(lines), encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_extra_metric_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8").replace(
            "[operations]", 'ebitda = ["ebitda"]\n\n[operations]'
        )
        path.write_text(text, encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_missing_operation_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if not line.startswith("restated =")
        ]
        path.write_text("\n".join(lines), encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_extra_operation_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        path.write_text(
            path.read_text(encoding="utf-8") + '\naverage = ["avg"]\n',
            encoding="utf-8",
        )
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_empty_list_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8").replace(
            'cash = ["\\\\bcash\\\\s+and\\\\s+cash\\\\s+equivalents\\\\b", "\\\\bcash\\\\s+balance\\\\b"]',
            "cash = []",
        )
        path.write_text(text, encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_non_list_value_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = "revenue"',
        )
        path.write_text(text, encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_non_string_item_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            "revenue = [123]",
        )
        path.write_text(text, encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_empty_string_item_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["   "]',
        )
        path.write_text(text, encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_invalid_regex_raises(self, tmp_path: Path) -> None:
        path = _write_vocab(tmp_path / "v.toml")
        text = path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["[unclosed"]',
        )
        path.write_text(text, encoding="utf-8")
        with pytest.raises(lexical_v2.LexicalV2Error):
            lexical_v2.load_vocabulary(path)

    def test_invalid_utf8_file_raises(self, tmp_path: Path) -> None:
        bad_bytes = tmp_path / "bad_utf8.toml"
        bad_bytes.write_bytes(b"\xff\xfe\x00\x00")
        with pytest.raises(lexical_v2.LexicalV2Error, match="cannot read"):
            lexical_v2.load_vocabulary(bad_bytes)

    def test_base_metric_specs_match_section_4(self) -> None:
        assert lexical_v2.BASE_METRIC_SPECS == {
            "total_assets": ("total assets", "total assets", "instant"),
            "current_assets": ("total current assets", "total current assets", "instant"),
            "current_liabilities": ("total current liabilities", "total current liabilities", "instant"),
            "equity": ("stockholders' equity attributable to the parent", "consolidated equity", "instant"),
            "net_income": ("net income attributable to the parent", "consolidated net income", "annual"),
            "operating_cash_flow": ("net cash from operating activities", "net cash from operating activities", "annual"),
            "revenue": ("net revenue from sales of goods and services", "net revenue from sales of goods and services", "annual"),
            "cash": ("cash and cash equivalents", "cash and cash equivalents", "instant"),
        }
        assert lexical_v2.RATIO_COMPONENTS == {
            "current_ratio": ("current_assets", "current_liabilities"),
            "return_on_assets": ("net_income", "total_assets"),
            "equity_ratio": ("equity", "total_assets"),
            "net_margin": ("net_income", "revenue"),
        }

    @pytest.mark.parametrize(
        ("question", "expected_val"),
        [
            ("What money sitting in the bank did ALPHA WIDGETS INC. (CIK 1001) hold at year-end 2025?", "75"),
            ("How much money collected from customers for selling goods did ALPHA WIDGETS INC. (CIK 1001) take in during 2025?", "500"),
            ("What was the 2025 asset profitability of ALPHA WIDGETS INC. (CIK 1001)?", "0.1250"),
            ("What share of sales did ALPHA WIDGETS INC. (CIK 1001) keep as profit in 2025?", "0.2500"),
            ("By what fraction did everything ALPHA WIDGETS INC. (CIK 1001) owned grow in 2025?", "0.2500"),
            ("At year-end 2025 for ALPHA WIDGETS INC. (CIK 1001), how many times over did holdings expected to turn into cash within twelve months cover everything due within twelve months?", "1.5000"),
            ("What was left for shareholders of ALPHA WIDGETS INC. (CIK 1001) after deducting all debts at year-end 2025?", "450"),
            ("What was the 2025 OCF for ALPHA WIDGETS INC. (CIK 1001)?", "180"),
        ],
    )
    def test_real_vocabulary_unseen_paraphrases(
        self,
        synthetic_toolbox: FakeToolbox,
        question: str,
        expected_val: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        res = lexical_v2.answer(synthetic_toolbox, question, vocab)
        assert res["status"] == "answered"
        assert res["value"] == expected_val


# ------------------------------------------------------------------ 2. All 13 metrics (SEC & CVM)


class TestAllThirteenMetrics:
    @pytest.mark.parametrize(
        ("phrase", "expected_val", "expected_accounts"),
        [
            ("total assets", "1000", ["Assets"]),
            ("current assets", "300", ["AssetsCurrent"]),
            ("current liabilities", "200", ["LiabilitiesCurrent"]),
            ("equity", "450", ["StockholdersEquity"]),
            ("net income", "125", ["NetIncomeLoss"]),
            ("operating cash flow", "180", ["NetCashProvidedByUsedInOperatingActivities"]),
            ("cash balance", "75", ["CashAndCashEquivalentsAtCarryingValue"]),
            ("revenue", "500", ["Revenues"]),
            ("current ratio", "1.5000", ["AssetsCurrent", "LiabilitiesCurrent"]),
            ("return on assets", "0.1250", ["Assets", "NetIncomeLoss"]),
            ("equity ratio", "0.4500", ["Assets", "StockholdersEquity"]),
            ("net margin", "0.2500", ["NetIncomeLoss", "Revenues"]),
            ("asset growth", "0.2500", ["Assets"]),
        ],
    )
    def test_sec_all_13_metrics(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        phrase: str,
        expected_val: str,
        expected_accounts: list[str],
    ) -> None:
        q = f"What was the 2025 {phrase} for ALPHA WIDGETS INC. (CIK 1001)?"
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == expected_val
        assert res["company"] is None
        ev_accounts = sorted({e["account"] for e in res["evidence"]})
        assert ev_accounts == sorted(expected_accounts)

    @pytest.mark.parametrize(
        ("phrase", "expected_val", "expected_accounts"),
        [
            ("total assets", "500000", ["1"]),
            ("current assets", "210000", ["1.01"]),
            ("current liabilities", "100000", ["2.01"]),
            ("equity", "250000", ["2.03"]),
            ("net income", "60000", ["3.11"]),
            ("operating cash flow", "80000", ["6.01"]),
            ("cash and cash equivalents", "45000", ["1.01.01"]),
            ("revenue", "300000", ["3.01"]),
            ("current ratio", "2.1000", ["1.01", "2.01"]),
            ("return on assets", "0.1200", ["1", "3.11"]),
            ("equity ratio", "0.5000", ["1", "2.03"]),
            ("net margin", "0.2000", ["3.01", "3.11"]),
            ("asset growth", "0.2500", ["1"]),
        ],
    )
    def test_cvm_all_13_metrics(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        phrase: str,
        expected_val: str,
        expected_accounts: list[str],
    ) -> None:
        q = f"For GAMA INDÚSTRIA S.A. (CNPJ 11.111.111/0001-01) in 2025, give me its {phrase}."
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == expected_val
        assert res["company"] is None
        ev_accounts = sorted({e["account"] for e in res["evidence"]})
        assert ev_accounts == sorted(expected_accounts)

    def test_no_glossary_disables_en_pt_matching(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        q = "For GAMA INDÚSTRIA S.A. (CNPJ 11.111.111/0001-01) in 2025, what was its total assets?"
        res = lexical_v2.answer(
            synthetic_toolbox, q, synthetic_vocab, use_glossary=False
        )
        assert res == baseline.answer_floor()

    def test_cvm_uses_consolidated_scope_not_individual(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # ind has exact label "Ativo Total" (higher lexical score); con has "Ativo Total Geral" (lower score).
        # With consolidated=True for CVM, ind MUST be excluded and con (500_000) MUST be chosen.
        c = _cvm_company("88.888.888/0001-88", "SCOPE TEST S.A.")
        tb = FakeToolbox(
            [c],
            {
                ("cvm", "88.888.888/0001-88"): [
                    {"account": "1", "label": "Ativo Total", "statement": "BPA", "scope": "ind"},
                    {"account": "1", "label": "Ativo Total Geral", "statement": "BPA", "scope": "con"},
                ]
            },
            {
                ("cvm", "88.888.888/0001-88", "1"): [
                    _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "999", scope="ind"),
                    _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total Geral", "", "2025-12-31", "500", scope="con"),
                ]
            },
        )
        res = lexical_v2.answer(
            tb, "2025 total assets of SCOPE TEST S.A. (CNPJ 88.888.888/0001-88)", synthetic_vocab
        )
        assert res["status"] == "answered"
        assert res["value"] == "500000"


# ------------------------------------------------------------------ 3. Operations


class TestOperations:
    def test_comparison_same_country(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        q = "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the highest total assets in 2025?"
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] is None
        assert res["company"] == "1002"
        assert res["evidence"] == [
            {"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"}
        ]

    def test_comparison_cross_country_by_name_and_by_ids(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Current ratio: ALPHA=1.5, GAMA=2.1, DELTA=3.0 -> DELTA wins
        q_names = (
            "Which company among ALPHA WIDGETS INC., GAMA INDÚSTRIA S.A., and "
            "DELTA SERVIÇOS S.A. had the highest current ratio at year-end 2025?"
        )
        res = lexical_v2.answer(synthetic_toolbox, q_names, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["company"] == "22.222.222/0001-02"
        assert res["value"] is None
        sources = {e["source"] for e in res["evidence"]}
        assert sources == {"sec-fsds-2026q1", "cvm-dfp-2025"}

        # Cross-country with mixed CIK and CNPJ
        q_ids = (
            "Compare ALPHA WIDGETS INC. (CIK 1001) and GAMA INDÚSTRIA S.A. "
            "(CNPJ 11.111.111/0001-01): which had the largest current ratio in 2025?"
        )
        res_ids = lexical_v2.answer(synthetic_toolbox, q_ids, synthetic_vocab)
        assert res_ids["status"] == "answered"
        assert res_ids["company"] == "11.111.111/0001-01"

    def test_count_negative(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Net income: ALPHA=+125, BETA=-50, GAMA=+60000, DELTA=-10000 -> 2 negative
        q = (
            "How many of ALPHA WIDGETS INC., BETA EQUITY CORP, GAMA INDÚSTRIA S.A., "
            "and DELTA SERVIÇOS S.A. had negative net income in 2025?"
        )
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "2"
        assert res["company"] is None
        assert len(res["evidence"]) == 2
        assert {e["account"] for e in res["evidence"]} == {"NetIncomeLoss", "3.11"}

    def test_count_zero_is_not_negative(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        c1 = _sec_company("8101", "ZERO PROFIT INC.")
        c2 = _sec_company("8102", "LOSS PROFIT INC.")
        accounts = {
            ("sec", "8101"): _standard_sec_accounts(),
            ("sec", "8102"): _standard_sec_accounts(),
        }
        values = {
            ("sec", "8101", "NetIncomeLoss"): [_sec_row("adsh-8101-2025", "2025-12-31", "4", "0")],
            ("sec", "8102", "NetIncomeLoss"): [_sec_row("adsh-8102-2025", "2025-12-31", "4", "-1")],
        }
        tb = FakeToolbox([c1, c2], accounts, values)
        res = lexical_v2.answer(
            tb,
            "How many of ZERO PROFIT INC. and LOSS PROFIT INC. had negative net income in 2025?",
            synthetic_vocab,
        )
        assert res["status"] == "answered"
        assert res["value"] == "1"

    def test_count_loss_wording(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        q = "Count how many of ALPHA WIDGETS INC. and BETA EQUITY CORP posted a final loss in 2025."
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "1"

    def test_count_without_negative_returns_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        q = "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had positive net income in 2025?"
        assert lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab) == baseline.answer_floor()

    def test_two_step_standard_order(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Highest net income between ALPHA (+125) and BETA (-50) -> ALPHA; ALPHA's equity ratio = 0.4500
        q = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, find the one with the "
            "highest net income in 2025, then give its equity ratio."
        )
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "0.4500"
        assert res["company"] is None
        ev_accounts = [e["account"] for e in res["evidence"]]
        assert ev_accounts == ["Assets", "NetIncomeLoss", "StockholdersEquity"]

    def test_two_step_reversed_clause_order(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Equity ratio of company with highest net income -> ALPHA -> 0.4500
        q = (
            "Give me the equity ratio in 2025 of the company with the highest "
            "net income among ALPHA WIDGETS INC. and BETA EQUITY CORP."
        )
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "0.4500"
        assert res["company"] is None

    def test_two_step_direct_second_metric_not_rounded(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Highest total assets -> BETA (2000); BETA's revenue = 400 (not rounded to 400.0000)
        q = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the largest "
            "total assets in 2025, and what was its revenue?"
        )
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "400"

    def test_two_step_trap_missing_second_metric_returns_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Highest total assets -> BETA (2000), but BETA has no LiabilitiesCurrent -> no_answer
        q = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, find the company with the "
            "largest total assets in 2025, and report its current ratio."
        )
        assert lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab) == baseline.answer_floor()

    def test_restated_positive_and_negative_signs(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Current liabilities for GAMA: 2025 filing = 125_000, 2024 filing = 100_000 -> +25000
        q_pos = (
            "For GAMA INDÚSTRIA S.A., what was the change in 2024 current liabilities "
            "between the 2024 filing and the 2025 filing?"
        )
        res_pos = lexical_v2.answer(synthetic_toolbox, q_pos, synthetic_vocab)
        assert res_pos["status"] == "answered"
        assert res_pos["value"] == "25000"
        assert res_pos["company"] is None
        assert res_pos["evidence"] == [
            {"source": "cvm-dfp-2024", "account": "2.01", "period": "2024-12-31"},
            {"source": "cvm-dfp-2025", "account": "2.01", "period": "2024-12-31"},
        ]

        # Current assets for GAMA: 2025 filing = 180_000, 2024 filing = 200_000 -> -20000
        q_neg = (
            "For GAMA INDÚSTRIA S.A., how much did current assets change between the two filings?"
        )
        res_neg = lexical_v2.answer(synthetic_toolbox, q_neg, synthetic_vocab)
        assert res_neg["status"] == "answered"
        assert res_neg["value"] == "-20000"

    def test_restated_on_sec_returns_no_answer(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Even if an SEC company had both 2024 and 2025 10-K filings, restated is CVM-only.
        sec_both = _sec_company(
            "8201",
            "SEC TWO FILINGS INC.",
            filings=[
                {
                    "filing_id": "adsh-8201-2024",
                    "form": "10-K",
                    "fiscal_year": "2024",
                    "period": "2024-12-31",
                    "filed": "2025-02-20",
                },
                {
                    "filing_id": "adsh-8201-2025",
                    "form": "10-K",
                    "fiscal_year": "2025",
                    "period": "2025-12-31",
                    "filed": "2026-02-20",
                },
            ],
        )
        tb = FakeToolbox(
            [sec_both],
            {("sec", "8201"): _standard_sec_accounts()},
            {
                ("sec", "8201", "Assets"): [
                    _sec_row("adsh-8201-2024", "2024-12-31", "0", "100"),
                    _sec_row("adsh-8201-2025", "2024-12-31", "0", "120"),
                ]
            },
        )
        q = "For SEC TWO FILINGS INC. (CIK 8201), what was the restated total assets change between the two filings?"
        assert lexical_v2.answer(tb, q, synthetic_vocab) == baseline.answer_floor()

    def test_restated_missing_new_or_old_filing_returns_no_answer(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        c_no_old = _cvm_company("66.666.666/0001-06", "ONLY NEW S.A.")
        c_no_new = _cvm_company("77.777.777/0001-07", "ONLY OLD S.A.")
        accounts = {
            ("cvm", "66.666.666/0001-06"): _standard_cvm_accounts(),
            ("cvm", "77.777.777/0001-07"): _standard_cvm_accounts(),
        }
        values = {
            ("cvm", "66.666.666/0001-06", "1"): [
                _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2024-12-31", "100"),
            ],
            ("cvm", "77.777.777/0001-07", "1"): [
                _cvm_row("cvm-dfp-2024", "BPA", "Ativo Total", "", "2024-12-31", "100"),
            ],
        }
        tb = FakeToolbox([c_no_old, c_no_new], accounts, values)
        assert (
            lexical_v2.answer(tb, "ONLY NEW S.A. restated total assets between the two filings", synthetic_vocab)
            == baseline.answer_floor()
        )
        assert (
            lexical_v2.answer(tb, "ONLY OLD S.A. restated total assets between the two filings", synthetic_vocab)
            == baseline.answer_floor()
        )

    def test_two_step_step1_tie_and_metric_ordering_edge_cases(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
        tmp_path: Path,
    ) -> None:
        # Step 1 tie -> no_answer
        c1 = _sec_company("8301", "STEP TIE ONE INC.")
        c2 = _sec_company("8302", "STEP TIE TWO INC.")
        accounts = {
            ("sec", "8301"): _standard_sec_accounts(),
            ("sec", "8302"): _standard_sec_accounts(),
        }
        values = {
            ("sec", "8301", "Assets"): [_sec_row("adsh-8301-2025", "2025-12-31", "0", "500")],
            ("sec", "8301", "Revenues"): [_sec_row("adsh-8301-2025", "2025-12-31", "4", "100")],
            ("sec", "8302", "Assets"): [_sec_row("adsh-8302-2025", "2025-12-31", "0", "500")],
            ("sec", "8302", "Revenues"): [_sec_row("adsh-8302-2025", "2025-12-31", "4", "200")],
        }
        tb = FakeToolbox([c1, c2], accounts, values)
        assert (
            lexical_v2.answer(
                tb,
                "Among STEP TIE ONE INC. and STEP TIE TWO INC., highest total assets in 2025 then revenue",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )

        # Overlapping highest inside metric span, repeated metric (far + close), and equal distance tie
        c3 = _sec_company("8303", "ORDER ONE INC.")
        c4 = _sec_company("8304", "ORDER TWO INC.")
        tb2 = FakeToolbox(
            [c3, c4],
            {("sec", "8303"): _standard_sec_accounts(), ("sec", "8304"): _standard_sec_accounts()},
            {
                ("sec", "8303", "Assets"): [_sec_row("adsh-8303-2025", "2025-12-31", "0", "100")],
                ("sec", "8303", "Revenues"): [_sec_row("adsh-8303-2025", "2025-12-31", "4", "900")],
                ("sec", "8304", "Assets"): [_sec_row("adsh-8304-2025", "2025-12-31", "0", "500")],
                ("sec", "8304", "Revenues"): [_sec_row("adsh-8304-2025", "2025-12-31", "4", "200")],
            },
        )
        # Same metric in both steps with single-clause ordering no longer allowed without step boundary;
        # use ";" / "then" so both steps sit in separate clauses.
        # Equal-distance tie when both clauses lack/have highest:
        res_eq = lexical_v2.answer(
            tb2,
            "Among ORDER ONE INC. and ORDER TWO INC. in 2025: revenue, highest; total assets",
            synthetic_vocab,
        )
        assert res_eq["value"] == "100"

        # Repeated metric in clause 1 and clause 2 with highest in clause 2:
        res_rep = lexical_v2.answer(
            tb2,
            "In 2025 for ORDER ONE INC. and ORDER TWO INC.: revenue; then largest total assets",
            synthetic_vocab,
        )
        assert res_rep["value"] == "200"
        res_rep2 = lexical_v2.answer(
            tb2,
            "In 2025 for ORDER ONE INC. and ORDER TWO INC.: total assets; largest revenue and revenue",
            synthetic_vocab,
        )
        assert res_rep2["value"] == "100"

        # Overlapping highest span inside a custom metric pattern (dist=0) in clause 2
        custom_path = _write_vocab(tmp_path / "overlap_vocab.toml")
        custom_text = custom_path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["\\\\brevenue\\\\b", "\\\\bhighest\\\\s+sales\\\\b"]',
        )
        custom_path.write_text(custom_text, encoding="utf-8")
        custom_vocab = lexical_v2.load_vocabulary(custom_path)
        res_ov = lexical_v2.answer(
            tb2,
            "2025 ORDER ONE INC. and ORDER TWO INC.: total assets; highest sales",
            custom_vocab,
        )
        assert res_ov["value"] == "100"


# ------------------------------------------------------------------ 4. Company name rules


class TestCompanyResolution:
    def test_case_accent_and_repeated_spaces_insensitive(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        q = "What was the 2025 total assets for gama   industria   s.a.?"
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "500000"

        # Leading/trailing spaces on stored company name must be stripped for matching at string start
        padded_co = _sec_company("2099", "  PADDED CORP  ")
        tb_pad = FakeToolbox(
            [padded_co],
            {("sec", "2099"): _standard_sec_accounts()},
            {("sec", "2099", "Assets"): [_sec_row("adsh-2099-2025", "2025-12-31", "0", "77")]},
        )
        assert lexical_v2.answer(tb_pad, "PADDED CORP 2025 total assets", synthetic_vocab)["value"] == "77"

    def test_company_words_not_counted_as_question_words(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # "BETA EQUITY CORP" contains the word "EQUITY"! Asking for its revenue must NOT see "equity".
        q_name = "What was the 2025 revenue of BETA EQUITY CORP?"
        res_name = lexical_v2.answer(synthetic_toolbox, q_name, synthetic_vocab)
        assert res_name["status"] == "answered"
        assert res_name["value"] == "400"

        # Same when identified by CIK!
        q_cik = "What was the 2025 revenue of BETA EQUITY CORP (CIK 1002)?"
        res_cik = lexical_v2.answer(synthetic_toolbox, q_cik, synthetic_vocab)
        assert res_cik["status"] == "answered"
        assert res_cik["value"] == "400"

    def test_longer_company_name_wins_over_contained_shorter_name(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        prefix_co = _sec_company("2001", "SUNRISE CORP")
        suffix_co = _sec_company("2003", "CORP HOLDINGS")
        long_co = _sec_company("2002", "SUNRISE CORP HOLDINGS")
        empty_co = _sec_company("2004", "")
        accounts = {
            ("sec", "2001"): _standard_sec_accounts(),
            ("sec", "2002"): _standard_sec_accounts(),
            ("sec", "2003"): _standard_sec_accounts(),
            ("sec", "2004"): _standard_sec_accounts(),
        }
        values = {
            ("sec", "2001", "Assets"): [_sec_row("adsh-2001-2025", "2025-12-31", "0", "111")],
            ("sec", "2002", "Assets"): [_sec_row("adsh-2002-2025", "2025-12-31", "0", "999")],
            ("sec", "2003", "Assets"): [_sec_row("adsh-2003-2025", "2025-12-31", "0", "222")],
        }
        tb = FakeToolbox([prefix_co, suffix_co, long_co, empty_co], accounts, values)
        res = lexical_v2.answer(
            tb, "SUNRISE CORP HOLDINGS 2025 total assets", synthetic_vocab
        )
        assert res["status"] == "answered"
        assert res["value"] == "999"

        # Repeated mention of the same company by name deduplicates to 1 company
        res_dup = lexical_v2.answer(
            tb, "For SUNRISE CORP HOLDINGS, check SUNRISE CORP HOLDINGS 2025 total assets", synthetic_vocab
        )
        assert res_dup["status"] == "answered"
        assert res_dup["value"] == "999"

        # Boundary checks: glued prefix/suffix letters must NOT match
        assert (
            lexical_v2.answer(tb, "XSUNRISE CORP 2025 total assets", synthetic_vocab)
            == baseline.answer_floor()
        )
        assert (
            lexical_v2.answer(tb, "CORP HOLDINGSX 2025 total assets", synthetic_vocab)
            == baseline.answer_floor()
        )

    def test_identifier_edge_cases_dedup_masking_and_source_check(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # CIK "2024" and CNPJ with "/2024-" look like years: both must be masked!
        c_yr = _sec_company("2024", "YEARLIKE EQUITY INC.")
        c_name_2024 = _sec_company("100", "2024 HOLDINGS")
        c_cvm = _cvm_company("11.111.111/2024-01", "GAMA S.A.")
        # Extra company with same ID "2024" in wrong source ("cvm" < "sec" alphabetically)
        c_wrong_src = _cvm_company("2024", "OTHER CO")
        accounts = {
            ("sec", "2024"): _standard_sec_accounts(),
            ("sec", "100"): _standard_sec_accounts(),
            ("cvm", "11.111.111/2024-01"): _standard_cvm_accounts(),
            ("cvm", "2024"): _standard_cvm_accounts(),
        }
        values = {
            ("sec", "2024", "Assets"): [_sec_row("adsh-2024-2025", "2025-12-31", "0", "333")],
            ("cvm", "11.111.111/2024-01", "1"): [
                _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "100")
            ],
        }
        tb = FakeToolbox([c_wrong_src, c_name_2024, c_yr, c_cvm], accounts, values)

        # Duplicate CIK 2024 must deduplicate to 1 company, mask "2024", AND mask "EQUITY" from SEC name
        res = lexical_v2.answer(
            tb, "CIK 2024 total assets in 2025 for YEARLIKE EQUITY INC. (CIK 2024)", synthetic_vocab
        )
        assert res["status"] == "answered"
        assert res["value"] == "333"

        # CNPJ containing /2024- must be masked so 2024 does not conflict with 2025
        res_cnpj = lexical_v2.answer(
            tb, "GAMA S.A. (CNPJ 11.111.111/2024-01) total assets for 2025", synthetic_vocab
        )
        assert res_cnpj["status"] == "answered"
        assert res_cnpj["value"] == "100000"

        # Mixed CNPJ first, then CIK -> both resolved
        res_mix = lexical_v2.answer(
            tb,
            "Compare GAMA S.A. (CNPJ 11.111.111/2024-01) and YEARLIKE EQUITY INC. (CIK 2024) for highest 2025 total assets",
            synthetic_vocab,
        )
        assert res_mix["status"] == "answered"
        assert res_mix["company"] == "11.111.111/2024-01"

    def test_dual_country_filing_variants_and_single_missing_filing_in_comparison(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Variant A: SEC has 10-K for 2024 (wrong fy) vs CVM with DFP period=2025-12-31 (custom filing_id)
        sec_old = _sec_company(
            "3101",
            "VAR A CORP",
            filings=[
                {
                    "filing_id": "adsh-3101-2024",
                    "form": "10-K",
                    "fiscal_year": "2024",
                    "period": "2024-12-31",
                    "filed": "2025-02-20",
                }
            ],
        )
        cvm_by_period = _cvm_company(
            "31.111.111/0001-01",
            "VAR A CORP",
            filings=[{"filing_id": "cvm-custom", "form": "DFP", "period": "2025-12-31"}],
        )
        # Variant B: CVM has ITR (not DFP) and DFP 2024 vs SEC 10-K 2025 -> SEC wins
        cvm_wrong = _cvm_company(
            "32.222.222/0001-02",
            "VAR B CORP",
            filings=[
                {"filing_id": "cvm-itr-2025", "form": "ITR", "period": "2025-12-31"},
                {"filing_id": "cvm-dfp-2024", "form": "DFP", "period": "2024-12-31"},
            ],
        )
        sec_ok = _sec_company("3102", "VAR B CORP")
        # Variant C: CVM DFP matched only by filing_id ending with -2025 (period not starting with 2025)
        cvm_by_id = _cvm_company(
            "33.333.333/0001-03",
            "VAR C CORP",
            filings=[{"filing_id": "cvm-dfp-2025", "form": "DFP", "period": "2026-01-01"}],
        )
        sec_20f = _sec_company(
            "3103",
            "VAR C CORP",
            filings=[
                {
                    "filing_id": "adsh-3103",
                    "form": "20-F",
                    "fiscal_year": "2025",
                    "period": "2025-12-31",
                    "filed": "2026-03-01",
                }
            ],
        )
        # Single company with only 10-Q inside a comparison must NOT be dropped (whole comparison -> no_answer)
        sec_only_10q = _sec_company(
            "3104",
            "NO ANNUAL INC.",
            filings=[
                {
                    "filing_id": "adsh-3104",
                    "form": "10-Q",
                    "fiscal_year": "2025",
                    "period": "2025-09-30",
                    "filed": "2025-11-01",
                }
            ],
        )
        sec_peer = _sec_company("3105", "HAS ANNUAL INC.")

        accounts = {
            ("cvm", "31.111.111/0001-01"): _standard_cvm_accounts(),
            ("sec", "3102"): _standard_sec_accounts(),
            ("cvm", "33.333.333/0001-03"): _standard_cvm_accounts(),
            ("sec", "3104"): _standard_sec_accounts(),
            ("sec", "3105"): _standard_sec_accounts(),
        }
        values = {
            ("cvm", "31.111.111/0001-01", "1"): [
                _cvm_row("cvm-custom", "BPA", "Ativo Total", "", "2025-12-31", "12")
            ],
            ("sec", "3102", "Assets"): [_sec_row("adsh-3102-2025", "2025-12-31", "0", "456")],
            ("cvm", "33.333.333/0001-03", "1"): [
                _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "34")
            ],
            ("sec", "3105", "Assets"): [_sec_row("adsh-3105-2025", "2025-12-31", "0", "789")],
        }
        tb = FakeToolbox(
            [sec_old, cvm_by_period, cvm_wrong, sec_ok, cvm_by_id, sec_20f, sec_only_10q, sec_peer],
            accounts,
            values,
        )
        assert lexical_v2.answer(tb, "VAR A CORP 2025 total assets", synthetic_vocab)["value"] == "12000"
        assert lexical_v2.answer(tb, "VAR B CORP 2025 total assets", synthetic_vocab)["value"] == "456"
        assert lexical_v2.answer(tb, "VAR C CORP 2025 total assets", synthetic_vocab)["value"] == "34000"
        assert (
            lexical_v2.answer(
                tb,
                "Which of NO ANNUAL INC. and HAS ANNUAL INC. had the highest 2025 total assets?",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )

    def test_dual_country_name_disambiguated_by_house_rules_filing(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # SEC has only 20-F; CVM has DFP 2025 -> CVM wins!
        sec_adr = _sec_company(
            "3001",
            "PACIFICO S.A.",
            filings=[
                {
                    "filing_id": "adsh-3001-20f",
                    "form": "20-F",
                    "fiscal_year": "2025",
                    "period": "2025-12-31",
                    "filed": "2026-03-01",
                }
            ],
        )
        cvm_local = _cvm_company("33.333.333/0001-03", "PACIFICO S.A.")
        accounts = {
            ("sec", "3001"): _standard_sec_accounts(),
            ("cvm", "33.333.333/0001-03"): _standard_cvm_accounts(),
        }
        values = {
            ("cvm", "33.333.333/0001-03", "1"): [
                _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "777")
            ],
        }
        tb = FakeToolbox([sec_adr, cvm_local], accounts, values)
        res = lexical_v2.answer(
            tb, "What were the 2025 total assets of PACIFICO S.A.?", synthetic_vocab
        )
        assert res["status"] == "answered"
        assert res["value"] == "777000"

    def test_dual_country_both_valid_filings_returns_no_answer(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        sec_co = _sec_company("3002", "DUAL CORP")
        cvm_co = _cvm_company("44.444.444/0001-04", "DUAL CORP")
        accounts = {
            ("sec", "3002"): _standard_sec_accounts(),
            ("cvm", "44.444.444/0001-04"): _standard_cvm_accounts(),
        }
        values = {
            ("sec", "3002", "Assets"): [_sec_row("adsh-3002-2025", "2025-12-31", "0", "100")],
            ("cvm", "44.444.444/0001-04", "1"): [
                _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "200")
            ],
        }
        tb = FakeToolbox([sec_co, cvm_co], accounts, values)
        assert (
            lexical_v2.answer(tb, "What were the 2025 total assets of DUAL CORP?", synthetic_vocab)
            == baseline.answer_floor()
        )
        # Disambiguated explicitly by CIK must succeed (and mask "DUAL CORP" before name search!)
        assert (
            lexical_v2.answer(tb, "What were the 2025 total assets of DUAL CORP (CIK 3002)?", synthetic_vocab)["value"]
            == "100"
        )
        assert (
            lexical_v2.answer(tb, "What were the 2025 total assets of DUAL CORP(CIK 3002)?", synthetic_vocab)["value"]
            == "100"
        )

    def test_find_company_prunes_empty_chunks_and_expands_truncated(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # max_results=1: both "common" and "zeta" are truncated individually (returning 4001/4000),
        # so ONLY expanding to "common zeta" finds 4002!
        companies = [
            _sec_company("4000", "ALPHA ZETA"),
            _sec_company("4001", "COMMON ALPHA"),
            _sec_company("4002", "COMMON ZETA"),
            _sec_company("4003", "UNIQUE CORP"),
        ]
        accounts = {("sec", cid): _standard_sec_accounts() for cid in ("4000", "4001", "4002", "4003")}
        values = {
            ("sec", "4002", "Assets"): [_sec_row("adsh-4002-2025", "2025-12-31", "0", "321")],
            ("sec", "4003", "Assets"): [_sec_row("adsh-4003-2025", "2025-12-31", "0", "654")],
        }
        tb = FakeToolbox(companies, accounts, values, max_results=1)
        res = lexical_v2.answer(
            tb, "Nonexistent phrase before COMMON ZETA total assets 2025.", synthetic_vocab
        )
        assert res["status"] == "answered"
        assert res["value"] == "321"
        assert "nonexistent" in tb.find_company_queries
        assert "nonexistent phrase" not in tb.find_company_queries
        assert "common zeta" in tb.find_company_queries

        # Non-truncated match ("unique") must NOT expand further to "unique corp"
        tb.find_company_queries.clear()
        res_u = lexical_v2.answer(tb, "repeat repeat UNIQUE CORP total assets 2025", synthetic_vocab)
        assert res_u["value"] == "654"
        assert "unique" in tb.find_company_queries
        assert "unique corp" not in tb.find_company_queries
        assert tb.find_company_queries.count("repeat") == 1

    def test_unknown_company_returns_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        assert (
            lexical_v2.answer(
                synthetic_toolbox,
                "What were 2025 total assets of UNKNOWN CO (CIK 999999)?",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )
        assert (
            lexical_v2.answer(
                synthetic_toolbox,
                "What were 2025 total assets of TOTALLY FAKE COMPANY?",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )


# ------------------------------------------------------------------ 5. Dates, ties, missing, rounding


class TestDatesTiesMissingRounding:
    @pytest.mark.parametrize(
        ("date_text", "expected"),
        [
            ("as of 2025-12-31", "1000"),
            ("as of 15 December 2025", "950"),
            ("as of Dec 15, 2025", "950"),
            ("as of December 31, 2025", "1000"),
            ("as of Dec 31, 2025", "1000"),
            ("as of Jan 31, 2025", "850"),
            ("as of 31 January 2025", "850"),
            ("as of 30 June 2025", "900"),
            ("for 2025 as of 30 June 2025", "900"),
            ("at year-end 2024", "800"),
            ("note 10 2025", "1000"),
            ("for 2025", "1000"),
        ],
    )
    def test_date_formats(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        date_text: str,
        expected: str,
    ) -> None:
        q = f"What were total assets of ALPHA WIDGETS INC. (CIK 1001) {date_text}?"
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == expected

    def test_missing_invalid_and_conflicting_dates_return_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        for q in [
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001)?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) on 2025-02-30?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) on 31 February 2025?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) on February 30, 2025?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) on 2024-12-31 and 2025-12-31?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) on 30 June 2025 and 31 December 2025?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) for 2024 as of 30 June 2025?",
            "What were total assets of ALPHA WIDGETS INC. (CIK 1001) for 2024 and 2025?",
            "What was asset growth of ALPHA WIDGETS INC. (CIK 1001) from 2023 to 2025?",
            "What was asset growth of ALPHA WIDGETS INC. (CIK 1001) in 2024, 2025, and 2026?",
            "For GAMA INDÚSTRIA S.A., restated total assets on 30 June 2024 between the two filings?",
            "For GAMA INDÚSTRIA S.A., restated total assets for 2022 between the two filings?",
        ]:
            assert lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab) == baseline.answer_floor()

    def test_asset_growth_allows_consecutive_years(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        q = "What was the asset growth of ALPHA WIDGETS INC. (CIK 1001) from 2024 to 2025?"
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["value"] == "0.2500"

    @pytest.mark.parametrize(
        "period",
        ["in 20\u0662\u0665", "from 2024 to 20\u0662\u0665", "from 20\u0662\u0664 to 2025"],
    )
    def test_a_year_with_digits_of_another_alphabet_is_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        period: str,
    ) -> None:
        q = f"What was the asset growth of ALPHA WIDGETS INC. (CIK 1001) {period}?"
        assert lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab) == baseline.answer_floor()

    def test_tie_in_highest_returns_no_answer(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        c1 = _sec_company("5001", "TIE ONE INC.")
        c2 = _sec_company("5002", "TIE TWO INC.")
        accounts = {
            ("sec", "5001"): _standard_sec_accounts(),
            ("sec", "5002"): _standard_sec_accounts(),
        }
        values = {
            ("sec", "5001", "Assets"): [_sec_row("adsh-5001-2025", "2025-12-31", "0", "500")],
            ("sec", "5002", "Assets"): [_sec_row("adsh-5002-2025", "2025-12-31", "0", "500")],
        }
        tb = FakeToolbox([c1, c2], accounts, values)
        res = lexical_v2.answer(
            tb, "Which of TIE ONE INC. and TIE TWO INC. had the highest total assets in 2025?", synthetic_vocab
        )
        assert res == baseline.answer_floor()

    def test_highest_compares_without_rounding(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # 100001 / 1000000 = 0.100001 vs 100002 / 1000000 = 0.100002 (both round to 0.1000!)
        c1 = _sec_company("5003", "CLOSE ONE INC.")
        c2 = _sec_company("5004", "CLOSE TWO INC.")
        accounts = {
            ("sec", "5003"): _standard_sec_accounts(),
            ("sec", "5004"): _standard_sec_accounts(),
        }
        values = {
            ("sec", "5003", "Assets"): [_sec_row("adsh-5003-2025", "2025-12-31", "0", "1000000")],
            ("sec", "5003", "StockholdersEquity"): [_sec_row("adsh-5003-2025", "2025-12-31", "0", "100001")],
            ("sec", "5004", "Assets"): [_sec_row("adsh-5004-2025", "2025-12-31", "0", "1000000")],
            ("sec", "5004", "StockholdersEquity"): [_sec_row("adsh-5004-2025", "2025-12-31", "0", "100002")],
        }
        tb = FakeToolbox([c1, c2], accounts, values)
        res = lexical_v2.answer(
            tb,
            "Which of CLOSE ONE INC. and CLOSE TWO INC. had the highest equity ratio in 2025?",
            synthetic_vocab,
        )
        assert res["status"] == "answered"
        assert res["company"] == "5004"

    def test_missing_one_company_in_comparison_or_count_returns_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # BETA is missing LiabilitiesCurrent -> current ratio missing for BETA
        q_cmp = "Which of ALPHA WIDGETS INC. and BETA EQUITY CORP had the highest current ratio in 2025?"
        assert lexical_v2.answer(synthetic_toolbox, q_cmp, synthetic_vocab) == baseline.answer_floor()

        q_cnt = "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had negative current liabilities in 2025?"
        assert lexical_v2.answer(synthetic_toolbox, q_cnt, synthetic_vocab) == baseline.answer_floor()

    def test_round_half_even_for_ratios(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # 1 / 20000 = 0.00005 -> rounds to 0.0000 (even)
        # 3 / 20000 = 0.00015 -> rounds to 0.0002 (even)
        # -1 / 100000 = -0.00001 -> rounds to 0.0000 (no negative zero)
        c1 = _sec_company("6001", "EVEN DOWN INC.")
        c2 = _sec_company("6002", "EVEN UP INC.")
        c3 = _sec_company("6003", "NEG ZERO INC.")
        accounts = {
            ("sec", "6001"): _standard_sec_accounts(),
            ("sec", "6002"): _standard_sec_accounts(),
            ("sec", "6003"): _standard_sec_accounts(),
        }
        values = {
            ("sec", "6001", "Assets"): [_sec_row("adsh-6001-2025", "2025-12-31", "0", "20000")],
            ("sec", "6001", "NetIncomeLoss"): [_sec_row("adsh-6001-2025", "2025-12-31", "4", "1")],
            ("sec", "6002", "Assets"): [_sec_row("adsh-6002-2025", "2025-12-31", "0", "20000")],
            ("sec", "6002", "NetIncomeLoss"): [_sec_row("adsh-6002-2025", "2025-12-31", "4", "3")],
            ("sec", "6003", "Assets"): [_sec_row("adsh-6003-2025", "2025-12-31", "0", "100000")],
            ("sec", "6003", "NetIncomeLoss"): [_sec_row("adsh-6003-2025", "2025-12-31", "4", "-1")],
        }
        tb = FakeToolbox([c1, c2, c3], accounts, values)
        assert lexical_v2.answer(tb, "2025 ROA of EVEN DOWN INC.", synthetic_vocab)["value"] == "0.0000"
        assert lexical_v2.answer(tb, "2025 ROA of EVEN UP INC.", synthetic_vocab)["value"] == "0.0002"
        assert lexical_v2.answer(tb, "2025 ROA of NEG ZERO INC.", synthetic_vocab)["value"] == "0.0000"


# ------------------------------------------------------------------ 6. Weird texts & corrupted store


class TestRobustnessAndFailLoud:
    @pytest.mark.parametrize(
        "weird",
        [
            "",
            "   \t\n  ",
            "???!@#$%^&*()—–…",
            "\u0301\u0302\u0303",
            "2025 total assets of ALPHA WIDGETS INC. (CIK 1001) \ud800",
            "2025 total assets of ALPHA WIDGETS INC. (CIK 1001) \udfff",
            "2025 " * 10,
            "ALPHA WIDGETS INC. in 2025",
            "ALPHA WIDGETS INC. and BETA EQUITY CORP highest in 2025",
            "ALPHA WIDGETS INC. total assets and revenue in 2025",
            "ALPHA WIDGETS INC. and BETA EQUITY CORP total assets in 2025",
            "ALPHA WIDGETS INC. highest total assets in 2025",
            "ALPHA WIDGETS INC. total assets, revenue, and cash balance in 2025",
            "ALPHA WIDGETS INC. and BETA EQUITY CORP highest total assets, revenue, and cash balance in 2025",
            "How many of ALPHA WIDGETS INC. had negative net income in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had negative net income and revenue in 2025?",
            "For GAMA INDÚSTRIA S.A. and DELTA SERVIÇOS S.A., restated total assets between the two filings",
            "For GAMA INDÚSTRIA S.A., restated total assets and revenue between the two filings",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had the highest negative total assets in 2025?",
        ],
    )
    def test_weird_and_ambiguous_texts_return_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        weird: str,
    ) -> None:
        assert lexical_v2.answer(synthetic_toolbox, weird, synthetic_vocab) == baseline.answer_floor()

    def test_non_string_and_non_surrogate_unicode_boundaries(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        assert lexical_v2.answer(synthetic_toolbox, None, synthetic_vocab) == baseline.answer_floor()  # type: ignore[arg-type]
        # Characters just outside the surrogate range (U+D7FF and U+E000) are valid UTF-8 and must NOT be blocked
        q_ok = "What were 2025 total assets of ALPHA WIDGETS INC. (CIK 1001) \ud7ff \ue000?"
        assert lexical_v2.answer(synthetic_toolbox, q_ok, synthetic_vocab)["value"] == "1000"

    def test_metric_span_longest_ambiguity_and_adjacency(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        tmp_path: Path,
    ) -> None:
        # Longest span ("ratio of current assets to current liabilities") beats shorter component spans
        q_ratio = "ALPHA WIDGETS INC. (CIK 1001) 2025 ratio of current assets to current liabilities"
        assert lexical_v2.answer(synthetic_toolbox, q_ratio, synthetic_vocab)["value"] == "1.5000"

        # Two DIFFERENT metrics matching the EXACT same span -> ambiguous -> no_answer
        amb_path = _write_vocab(tmp_path / "amb.toml")
        amb_text = amb_path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["\\\\brevenue\\\\b", "\\\\btotal\\\\s+assets\\\\b"]',
        )
        amb_path.write_text(amb_text, encoding="utf-8")
        amb_vocab = lexical_v2.load_vocabulary(amb_path)
        assert (
            lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) 2025 total assets", amb_vocab)
            == baseline.answer_floor()
        )

        # Adjacent non-overlapping metrics in both length orders (tests both < checks in overlap)
        adj_path = _write_vocab(tmp_path / "adj.toml")
        adj_text = adj_path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["revs", "rv"]',
        ).replace(
            'total_assets = ["\\\\btotal\\\\s+assets\\\\b", "\\\\bbalance\\\\s+sheet\\\\s+total\\\\b"]',
            'total_assets = ["ass"]',
        )
        adj_path.write_text(adj_text, encoding="utf-8")
        adj_vocab = lexical_v2.load_vocabulary(adj_path)
        spans_adj = lexical_v2._match_metrics("assrevs", adj_vocab)
        assert spans_adj is not None and [s.name for s in spans_adj] == ["total_assets", "revenue"]
        spans_adj2 = lexical_v2._match_metrics("assrv", adj_vocab)
        assert spans_adj2 is not None and [s.name for s in spans_adj2] == ["total_assets", "revenue"]

        # Longer overlapping span starting LATER beats shorter span starting EARLIER
        lat_path = _write_vocab(tmp_path / "lat.toml")
        lat_text = lat_path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["alpha beta"]',
        ).replace(
            'total_assets = ["\\\\btotal\\\\s+assets\\\\b", "\\\\bbalance\\\\s+sheet\\\\s+total\\\\b"]',
            'total_assets = ["beta gamma delta"]',
        )
        lat_path.write_text(lat_text, encoding="utf-8")
        lat_vocab = lexical_v2.load_vocabulary(lat_path)
        res_lat = lexical_v2.answer(
            synthetic_toolbox,
            "ALPHA WIDGETS INC. (CIK 1001) 2025 alpha beta gamma delta",
            lat_vocab,
        )
        assert res_lat["value"] == "1000"

    def test_corrupted_store_value_raises_error(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        c = _sec_company("7001", "BROKEN DATA INC.")
        tb = FakeToolbox(
            [c],
            {("sec", "7001"): _standard_sec_accounts()},
            {
                ("sec", "7001", "Assets"): [
                    _sec_row("adsh-7001-2025", "2025-12-31", "0", "NOT_A_NUMBER")
                ]
            },
        )
        with pytest.raises((tools.ToolError, baseline.BaselineError)):
            lexical_v2.answer(
                tb, "What were 2025 total assets of BROKEN DATA INC. (CIK 7001)?", synthetic_vocab
            )

    def test_corrupted_cvm_scale_raises_error(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        c = _cvm_company("55.555.555/0001-05", "ESCALA RUIM S.A.")
        tb = FakeToolbox(
            [c],
            {("cvm", "55.555.555/0001-05"): _standard_cvm_accounts()},
            {
                ("cvm", "55.555.555/0001-05", "1"): [
                    _cvm_row("cvm-dfp-2025", "BPA", "Ativo Total", "", "2025-12-31", "10", scale="BILHAO")
                ]
            },
        )
        with pytest.raises(baseline.BaselineError, match="scale"):
            lexical_v2.answer(
                tb, "2025 total assets of ESCALA RUIM S.A. (CNPJ 55.555.555/0001-05)", synthetic_vocab
            )


# ------------------------------------------------------------------ 7. CLI & DuckDB integration


def _create_mini_store(db_path: Path) -> None:
    con = duckdb.connect(str(db_path))
    try:
        con.execute(
            """
            CREATE TABLE sec_sub (
                source_id VARCHAR, adsh VARCHAR, cik VARCHAR, name VARCHAR,
                form VARCHAR, fy VARCHAR, period VARCHAR, filed VARCHAR
            );
            CREATE TABLE sec_tag (tag VARCHAR, version VARCHAR, tlabel VARCHAR);
            CREATE TABLE sec_num (
                adsh VARCHAR, tag VARCHAR, version VARCHAR, ddate VARCHAR,
                qtrs VARCHAR, uom VARCHAR, segments VARCHAR, coreg VARCHAR, value VARCHAR
            );
            CREATE TABLE cvm_line (
                source_id VARCHAR, statement VARCHAR, scope VARCHAR, CNPJ_CIA VARCHAR,
                DENOM_CIA VARCHAR, DT_REFER VARCHAR, VERSAO VARCHAR, ORDEM_EXERC VARCHAR,
                DT_INI_EXERC VARCHAR, DT_FIM_EXERC VARCHAR, CD_CONTA VARCHAR,
                DS_CONTA VARCHAR, ESCALA_MOEDA VARCHAR, MOEDA VARCHAR, VL_CONTA VARCHAR
            );
            INSERT INTO sec_sub VALUES
                ('sec-fsds-2026q1', 'adsh-9001', '9001', 'MINI CORP', '10-K', '2025', '20251231', '20260215');
            INSERT INTO sec_tag VALUES
                ('Assets', 'us-gaap/2025', 'Total Assets');
            INSERT INTO sec_num VALUES
                ('adsh-9001', 'Assets', 'us-gaap/2025', '20251231', '0', 'USD', '', '', '42000');
            INSERT INTO cvm_line VALUES
                ('cvm-dfp-2025', 'BPA', 'con', '99.999.999/0001-99', 'MINI BRASIL S.A.',
                 '2025-12-31', '1', 'ÚLTIMO', '', '2025-12-31', '1', 'Ativo Total', 'MIL', 'REAL', '15');
            """
        )
    finally:
        con.close()


class TestCLI:
    def test_cli_end_to_end_and_guards(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        (tmp_path / "config").mkdir()
        _write_vocab(tmp_path / "config" / "lexical_v2.toml")

        dev_dir = tmp_path / "benchmark" / "v2" / "dev"
        dev_dir.mkdir(parents=True)
        (dev_dir / "questions.jsonl").write_text(
            json.dumps({"id": "q1-ação", "question": "What were 2025 total assets of MINI CORP?"}, ensure_ascii=False)
            + "\n"
            + json.dumps({"id": "q2", "question": "What were 2025 total assets of MINI BRASIL S.A.?"})
            + "\n",
            encoding="utf-8",
        )

        store = tmp_path / "mini.duckdb"
        _create_mini_store(store)
        out = tmp_path / "out.jsonl"

        rc = lexical_v2.main(
            ["--split", "dev", "--store", str(store), "--out", str(out)],
            root=tmp_path,
        )
        assert rc == 0
        assert "Wrote 2 responses" in capsys.readouterr().out
        raw_out = out.read_text(encoding="utf-8")
        assert "q1-ação" in raw_out
        rows = [json.loads(line) for line in raw_out.splitlines()]
        assert len(rows) == 2
        assert rows[0]["id"] == "q1-ação"
        assert rows[1]["id"] == "q2"
        assert json.loads(rows[0]["response"])["value"] == "42000"
        assert json.loads(rows[1]["response"])["value"] == "15000"

        # Refuses overwrite even before checking store
        rc_dup = lexical_v2.main(
            ["--split", "dev", "--store", str(tmp_path / "nope.duckdb"), "--out", str(out)],
            root=tmp_path,
        )
        assert rc_dup == 1
        assert "already exists" in capsys.readouterr().err

        # Missing store fails cleanly with explicit message
        rc_missing_store = lexical_v2.main(
            ["--split", "dev", "--store", str(tmp_path / "nope.duckdb"), "--out", str(tmp_path / "m.jsonl")],
            root=tmp_path,
        )
        assert rc_missing_store == 1
        assert "missing store database" in capsys.readouterr().err

        # Invalid split to run_lexical_v2 raises LexicalV2Error
        with pytest.raises(lexical_v2.LexicalV2Error, match="invalid split"):
            lexical_v2.run_lexical_v2(
                root=tmp_path,
                split="other",
                store_path=store,
                out_path=tmp_path / "bad.jsonl",
                confirm_exam=False,
                no_glossary=False,
            )

        # CLI requires --split, --store, --out
        for missing_args in (
            ["--store", str(store), "--out", str(tmp_path / "x.jsonl")],
            ["--split", "dev", "--out", str(tmp_path / "x.jsonl")],
            ["--split", "dev", "--store", str(store)],
        ):
            with pytest.raises(SystemExit):
                lexical_v2.main(missing_args, root=tmp_path)

        # --no-glossary works
        out_ng = tmp_path / "out_ng.jsonl"
        rc_ng = lexical_v2.main(
            ["--split", "dev", "--store", str(store), "--out", str(out_ng), "--no-glossary"],
            root=tmp_path,
        )
        assert rc_ng == 0
        ng_rows = [json.loads(line) for line in out_ng.read_text(encoding="utf-8").splitlines()]
        assert json.loads(ng_rows[0]["response"])["value"] == "42000"
        assert json.loads(ng_rows[1]["response"])["status"] == "no_answer"

    def test_cli_exam_requires_confirm_and_vocab_checked_before_questions(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "config").mkdir()
        store = tmp_path / "mini.duckdb"
        _create_mini_store(store)

        # Missing vocabulary must fail BEFORE checking questions.jsonl (which doesn't even exist)
        rc_no_vocab = lexical_v2.main(
            ["--split", "dev", "--store", str(store), "--out", str(tmp_path / "a.jsonl")],
            root=tmp_path,
        )
        assert rc_no_vocab == 1
        assert "ERROR:" in capsys.readouterr().err

        _write_vocab(tmp_path / "config" / "lexical_v2.toml")
        exam_dir = tmp_path / "benchmark" / "v2" / "exam"
        exam_dir.mkdir(parents=True)
        (exam_dir / "questions.jsonl").write_text(
            json.dumps({"id": "e1", "question": "2025 total assets of MINI CORP"}) + "\n",
            encoding="utf-8",
        )

        rc_refused = lexical_v2.main(
            ["--split", "exam", "--store", str(store), "--out", str(tmp_path / "e.jsonl")],
            root=tmp_path,
        )
        assert rc_refused == 1
        assert "ERROR:" in capsys.readouterr().err

        rc_ok = lexical_v2.main(
            [
                "--split",
                "exam",
                "--store",
                str(store),
                "--out",
                str(tmp_path / "e.jsonl"),
                "--confirm-exam",
            ],
            root=tmp_path,
        )
        assert rc_ok == 0


# ------------------------------------------------------------------ 8. Correction round: classes 1-7


class TestCorrectionRound:
    # 1a. Unrecognized company in a list & mixed ID + name
    @pytest.mark.parametrize(
        "question",
        [
            "Among ALPHA WIDGETS INC., BETA EQUITY CORP, and PHANTOM VENTURES LTD, which had the highest total assets in 2025?",
            "Among PHANTOM VENTURES LTD., ALPHA WIDGETS INC., and BETA EQUITY CORP, which had the highest total assets in 2025?",
            "Among ALPHA WIDGETS INC., PHANTOM VENTURES LTD, and BETA EQUITY CORP, which had the highest total assets in 2025?",
            "How many of ALPHA WIDGETS INC., BETA EQUITY CORP, and PHANTOM VENTURES LTD had negative net income in 2025?",
            "Among ALPHA WIDGETS INC., BETA EQUITY CORP, and PHANTOM VENTURES LTD, find the highest total assets in 2025 and give its revenue.",
            "Among ALPHA WIDGETS INC., BETA EQUITY CORP, and ALPHA WIDGETS, which had the highest total assets in 2025?",
            "Among ALPHA WIDGETS INC. (CIK 1001), BETA EQUITY CORP (CIK 1002), and PHANTOM VENTURES LTD, which had the highest total assets in 2025?",
        ],
    )
    def test_1a_unrecognized_company_in_list_returns_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
        question: str,
    ) -> None:
        assert lexical_v2.answer(synthetic_toolbox, question, synthetic_vocab) == baseline.answer_floor()

    def test_1a_mixed_ids_and_known_name_answers_correctly(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # ALPHA (1000), BETA (2000), GAMA (500000) -> GAMA wins even though only GAMA has no ID
        q = (
            "Among ALPHA WIDGETS INC. (CIK 1001), BETA EQUITY CORP (CIK 1002), and "
            "GAMA INDÚSTRIA S.A., which had the highest total assets in 2025?"
        )
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["status"] == "answered"
        assert res["company"] == "11.111.111/0001-01"

    # 1b. Variant & unreadable CIK / CNPJ markers
    def test_1b_variant_and_unreadable_identifiers(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # Unknown CIK with colon must NOT fall back to company name
        assert (
            lexical_v2.answer(
                synthetic_toolbox,
                "What were 2025 total assets of ALPHA WIDGETS INC. (CIK: 88888)?",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )
        # Unreadable CIK / CNPJ markers must return no_answer
        assert (
            lexical_v2.answer(
                synthetic_toolbox,
                "What were 2025 total assets of ALPHA WIDGETS INC. (CIK: N/A)?",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )
        assert (
            lexical_v2.answer(
                synthetic_toolbox,
                "What were 2025 total assets of GAMA INDÚSTRIA S.A. (CNPJ 12345)?",
                synthetic_vocab,
            )
            == baseline.answer_floor()
        )
        # Valid CIK with colon & leading zeros resolves cleanly
        res_cik = lexical_v2.answer(
            synthetic_toolbox,
            "What were 2025 total assets of ALPHA WIDGETS INC. (CIK: 00001001)?",
            synthetic_vocab,
        )
        assert res_cik["value"] == "1000"
        # Valid CNPJ with colon and 14-digit unformatted CNPJ resolve cleanly
        res_cnpj = lexical_v2.answer(
            synthetic_toolbox,
            "What were 2025 total assets of GAMA INDÚSTRIA S.A. (CNPJ: 11.111.111/0001-01)?",
            synthetic_vocab,
        )
        assert res_cnpj["value"] == "500000"
        res_cnpj_raw = lexical_v2.answer(
            synthetic_toolbox,
            "What were 2025 total assets of GAMA INDÚSTRIA S.A. (CNPJ 11111111000101)?",
            synthetic_vocab,
        )
        assert res_cnpj_raw["value"] == "500000"

    # 2. Non-year-end dates, date formats, and asset_growth full-date range
    @pytest.mark.parametrize(
        "date_clause",
        [
            "in April 2025",
            "at the close of March 2025",
            "as of 15/08/2025",
            "as of 08/15/2025",
            "as of 15.08.2025",
            "as of 04/05/2025",
            "as of 2025-8-15",
            "as of 15 Aug 2025",
            "as of Aug. 15, 2025",
            "on the 15th of August 2025",
            "on August 15th of 2025",
            "for Q2 2025",
            "for the second half of 2025",
            "at mid-2025",
            "at the beginning of 2025",
            "two years before the end of 2025",
        ],
    )
    def test_2_non_year_end_dates_never_fall_back_to_dec31(
        self,
        synthetic_toolbox: FakeToolbox,
        date_clause: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        q = f"What were total assets of ALPHA WIDGETS INC. (CIK 1001) {date_clause}?"
        assert lexical_v2.answer(synthetic_toolbox, q, vocab) == baseline.answer_floor()

    @pytest.mark.parametrize(
        "date_clause",
        [
            "as of 15/12/2025",
            "as of 12/15/2025",
            "as of 15.12.2025",
            "as of 2025-12-15",
            "on 15th December 2025",
            "on December 15th, 2025",
            "on the 15th of December 2025",
            "on December 15th of 2025",
        ],
    )
    def test_2_and_7b_explicit_non_yearend_formats_and_ordinals_parse_exact_date(
        self,
        synthetic_toolbox: FakeToolbox,
        date_clause: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        q = f"What were total assets of ALPHA WIDGETS INC. (CIK 1001) {date_clause}?"
        res = lexical_v2.answer(synthetic_toolbox, q, vocab)
        assert res["status"] == "answered"
        assert res["value"] == "950"

    def test_2_asset_growth_accepts_full_dates_one_year_apart(
        self,
        synthetic_toolbox: FakeToolbox,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        q_ok = "What was asset growth of ALPHA WIDGETS INC. (CIK 1001) from 31 December 2024 to 31 December 2025?"
        assert lexical_v2.answer(synthetic_toolbox, q_ok, vocab)["value"] == "0.2500"
        q_bad = "What was asset growth of ALPHA WIDGETS INC. (CIK 1001) from 30 June 2024 to 31 December 2025?"
        assert lexical_v2.answer(synthetic_toolbox, q_bad, vocab) == baseline.answer_floor()

    # 3a. Highest modifiers, exclusions, and inverted polarity
    @pytest.mark.parametrize(
        "question",
        [
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the second-largest total assets in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the third highest total assets in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the next biggest total assets in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which was not the highest in total assets in 2025?",
            "Excluding BETA EQUITY CORP, which of ALPHA WIDGETS INC. and GAMA INDÚSTRIA S.A. had the highest total assets in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which posted the biggest net loss in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the most negative operating cash flow in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which recorded the largest cash outflow in 2025?",
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which saw the largest drop in total assets in 2025?",
        ],
    )
    def test_3a_modified_or_inverted_highest_returns_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        question: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        assert lexical_v2.answer(synthetic_toolbox, question, vocab) == baseline.answer_floor()

    # 3b. Count negation, thresholds, and non-asset-growth decline
    @pytest.mark.parametrize(
        "question",
        [
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP did not have negative net income in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP were not negative in operating cash flow in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP avoided a loss in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had no net loss in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had a net loss greater than 30 in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had revenue that fell in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had equity that dropped in 2025?",
            "How many of ALPHA WIDGETS INC. and BETA EQUITY CORP had cash balance that shrank in 2025?",
        ],
    )
    def test_3b_count_negation_threshold_and_decline_return_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        question: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        assert lexical_v2.answer(synthetic_toolbox, question, vocab) == baseline.answer_floor()

    # 3c. Two-step order, unknown 2nd metric, same metric twice, non-two-step
    def test_3c_two_step_clause_ordering_same_metric_and_guards(
        self,
        synthetic_toolbox: FakeToolbox,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")

        # Clause 1 has net_income + highest; Clause 2 asks for revenue -> ALPHA (125 > -50) -> 500
        q1 = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, pick the firm whose "
            "2025 net income was the highest; revenue for that firm?"
        )
        assert lexical_v2.answer(synthetic_toolbox, q1, vocab)["value"] == "500"

        # Anaphoric "For the highest," refers back to equity ratio in sentence 1 -> ALPHA (0.45 > 0.30) -> cash 75
        q2 = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP in 2025, each posted equity ratio. "
            "For the highest, cash balance was how much?"
        )
        assert lexical_v2.answer(synthetic_toolbox, q2, vocab)["value"] == "75"

        # Single-clause reversed: "cash balance of the largest firm by total assets" -> BETA (2000 > 1000) -> 90
        q3 = (
            "What was the cash balance in 2025 of the largest firm by total assets "
            "among ALPHA WIDGETS INC. and BETA EQUITY CORP?"
        )
        assert lexical_v2.answer(synthetic_toolbox, q3, vocab)["value"] == "90"

        # Second metric not among the 13 -> no_answer (must NOT return winner company ID!)
        q4 = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the highest "
            "total assets in 2025, and what was its total liabilities?"
        )
        assert lexical_v2.answer(synthetic_toolbox, q4, vocab) == baseline.answer_floor()

        # Same metric twice -> returns the VALUE (2000), NOT the company ID!
        q5 = (
            "What were the total assets in 2025 of whichever had the highest total assets "
            "among ALPHA WIDGETS INC. and BETA EQUITY CORP?"
        )
        res5 = lexical_v2.answer(synthetic_toolbox, q5, vocab)
        assert res5["status"] == "answered"
        assert res5["value"] == "2000"
        assert res5["company"] is None

        # Non-two-step with 2 metrics -> no_answer
        q6 = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the highest "
            "cash balance relative to total assets in 2025?"
        )
        q7 = (
            "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the highest "
            "revenue among those with negative net income in 2025?"
        )
        assert lexical_v2.answer(synthetic_toolbox, q6, vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, q7, vocab) == baseline.answer_floor()

    # 3d. Compound / out-of-scope metrics containing one of the 13 names
    @pytest.mark.parametrize(
        "metric_phrase",
        [
            "non-current assets",
            "non-current liabilities",
            "net current assets",
            "return on equity",
            "debt-to-equity ratio",
            "liabilities and equity",
            "equity multiplier",
            "cost of revenue",
            "cost of sales",
            "deferred revenue",
            "sales and marketing expense",
            "revenue growth",
            "net income growth",
            "asset turnover",
            "operating profit margin",
            "gross profit margin",
            "cash ratio",
            "restricted cash",
            "cash dividends",
            "change in cash",
            "average total assets",
            "net income per share",
            "book value per share",
        ],
    )
    def test_3d_compound_other_metrics_return_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        metric_phrase: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        q = f"What was the 2025 {metric_phrase} for ALPHA WIDGETS INC. (CIK 1001)?"
        assert lexical_v2.answer(synthetic_toolbox, q, vocab) == baseline.answer_floor()

    # 3e. Single-company figure asked in an unsupported way
    @pytest.mark.parametrize(
        "question",
        [
            "By how many dollars did total assets of ALPHA WIDGETS INC. (CIK 1001) increase in 2025?",
            "How much did revenue of ALPHA WIDGETS INC. (CIK 1001) grow in 2025?",
            "Did BETA EQUITY CORP (CIK 1002) have negative net income in 2025?",
            "What was the parent-only total assets of GAMA INDÚSTRIA S.A. (CNPJ 11.111.111/0001-01) in 2025?",
            "What was the standalone equity of GAMA INDÚSTRIA S.A. (CNPJ 11.111.111/0001-01) in 2025?",
        ],
    )
    def test_3e_unsupported_single_company_requests_return_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        question: str,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        assert lexical_v2.answer(synthetic_toolbox, question, vocab) == baseline.answer_floor()

    # 4. Restated edge cases & ratio rounding
    def test_4_restated_distinctions_and_ratio_rounding(
        self,
        synthetic_toolbox: FakeToolbox,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")

        # Asking for the restated figure in 2025 filing -> returns the figure (400000), NOT the change
        q_fig = "What was the restated 2024 total assets of GAMA INDÚSTRIA S.A. in the 2025 filing?"
        assert lexical_v2.answer(synthetic_toolbox, q_fig, vocab)["value"] == "400000"

        # Asking for the originally reported figure -> no_answer (not change, not 2025 figure)
        q_orig = "What was the 2024 total assets GAMA INDÚSTRIA S.A. originally reported?"
        assert lexical_v2.answer(synthetic_toolbox, q_orig, vocab) == baseline.answer_floor()

        # Asking by how much it restated -> returns the change (400000 - 390000 = 10000)
        q_delta = "By how much did GAMA INDÚSTRIA S.A. restate its 2024 total assets?"
        assert lexical_v2.answer(synthetic_toolbox, q_delta, vocab)["value"] == "10000"

        # Reversed sign ("older minus newer"), percentage change, and wrong target year (2025) -> no_answer
        for q_bad in [
            "Change in 2024 current liabilities of GAMA INDÚSTRIA S.A. between the two filings, older minus newer",
            "By what percentage did 2024 current liabilities of GAMA INDÚSTRIA S.A. change between the two filings?",
            "How much did 2025 total assets of GAMA INDÚSTRIA S.A. change between the two filings?",
        ]:
            assert lexical_v2.answer(synthetic_toolbox, q_bad, vocab) == baseline.answer_floor()

        # Restated ratio: current_ratio of GAMA in 2024: new=180/125=1.44, old=200/100=2.0 -> -0.5600
        q_ratio = "How much did 2024 current ratio of GAMA INDÚSTRIA S.A. change between the 2024 filing and the 2025 filing?"
        assert lexical_v2.answer(synthetic_toolbox, q_ratio, vocab)["value"] == "-0.5600"

    # 5a & 5b. Dotless i, corrupted duckdb, non-UTF-8 questions, regex overflow
    def test_5a_turkish_dotless_i_does_not_crash(
        self,
        synthetic_toolbox: FakeToolbox,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")
        q = "What were total assets of ALPHA WIDGETS INC. (CIK 1001) on 15 apr\u0131l 2025?"
        assert lexical_v2.answer(synthetic_toolbox, q, vocab) == baseline.answer_floor()

    def test_5b_cli_errors_return_1_without_traceback(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (tmp_path / "config").mkdir()
        # Overflowing regex in vocabulary
        bad_vocab = _write_vocab(tmp_path / "config" / "lexical_v2.toml")
        bad_vocab.write_text(
            bad_vocab.read_text(encoding="utf-8").replace(
                'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
                'revenue = ["a{5000000000}"]',
            ),
            encoding="utf-8",
        )
        with pytest.raises(lexical_v2.LexicalV2Error, match="invalid regex"):
            lexical_v2.load_vocabulary(bad_vocab)
        rc_ov = lexical_v2.main(
            ["--split", "dev", "--store", str(tmp_path / "s.duckdb"), "--out", str(tmp_path / "o1.jsonl")],
            root=tmp_path,
        )
        assert rc_ov == 1
        assert "ERROR:" in capsys.readouterr().err

        # Fix vocab, test non-UTF-8 questions.jsonl
        _write_vocab(tmp_path / "config" / "lexical_v2.toml")
        dev_dir = tmp_path / "benchmark" / "v2" / "dev"
        dev_dir.mkdir(parents=True)
        (dev_dir / "questions.jsonl").write_bytes(b"\xff\xfe\x00\x00")
        rc_utf8 = lexical_v2.main(
            ["--split", "dev", "--store", str(tmp_path / "s.duckdb"), "--out", str(tmp_path / "o2.jsonl")],
            root=tmp_path,
        )
        assert rc_utf8 == 1
        assert "ERROR:" in capsys.readouterr().err

        # Valid questions, corrupted DuckDB file
        (dev_dir / "questions.jsonl").write_text(
            json.dumps({"id": "q1", "question": "2025 total assets of MINI CORP"}) + "\n",
            encoding="utf-8",
        )
        corrupt_db = tmp_path / "corrupt.duckdb"
        corrupt_db.write_bytes(b"not a duckdb database file at all")
        rc_corrupt = lexical_v2.main(
            ["--split", "dev", "--store", str(corrupt_db), "--out", str(tmp_path / "o3.jsonl")],
            root=tmp_path,
        )
        assert rc_corrupt == 1
        assert "ERROR:" in capsys.readouterr().err

        # Valid empty DuckDB (missing tables)
        empty_db = tmp_path / "empty.duckdb"
        duckdb.connect(str(empty_db)).close()
        rc_empty = lexical_v2.main(
            ["--split", "dev", "--store", str(empty_db), "--out", str(tmp_path / "o4.jsonl")],
            root=tmp_path,
        )
        assert rc_empty == 1
        assert "ERROR:" in capsys.readouterr().err

    # 7b. Missing checks: count evidence includes non-negative companies; --no-glossary on old restated filing
    def test_7b_count_evidence_includes_positive_and_negative_companies(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # ALPHA (SEC, +125 positive) and DELTA (CVM, -10000 negative)
        q = "How many of ALPHA WIDGETS INC. and DELTA SERVIÇOS S.A. had negative net income in 2025?"
        res = lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab)
        assert res["value"] == "1"
        sources = {e["source"] for e in res["evidence"]}
        assert sources == {"sec-fsds-2026q1", "cvm-dfp-2025"}

    def test_7b_no_glossary_applies_to_old_filing_in_restated(
        self,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        # CVM company with English label "Total Assets" so new_res succeeds even with use_glossary=False;
        # verify search_accounts NEVER uses Portuguese glossary term "ativo" on either 2025 or 2024 call!
        c = _cvm_company("91.111.111/0001-91", "RESTATED GLOS S.A.")
        tb = FakeToolbox(
            [c],
            {
                ("cvm", "91.111.111/0001-91"): [
                    {"account": "1", "label": "Total Assets", "statement": "BPA", "scope": "con"}
                ]
            },
            {
                ("cvm", "91.111.111/0001-91", "1"): [
                    _cvm_row("cvm-dfp-2025", "BPA", "Total Assets", "", "2024-12-31", "110"),
                    _cvm_row("cvm-dfp-2024", "BPA", "Total Assets", "", "2024-12-31", "100"),
                ]
            },
        )
        q = "For RESTATED GLOS S.A., change in 2024 total assets between the 2024 filing and the 2025 filing"
        res = lexical_v2.answer(tb, q, synthetic_vocab, use_glossary=False)
        assert res["value"] == "10000"
        queried_texts = [text for _, _, text in tb.search_accounts_calls]
        assert queried_texts.count("assets") >= 2
        assert "ativo" not in queried_texts

    # 7c. Subprocess __main__ test and crossing equal-length metric spans -> no_answer
    def test_7c_crossing_equal_length_metrics_return_no_answer(
        self,
        synthetic_toolbox: FakeToolbox,
        tmp_path: Path,
    ) -> None:
        cross_path = _write_vocab(tmp_path / "cross.toml")
        cross_text = cross_path.read_text(encoding="utf-8").replace(
            'revenue = ["\\\\brevenue\\\\b", "\\\\bnet\\\\s+sales\\\\b"]',
            'revenue = ["alpha beta"]',
        ).replace(
            'total_assets = ["\\\\btotal\\\\s+assets\\\\b", "\\\\bbalance\\\\s+sheet\\\\s+total\\\\b"]',
            'total_assets = ["beta gamma"]',
        )
        cross_path.write_text(cross_text, encoding="utf-8")
        cross_vocab = lexical_v2.load_vocabulary(cross_path)
        assert (
            lexical_v2.answer(
                synthetic_toolbox,
                "ALPHA WIDGETS INC. (CIK 1001) 2025 alpha beta gamma",
                cross_vocab,
            )
            == baseline.answer_floor()
        )

    def test_7c_script_runs_as_main_subprocess(self, tmp_path: Path) -> None:
        store = tmp_path / "mini.duckdb"
        _create_mini_store(store)
        out = tmp_path / "sub_out.jsonl"
        done = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "lexical_v2.py"),
                "--split",
                "exam",
                "--store",
                str(store),
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert done.returncode == 1
        assert "ERROR:" in done.stderr

    def test_extra_mutation_guards(
        self,
        synthetic_toolbox: FakeToolbox,
        synthetic_vocab: lexical_v2.Vocabulary,
    ) -> None:
        vocab = lexical_v2.load_vocabulary(ROOT / "config" / "lexical_v2.toml")

        # 1. Sept maps to month 9 (not 8 or 10), and slash/dot boundary days 13/12, 12/13, 12/12, 11/12
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 30 Sept 2025", vocab)["value"] == "925"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets Sept. 30, 2025", vocab)["value"] == "925"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 13/12/2025", vocab)["value"] == "940"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 12/13/2025", vocab)["value"] == "940"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 12/12/2025", vocab)["value"] == "930"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 11/12/2025", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "In 2025, ALPHA WIDGETS INC. (CIK 1001) total assets 11/12/2025", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 12/11/2025", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) total assets 32/12/2025", vocab) == baseline.answer_floor()

        # 2. asset_growth with 2 full dates + matching year vs conflicting year vs 3 full dates + standalone year
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) 2025 asset growth from 31 December 2024 to 31 December 2025", vocab)["value"] == "0.2500"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) 2024 asset growth from 31 December 2024 to 31 December 2025", vocab)["value"] == "0.2500"
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) 2022 asset growth from 31 December 2024 to 31 December 2025", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC. (CIK 1001) in 2025 asset growth 2023-12-31, 2024-12-31, 2025-12-31", vocab) == baseline.answer_floor()

        # 3. Two-step unknown 2nd metric NOT in other_metric (and not containing "count"!), 3 segments, both highest, highest before both
        assert lexical_v2.answer(synthetic_toolbox, "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, which had the highest total assets in 2025, and what was its widget price?", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "Among ALPHA WIDGETS INC. and BETA EQUITY CORP in 2025: highest total assets; revenue; total assets", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "Among ALPHA WIDGETS INC. and BETA EQUITY CORP in 2025: highest total assets; highest revenue", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "Among ALPHA WIDGETS INC. and BETA EQUITY CORP in 2025: highest total assets; highest; highest revenue", vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "Among ALPHA WIDGETS INC. and BETA EQUITY CORP in 2025: highest; total assets; revenue", vocab) == baseline.answer_floor()

        # 4. List integrity edge cases: comma-only valid list, zero-space parens, non-adjacent name+CIK, mixed name-first + IDs, ID-only list, clause split
        assert lexical_v2.answer(synthetic_toolbox, "ALPHA WIDGETS INC., BETA EQUITY CORP: which had the highest 2025 total assets?", vocab)["company"] == "1002"
        assert lexical_v2.answer(synthetic_toolbox, "Among BETA EQUITY CORP (CIK 1002) and ALPHA WIDGETS INC.(CIK 1001), highest 2025 total assets?", vocab)["company"] == "1002"
        assert lexical_v2.answer(synthetic_toolbox, "Among BETA EQUITY CORP (CIK 1002) and CIK 1001; note ALPHA WIDGETS INC. highest 2025 total assets", vocab)["company"] == "1002"
        assert lexical_v2.answer(synthetic_toolbox, "For ALPHA WIDGETS INC., 2025 note; among BETA EQUITY CORP (CIK 1002) and CIK 1001, highest total assets", vocab)["company"] == "1002"
        assert lexical_v2.answer(synthetic_toolbox, "Among CIK 1001 and CIK 1002, highest 2025 total assets?", vocab)["company"] == "1002"
        assert lexical_v2.answer(synthetic_toolbox, "Note of 2025, context. ALPHA WIDGETS INC. and BETA EQUITY CORP: highest 2025 total assets?", vocab)["company"] == "1002"
        assert lexical_v2.answer(synthetic_toolbox, "Among GAMA INDÚSTRIA S.A., ALPHA WIDGETS INC. (CIK 1001), and BETA EQUITY CORP (CIK 1002), highest 2025 total assets?", vocab)["company"] == "11.111.111/0001-01"
        q_ok_clause = "End of 2025, note. Out of these, among ALPHA WIDGETS INC., BETA EQUITY CORP, and GAMA INDÚSTRIA S.A., and what was its revenue in 2025? Highest total assets"
        res_ok_clause = lexical_v2.answer(synthetic_toolbox, q_ok_clause, vocab)
        assert res_ok_clause["status"] == "answered"
        assert lexical_v2.answer(synthetic_toolbox, "Between PHANTOM CO and ALPHA WIDGETS INC. and BETA EQUITY CORP, highest 2025 total assets", vocab) == baseline.answer_floor()

        # 5. Dispatch guards: decline in count for asset_growth (valid!), decline in highest, negative & decline in single
        c_shrink = _sec_company("9501", "SHRINK CO")
        c_grow = _sec_company("9502", "GROW CO")
        tb_ag = FakeToolbox(
            [c_shrink, c_grow],
            {("sec", "9501"): _standard_sec_accounts(), ("sec", "9502"): _standard_sec_accounts()},
            {
                ("sec", "9501", "Assets"): [_sec_row("adsh-9501-2025", "2025-12-31", "0", "80"), _sec_row("adsh-9501-2025", "2024-12-31", "0", "100")],
                ("sec", "9502", "Assets"): [_sec_row("adsh-9502-2025", "2025-12-31", "0", "120"), _sec_row("adsh-9502-2025", "2024-12-31", "0", "100")],
            },
        )
        assert lexical_v2.answer(tb_ag, "How many of SHRINK CO and GROW CO had asset growth that shrank in 2025?", synthetic_vocab)["value"] == "1"
        assert lexical_v2.answer(tb_ag, "How many of SHRINK CO and GROW CO had asset growth in 2025?", synthetic_vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "Among ALPHA WIDGETS INC. and BETA EQUITY CORP, highest total assets that dropped in 2025", synthetic_vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "BETA EQUITY CORP (CIK 1002) negative net income in 2025", synthetic_vocab) == baseline.answer_floor()
        assert lexical_v2.answer(synthetic_toolbox, "BETA EQUITY CORP (CIK 1002) total assets fell in 2025", synthetic_vocab) == baseline.answer_floor()

        # 6. 14-digit SEC CIK and CIK 000 edge cases
        c_14 = _sec_company("12345678901234", "LONG ID INC.")
        tb_14 = FakeToolbox(
            [c_14],
            {("sec", "12345678901234"): _standard_sec_accounts()},
            {("sec", "12345678901234", "Assets"): [_sec_row("adsh-12345678901234-2025", "2025-12-31", "0", "444")]},
        )
        assert lexical_v2.answer(tb_14, "2025 total assets of LONG ID INC. (CIK 12345678901234)", synthetic_vocab)["value"] == "444"
        assert lexical_v2.answer(tb_14, "2025 total assets of CIK 000", synthetic_vocab) == baseline.answer_floor()
        # Wrong-source ID collision ("cvm" < "sec" alphabetically): CIK 999888 must pick SEC ("DUAL CORP") and mask its name!
        c_only_cvm = _cvm_company("999888", "WRONG NAME S.A.")
        c_dual_cvm = _cvm_company("99.888.777/0001-01", "DUAL CORP")
        c_dual_sec = _sec_company("999888", "DUAL CORP")
        tb_src = FakeToolbox(
            [c_only_cvm, c_dual_cvm, c_dual_sec],
            {
                ("cvm", "999888"): _standard_cvm_accounts(),
                ("cvm", "99.888.777/0001-01"): _standard_cvm_accounts(),
                ("sec", "999888"): _standard_sec_accounts(),
            },
            {("sec", "999888", "Assets"): [_sec_row("adsh-999888-2025", "2025-12-31", "0", "555")]},
        )
        assert lexical_v2.answer(tb_src, "2025 total assets of DUAL CORP (CIK 999888)", synthetic_vocab)["value"] == "555"
        # Non-adjacent name and CIK + filing_ref 2024 in non-restated synthetic vocab
        assert lexical_v2.answer(synthetic_toolbox, "2025 total assets of BETA EQUITY CORP (CIK 1002) in 2024 filing", synthetic_vocab) == baseline.answer_floor()
