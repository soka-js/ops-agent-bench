"""Rules of scripts/build_specs_v2.py and scripts/restated.py that the first tests did not cover.

Written from the changes by hand that a reviewer made and no test noticed (task 19). Invented data only.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))
import build_specs_v2  # noqa: E402
import restated  # noqa: E402
from test_build_specs_v2 import _fact_map, _make_company, _write_synthetic_inputs  # noqa: E402
from test_restated import _make_simple_restated_root  # noqa: E402

METRICS = (
    "total_assets", "equity", "net_income", "operating_cash_flow", "revenue",
    "current_ratio", "asset_growth", "return_on_assets", "equity_ratio",
)
SEC = [_make_company("sec", f"77{i}", f"SECRET SEC {i}") for i in range(5)]
CVM = [_make_company("cvm", f"88{i}", f"SECRET CVM {i}") for i in range(5)]
TOP = _make_company("sec", "779", "SECRET TOP", mcr=1)
# Every company has every fact with the same value: there are candidates and full groups, but nobody wins.
TIED = _fact_map([(c.source, c.company_id, m, "5000000") for c in (*SEC, *CVM, TOP) for m in METRICS])
SAME = {(c.company_id, "total_assets"): (TIED["cvm", c.company_id, "total_assets"][1],) * 2 for c in CVM}


@pytest.mark.parametrize(
    ("pick", "message"),
    [
        (lambda: build_specs_v2.pick_trap([TOP], SEC, TIED, set(), "s", "exam", "sec", 0), "trap (sec, exam, i=0)"),
        (lambda: build_specs_v2.pick_restated(CVM, SAME, set(), "s", "exam", 0), "restated (cvm, exam, i=0)"),
        (lambda: build_specs_v2.pick_two_step(SEC, TIED, set(), "s", "exam", "sec", 0), "two_step (sec, exam, i=0)"),
        (lambda: build_specs_v2.pick_count(SEC, TIED, set(), "s", "exam", "sec", 0), "count (sec, exam, i=0)"),
        (lambda: build_specs_v2.pick_cross(SEC, CVM, TIED, set(), "s", "exam", 0), "cross (both, exam, i=0)"),
    ],
)
def test_the_error_for_missing_candidates_says_only_which_question_failed(
    pick: Callable[[], object], message: str
) -> None:
    with pytest.raises(build_specs_v2.SpecsError) as caught:
        pick()

    assert str(caught.value) == f"not enough candidates for {message}"


def test_the_screen_of_a_real_process_has_only_the_counts(tmp_path: Path) -> None:
    # A separate process also shows what goes through logging or warnings.
    root, calc, rest = _write_synthetic_inputs(tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv")
    code = (
        "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import build_specs_v2; "
        "sys.exit(build_specs_v2.main(sys.argv[3:], root=Path(sys.argv[2])))"
    )
    args = ["--calc", str(calc), "--restated", str(rest), "--out", str(tmp_path / "out")]

    done = subprocess.run(
        [sys.executable, "-c", code, str(REPO / "scripts"), str(root), *args],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )

    assert (done.returncode, done.stdout, done.stderr) == (0, "OK  wrote 300 exam and 60 dev specs\n", "")


def test_the_temporary_output_is_made_next_to_the_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Renaming only works inside one disk, so the system folder for temporary files must not be used.
    root, calc, rest = _write_synthetic_inputs(tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv")
    cvm_root = _make_simple_restated_root(tmp_path / "cvm")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "missing"))

    build_specs_v2.build_specs(root, calc, rest, tmp_path / "specs")
    restated.run_restated(cvm_root, tmp_path / "restated")

    assert (tmp_path / "specs" / "dev" / "answers.jsonl").is_file()
    assert (tmp_path / "restated" / "restated.csv").is_file()


def test_an_interrupted_run_leaves_nothing_behind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, calc, rest = _write_synthetic_inputs(tmp_path / "repo", tmp_path / "calc", tmp_path / "restated.csv")
    cvm_root = _make_simple_restated_root(tmp_path / "cvm")
    before = sorted(p.name for p in tmp_path.iterdir())
    real_write = Path.write_text

    def interrupted(self: Path, data: str, **kwargs: str) -> int:
        real_write(self, data[: len(data) // 2], **kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr(Path, "write_text", interrupted)

    with pytest.raises(KeyboardInterrupt):
        build_specs_v2.build_specs(root, calc, rest, tmp_path / "specs")
    with pytest.raises(KeyboardInterrupt):
        restated.run_restated(cvm_root, tmp_path / "restated")

    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([*before, "restated"])
    assert list((tmp_path / "restated").iterdir()) == []
