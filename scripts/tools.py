"""Read-only financial data tools backed by DuckDB and an AST Decimal calculator."""
from __future__ import annotations

import ast
import re
import unicodedata
from decimal import (
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    ROUND_HALF_EVEN,
    localcontext,
)
from pathlib import Path
from typing import Any

import duckdb

MAX_RESULTS = 50
MAX_EXPRESSION_LENGTH = 500
DECIMAL_PRECISION = 50
DECIMAL_QUANT = Decimal("0.000000000001")
MAX_RESULT_EXPONENT = 100
VALID_SOURCES = frozenset({"sec", "cvm"})

_CAMEL_SPLIT = re.compile(
    r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])"
)
_ALLOWED_EXPR_CHARS = re.compile(r"^[0-9eE.+\-*/() \t\r\n]+$")


class ToolError(Exception):
    """Raised when a tool name, argument, or expression is invalid."""


TOOLS: list[dict[str, Any]] = [
    {
        "name": "find_company",
        "description": (
            "Search for companies across SEC and CVM filings by exact company_id (CIK or CNPJ) "
            "or by a case- and accent-insensitive substring of the company name. "
            "Returns a JSON object with companies (at most 50 entries), total (number of matching "
            "companies), and truncated (true when total exceeds 50). "
            "Each company entry contains: source ('sec' or 'cvm'); company_id (CIK string for SEC "
            "or formatted CNPJ string for CVM); name (company name from the filing); and filings "
            "(list of filings for that company). "
            "Each SEC filing object contains: filing_id (SEC accession number, adsh); form (SEC form "
            "type such as '10-K', '10-Q', '20-F', or '8-K'); fiscal_year (fiscal year string such as "
            "'2025', or empty string); period (reporting period end date in YYYY-MM-DD format, or "
            "empty string); and filed (SEC filing date in YYYY-MM-DD format). "
            "Each CVM filing object contains: filing_id (archive source_id, 'cvm-dfp-2024' or "
            "'cvm-dfp-2025'); form ('DFP', annual financial statement); and period (reference date "
            "DT_REFER in YYYY-MM-DD format)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Exact company identifier (CIK or CNPJ) or part of the company name.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_accounts",
        "description": (
            "List accounts reported by a company whose account identifier or label contains all "
            "space-separated words in text, ignoring case and accents. An empty text string lists "
            "all accounts reported by that company. "
            "Returns a JSON object with accounts (at most 50 entries), total (number of matching "
            "accounts), and truncated (true when total exceeds 50). "
            "Each SEC account object contains: account (XBRL tag name such as 'AssetsCurrent'); "
            "label (human-readable tag label tlabel from sec_tag, or empty string); and version "
            "(taxonomy or extension version string such as 'us-gaap/2025' or a filing accession number). "
            "Each CVM account object contains: account (account code CD_CONTA such as '1.01' or "
            "'2.03'); label (Portuguese account description DS_CONTA); statement (financial statement "
            "code: 'BPA' assets balance sheet, 'BPP' liabilities and equity balance sheet, 'DRE' "
            "income statement, 'DFC_MD' direct cash flow, or 'DFC_MI' indirect cash flow); and "
            "scope (consolidation scope: 'con' for consolidated or 'ind' for individual)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "enum": ["sec", "cvm"],
                    "description": "Data source: 'sec' or 'cvm'.",
                },
                "company_id": {
                    "type": "string",
                    "description": "Company identifier: CIK for SEC or CNPJ for CVM.",
                },
                "text": {
                    "type": "string",
                    "description": "Space-separated words to match against account names and labels, or empty string for all accounts.",
                },
            },
            "required": ["source", "company_id", "text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_values",
        "description": (
            "Return reported rows for a specific company and exact account identifier, up to 50 rows "
            "per call, together with total (total number of matching rows) and truncated (true when "
            "more rows remain after the returned rows). "
            "An optional offset (integer >= 0, default 0) skips that many rows in the same order "
            "before returning up to 50 rows. "
            "Each SEC row contains: source_id (SEC archive identifier); filing_id (SEC accession "
            "number adsh); version (taxonomy version "
            "such as 'us-gaap/2025' or 'ifrs/2025', or a filing accession number); period (fact end "
            "date ddate in YYYY-MM-DD format); quarters (number of quarters covered by the value as "
            "text; '0' represents a point-in-time date); unit (unit of measure uom such as 'USD', "
            "'EUR', 'shares', or 'pure'); segments (XBRL segment dimension string, or empty string); "
            "coreg (co-registrant name, or empty string); and value (reported value as raw text, or "
            "empty string). "
            "Each CVM row contains: source_id (CVM archive identifier, 'cvm-dfp-2024' or "
            "'cvm-dfp-2025'); statement ('BPA', 'BPP', 'DRE', 'DFC_MD', or 'DFC_MI'); scope "
            "('con' for consolidated or 'ind' for individual); label (account description DS_CONTA "
            "on that row); filing_period (filing reference date DT_REFER in YYYY-MM-DD format); "
            "order (exercise order ORDEM_EXERC: 'ÚLTIMO' for the filing period or 'PENÚLTIMO' for "
            "the prior comparative period); period_start (period start date DT_INI_EXERC in "
            "YYYY-MM-DD format, empty string for 'BPA' and 'BPP'); period_end (period end date "
            "DT_FIM_EXERC in YYYY-MM-DD format); scale (monetary scale ESCALA_MOEDA: 'MIL' for "
            "thousands or 'UNIDADE' for single units); currency (monetary currency MOEDA, 'REAL'); "
            "and value (reported value as raw text)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "enum": ["sec", "cvm"],
                    "description": "Data source: 'sec' or 'cvm'.",
                },
                "company_id": {
                    "type": "string",
                    "description": "Company identifier: CIK for SEC or CNPJ for CVM.",
                },
                "account": {
                    "type": "string",
                    "description": "Exact account identifier: tag name for SEC or account code for CVM.",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Optional non-negative integer number of rows to skip before returning up to 50 rows (default 0).",
                },
            },
            "required": ["source", "company_id", "account"],
            "additionalProperties": False,
        },
    },
    {
        "name": "calculate",
        "description": (
            "Evaluate an arithmetic expression containing decimal numbers, +, -, *, /, unary sign, "
            "parentheses, and spaces using 50-digit decimal arithmetic. "
            "Returns a JSON object with result (computed decimal value as a string with up to "
            "12 decimal places and no trailing zeros)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Arithmetic expression up to 500 characters using decimal numbers, +, -, *, /, unary sign, parentheses, and spaces.",
                },
            },
            "required": ["expression"],
            "additionalProperties": False,
        },
    },
]


