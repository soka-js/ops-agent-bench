"""Download, verify and freeze the raw datasets.

    python scripts/data.py plan                 # asks the servers, writes nothing
    python scripts/data.py download --confirm   # downloads, verifies, then freezes
    python scripts/data.py verify               # re-checks what is on disk

Add --source cvm (or sec) to work on one source only.

Rules
- A file reaches data/raw/ only after passing every check. Any failure stops the
  run with exit code 1 and leaves nothing behind.
- Raw ZIPs are never edited, extracted or overwritten. data/manifest.json records
  the SHA-256 of each one.
- Oddities that are in the source itself (repeated keys) do not stop the run:
  they are printed as FINDING and recorded in the manifest.
"""
import argparse
import collections
import contextlib
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("FAIL  Python 3.11+ is required (tomllib). You have " + sys.version.split()[0])
import tomllib

ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"-?\d+(\.\d+)?")
CHUNK = 1 << 20


class DataError(Exception):
    """Anything that must stop the run."""


# ------------------------------------------------------------------ inputs

def load_sources(root, only=None):
    with open(root / "config" / "sources.toml", "rb") as f:
        sources = tomllib.load(f)["sources"]
    if only:
        if only not in sources:
            raise DataError(f"unknown source {only!r}; configured: {', '.join(sources)}")
        sources = {only: sources[only]}
    return sources


def load_manifest(root):
    path = root / "data" / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_manifest(root, manifest):
    tmp = root / "data" / "tmp" / "manifest.json"
    # newline: without it, Python writes CRLF on Windows.
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8", newline="\n")
    os.replace(tmp, root / "data" / "manifest.json")


# ------------------------------------------------------------------ network

def headers_for(name, source):
    if not source["requires_contact"]:
        return {"User-Agent": "ops-agent-bench"}
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", contact):
        raise DataError(
            f"{name} requires a contact email in the User-Agent. Set the SEC_CONTACT "
            'environment variable (PowerShell: $env:SEC_CONTACT = "you@example.com")')
    return {"User-Agent": f"ops-agent-bench {contact}"}


def open_url(url, headers, method="GET"):
    try:
        return urllib.request.urlopen(
            urllib.request.Request(url, headers=headers, method=method), timeout=60)
    except urllib.error.HTTPError as e:
        raise DataError(f"HTTP {e.code} from {url}") from e
    except OSError as e:
        raise DataError(f"could not reach {url}: {e}") from e


def fetch(url, headers, dest):
    """Stream url to dest. Returns the Last-Modified header."""
    with open_url(url, headers) as r, open(dest, "wb") as f:
        expected = r.headers.get("Content-Length")
        modified = r.headers.get("Last-Modified")
        try:
            shutil.copyfileobj(r, f, CHUNK)
        except OSError as e:
            raise DataError(f"download cut off for {url}: {e}") from e
    size = dest.stat().st_size
    if expected is not None and size != int(expected):
        raise DataError(f"{url}: server announced {expected} bytes, received {size}")
    return modified


# ------------------------------------------------------------------ checks

def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def split_line(line, source):
    """Return (fields, was_quoted). Quotes only count in sources with quoted = true (ADR 0006)."""
    if not (source.get("quoted") and '"' in line):
        return line.split(source["delimiter"]), False
    return next(csv.reader([line], delimiter=source["delimiter"], strict=True)), True


def read_rows(archive, member, source):
    """Yield (line number, fields, was_quoted). The first item is the header."""
    with archive.open(member) as raw:
        text = io.TextIOWrapper(raw, encoding=source["encoding"], newline="\n")
        try:
            for n, line in enumerate(text, 1):
                yield n, *split_line(line.rstrip("\r\n"), source)
        except csv.Error as e:
            raise DataError(f"{member} line {n}: broken quotes: {e}") from e
        except UnicodeDecodeError as e:
            raise DataError(f"{member}: not valid {source['encoding']}: {e}") from e


def check_table(archive, member, table, source):
    """Check one table. Returns its measurements; raises DataError if it is broken."""
    # closing(): Windows cannot delete data/tmp while a member is still open.
    with contextlib.closing(read_rows(archive, member, source)) as rows:
        return measure(rows, archive, member, table, source)


