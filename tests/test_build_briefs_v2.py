"""Unit and integration tests for scripts/build_briefs_v2.py (synthetic data only)."""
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

import build_benchmark  # noqa: E402
import build_briefs_v2  # noqa: E402

EXPECTED_STYLES: list[tuple[str, str]] = [
    ("chat", "A short chat message to a coworker. Informal. Two sentences are fine."),
    ("email", "A polite request inside an email, with one sentence of context first."),
    ("voice", "A voice note turned into text: spoken, a little loose, still clear."),
    ("analyst", "Short and dry, as one analyst writes to another."),
    ("order", "An instruction, not a question."),
    ("reversed", "First the companies and the date, and the request at the end."),
    ("reporter", "A journalist who checks a fact before publishing."),
    ("form", "A line in a task list: a title and the details, in fragments."),
]

EXPECTED_WORDS: list[tuple[str, str]] = [
    ("usual", "Use one of the usual names of the figure."),
    (
        "other_name",
        "Use none of the usual names of the figure. Use another name that finance people accept for exactly the same figure.",
    ),
    (
        "described",
        "Do not name the figure and do not use finance terms. Say in everyday words what it measures.",
    ),
]

EXPECTED_METRIC_NAMES: dict[str, str] = {
    "total_assets": "total assets",
    "total_assets_prev": "total assets",
    "current_assets": "total current assets",
    "current_liabilities": "total current liabilities",
    "equity": "equity",
    "cash": "cash and cash equivalents on the balance sheet",
    "net_income": "net income of the year",
    "operating_cash_flow": "net cash from operating activities over the year",
    "revenue": "net revenue of the year",
    "current_ratio": "current ratio",
    "return_on_assets": "return on assets",
    "equity_ratio": "equity ratio",
    "asset_growth": "growth of total assets over the year",
    "net_margin": "net margin",
}

BRIEF_KEY_ORDER = [
    "id",
    "style",
    "style_text",
    "words",
    "words_text",
    "ask",
    "when",
    "companies",
]
BRIEF_KEYS = set(BRIEF_KEY_ORDER)


def _make_spec_dict(
    qid: str = "v2-dev-001",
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
                "company_id": "123456" if source != "cvm" else "12.345.678/0001-90",
                "name": "ACME CORP",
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


def _write_root_and_specs(
    tmp_path: Path,
    specs: list[dict[str, Any]],
    manifest_text: str = '{"seed": "briefs-test"}\n',
) -> tuple[Path, Path]:
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "manifest.json").write_bytes(manifest_text.encode("utf-8"))
    specs_path = tmp_path / "specs.jsonl"
    content = "\n".join(json.dumps(s, ensure_ascii=False) for s in specs)
    if content:
        content += "\n"
    specs_path.write_text(content, encoding="utf-8", newline="\n")
    return root, specs_path


# ------------------------------------------------------------------ styles & order


def test_styles_sha256_assignment_cycles_all_eight_and_preserves_input_order(
    tmp_path: Path,
) -> None:
    specs = [_make_spec_dict(f"v2-test-{i:03d}") for i in range(1, 18)]
    root, specs_path = _write_root_and_specs(tmp_path, specs)
    out_path = tmp_path / "a" / "b" / "briefs.jsonl"

    count = build_briefs_v2.build_briefs(root, specs_path, out_path)
    assert count == 17

    raw = out_path.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")

    briefs = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    assert [b["id"] for b in briefs] == [s["id"] for s in specs]

    seed = build_benchmark.load_seed(root / "data" / "manifest.json")
    sorted_ids = sorted(
        (s["id"] for s in specs),
        key=lambda qid: build_benchmark.sha256_text(f"{seed}:v2:style:{qid}"),
    )
    expected_by_id = {
        qid: EXPECTED_STYLES[pos % 8] for pos, qid in enumerate(sorted_ids)
    }
    sorted_for_words = sorted(
        specs,
        key=lambda s: (
            s["block"],
            s["type"],
            build_benchmark.sha256_text(f"{seed}:v2:words:{s['id']}"),
        ),
    )
    expected_words_by_id = {
        s["id"]: EXPECTED_WORDS[pos % 3] for pos, s in enumerate(sorted_for_words)
    }

    seen_styles = set()
    seen_words = set()
    for brief in briefs:
        assert list(brief.keys()) == BRIEF_KEY_ORDER
        assert set(brief.keys()) == BRIEF_KEYS
        exp_style, exp_text = expected_by_id[brief["id"]]
        assert brief["style"] == exp_style
        assert brief["style_text"] == exp_text
        exp_words, exp_words_text = expected_words_by_id[brief["id"]]
        assert brief["words"] == exp_words
        assert brief["words_text"] == exp_words_text
        assert brief["when"] == "31 December 2025"
        seen_styles.add(exp_style)
        seen_words.add(exp_words)

    assert len(seen_styles) == 8
    assert len(seen_words) == 3
    assert build_briefs_v2.ROOT == REPO