def normalize_text(text: str) -> str:
    """Fold case and strip diacritics for case- and accent-insensitive matching."""
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.casefold()


def split_camel_case(tag: str) -> str:
    """Split a CamelCase or alphanumeric tag identifier into space-separated words."""
    return _CAMEL_SPLIT.sub(" ", tag)


def _format_sec_date(raw: str) -> str:
    if raw == "":
        return ""
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    return raw


def _validate_args(arguments: Any, required: tuple[str, ...]) -> dict[str, str]:
    if not isinstance(arguments, dict):
        raise ToolError("arguments must be a dictionary")
    expected = set(required)
    provided = set(arguments.keys())
    missing = sorted(expected - provided)
    if missing:
        raise ToolError(f"missing required argument(s): {', '.join(missing)}")
    extra = sorted(
        name if isinstance(name, str) else f"<{type(name).__name__}>"
        for name in provided - expected
    )
    if extra:
        raise ToolError(f"unexpected argument(s): {', '.join(extra)}")

    validated: dict[str, str] = {}
    for key in required:
        value = arguments[key]
        if not isinstance(value, str):
            raise ToolError(
                f"argument {key!r} must be a string, got {type(value).__name__}"
            )
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ToolError(f"argument {key!r} must be valid UTF-8 text") from exc
        validated[key] = value
    return validated


def _validate_source(source: str) -> str:
    if source not in VALID_SOURCES:
        raise ToolError(f"invalid source {source!r}; expected 'sec' or 'cvm'")
    return source


def _extract_offset(arguments: Any) -> tuple[Any, int]:
    if not isinstance(arguments, dict) or "offset" not in arguments:
        return arguments, 0
    raw = arguments["offset"]
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise ToolError("argument 'offset' must be an integer >= 0")
    remaining = {key: val for key, val in arguments.items() if key != "offset"}
    return remaining, raw


def _parse_number_node(node: ast.Constant, expression: str) -> Decimal:
    if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
        raise ToolError(f"unsupported literal in expression: {node.value!r}")
    segment = ast.get_source_segment(expression, node)
    raw = str(node.value) if segment is None else segment.strip()
    if "_" in raw:
        raise ToolError(f"underscores are not allowed in numeric literals: {raw!r}")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ToolError(f"invalid numeric literal: {raw!r}") from exc
    if not value.is_finite():
        raise ToolError(f"non-finite numeric literal: {raw!r}")
    return value