def measure(rows, archive, member, table, source):
    _, header, _ = next(rows, (0, [], False))
    missing = [c for c in table["columns"] if c not in header]
    if missing:
        raise DataError(f"{member}: missing columns {missing}; found {header}")

    at = header.index
    key = [at(c) for c in table["key"]]
    entity = [at(c) for c in table["entity"]]
    nullable = set(table.get("nullable", []))
    numeric = [(c, at(c), c in nullable) for c in table.get("numeric", [])]
    domain = [(c, at(c), set(v)) for c, v in table.get("domain", {}).items()]
    counters = {c: collections.Counter() for c in [*table.get("domain", {}), *table.get("count", [])]}
    counted = [(at(c), counter) for c, counter in counters.items()]

    total, quoted, seen, repeated = 0, 0, set(), set()
    for n, row, was_quoted in rows:
        if len(row) != len(header):
            raise DataError(f"{member} line {n}: {len(row)} fields, header has {len(header)}")
        for c, i, can_be_empty in numeric:
            if not NUMBER.fullmatch(row[i]) and not (can_be_empty and row[i] == ""):
                raise DataError(f"{member} line {n}: {c}={row[i]!r} is not a number")
        for c, i, allowed in domain:
            if row[i] not in allowed:
                raise DataError(f"{member} line {n}: {c}={row[i]!r} not in {sorted(allowed)}")
        for i, counter in counted:
            counter[row[i]] += 1
        h = hash(tuple(row[i] for i in key))
        (repeated if h in seen else seen).add(h)
        total += 1
        quoted += was_quoted
    if total == 0:
        raise DataError(f"{member}: no data rows")

    result = {"rows": total, "columns": len(header)}
    if source.get("quoted"):
        result["quoted_lines"] = quoted
    if counters:
        result["counts"] = {c: dict(v.most_common()) for c, v in counters.items()}
    if repeated:
        # Second pass with the real keys, so a hash collision cannot invent a repeat.
        groups = collections.defaultdict(list)
        for n, row, _ in read_rows(archive, member, source):
            k = tuple(row[i] for i in key)
            if n > 1 and hash(k) in repeated:
                groups[k].append(row)
        groups = {k: v for k, v in groups.items() if len(v) > 1}
        if groups:
            identical = sum(all(r == v[0] for r in v) for v in groups.values())
            result["repeated_keys"] = {
                "keys": len(groups),
                "identical_rows": identical,
                "conflicting_rows": len(groups) - identical,
                "extra_rows": sum(len(v) - 1 for v in groups.values()),
                "entities": sorted({" | ".join(v[0][i] for i in entity) for v in groups.values()}),
            }
    return result


def check_zip(path, period, source):
    if not zipfile.is_zipfile(path):
        with open(path, "rb") as f:
            raise DataError(f"not a ZIP; it starts with {f.read(60)!r}")
    with zipfile.ZipFile(path) as archive:
        broken = archive.testzip()
        if broken:
            raise DataError(f"corrupt member (CRC): {broken}")
        present = archive.namelist()
        result = {}
        for table in source["tables"]:
            for member in (m.format(period=period) for m in table["members"]):
                if member not in present:
                    raise DataError(f"missing {member}; the ZIP has {present}")
                result[member] = check_table(archive, member, table, source)
    return result


def report(tables):
    for member, t in tables.items():
        print(f"  ok   {member:<42} {t['rows']:>10,} rows  {t['columns']:>2} cols")
        if t.get("quoted_lines"):
            print(f"         lines with quoted fields: {t['quoted_lines']:,}")
        for column, values in t.get("counts", {}).items():
            top = ", ".join(f"{v or '(empty)'}={n:,}" for v, n in list(values.items())[:5])
            more = f" (+{len(values) - 5} more, see manifest)" if len(values) > 5 else ""
            print(f"         {column}: {top}{more}")
        if r := t.get("repeated_keys"):
            print(f"  FINDING repeated keys: {r['keys']:,} "
                  f"({r['identical_rows']:,} identical, {r['conflicting_rows']:,} conflicting), "
                  f"{r['extra_rows']:,} extra rows, {len(r['entities'])} entities")


# ------------------------------------------------------------------ commands

def each_file(sources):
    for name, source in sources.items():
        for file in source["files"]:
            yield name, source, file