def test_words_distribution_balanced_per_type_continuous_and_order_independent(
    tmp_path: Path,
) -> None:
    # Mix blocks D and R with types whose sizes are NOT multiples of 3 so that:
    # - block sorting ("D" before "R") matters even though "calculation" < "count",
    # - type sorting within a block matters,
    # - counter does NOT reset across types (balanced overall AND max diff 1 per type).
    specs: list[dict[str, Any]] = []
    # Block D: 4 count, 4 cross, 4 restated, 4 trap, 4 two_step (20 total)
    for i in range(4):
        specs.append(
            _make_spec_dict(
                f"d-cnt-{i}", block="D", qtype="count", metric="net_income", condition="negative"
            )
        )
        specs.append(
            _make_spec_dict(f"d-crs-{i}", block="D", qtype="cross", source="both", metric="asset_growth")
        )
        specs.append(
            _make_spec_dict(f"d-rst-{i}", block="D", qtype="restated", source="cvm", metric="revenue", date="2024-12-31")
        )
        specs.append(
            _make_spec_dict(f"d-trp-{i}", block="D", qtype="trap", metric="current_ratio", first_metric="total_assets")
        )
        specs.append(
            _make_spec_dict(f"d-two-{i}", block="D", qtype="two_step", metric="current_ratio", first_metric="equity")
        )
    # Block R: 10 calculation, 10 comparison, 10 direct, 10 no_answer (40 total)
    for i in range(10):
        specs.append(_make_spec_dict(f"r-cal-{i}", block="R", qtype="calculation", metric="current_ratio"))
        specs.append(_make_spec_dict(f"r-cmp-{i}", block="R", qtype="comparison", metric="total_assets"))
        specs.append(_make_spec_dict(f"r-dir-{i}", block="R", qtype="direct", metric="total_assets"))
        specs.append(_make_spec_dict(f"r-noa-{i}", block="R", qtype="no_answer", metric="current_ratio"))

    root, specs_path = _write_root_and_specs(tmp_path, specs)
    out_path = tmp_path / "briefs_a.jsonl"
    assert build_briefs_v2.build_briefs(root, specs_path, out_path) == 60
    briefs_a = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]

    # Exact deterministic assignment matches (block, type, sha256("{seed}:v2:words:{id}"))
    seed = build_benchmark.load_seed(root / "data" / "manifest.json")
    ordered = sorted(
        specs,
        key=lambda s: (
            s["block"],
            s["type"],
            build_benchmark.sha256_text(f"{seed}:v2:words:{s['id']}"),
        ),
    )
    expected_map = {s["id"]: EXPECTED_WORDS[idx % 3] for idx, s in enumerate(ordered)}
    by_id_a = {b["id"]: (b["words"], b["words_text"]) for b in briefs_a}
    assert by_id_a == expected_map

    # Overall counts are equal (20 each)
    overall_counts = {g: sum(1 for b in briefs_a if b["words"] == g) for g, _ in EXPECTED_WORDS}
    assert overall_counts == {"usual": 20, "other_name": 20, "described": 20}

    # Within every (block, type), max difference between the three groups is at most 1
    spec_by_id = {s["id"]: s for s in specs}
    groups_by_type: dict[tuple[str, str], dict[str, int]] = {}
    for b in briefs_a:
        sp = spec_by_id[b["id"]]
        key = (sp["block"], sp["type"])
        bucket = groups_by_type.setdefault(key, {"usual": 0, "other_name": 0, "described": 0})
        bucket[b["words"]] += 1
    for counts in groups_by_type.values():
        assert max(counts.values()) - min(counts.values()) <= 1

    # Reversing input file order changes output line order, NOT any id's words or style
    reversed_specs = list(reversed(specs))
    rev_path = tmp_path / "specs_rev.jsonl"
    rev_path.write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in reversed_specs) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    out_rev = tmp_path / "briefs_rev.jsonl"
    assert build_briefs_v2.build_briefs(root, rev_path, out_rev) == 60
    briefs_rev = [json.loads(line) for line in out_rev.read_text(encoding="utf-8").splitlines()]
    assert [b["id"] for b in briefs_rev] == [s["id"] for s in reversed_specs]
    assert {b["id"]: b for b in briefs_rev} == {b["id"]: b for b in briefs_a}

    # Verify block precedes type in sort order even when same qtype exists in both blocks
    same_type_specs = [
        _make_spec_dict("id-r-1", block="R", qtype="direct", metric="total_assets"),
        _make_spec_dict("id-d-1", block="D", qtype="direct", metric="total_assets"),
        _make_spec_dict("id-r-2", block="R", qtype="direct", metric="total_assets"),
    ]
    _, st_specs_path = _write_root_and_specs(tmp_path / "same_type", same_type_specs)
    st_out = tmp_path / "same_type" / "briefs.jsonl"
    build_briefs_v2.build_briefs(tmp_path / "same_type" / "repo", st_specs_path, st_out)
    st_briefs = {
        b["id"]: b["words"]
        for b in (json.loads(line) for line in st_out.read_text(encoding="utf-8").splitlines())
    }
    # Block D item must come first (index 0 -> usual), regardless of hash vs block R items
    assert st_briefs["id-d-1"] == "usual"
    assert set(st_briefs.values()) == {"usual", "other_name", "described"}


