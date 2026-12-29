"""Break one thing at a time in a script and check that some test notices (ADR 0014).

Every change comes from a fixed rule, so nobody picks the list and two runs give the same one.

Usage:
    python scripts/mutate.py scripts/tools.py --tests tests/test_tools.py [--jobs 6]
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACCEPTED = "tests/mutants_accepted.toml"
COPIED = ("scripts", "tests", "config", "prompts", "pyproject.toml")
TIMEOUT_SECONDS = 60  # a change can leave a loop that never ends and keeps taking memory

COMPARE = {
    ast.Eq: "!=", ast.NotEq: "==", ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">",
    ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is",
}
ARITHMETIC = {ast.Add: "-", ast.Sub: "+", ast.Mult: "/", ast.Div: "*"}
SWAPPED_CALLS = {"all": "any", "any": "all", "min": "max", "max": "min"}
SQL = re.compile(r"\b(SELECT|CREATE|INSERT|COPY)\b")


class MutateError(Exception):
    """Raised when the run cannot start."""


@dataclass(frozen=True)
class Edit:
    start: int
    end: int
    new: str
    rule: str
    line: int


@dataclass(frozen=True)
class Mutant:
    id: str
    line: int
    where: str
    rule: str
    old: str
    new: str
    source: str


class Mutator:
    """Lists every edit the rules allow on one source file."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.raw = source.encode("utf-8")
        self.tree = ast.parse(source)
        self.starts = [0]
        for line in self.raw.split(b"\n"):
            self.starts.append(self.starts[-1] + len(line) + 1)
        self.parent = {child: node for node in ast.walk(self.tree) for child in ast.iter_child_nodes(node)}

    def span(self, node: ast.AST) -> tuple[int, int]:
        return self.starts[node.lineno - 1] + node.col_offset, self.starts[node.end_lineno - 1] + node.end_col_offset

    def text(self, node: ast.AST) -> str:
        return self.raw[slice(*self.span(node))].decode("utf-8")

    def ancestors(self, node: ast.AST) -> Iterator[ast.AST]:
        while node in self.parent:
            node = self.parent[node]
            yield node

    def is_docstring(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)

    def skipped(self, node: ast.AST) -> bool:
        """Docstrings, types, the words of an error, and tool descriptions, which have their own test."""
        chain = [node, *self.ancestors(node)]
        return any(
            self.is_docstring(n)
            or any(getattr(self.parent.get(n), field, None) is n for field in ("annotation", "returns"))
            or (isinstance(n, ast.Raise) and n is not node)
            or (isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == "TOOLS")
            # Before Python 3.12 the positions inside an f-string are wrong.
            or (sys.version_info < (3, 12) and isinstance(n, ast.FormattedValue))
            for n in chain
        )

    def where(self, node_line: int) -> str:
        names = [
            n.name for n in ast.walk(self.tree)
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.lineno <= node_line <= n.end_lineno
        ]
        return ".".join(names) or "module"

    def edits(self) -> Iterator[Edit]:
        for node in ast.walk(self.tree):
            if not hasattr(node, "lineno") or self.skipped(node):
                continue
            for start, end, new, rule in self.edits_for(node):
                yield Edit(start, end, new, rule, node.lineno)

    def edits_for(self, node: ast.AST) -> Iterator[tuple[int, int, str, str]]:
        whole = self.span(node)
        for new, rule in self.replacements(node):
            yield *whole, new, rule
        if isinstance(node, ast.Compare):
            for op, left, right in zip(node.ops, [node.left, *node.comparators], node.comparators):
                yield self.span(left)[1], self.span(right)[0], f" {COMPARE[type(op)]} ", "comparison"
        elif isinstance(node, ast.BinOp) and type(node.op) in ARITHMETIC:
            yield self.span(node.left)[1], self.span(node.right)[0], f" {ARITHMETIC[type(node.op)]} ", "arithmetic"
        elif isinstance(node, (ast.List, ast.Tuple)) and isinstance(node.ctx, ast.Load):
            for one, two in zip(node.elts, node.elts[1:]):
                yield self.span(one)[0], self.span(two)[1], f"{self.text(two)}, {self.text(one)}", "swap order"
        elif isinstance(node, ast.Call):
            yield from self.inlined_parameters(node)

    def replacements(self, node: ast.AST) -> Iterator[tuple[str, str]]:
        if isinstance(node, (ast.Expr, ast.Raise)):
            yield "pass", "delete statement"
        elif isinstance(node, ast.IfExp):
            yield f"({self.text(node.body)})", "always the first"
            yield f"({self.text(node.orelse)})", "always the second"
        elif isinstance(node, ast.BoolOp):
            word = " and " if isinstance(node.op, ast.And) else " or "
            for i in range(len(node.values)):
                yield word.join(f"({self.text(v)})" for j, v in enumerate(node.values) if j != i), f"drop condition {i + 1}"
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub, ast.UAdd)):
            yield f"({self.text(node.operand)})", "drop operator"
        elif isinstance(node, ast.Call):
            yield from self.unwrapped_calls(node)
        elif isinstance(node, ast.Constant):
            yield from self.constants(node)
        parent = self.parent.get(node)
        if isinstance(parent, ast.If) and node is parent.test:
            yield "True", "always true"
            yield "False", "always false"
        if isinstance(parent, ast.Slice):
            yield "", "open slice"
        if isinstance(parent, ast.Dict) and node in parent.values and len(parent.values) > 1:
            yield self.text(parent.values[(parent.values.index(node) + 1) % len(parent.values)]), "value of the next key"

    def unwrapped_calls(self, node: ast.Call) -> Iterator[tuple[str, str]]:
        if isinstance(node.func, ast.Attribute) and node.func.attr in ("strip", "rstrip", "casefold", "lower"):
            yield self.text(node.func.value), f"drop .{node.func.attr}()"
        if isinstance(node.func, ast.Name) and node.args:
            name = node.func.id
            if name in SWAPPED_CALLS:
                yield SWAPPED_CALLS[name] + self.text(node)[len(name):], f"{name} for {SWAPPED_CALLS[name]}"
            if name in ("sorted", "str", "abs") or name in self.local_functions():
                yield f"({self.text(node.args[0])})", f"drop {name}()"

    def local_functions(self) -> set[str]:
        """Functions of this file that take one text and return one text."""
        return {
            n.name for n in self.tree.body
            if isinstance(n, ast.FunctionDef) and len(n.args.args) == 1
            and ast.dump(n.returns or ast.Pass()) == ast.dump(ast.Name("str", ast.Load()))
            and ast.dump(n.args.args[0].annotation or ast.Pass()) == ast.dump(ast.Name("str", ast.Load()))
        }

    def constants(self, node: ast.Constant) -> Iterator[tuple[str, str]]:
        value = node.value
        if isinstance(self.parent.get(node), ast.JoinedStr):
            return
        if isinstance(value, bool):
            yield str(not value), "flip"
        elif isinstance(value, int):
            yield str(value + 1), "plus one"
            if value:
                yield str(value - 1), "minus one"
        elif isinstance(value, str) and SQL.search(value):
            yield from self.sql(self.text(node))
        elif isinstance(value, str) and "\n" not in value and len(value) < 60:
            yield repr(value + "~"), "other text"

    def sql(self, text: str) -> Iterator[tuple[str, str]]:
        for old, new in (("DISTINCT ", ""), ("LEFT JOIN", "JOIN")):
            if old in text:
                yield text.replace(old, new, 1), f"sql: {old.strip()} -> {new or 'nothing'}"
        for found in re.finditer(r" AND [^\n]+", text):
            yield text[:found.start()] + text[found.end():], f"sql: no{found.group()}"
        for found in re.finditer(r"WHERE ([^\n]+?) AND ", text):
            yield text[:found.start(1)] + text[found.end():], f"sql: no {found.group(1)}"
        for found in re.finditer(r" DESC", text):
            yield text[:found.start()] + " ASC" + text[found.end():], "sql: DESC -> ASC"
        order = re.search(r"ORDER BY (.*?)(?=\n\s*LIMIT|\n\s*\"\"\"|\"|\Z)", text, re.S)
        if order:
            keys = [key.strip() for key in order.group(1).split(",")]
            yield text[:order.start()] + text[order.end():], "sql: no ORDER BY"
            for i, key in enumerate(keys if len(keys) > 1 else []):
                rest = ", ".join(keys[:i] + keys[i + 1:])
                yield text[:order.start(1)] + rest + text[order.end(1):], f"sql: ORDER BY without {key}"

    def inlined_parameters(self, node: ast.Call) -> Iterator[tuple[int, int, str, str]]:
        """execute("... = ?", [value]) turned into SQL written with the value inside."""
        if not (isinstance(node.func, ast.Attribute) and node.func.attr == "execute" and len(node.args) == 2):
            return
        query, values = node.args
        if not (isinstance(query, ast.Constant) and isinstance(values, ast.List)) or "{" in query.value:
            return
        parts = query.value.split("?")
        for i, value in enumerate(values.elts):
            if isinstance(value, ast.Name) and re.search(r"= $", parts[i]):
                sql = "?".join(parts[: i + 1]) + "'{" + value.id + "}'" + "?".join(parts[i + 1:])
                rest = ", ".join(self.text(v) for j, v in enumerate(values.elts) if j != i)
                yield self.span(query)[0], self.span(values)[1], f'f"""{sql}""", [{rest}]', f"SQL with {value.id} inside"

    def mutants(self, name: str) -> list[Mutant]:
        found: list[Mutant] = []
        same = Counter()
        seen = {ast.dump(self.tree)}
        for edit in sorted(self.edits(), key=lambda e: (e.start, e.end, e.rule, e.new)):
            source = (self.raw[:edit.start] + edit.new.encode("utf-8") + self.raw[edit.end:]).decode("utf-8")
            try:
                shape = ast.dump(ast.parse(source))
            except SyntaxError:
                continue
            if shape in seen:
                continue
            seen.add(shape)
            old, where = self.raw[edit.start:edit.end].decode("utf-8"), self.where(edit.line)
            key = "|".join((name, where, edit.rule, old, edit.new))
            same[key] += 1
            digest = hashlib.sha256(f"{key}|{same[key]}".encode("utf-8")).hexdigest()[:10]
            found.append(Mutant(digest, edit.line, where, edit.rule, old, edit.new, source))
        return found