def raw_path(root, name, file, digest):
    stem = file["url"].rsplit("/", 1)[1].removesuffix(".zip")
    return root / "data" / "raw" / name / f"{stem}.{digest[:8]}.zip"


def cmd_plan(root, sources):
    manifest = load_manifest(root)
    headers = {n: headers_for(n, s) for n, s in sources.items()}
    for name, _, file in each_file(sources):
        with open_url(file["url"], headers[name], "HEAD") as r:
            size, modified = r.headers.get("Content-Length"), r.headers.get("Last-Modified")
        state = "already frozen" if file["id"] in manifest else "new"
        print(f"\n{file['id']}  [{state}]")
        print(f"  from {file['url']}")
        print(f"  to   data/raw/{name}/")
        print(f"  size {int(size):,} bytes" if size else "  size not reported by the server")
        print(f"  last modified {modified or 'not reported by the server'}")
    print("\nNothing was written. To download: python scripts/data.py download --confirm")


def cmd_download(root, sources):
    headers = {n: headers_for(n, s) for n, s in sources.items()}
    manifest = load_manifest(root)
    tmp = root / "data" / "tmp"
    if tmp.exists():
        raise DataError(f"{tmp} already exists: another run is active or was killed. "
                        "Check it and delete it before retrying")
    tmp.mkdir(parents=True)
    try:
        for name, source, file in each_file(sources):
            print(f"\n{file['id']}")
            frozen = manifest.get(file["id"])
            if frozen and (root / frozen["path"]).exists():
                print("  already frozen, not downloaded again (use verify to re-check it)")
                continue
            part = tmp / f"{file['id']}.part"
            modified = fetch(file["url"], headers[name], part)
            digest = sha256(part)
            print(f"  got  {part.stat().st_size:,} bytes  sha256 {digest}")
            if frozen and frozen["sha256"] != digest:
                raise DataError(f"{file['id']}: the source changed since it was frozen "
                                f"(manifest has sha256 {frozen['sha256']})")
            tables = check_zip(part, file["period"], source)
            report(tables)
            dest = raw_path(root, name, file, digest)
            if dest.exists():
                raise DataError(f"{dest} exists but is not in the manifest")
            dest.parent.mkdir(parents=True, exist_ok=True)
            size = part.stat().st_size
            os.replace(part, dest)
            if not frozen:
                manifest[file["id"]] = {
                    "url": file["url"],
                    "path": dest.relative_to(root).as_posix(),
                    "bytes": size,
                    "sha256": digest,
                    "last_modified": modified,
                    "downloaded_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                    "tables": tables,
                }
                save_manifest(root, manifest)
            print(f"  frozen as {dest.relative_to(root).as_posix()}")
    finally:
        shutil.rmtree(tmp)


def cmd_verify(root, sources):
    manifest = load_manifest(root)
    for name, source, file in each_file(sources):
        print(f"\n{file['id']}")
        frozen = manifest.get(file["id"])
        if not frozen:
            raise DataError(f"{file['id']} is configured but not in the manifest")
        path = root / frozen["path"]
        if not path.exists():
            raise DataError(f"{frozen['path']} is in the manifest but not on disk")
        digest = sha256(path)
        if digest != frozen["sha256"]:
            raise DataError(f"{frozen['path']}: sha256 {digest}, manifest has {frozen['sha256']}")
        tables = check_zip(path, file["period"], source)
        if tables != frozen["tables"]:
            raise DataError(f"{file['id']}: measurements differ from the manifest "
                            "(did config/sources.toml or the checks change?)")
        report(tables)
        print("  sha256 and measurements match the manifest")


def main(argv=None, root=ROOT):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "download", "verify"])
    parser.add_argument("--source", help="work on one source only")
    parser.add_argument("--confirm", action="store_true", help="required by download")
    args = parser.parse_args(argv)
    try:
        sources = load_sources(root, args.source)
        if args.command == "download" and not args.confirm:
            raise DataError("download writes to disk: review `plan` first, then add --confirm")
        {"plan": cmd_plan, "download": cmd_download, "verify": cmd_verify}[args.command](root, sources)
    except DataError as e:
        print(f"\nFAIL  {e}", file=sys.stderr)
        return 1
    print("\nOK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