def test_preserves_unsorted_input_order_not_id_order(tmp_path: Path) -> None:
    specs = [
        _make_spec_dict("v2-z-003"),
        _make_spec_dict("v2-a-001"),
        _make_spec_dict("v2-m-002"),
    ]
    root, specs_path = _write_root_and_specs(tmp_path, specs)
    out_path = tmp_path / "briefs_order.jsonl"
    assert build_briefs_v2.build_briefs(root, specs_path, out_path) == 3
    briefs = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]
    assert [b["id"] for b in briefs] == ["v2-z-003", "v2-a-001", "v2-m-002"]


# ------------------------------------------------------------------ metrics & ask


@pytest.mark.parametrize("metric,expected_name", list(EXPECTED_METRIC_NAMES.items()))
def test_all_metric_names_in_direct_ask(
    tmp_path: Path, metric: str, expected_name: str
) -> None:
    root, specs_path = _write_root_and_specs(
        tmp_path, [_make_spec_dict("v2-m-001", qtype="direct", metric=metric)]
    )
    out_path = tmp_path / "briefs.jsonl"
    build_briefs_v2.build_briefs(root, specs_path, out_path)
    brief = json.loads(out_path.read_text(encoding="utf-8").splitlines()[0])
    assert brief["ask"] == f"The {expected_name} of the company."


