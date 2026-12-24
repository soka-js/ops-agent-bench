"""Each test breaks one thing and checks that the script stops and leaves nothing behind."""
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import data  # noqa: E402

CONFIG = """
[sources.demo]
encoding = "latin-1"
delimiter = ";"
requires_contact = false
[[sources.demo.files]]
id = "demo-1"
period = "1"
url = "https://example.test/demo_1.zip"
[[sources.demo.tables]]
members = ["t_{period}.csv"]
columns = ["WHO", "ACCOUNT", "ORDER", "VALUE"]
key = ["WHO", "ACCOUNT"]
entity = ["WHO"]
numeric = ["VALUE"]
domain = { ORDER = ["ÚLTIMO"] }
"""
GOOD = "WHO;ACCOUNT;ORDER;VALUE\r\nA;1;ÚLTIMO;10.5\r\nB;1;ÚLTIMO;-3\r\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "sources.toml").write_text(CONFIG, encoding="utf-8")
    served = tmp_path / "served.zip"

    def fake_fetch(url, headers, dest):
        shutil.copy(served, dest)
        return "Sun, 20 Dec 2026 10:26:05 GMT"

    monkeypatch.setattr(data, "fetch", fake_fetch)

    def serve(text=GOOD, member="t_1.csv", encoding="latin-1"):
        with zipfile.ZipFile(served, "w") as z:
            z.writestr(member, text.encode(encoding))

    serve()
    return tmp_path, serve, served


def run(root, *args):
    return data.main(list(args), root=root)


def assert_nothing_written(root):
    assert not (root / "data" / "tmp").exists()
    assert not list((root / "data").rglob("*.zip"))
    assert not (root / "data" / "manifest.json").exists()


def test_good_file_is_frozen_and_verifies(repo):
    root, _, _ = repo
    assert run(root, "download", "--confirm") == 0
    entry = json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))["demo-1"]
    assert entry["tables"]["t_1.csv"]["rows"] == 2
    assert (root / entry["path"]).exists()
    assert not (root / "data" / "tmp").exists()
    assert run(root, "verify") == 0


def test_manifest_is_lf_on_every_system(repo):
    root, _, _ = repo
    assert run(root, "download", "--confirm") == 0
    assert b"\r" not in (root / "data" / "manifest.json").read_bytes()


def test_download_without_confirm_writes_nothing(repo, capsys):
    root, _, _ = repo
    assert run(root, "download") == 1
    assert "--confirm" in capsys.readouterr().err
    assert not (root / "data").exists()


@pytest.mark.parametrize("text, encoding, message", [
    (GOOD.replace(";VALUE", ";VALOR"), "latin-1", "missing columns ['VALUE']"),
    (GOOD.replace("-3", "-3;extra"), "latin-1", "line 3: 5 fields, header has 4"),
    (GOOD.replace("10.5", "10,5"), "latin-1", "VALUE='10,5' is not a number"),
    (GOOD.replace("10.5", ""), "latin-1", "VALUE='' is not a number"),
    (GOOD.replace("ÚLTIMO;-3", "OTRO;-3"), "latin-1", "ORDER='OTRO' not in"),
    (GOOD, "utf-8", "not in ['ÚLTIMO']"),  # wrong encoding, which latin-1 alone would accept
    (GOOD.splitlines()[0] + "\r\n", "latin-1", "no data rows"),
])
def test_broken_content_stops_the_run(repo, capsys, text, encoding, message):
    root, serve, _ = repo
    serve(text, encoding=encoding)
    assert run(root, "download", "--confirm") == 1
    assert message in capsys.readouterr().err
    assert_nothing_written(root)


def test_missing_member(repo, capsys):
    root, serve, _ = repo
    serve(member="other.csv")
    assert run(root, "download", "--confirm") == 1
    assert "missing t_1.csv" in capsys.readouterr().err
    assert_nothing_written(root)


def test_html_error_page_instead_of_zip(repo, capsys):
    root, _, served = repo
    served.write_text("<html>Request Rate Threshold Exceeded</html>")
    assert run(root, "download", "--confirm") == 1
    assert "not a ZIP" in capsys.readouterr().err
    assert_nothing_written(root)