def _eval_ast_node(node: ast.AST, expression: str) -> Decimal:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, expression)
    if isinstance(node, ast.Constant):
        return _parse_number_node(node, expression)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_ast_node(node.operand, expression)
        if isinstance(node.op, ast.UAdd):
            return +operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise ToolError(f"unsupported unary operator: {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        left = _eval_ast_node(node.left, expression)
        right = _eval_ast_node(node.right, expression)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise ToolError("division by zero")
            return left / right
        raise ToolError(f"unsupported operator: {type(node.op).__name__}")
    raise ToolError(f"unsupported expression element: {type(node).__name__}")


def _format_decimal(value: Decimal) -> str:
    if not value.is_finite():
        raise ToolError("expression produced a non-finite result")
    if value == 0:
        return "0"
    adjusted = value.adjusted()
    if adjusted > MAX_RESULT_EXPONENT:
        raise ToolError("result exceeds supported decimal range")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -12:
        with localcontext() as fmt_ctx:
            fmt_ctx.prec = max(DECIMAL_PRECISION, max(0, adjusted) + 15)
            fmt_ctx.rounding = ROUND_HALF_EVEN
            try:
                quantized = value.quantize(DECIMAL_QUANT)
            except InvalidOperation as exc:
                raise ToolError("result exceeds supported decimal range") from exc
    else:
        quantized = value
    text = format(quantized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


def calculate_expression(expression: str) -> str:
    """Safely evaluate an arithmetic expression with 50-digit Decimal precision."""
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ToolError(
            f"expression length {len(expression)} exceeds maximum of {MAX_EXPRESSION_LENGTH} characters"
        )
    expr = expression.strip()
    if not expr:
        raise ToolError("expression must not be empty")
    if not _ALLOWED_EXPR_CHARS.fullmatch(expr):
        raise ToolError("expression contains disallowed characters")
    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ToolError(f"invalid arithmetic expression: {exc}") from exc

    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        ctx.rounding = ROUND_HALF_EVEN
        try:
            result = +_eval_ast_node(tree, expr)
            return _format_decimal(result)
        except DivisionByZero as exc:
            raise ToolError("division by zero") from exc
        except (InvalidOperation, Overflow, RecursionError) as exc:
            raise ToolError(f"arithmetic error: {exc}") from exc


class Toolbox:
    """Read-only query and calculation tools backed by a DuckDB store."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._con = duckdb.connect(str(self._path), read_only=True)
        self._con.execute("SET autoinstall_known_extensions = false")
        self._company_index: tuple[tuple[str, str, str], ...] | None = None

    def close(self) -> None:
        self._con.close()

    def __enter__(self) -> Toolbox:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Invoke a named tool with validated arguments and return a JSON-serializable dict."""
        if not isinstance(name, str):
            raise ToolError(f"tool name must be a string, got {type(name).__name__}")
        handlers = {
            "find_company": self._find_company,
            "search_accounts": self._search_accounts,
            "get_values": self._get_values,
            "calculate": self._calculate,
        }
        handler = handlers.get(name)
        if handler is None:
            raise ToolError(f"unknown tool: {name!r}")
        return handler(arguments)

    def _fetch_sec_company_details(
        self, ciks: list[str]
    ) -> dict[str, tuple[str, list[dict[str, str]]]]:
        if not ciks:
            return {}
        rows = self._con.execute(
            """
            SELECT cik, name, adsh, form, fy, period, filed
            FROM sec_sub
            WHERE list_contains(?, cik)
            ORDER BY cik, period, filed, adsh
            """,
            [ciks],
        ).fetchall()

        filings_by_cik: dict[str, list[dict[str, str]]] = {}
        latest_name: dict[str, tuple[tuple[str, str, str], str]] = {}
        for cik, name, adsh, form, fy, period, filed in rows:
            filings_by_cik.setdefault(cik, []).append(
                {
                    "filing_id": adsh,
                    "form": form,
                    "fiscal_year": fy,
                    "period": _format_sec_date(period),
                    "filed": _format_sec_date(filed),
                }
            )
            rank = (filed, period, adsh)
            if cik not in latest_name or rank > latest_name[cik][0]:
                latest_name[cik] = (rank, name)

        return {cik: (latest_name[cik][1], filings_by_cik[cik]) for cik in filings_by_cik}

    def _fetch_cvm_company_details(
        self, cnpjs: list[str]
    ) -> dict[str, tuple[str, list[dict[str, str]]]]:
        if not cnpjs:
            return {}
        filing_rows = self._con.execute(
            """
            SELECT DISTINCT CNPJ_CIA, source_id, DT_REFER
            FROM cvm_line
            WHERE list_contains(?, CNPJ_CIA)
            ORDER BY CNPJ_CIA, DT_REFER, source_id
            """,
            [cnpjs],
        ).fetchall()
        name_rows = self._con.execute(
            """
            SELECT CNPJ_CIA, DENOM_CIA, DT_REFER, source_id, VERSAO
            FROM cvm_line
            WHERE list_contains(?, CNPJ_CIA)
            GROUP BY CNPJ_CIA, DENOM_CIA, DT_REFER, source_id, VERSAO
            ORDER BY CNPJ_CIA, DT_REFER DESC, source_id DESC, VERSAO DESC, DENOM_CIA ASC
            """,
            [cnpjs],
        ).fetchall()

        filings_by_cnpj: dict[str, list[dict[str, str]]] = {}
        for cnpj, source_id, dt_refer in filing_rows:
            filings_by_cnpj.setdefault(cnpj, []).append(
                {
                    "filing_id": source_id,
                    "form": "DFP",
                    "period": dt_refer,
                }
            )

        chosen_name: dict[str, str] = {}
        for cnpj, denom, *_ in name_rows:
            if cnpj not in chosen_name:
                chosen_name[cnpj] = denom

        return {
            cnpj: (chosen_name[cnpj], filings_by_cnpj[cnpj])
            for cnpj in filings_by_cnpj
        }

    def _get_company_index(self) -> tuple[tuple[str, str, str], ...]:
        if self._company_index is None:
            sec_rows = self._con.execute(
                "SELECT DISTINCT cik, name FROM sec_sub"
            ).fetchall()
            cvm_rows = self._con.execute(
                "SELECT DISTINCT CNPJ_CIA, DENOM_CIA FROM cvm_line"
            ).fetchall()
            self._company_index = tuple(
                ("sec", cid, normalize_text(name)) for cid, name in sec_rows
            ) + tuple(
                ("cvm", cid, normalize_text(name)) for cid, name in cvm_rows
            )
        return self._company_index

    def _find_company(self, arguments: Any) -> dict[str, Any]:
        args = _validate_args(arguments, ("query",))
        query = args["query"].strip()
        norm_query = normalize_text(query)
        if not norm_query:
            raise ToolError("query must not be empty")

        matches = sorted(
            {
                (src, cid)
                for src, cid, norm_name in self._get_company_index()
                if cid == query or norm_query in norm_name
            }
        )

        total = len(matches)
        page = matches[:MAX_RESULTS]
        sec_ids = [cid for src, cid in page if src == "sec"]
        cvm_ids = [cid for src, cid in page if src == "cvm"]
        sec_details = self._fetch_sec_company_details(sec_ids)
        cvm_details = self._fetch_cvm_company_details(cvm_ids)

        companies: list[dict[str, Any]] = []
        for src, cid in page:
            name, filings = sec_details[cid] if src == "sec" else cvm_details[cid]
            companies.append(
                {
                    "source": src,
                    "company_id": cid,
                    "name": name,
                    "filings": filings,
                }
            )

        return {
            "companies": companies,
            "total": total,
            "truncated": total > MAX_RESULTS,
        }

    def _search_sec_accounts(
        self, company_id: str, words: list[str], exact_norm: str
    ) -> list[dict[str, str]]:
        rows = self._con.execute(
            """
            SELECT DISTINCT n.tag, COALESCE(t.tlabel, '') AS label, n.version
            FROM sec_num n
            JOIN sec_sub s ON n.adsh = s.adsh
            LEFT JOIN sec_tag t ON t.tag = n.tag AND t.version = n.version
            WHERE s.cik = ?
            ORDER BY n.tag, n.version, label
            """,
            [company_id],
        ).fetchall()
        matched: list[dict[str, str]] = []
        for tag, label, version in rows:
            haystack = normalize_text(f"{split_camel_case(tag)} {label}")
            if not words or exact_norm == normalize_text(tag) or all(w in haystack for w in words):
                matched.append({"account": tag, "label": label, "version": version})
        return matched

    def _search_cvm_accounts(
        self, company_id: str, words: list[str]
    ) -> list[dict[str, str]]:
        rows = self._con.execute(
            """
            SELECT DISTINCT CD_CONTA, DS_CONTA, statement, scope
            FROM cvm_line
            WHERE CNPJ_CIA = ?
            ORDER BY statement, scope, CD_CONTA, DS_CONTA
            """,
            [company_id],
        ).fetchall()
        matched: list[dict[str, str]] = []
        for code, label, statement, scope in rows:
            haystack = normalize_text(f"{code} {label}")
            if not words or all(w in haystack for w in words):
                matched.append(
                    {
                        "account": code,
                        "label": label,
                        "statement": statement,
                        "scope": scope,
                    }
                )
        return matched

    def _search_accounts(self, arguments: Any) -> dict[str, Any]:
        args = _validate_args(arguments, ("source", "company_id", "text"))
        source = _validate_source(args["source"])
        raw_text = args["text"]
        words = normalize_text(raw_text).split()
        exact_norm = normalize_text(raw_text.strip())

        if source == "sec":
            matched = self._search_sec_accounts(args["company_id"], words, exact_norm)
        else:
            matched = self._search_cvm_accounts(args["company_id"], words)

        total = len(matched)
        return {
            "accounts": matched[:MAX_RESULTS],
            "total": total,
            "truncated": total > MAX_RESULTS,
        }

    def _get_sec_values(
        self, company_id: str, account: str, offset: int
    ) -> tuple[int, list[dict[str, str]]]:
        total = self._con.execute(
            """
            SELECT count(*)
            FROM sec_num n
            JOIN sec_sub s ON n.adsh = s.adsh
            WHERE s.cik = ? AND n.tag = ?
            """,
            [company_id, account],
        ).fetchone()[0]
        if offset >= total:
            return total, []
        rows = self._con.execute(
            """
            SELECT s.source_id, n.adsh, n.version, n.ddate, n.qtrs, n.uom, n.segments, n.coreg, n.value
            FROM sec_num n
            JOIN sec_sub s ON n.adsh = s.adsh
            WHERE s.cik = ? AND n.tag = ?
            ORDER BY n.adsh, n.version, n.ddate, n.qtrs, n.uom, n.segments, n.coreg, n.value
            LIMIT ? OFFSET ?
            """,
            [company_id, account, MAX_RESULTS, offset],
        ).fetchall()
        values = [
            {
                "source_id": source_id,
                "filing_id": adsh,
                "version": version,
                "period": _format_sec_date(ddate),
                "quarters": qtrs,
                "unit": uom,
                "segments": segments,
                "coreg": coreg,
                "value": value,
            }
            for source_id, adsh, version, ddate, qtrs, uom, segments, coreg, value in rows
        ]
        return total, values

    def _get_cvm_values(
        self, company_id: str, account: str, offset: int
    ) -> tuple[int, list[dict[str, str]]]:
        total = self._con.execute(
            """
            SELECT count(*)
            FROM cvm_line
            WHERE CNPJ_CIA = ? AND CD_CONTA = ?
            """,
            [company_id, account],
        ).fetchone()[0]
        if offset >= total:
            return total, []
        rows = self._con.execute(
            """
            SELECT source_id, statement, scope, DS_CONTA, DT_REFER, ORDEM_EXERC,
                   DT_INI_EXERC, DT_FIM_EXERC, ESCALA_MOEDA, MOEDA, VL_CONTA
            FROM cvm_line
            WHERE CNPJ_CIA = ? AND CD_CONTA = ?
            ORDER BY source_id, statement, scope, DT_REFER, ORDEM_EXERC,
                     DT_INI_EXERC, DT_FIM_EXERC, ESCALA_MOEDA, MOEDA, DS_CONTA, VL_CONTA
            LIMIT ? OFFSET ?
            """,
            [company_id, account, MAX_RESULTS, offset],
        ).fetchall()
        values = [
            {
                "source_id": row[0],
                "statement": row[1],
                "scope": row[2],
                "label": row[3],
                "filing_period": row[4],
                "order": row[5],
                "period_start": row[6],
                "period_end": row[7],
                "scale": row[8],
                "currency": row[9],
                "value": row[10],
            }
            for row in rows
        ]
        return total, values

    def _get_values(self, arguments: Any) -> dict[str, Any]:
        remaining, offset = _extract_offset(arguments)
        args = _validate_args(remaining, ("source", "company_id", "account"))
        source = _validate_source(args["source"])
        if source == "sec":
            total, values = self._get_sec_values(args["company_id"], args["account"], offset)
        else:
            total, values = self._get_cvm_values(args["company_id"], args["account"], offset)
        return {
            "values": values,
            "total": total,
            "truncated": (offset + len(values)) < total,
        }

    def _calculate(self, arguments: Any) -> dict[str, Any]:
        args = _validate_args(arguments, ("expression",))
        return {"result": calculate_expression(args["expression"])}