def test_ask_for_every_type_and_indistinguishability(tmp_path: Path) -> None:
    specs = [
        _make_spec_dict("id-01", block="R", qtype="direct", metric="cash"),
        _make_spec_dict("id-02", block="R", qtype="calculation", metric="current_ratio"),
        _make_spec_dict("id-03", block="R", qtype="no_answer", metric="current_ratio"),
        _make_spec_dict("id-04", block="R", qtype="comparison", metric="equity_ratio"),
        _make_spec_dict("id-05", block="D", qtype="cross", source="both", metric="asset_growth"),
        _make_spec_dict(
            "id-06",
            block="D",
            qtype="two_step",
            metric="current_ratio",
            first_metric="total_assets",
        ),
        _make_spec_dict(
            "id-07",
            block="D",
            qtype="trap",
            metric="current_ratio",
            first_metric="total_assets",
        ),
        _make_spec_dict(
            "id-08",
            block="D",
            qtype="restated",
            source="cvm",
            metric="revenue",
            date="2024-12-31",
        ),
        _make_spec_dict(
            "id-09",
            block="D",
            qtype="count",
            metric="net_income",
            condition="negative",
        ),
        _make_spec_dict(
            "id-10",
            block="D",
            qtype="count",
            metric="operating_cash_flow",
            condition="negative",
        ),
        _make_spec_dict(
            "id-11",
            block="D",
            qtype="count",
            metric="asset_growth",
            condition="negative",
        ),
    ]
    root, specs_path = _write_root_and_specs(tmp_path, specs)
    out_path = tmp_path / "briefs.jsonl"
    build_briefs_v2.build_briefs(root, specs_path, out_path)
    briefs = {
        b["id"]: b
        for b in (
            json.loads(line)
            for line in out_path.read_text(encoding="utf-8").splitlines()
        )
    }

    assert briefs["id-01"]["ask"] == "The cash and cash equivalents on the balance sheet of the company."
    assert briefs["id-02"]["ask"] == "The current ratio of the company."
    assert briefs["id-03"]["ask"] == briefs["id-02"]["ask"]
    assert briefs["id-04"]["ask"] == "Which of the companies has the highest equity ratio."
    assert briefs["id-05"]["ask"] == "Which of the companies has the highest growth of total assets over the year."
    assert briefs["id-06"]["ask"] == (
        "Two steps. First, find the company with the highest total assets. "
        "Then, the current ratio of that company."
    )
    assert briefs["id-07"]["ask"] == briefs["id-06"]["ask"]
    assert briefs["id-08"]["ask"] == (
        "By how much the net revenue of the year for 2024 changed "
        "between the 2024 filing and the 2025 filing."
    )
    assert briefs["id-09"]["ask"] == (
        "How many of the companies lost money in the year, with negative net income."
    )
    assert briefs["id-10"]["ask"] == (
        "How many of the companies had negative net cash from operating activities in the year."
    )
    assert briefs["id-11"]["ask"] == (
        "How many of the companies ended the year with fewer total assets than they started."
    )

    # Identical fields except id/style between calculation & no_answer, and two_step & trap
    for key in ("ask", "when", "companies"):
        assert briefs["id-02"][key] == briefs["id-03"][key]
        assert briefs["id-06"][key] == briefs["id-07"][key]


# ------------------------------------------------------------------ when & companies


@pytest.mark.parametrize(
    "date_iso,expected_when",
    [
        ("2025-01-01", "1 January 2025"),
        ("2025-02-28", "28 February 2025"),
        ("2025-03-05", "5 March 2025"),
        ("2025-04-09", "9 April 2025"),
        ("2025-05-31", "31 May 2025"),
        ("2025-06-30", "30 June 2025"),
        ("2025-07-04", "4 July 2025"),
        ("2025-08-15", "15 August 2025"),
        ("2025-09-30", "30 September 2025"),
        ("2025-10-02", "2 October 2025"),
        ("2025-11-30", "30 November 2025"),
        ("2025-12-31", "31 December 2025"),
    ],
)
def test_when_formats_all_months_and_strips_leading_zero(
    date_iso: str, expected_when: str
) -> None:
    assert build_briefs_v2.format_when(date_iso) == expected_when


def test_companies_whitespace_collapse_utf8_and_block_r_vs_d(tmp_path: Path) -> None:
    specs = [
        _make_spec_dict(
            "r-sec",
            block="R",
            qtype="direct",
            source="sec",
            companies=[{"source": "sec", "company_id": "1959604", "name": "  ALPHA   BETA   INC. "}],
        ),
        _make_spec_dict(
            "r-cvm",
            block="R",
            qtype="direct",
            source="cvm",
            companies=[
                {
                    "source": "cvm",
                    "company_id": "01.027.058/0001-91",
                    "name": "CIELO S.A. -  INSTITUIÇÃO  DE PAGAMENTO",
                }
            ],
        ),
        _make_spec_dict(
            "d-both",
            block="D",
            qtype="cross",
            source="both",
            metric="asset_growth",
            companies=[
                {"source": "cvm", "company_id": "43.948.405/0001-69", "name": "LUPO   S.A."},
                {"source": "sec", "company_id": "1513363", "name": "FIDUS  INVESTMENT CORP"},
            ],
        ),
    ]
    root, specs_path = _write_root_and_specs(tmp_path, specs)
    out_path = tmp_path / "briefs.jsonl"
    build_briefs_v2.build_briefs(root, specs_path, out_path)

    raw_text = out_path.read_text(encoding="utf-8")
    assert "INSTITUIÇÃO" in raw_text
    assert "\\u00c7" not in raw_text
    assert "\\u00c3" not in raw_text

    briefs = {b["id"]: b for b in (json.loads(line) for line in raw_text.splitlines())}
    assert briefs["r-sec"]["companies"] == ["ALPHA BETA INC. (CIK 1959604)"]
    assert briefs["r-cvm"]["companies"] == [
        "CIELO S.A. - INSTITUIÇÃO DE PAGAMENTO (CNPJ 01.027.058/0001-91)"
    ]
    assert briefs["d-both"]["companies"] == ["LUPO S.A.", "FIDUS INVESTMENT CORP"]
    assert briefs["r-sec"]["when"] == "31 December 2025"

    # Writing into an already-existing output directory works (exist_ok=True)
    out_path2 = tmp_path / "briefs_second.jsonl"
    assert build_briefs_v2.build_briefs(root, specs_path, out_path2) == 3
    assert out_path2.is_file()