def test_repeated_keys_are_reported_and_recorded(repo, capsys):
    root, serve, _ = repo
    serve(GOOD + "A;1;ÚLTIMO;10.5\r\nB;1;ÚLTIMO;999\r\n")
    assert run(root, "download", "--confirm") == 0
    assert "FINDING repeated keys: 2 (1 identical, 1 conflicting)" in capsys.readouterr().out
    entry = json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))["demo-1"]
    assert entry["tables"]["t_1.csv"]["repeated_keys"]["entities"] == ["A", "B"]


def test_file_changed_on_disk(repo, capsys):
    root, _, _ = repo
    run(root, "download", "--confirm")
    frozen = next((root / "data" / "raw").rglob("*.zip"))
    frozen.write_bytes(frozen.read_bytes() + b"x")
    assert run(root, "verify") == 1
    assert "manifest has" in capsys.readouterr().err


def test_source_republished_after_freeze(repo, capsys):
    root, serve, _ = repo
    run(root, "download", "--confirm")
    before = (root / "data" / "manifest.json").read_text(encoding="utf-8")
    next((root / "data" / "raw").rglob("*.zip")).unlink()  # e.g. a fresh clone
    serve(GOOD.replace("10.5", "11"))
    assert run(root, "download", "--confirm") == 1
    assert "the source changed since it was frozen" in capsys.readouterr().err
    assert (root / "data" / "manifest.json").read_text(encoding="utf-8") == before


def test_sec_without_contact_fails_before_any_network(monkeypatch, capsys):
    monkeypatch.delenv("SEC_CONTACT", raising=False)
    monkeypatch.setattr(data, "open_url", lambda *a, **k: pytest.fail("network was used"))
    assert data.main(["plan", "--source", "sec"], root=REPO) == 1
    assert "SEC_CONTACT" in capsys.readouterr().err


# ---- quoted fields (ADR 0006)

HEAD = "WHO;ACCOUNT;ORDER;VALUE\n"


@pytest.fixture
def quoted_repo(repo):
    root, serve, _ = repo
    config = root / "config" / "sources.toml"
    config.write_text(CONFIG.replace('delimiter = ";"', 'delimiter = ";"\nquoted = true'), encoding="utf-8")
    return root, serve


def test_delimiter_and_quote_inside_quotes_are_text(quoted_repo, capsys):
    root, serve = quoted_repo
    serve(HEAD + '"A;x";1;ÚLTIMO;1\n"B ""y""";1;ÚLTIMO;2\nC;1;ÚLTIMO;3\n')
    assert run(root, "download", "--confirm") == 0
    assert "lines with quoted fields: 2" in capsys.readouterr().out
    entry = json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))["demo-1"]
    assert entry["tables"]["t_1.csv"]["rows"] == 3
    source = data.load_sources(root)["demo"]
    assert data.split_line('"A;x";1;ÚLTIMO;1', source) == (["A;x", "1", "ÚLTIMO", "1"], True)
    assert data.split_line('"B ""y""";1;ÚLTIMO;2', source)[0][0] == 'B "y"'


@pytest.mark.parametrize("line, message", [
    ('"A;1;ÚLTIMO;1\n', "line 2: broken quotes"),        # never closed
    ('"A"x;1;ÚLTIMO;1\n', "line 2: broken quotes"),      # text after the closing quote
    ('"A;x";1;ÚLTIMO;1;extra\n', "line 2: 5 fields, header has 4"),
])
def test_broken_quotes_still_stop_the_run(quoted_repo, capsys, line, message):
    root, serve = quoted_repo
    serve(HEAD + line)
    assert run(root, "download", "--confirm") == 1
    assert message in capsys.readouterr().err
    assert_nothing_written(root)


def test_without_quoted_a_quote_is_plain_text(repo):
    root, _, _ = repo
    source = data.load_sources(root)["demo"]
    assert data.split_line('"A;x";1', source) == (['"A', 'x"', "1"], False)
