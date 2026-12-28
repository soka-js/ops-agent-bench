"""The frozen benchmark v2 must never change (ADR 0016, S1).

A failure here shows only file names, counts and hashes: the text of an exam question must not reach a screen or a log.
If one of these tests fails, fix the code. A real change to the benchmark is a new version.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import build_briefs_v2  # noqa: E402
import build_specs_v2  # noqa: E402
import check_questions_v2  # noqa: E402

V1 = REPO / "benchmark" / "v1"
V2 = REPO / "benchmark" / "v2"
SIZES = {"dev": 60, "exam": 300}
FROZEN = {
    "exam/questions.jsonl": "db54a3f7e20d1162b57305cbc4d74726519a7ba1ea28c8cba1856c53c917e972",
    "exam/answers.jsonl": "0df88279e346c9a9630a73a7724cadd68e522fdee33972c6f1309c7604ef840d",
    "exam/specs.jsonl": "325423a1f428287788fd74eee8d0a78718fc99541d73dc163719b877f42ae631",
    "exam/briefs.jsonl": "ea7221a321ab3b71f42900bd6ad70ab253618d8eef5d34d48eb3d4718558bd62",
    "exam/history.jsonl": "527a42e356a186add50495a9786ac933bed0cc0b245d2be466b15858530f317f",
    "dev/questions.jsonl": "7d248eca72caee307700c38803840931388a494028cb8a3baa14df0633dde825",
    "dev/answers.jsonl": "668811d87d25057c44219d125619737cb9de34db5a439b9722c2ec8160ffa896",
    "dev/specs.jsonl": "8c6bc21bf2751cc69afc4059c86c676ccf220188c48b9eb14937439eaffe9487",
    "dev/briefs.jsonl": "d6f56fd15caf980bd8005a2f9f0f301633c48272e9732e4f13cd1c457569b017",
    "dev/history.jsonl": "d56e41e6681f98a1cf61446c6f07784f651d9da01328dde20cd6032f6e654fbf",
    "inputs/companies.csv": "fb95f2d55aaea0556eadf2c3474dbcd34b9339a33d1a7bd8ce8ef29e0113d0b2",
    "inputs/facts.csv": "3de70f5f441ae711aaf74ac2f96d059bf9ba125b2c3f99648c722ca47f5c0266",
    "inputs/restated.csv": "dae96c6254c5b493f7038fa85bf93e3fc60f657011ebaf7fdc21e0d113b6d680",
    "meta.json": "d39048a6e3a282f63386da750272fad34d6103e5122e68cc208bcf4c1f0489db",
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_v2_has_only_the_frozen_files():
    assert {p.relative_to(V2).as_posix() for p in V2.rglob("*") if p.is_file()} == set(FROZEN)


@pytest.mark.parametrize("name", FROZEN)
def test_v2_file_is_unchanged(name):
    assert sha256(V2 / name) == FROZEN[name]


def test_meta_has_the_hash_of_every_other_file():
    meta = json.loads((V2 / "meta.json").read_text(encoding="utf-8"))
    listed = {**{f"inputs/{name}": value for name, value in meta["inputs"].items()}, **meta["files"]}
    assert meta["version"] == "v2"
    assert listed == {name: value for name, value in FROZEN.items() if name != "meta.json"}


@pytest.mark.parametrize("name", ["companies.csv", "facts.csv"])
def test_v2_uses_the_same_data_as_v1(name):
    assert sha256(V2 / "inputs" / name) == sha256(V1 / "inputs" / name)


def test_specs_and_answers_are_rebuilt_byte_for_byte(tmp_path):
    out = tmp_path / "specs"
    inputs = V2 / "inputs"
    args = ["--calc", str(inputs), "--restated", str(inputs / "restated.csv"), "--out", str(out)]
    assert build_specs_v2.main(args, root=REPO) == 0
    built = {p.relative_to(out).as_posix(): sha256(p) for p in out.rglob("*") if p.is_file()}
    assert built == {f"{split}/{name}.jsonl": FROZEN[f"{split}/{name}.jsonl"] for split in SIZES for name in ("specs", "answers")}


@pytest.mark.parametrize("split", SIZES)
def test_briefs_are_rebuilt_byte_for_byte(split, tmp_path):
    out = tmp_path / "briefs.jsonl"
    assert build_briefs_v2.main(["--specs", str(V2 / split / "specs.jsonl"), "--out", str(out)], root=REPO) == 0
    assert sha256(out) == FROZEN[f"{split}/briefs.jsonl"]


@pytest.mark.parametrize("split", SIZES)
def test_questions_pass_the_text_check(split, tmp_path):
    folder = V2 / split
    args = ["text", "--specs", str(folder / "specs.jsonl"), "--questions", str(folder / "questions.jsonl"),
            "--briefs", str(folder / "briefs.jsonl"), "--out", str(tmp_path / "problems.jsonl")]
    assert check_questions_v2.main(args) == 0


@pytest.mark.parametrize("split", SIZES)
def test_the_five_files_have_the_same_ids_in_the_same_order(split):
    ids = [f"v2-{split}-{n:03d}" for n in range(1, SIZES[split] + 1)]
    for name in ("questions", "answers", "specs", "briefs", "history"):
        same = [row["id"] for row in rows(V2 / split / f"{name}.jsonl")] == ids
        assert same, f"{split}/{name}.jsonl: ids are not 1 to {SIZES[split]} in order"


@pytest.mark.parametrize("split", SIZES)
def test_a_question_has_only_id_and_text(split):
    extra = sum(set(row) != {"id", "question"} for row in rows(V2 / split / "questions.jsonl"))
    assert extra == 0, f"{extra} questions have other keys"


def test_no_question_is_repeated_in_v1_or_v2():
    texts = [row["question"] for root in (V1, V2) for split in SIZES for row in rows(root / split / "questions.jsonl")]
    repeated = len(texts) - len(set(texts))
    assert repeated == 0, f"{repeated} repeated questions"


@pytest.mark.parametrize("split, total", [("dev", 40), ("exam", 200)])
def test_block_r_has_the_answers_of_v1(split, total):
    keys = ("status", "value", "company", "source", "type", "metric", "date", "company_ids")
    old = {row["id"]: [row[key] for key in keys] for row in rows(V1 / split / "answers.jsonl")}
    new = {row["v1_id"]: [row[key] for key in keys] for row in rows(V2 / split / "answers.jsonl") if row["block"] == "R"}
    different = sum(new.get(key) != value for key, value in old.items())
    assert (len(old), len(new), different) == (total, total, 0)