def test_dataclasses_are_immutable(tmp_path: Path) -> None:
    _, specs_path = _write_root_and_specs(tmp_path, [_make_spec_dict("v2-imm-001")])
    loaded = build_briefs_v2.load_specs(specs_path)
    with pytest.raises(FrozenInstanceError):
        loaded[0].block = "D"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        loaded[0].companies[0].name = "OTHER"  # type: ignore[misc]


# ------------------------------------------------------------------ CLI, silence, atomic writes


def test_cli_outputs_only_counts_and_refuses_existing_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret_company = "UNIQUE SECRET COMPANY NAME S.A."
    specs = [
        _make_spec_dict(
            "v2-s-001",
            companies=[{"source": "cvm", "company_id": "11.222.333/0001-44", "name": secret_company}],
        )
    ]
    root, specs_path = _write_root_and_specs(tmp_path, specs)
    out_path = tmp_path / "nested" / "briefs.jsonl"

    rc = build_briefs_v2.main(
        ["--specs", str(specs_path), "--out", str(out_path)],
        root=root,
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert captured.out == "OK  wrote 1 briefs\n"
    assert captured.err == ""
    assert secret_company not in captured.out
    assert "11.222.333/0001-44" not in captured.out

    original_bytes = out_path.read_bytes()
    with pytest.raises(build_briefs_v2.BriefError, match="already exists"):
        build_briefs_v2.build_briefs(root, tmp_path / "does_not_even_exist.jsonl", out_path)
    rc_existing = build_briefs_v2.main(
        ["--specs", str(specs_path), "--out", str(out_path)],
        root=root,
    )
    assert rc_existing == 1
    captured_err = capsys.readouterr()
    assert captured_err.out == ""
    assert "FAIL" in captured_err.err
    assert secret_company not in captured_err.err
    assert out_path.read_bytes() == original_bytes

    # Missing required CLI arguments exits with argparse code 2
    with pytest.raises(SystemExit) as exc_specs:
        build_briefs_v2.main(["--out", str(tmp_path / "x.jsonl")], root=root)
    assert exc_specs.value.code == 2
    with pytest.raises(SystemExit) as exc_out:
        build_briefs_v2.main(["--specs", str(specs_path)], root=root)
    assert exc_out.value.code == 2

    # Script entry point works via subprocess
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "build_briefs_v2.py"), "--specs", str(tmp_path / "missing.jsonl"), "--out", str(tmp_path / "sub.jsonl")],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 1
    assert "FAIL" in proc.stderr


def test_failed_write_leaves_no_output_and_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root, specs_path = _write_root_and_specs(tmp_path, [_make_spec_dict("v2-w-001")])
    out_dir = tmp_path / "out"
    out_path = out_dir / "briefs.jsonl"

    def boom_rename(self: Path, target: Path) -> Path:
        raise OSError("simulated rename failure")

    monkeypatch.setattr(Path, "rename", boom_rename)
    rc = build_briefs_v2.main(
        ["--specs", str(specs_path), "--out", str(out_path)],
        root=root,
    )
    assert rc == 1
    assert not out_path.exists()
    assert list(out_dir.iterdir()) == []
    assert "FAIL" in capsys.readouterr().err


def test_failed_write_midstream_cleans_up_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, specs_path = _write_root_and_specs(tmp_path, [_make_spec_dict("v2-w-002")])
    out_dir = tmp_path / "out"
    out_path = out_dir / "briefs.jsonl"

    real_ntf = build_briefs_v2.tempfile.NamedTemporaryFile

    class FailingFile:
        def __init__(self, wrapped: Any) -> None:
            self._wrapped = wrapped
            self.name = wrapped.name

        def write(self, data: str) -> int:
            self._wrapped.write(data[:5])
            raise OSError("disk full")

        def __enter__(self) -> FailingFile:
            self._wrapped.__enter__()
            return self

        def __exit__(self, *exc: Any) -> bool:
            return bool(self._wrapped.__exit__(*exc))

    def failing_ntf(*args: Any, **kwargs: Any) -> FailingFile:
        return FailingFile(real_ntf(*args, **kwargs))

    monkeypatch.setattr(build_briefs_v2.tempfile, "NamedTemporaryFile", failing_ntf)
    with pytest.raises(OSError, match="disk full"):
        build_briefs_v2.build_briefs(root, specs_path, out_path)
    assert not out_path.exists()
    assert list(out_dir.iterdir()) == []