def load_accepted(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    groups = tomllib.loads(path.read_text(encoding="utf-8")).get("accepted", [])
    ids = [i for group in groups for i in group["ids"]]
    if len(set(ids)) != len(ids):
        raise MutateError(f"{path.name}: repeated ids {[i for i, n in Counter(ids).items() if n > 1]}")
    if any(not group["reason"].strip() for group in groups):
        raise MutateError(f"{path.name}: every group needs a reason")
    return {i: group["reason"] for group in groups for i in group["ids"]}


def run_tests(root: Path, work: Path, script: str, source: str, tests: list[str], also: list[str]) -> str:
    """Run the tests on a copy with this source. Returns 'unnoticed' or how it was noticed."""
    try:
        for name in [*COPIED, *also]:
            origin = root / name
            if origin.is_dir():
                shutil.copytree(origin, work / name, ignore=shutil.ignore_patterns("__pycache__"))
            elif origin.exists():
                (work / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, work / name)
        (work / script).write_text(source, encoding="utf-8", newline="\n")
        command = [sys.executable, "-B", "-X", "utf8", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                   "--rootdir", ".", "--basetemp", "tmp", *tests]
        try:
            done = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            return "timeout"
        return "unnoticed" if done.returncode == 0 else "noticed"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(args: argparse.Namespace, root: Path) -> int:
    script = args.script.replace("\\", "/")
    source = (root / script).read_text(encoding="utf-8")
    accepted = load_accepted(root / ACCEPTED)
    for name in args.also:
        if "exam" in Path(name).parts or any((root / name).rglob("exam")):
            raise MutateError(f"{name}: the exam is never copied")
    work = root / "build" / "mutate"
    if work.exists():
        raise MutateError(f"{work} already exists")
    try:
        if run_tests(root, work / "control", script, source, args.tests, args.also) != "unnoticed":
            raise MutateError("the tests fail without any change")
        mutants = Mutator(source).mutants(script)
        with ThreadPoolExecutor(args.jobs) as pool:
            results = list(pool.map(lambda m: run_tests(root, work / m.id, script, m.source, args.tests, args.also), mutants))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    unnoticed = [m for m, result in zip(mutants, results) if result == "unnoticed"]
    pending = [m for m in unnoticed if m.id not in accepted]
    report = [
        {"id": m.id, "line": m.line, "where": m.where, "rule": m.rule, "old": m.old, "new": m.new, "result": r,
         "accepted": accepted.get(m.id)}
        for m, r in zip(mutants, results)
    ]
    out = root / "build" / f"mutate-{Path(script).stem}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for m in pending:
        print(f"UNNOTICED {m.id} {script}:{m.line} {m.where} | {m.rule} | {' '.join(m.old.split())[:90]} -> {' '.join(m.new.split())[:90]}")
    print(f"{script}: {len(mutants)} changes, {len(mutants) - len(unnoticed)} noticed, "
          f"{len(unnoticed) - len(pending)} accepted with a reason, {len(pending)} pending")
    print(f"timeouts: {results.count('timeout')} | detail: {out.relative_to(root).as_posix()}")
    return 1 if pending else 0


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Check that the tests notice every mechanical change to a script.")
    parser.add_argument("script", help="script to change, such as scripts/tools.py")
    parser.add_argument("--tests", nargs="+", required=True, help="test files that must notice")
    parser.add_argument("--also", nargs="*", default=[], help="other files or folders the tests read")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args(argv)
    try:
        return run(args, root)
    except (MutateError, OSError, SyntaxError) as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