def test_failed_tempfile_creation_and_cleanup_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, specs_path = _write_root_and_specs(tmp_path, [_make_spec_dict("v2-w-003")])
    out_path = tmp_path / "out_open_fail" / "briefs.jsonl"

    def boom_ntf(*args: Any, **kwargs: Any) -> Any:
        raise OSError("cannot create temp")

    monkeypatch.setattr(build_briefs_v2.tempfile, "NamedTemporaryFile", boom_ntf)
    with pytest.raises(OSError, match="cannot create temp"):
        build_briefs_v2.build_briefs(root, specs_path, out_path)
    assert not out_path.exists()

    monkeypatch.undo()
    out_path2 = tmp_path / "out_cleanup_fail" / "briefs.jsonl"
    real_unlink = Path.unlink

    def boom_rename(self: Path, target: Path) -> Path:
        raise OSError("rename boom")

    def boom_unlink(self: Path, missing_ok: bool = False) -> None:
        raise OSError("unlink boom")

    monkeypatch.setattr(Path, "rename", boom_rename)
    monkeypatch.setattr(Path, "unlink", boom_unlink)
    with pytest.raises(OSError, match="rename boom") as exc_info:
        build_briefs_v2.build_briefs(root, specs_path, out_path2)
    assert any("cleanup failed" in note for note in getattr(exc_info.value, "__notes__", []))
    monkeypatch.setattr(Path, "unlink", real_unlink)
    for leftover in out_path2.parent.iterdir():
        leftover.unlink()


# ------------------------------------------------------------------ invalid inputs


@pytest.mark.parametrize(
    "raw_specs",
    [
        "",
        "not json\n",
        "[]\n",
        json.dumps(list(build_briefs_v2.SPEC_KEYS)) + "\n",
        json.dumps({"id": "only-id"}) + "\n",
        json.dumps({**_make_spec_dict(), "extra": 1}) + "\n",
        json.dumps(_make_spec_dict(qid="")) + "\n",
        json.dumps(_make_spec_dict(qid="   ")) + "\n",
        json.dumps({**_make_spec_dict(), "id": 123}) + "\n",
        json.dumps(_make_spec_dict(qid="dup")) + "\n" + json.dumps(_make_spec_dict(qid="dup")) + "\n",
        json.dumps(_make_spec_dict(block="X")) + "\n",
        json.dumps(_make_spec_dict(qtype="unknown_type")) + "\n",
        json.dumps(_make_spec_dict(block="D", qtype="unknown_type", metric="net_income", condition="negative")) + "\n",
        json.dumps({**_make_spec_dict(), "type": 123}) + "\n",
        json.dumps({**_make_spec_dict(), "type": []}) + "\n",
        json.dumps({**_make_spec_dict(), "source": 123}) + "\n",
        json.dumps({**_make_spec_dict(), "metric": 123}) + "\n",
        json.dumps({**_make_spec_dict(), "metric": []}) + "\n",
        json.dumps({**_make_spec_dict(), "first_metric": 123}) + "\n",
        json.dumps({**_make_spec_dict(), "condition": 123}) + "\n",
        json.dumps(_make_spec_dict(metric="unknown_metric")) + "\n",
        json.dumps(_make_spec_dict(block="D", qtype="two_step", metric="current_ratio", first_metric=None)) + "\n",
        json.dumps(_make_spec_dict(block="D", qtype="trap", metric="current_ratio", first_metric="bad_metric")) + "\n",
        json.dumps(_make_spec_dict(block="D", qtype="count", metric="total_assets", condition="negative")) + "\n",
        json.dumps(_make_spec_dict(block="D", qtype="count", metric="net_income", condition="positive")) + "\n",
        json.dumps(_make_spec_dict(date="2025-13-01")) + "\n",
        json.dumps(_make_spec_dict(date="2025/12/31")) + "\n",
        json.dumps(_make_spec_dict(date="20251231")) + "\n",
        json.dumps({**_make_spec_dict(), "date": 20251231}) + "\n",
        json.dumps(_make_spec_dict(companies=[])) + "\n",
        json.dumps({**_make_spec_dict(), "companies": "not-a-list"}) + "\n",
        json.dumps({**_make_spec_dict(), "companies": 123}) + "\n",
        json.dumps({**_make_spec_dict(), "companies": ["not-a-dict"]}) + "\n",
        json.dumps({**_make_spec_dict(), "companies": [["source", "company_id", "name"]]}) + "\n",
        json.dumps(_make_spec_dict(companies=[{"source": "sec", "company_id": "1"}])) + "\n",
        json.dumps(_make_spec_dict(companies=[{"source": "other", "company_id": "1", "name": "CO"}])) + "\n",
        json.dumps(_make_spec_dict(companies=[{"source": ["sec"], "company_id": "1", "name": "CO"}])) + "\n",  # type: ignore[list-item]
        json.dumps(_make_spec_dict(companies=[{"source": "sec", "company_id": "", "name": "CO"}])) + "\n",
        json.dumps(_make_spec_dict(companies=[{"source": "sec", "company_id": "   ", "name": "CO"}])) + "\n",
        json.dumps(_make_spec_dict(companies=[{"source": "sec", "company_id": 123, "name": "CO"}])) + "\n",  # type: ignore[list-item]
        json.dumps(_make_spec_dict(companies=[{"source": "sec", "company_id": "1", "name": "   "}])) + "\n",
        json.dumps(_make_spec_dict(companies=[{"source": "sec", "company_id": "1", "name": 123}])) + "\n",  # type: ignore[list-item]
    ],
)
def test_bad_specs_fail_loudly_without_creating_out(
    tmp_path: Path, raw_specs: str, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    (root / "data" / "manifest.json").write_bytes(b'{"seed": "bad"}\n')
    specs_path = tmp_path / "specs.jsonl"
    specs_path.write_text(raw_specs, encoding="utf-8", newline="\n")
    out_path = tmp_path / "briefs.jsonl"

    rc = build_briefs_v2.main(["--specs", str(specs_path), "--out", str(out_path)], root=root)
    assert rc == 1
    assert not out_path.exists()
    err = capsys.readouterr().err
    assert "FAIL" in err
    assert "ACME CORP" not in err


def test_missing_specs_directory_non_utf8_and_load_specs_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    out_path = tmp_path / "briefs.jsonl"

    rc = build_briefs_v2.main(
        ["--specs", str(tmp_path / "nope.jsonl"), "--out", str(out_path)],
        root=root,
    )
    assert rc == 1
    assert not out_path.exists()
    assert "FAIL" in capsys.readouterr().err

    # Directory passed as --specs raises BriefError
    with pytest.raises(build_briefs_v2.BriefError, match="missing specs file"):
        build_briefs_v2.load_specs(tmp_path)

    # Non-UTF-8 specs file raises BriefError
    bad_utf8 = tmp_path / "bad_utf8.jsonl"
    bad_utf8.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(build_briefs_v2.BriefError, match="UTF-8"):
        build_briefs_v2.load_specs(bad_utf8)

    # Invalid date is caught inside load_specs itself
    bad_date = tmp_path / "bad_date.jsonl"
    bad_date.write_text(json.dumps(_make_spec_dict(date="20251231")) + "\n", encoding="utf-8")
    with pytest.raises(build_briefs_v2.BriefError):
        build_briefs_v2.load_specs(bad_date)


def test_duplicate_json_keys_huge_int_deep_brackets_and_duplicate_id_silence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    (root / "data" / "manifest.json").write_bytes(b'{"seed": "strict"}\n')
    valid_line = json.dumps(_make_spec_dict("v2-ok-001"), ensure_ascii=False)

    # 1. Duplicate top-level key ("metric") and duplicate nested company key ("name")
    dup_top = (
        '{"id": "v2-dup-1", "block": "R", "type": "direct", "source": "sec", '
        '"metric": "cash", "metric": "total_assets", "first_metric": null, '
        '"condition": null, "date": "2025-12-31", '
        '"companies": [{"source": "sec", "company_id": "1", "name": "SECRET CO"}]}'
    )
    dup_nested = (
        '{"id": "v2-dup-2", "block": "R", "type": "direct", "source": "sec", '
        '"metric": "total_assets", "first_metric": null, "condition": null, "date": "2025-12-31", '
        '"companies": [{"source": "sec", "company_id": "1", "name": "FIRST SECRET", "name": "SECOND SECRET"}]}'
    )
    huge_int = '{"id": "v2-huge", "x": ' + ("9" * 5000) + "}"
    deep_brackets = "[" * 200_000

    for label, line2, forbidden_tokens in [
        ("dup_top", dup_top, ("metric", "cash", "total_assets", "SECRET CO")),
        ("dup_nested", dup_nested, ("name", "FIRST SECRET", "SECOND SECRET")),
        ("huge_int", huge_int, ("99999",)),
        ("deep_brackets", deep_brackets, ("[[[[[",)),
    ]:
        specs_path = tmp_path / f"{label}.jsonl"
        specs_path.write_text(valid_line + "\n" + line2 + "\n", encoding="utf-8", newline="\n")
        out_path = tmp_path / f"{label}_out.jsonl"
        rc = build_briefs_v2.main(["--specs", str(specs_path), "--out", str(out_path)], root=root)
        assert rc == 1
        assert not out_path.exists()
        err = capsys.readouterr().err
        assert "FAIL" in err
        assert str(specs_path) in err
        assert "2" in err
        for token in forbidden_tokens:
            assert token not in err

    # 5. Duplicate id must NOT leak the id text to stderr (only file and line number)
    secret_id = "SECRET-LEAK-ID-XYZ"
    dup_id_path = tmp_path / "dup_id.jsonl"
    dup_id_path.write_text(
        json.dumps(_make_spec_dict(secret_id)) + "\n" + json.dumps(_make_spec_dict(secret_id)) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    out_dup = tmp_path / "dup_id_out.jsonl"
    rc_dup = build_briefs_v2.main(["--specs", str(dup_id_path), "--out", str(out_dup)], root=root)
    assert rc_dup == 1
    assert not out_dup.exists()
    err_dup = capsys.readouterr().err
    assert "FAIL" in err_dup
    assert str(dup_id_path) in err_dup
    assert "2" in err_dup
    assert secret_id not in err_dup


def test_line_splitting_allows_u2028_u0085_crlf_and_rejects_blank_lines(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    (root / "data" / "manifest.json").write_bytes(b'{"seed": "lines"}\n')

    # U+2028 and U+0085 inside a valid JSON string must NOT split the line; CRLF is allowed
    spec1 = _make_spec_dict(
        "v2-ls-1",
        companies=[{"source": "sec", "company_id": "1", "name": "ALPHA\u2028BETA\u0085CORP"}],
    )
    spec2 = _make_spec_dict("v2-ls-2")
    specs_path = tmp_path / "crlf_u2028.jsonl"
    specs_path.write_bytes(
        (json.dumps(spec1, ensure_ascii=False) + "\r\n" + json.dumps(spec2, ensure_ascii=False) + "\r\n").encode("utf-8")
    )
    out_path = tmp_path / "briefs_crlf.jsonl"
    assert build_briefs_v2.build_briefs(root, specs_path, out_path) == 2
    briefs = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]
    assert briefs[0]["companies"] == ["ALPHA BETA CORP (CIK 1)"]

    # Trailing blank line and interior blank line must be rejected as bad input
    for label, content in [
        ("trailing_blank", json.dumps(spec2) + "\n\n"),
        ("middle_blank", json.dumps(spec2) + "\n\n" + json.dumps(_make_spec_dict("v2-ls-3")) + "\n"),
        ("only_newline", "\n"),
        ("only_crlf", "\r\n"),
    ]:
        bad_path = tmp_path / f"{label}.jsonl"
        bad_path.write_bytes(content.encode("utf-8"))
        with pytest.raises(build_briefs_v2.BriefError):
            build_briefs_v2.load_specs(bad_path)

    # Valid file without trailing newline, empty check, and exact CRLF stripping
    no_nl = tmp_path / "no_nl.jsonl"
    no_nl.write_bytes(json.dumps(spec2, ensure_ascii=False).encode("utf-8"))
    assert len(build_briefs_v2.load_specs(no_nl)) == 1
    assert build_briefs_v2._split_jsonl_lines("") == []
    assert build_briefs_v2._split_jsonl_lines("a\r\nb\r\n") == ["a", "b"]
