# Tarea 01: leer las comillas de la SEC y congelar 2026q1

Preparada por Claude desde el chat. SOKA aprobó su contenido el 2026-12-23 a las 18:57.
La hace Claude Code directamente; es pequeña y no se delega a Antigravity.

## Qué está aprobado
1. C tiene prioridad sobre B en el ADR 0006.
2. Corregir el contexto del ADR 0006.
3. Cambiar el lector para respetar comillas solo en la SEC.
4. Descargar el ZIP de la SEC 2026q1 (85.259.424 bytes) a `data/raw/sec/`, registrarlo en
   `data/manifest.json` y correr `verify`.

No está aprobado: `git init`, commits, push, tocar `data/raw/cvm/`, ni cambiar algo de esta
tarea para que un paso pase. Si un paso no da lo esperado, **detente**, anótalo en el log y
no lo arregles.

Usa el Python del repo: `.\.venv\Scripts\python.exe`.

## Paso 0. Revisar el punto de partida
- El SHA-256 de los tres archivos es el de la columna "antes" (paso 2).
- `data/tmp/` no existe.
- `SEC_CONTACT` está definida. No la imprimas.

## Paso 1. ADR 0006
Reemplaza el contenido de `docs/adr/0006-lineas-malformadas-sec.md` por este:

```markdown
# ADR 0006 (D6)

## Contexto
La línea 2.451.014 de `num.txt` (SEC 2026q1) trae 11 campos y el encabezado 10. El texto
de la regla se escribió antes del diagnóstico; SOKA la aprobó cuando el primero ya se
había corrido. La prioridad de C sobre B se decidió después de ver el resultado.

## Decisión
- **A.** Si el campo extra cae en `footnote` y los 9 primeros son válidos: volver a unir
  el texto en `footnote` y reportarlo como `FINDING` con su conteo.
- **B.** Si cae en otra columna o los 9 primeros no son válidos: no adivinar; excluir ese
  informe (`adsh`) completo del banco de pruebas y registrarlo, como en D4.
- **C.** Si los campos vienen entre comillas: cambiar el lector para respetarlas.

C tiene prioridad sobre B: recupera el dato exacto sin adivinar. Si hay mezcla, cada línea
sigue su caso. El ZIP nunca se modifica.

## Estado
aprobada 2026-12-23
```

## Paso 2. Cambiar el lector
Aplica el diff del final de este archivo. Después, el SHA-256 debe ser el de la columna
"después" (finales de línea LF, UTF-8 sin BOM):

| Archivo | Antes | Después |
|---|---|---|
| `scripts/data.py` | `5a184196d85f8643fc0f5441b7a9f08896927b7cc7ebb907a1c6e8ce19b9ad3e` | `a531b0febb6f021e3f8df8206ee235212e566c4589cbc690a0ff1b5523abda56` |
| `config/sources.toml` | `3de4969b702534b65b22f7c753cebed7faae1d40555c3e1a320cc4269bbc5489` | `2137a9e8c6ecfc6f1d5cd7515a72053afecce1ec0d721c28bdc2cbf64781fbe2` |
| `tests/test_data.py` | `e382986c8fe812afff7844cbcc30f0f1cf09b9f59fc2bd7db444d59766bd493b` | `b7b4d39c301fcd3ef389c438bbe3461a131e7406a5cb21176634bf3306904212` |

## Paso 3. Probar antes de descargar
```
python -m pytest                            # 20 passed
python scripts/data.py verify --source cvm  # OK: el cambio no altera la CVM
```

## Paso 4. Descargar y congelar la SEC
```
python scripts/data.py download --source sec --confirm
```
Luego corre esta revisión desde la raíz del repo, por la entrada estándar y sin crear un
archivo. Los valores salen del diagnóstico del 2026-12-23, hecho con otro lector, y no se
cambian:

```python
import json
want = {"sub.txt": (6169, 0, None), "num.txt": (3690955, 533, (17, 1, 16, 1)),
        "tag.txt": (91794, 131, None), "pre.txt": (733134, 299, None)}
entry = json.load(open("data/manifest.json", encoding="utf-8"))["sec-fsds-2026q1"]
bad = []
def check(what, got, expected):
    print("ok  " if got == expected else "MAL ", what, got, "" if got == expected else f"esperado {expected}")
    if got != expected:
        bad.append(what)
check("sha256", entry["sha256"], "d18c01c615da8f5cd46273b0dacaeee5b1163f4089171da0f84153a5f3c362f6")
check("bytes", entry["bytes"], 85259424)
check("tablas", sorted(entry["tables"]), sorted(want))
for name, (rows, quoted, repeated) in want.items():
    t = entry["tables"][name]
    r = t.get("repeated_keys")
    check(f"{name} filas", t["rows"], rows)
    check(f"{name} lineas con comillas", t["quoted_lines"], quoted)
    check(f"{name} claves repetidas (total, identicas, en conflicto, adsh)",
          r and (r["keys"], r["identical_rows"], r["conflicting_rows"], len(r["entities"])), repeated)
check("sub.txt 10-K", entry["tables"]["sub.txt"]["counts"]["form"].get("10-K"), 4262)
if bad:
    raise SystemExit(f"FAIL  {bad}")
print("ACEPTADO")
```

Debe terminar en `ACEPTADO`. Si no, detente y deja todo como está para revisarlo. Si da
`ACEPTADO`, corre `verify` con las dos fuentes:
```
python scripts/data.py verify               # OK
```

## Paso 5. Actualizar CLAUDE.md
Solo si todo lo anterior pasó:
- **Comandos:** primero se activa el entorno con `.\.venv\Scripts\Activate.ps1`.
- **Medido en los datos de la SEC (2026-12-23), sección nueva:** SHA-256 `d18c01c6…`; 6.169
  informes, 4.262 de ellos 10-K; los archivos usan comillas alrededor de textos con
  tabulador o comillas; 1 informe con 17 claves repetidas, 16 con `value` distinto
  (`0001918712-26-000018`, se excluye por D4); 1.204 filas de `pre.txt` tienen `stmt` vacío,
  aunque el PDF de la SEC dice que nunca lo está.
- **Sin verificar:** quita lo de la SEC. Agrega: no se sabe por qué `0001918712-26-000018`
  repite claves.
- **Estado y Siguiente paso:** CVM y SEC congeladas y verificadas; pruebas en Windows en
  verde. Sigue la revisión de Claude desde el chat, los porqués de los ADR y `git init` con
  el primer commit.
- No marques la casilla de la Meta 0 hasta que SOKA confirme la revisión.

## Paso 6. Log
Crea `logs/AAAA-MM-DD-HHMM-01-lector-comillas-sec.md` con la salida literal de cada paso y
detente.

## Diff
```diff
--- a/scripts/data.py
+++ b/scripts/data.py
@@ -17,6 +17,7 @@
 import argparse
 import collections
 import contextlib
+import csv
 import datetime as dt
 import hashlib
 import io
@@ -111,13 +112,22 @@
         return hashlib.file_digest(f, "sha256").hexdigest()
 
 
+def split_line(line, source):
+    """Return (fields, was_quoted). Quotes only count in sources with quoted = true (ADR 0006)."""
+    if not (source.get("quoted") and '"' in line):
+        return line.split(source["delimiter"]), False
+    return next(csv.reader([line], delimiter=source["delimiter"], strict=True)), True
+
+
 def read_rows(archive, member, source):
-    """Yield (line number, fields). The first item is the header."""
+    """Yield (line number, fields, was_quoted). The first item is the header."""
     with archive.open(member) as raw:
         text = io.TextIOWrapper(raw, encoding=source["encoding"], newline="\n")
         try:
             for n, line in enumerate(text, 1):
-                yield n, line.rstrip("\r\n").split(source["delimiter"])
+                yield n, *split_line(line.rstrip("\r\n"), source)
+        except csv.Error as e:
+            raise DataError(f"{member} line {n}: broken quotes: {e}") from e
         except UnicodeDecodeError as e:
             raise DataError(f"{member}: not valid {source['encoding']}: {e}") from e
 
@@ -130,7 +140,7 @@
 
 
 def measure(rows, archive, member, table, source):
-    _, header = next(rows, (0, []))
+    _, header, _ = next(rows, (0, [], False))
     missing = [c for c in table["columns"] if c not in header]
     if missing:
         raise DataError(f"{member}: missing columns {missing}; found {header}")
@@ -144,8 +154,8 @@
     counters = {c: collections.Counter() for c in [*table.get("domain", {}), *table.get("count", [])]}
     counted = [(at(c), counter) for c, counter in counters.items()]
 
-    total, seen, repeated = 0, set(), set()
-    for n, row in rows:
+    total, quoted, seen, repeated = 0, 0, set(), set()
+    for n, row, was_quoted in rows:
         if len(row) != len(header):
             raise DataError(f"{member} line {n}: {len(row)} fields, header has {len(header)}")
         for c, i, can_be_empty in numeric:
@@ -159,16 +169,19 @@
         h = hash(tuple(row[i] for i in key))
         (repeated if h in seen else seen).add(h)
         total += 1
+        quoted += was_quoted
     if total == 0:
         raise DataError(f"{member}: no data rows")
 
     result = {"rows": total, "columns": len(header)}
+    if source.get("quoted"):
+        result["quoted_lines"] = quoted
     if counters:
         result["counts"] = {c: dict(v.most_common()) for c, v in counters.items()}
     if repeated:
         # Second pass with the real keys, so a hash collision cannot invent a repeat.
         groups = collections.defaultdict(list)
-        for n, row in read_rows(archive, member, source):
+        for n, row, _ in read_rows(archive, member, source):
             k = tuple(row[i] for i in key)
             if n > 1 and hash(k) in repeated:
                 groups[k].append(row)
@@ -206,6 +219,8 @@
 def report(tables):
     for member, t in tables.items():
         print(f"  ok   {member:<42} {t['rows']:>10,} rows  {t['columns']:>2} cols")
+        if t.get("quoted_lines"):
+            print(f"         lines with quoted fields: {t['quoted_lines']:,}")
         for column, values in t.get("counts", {}).items():
             top = ", ".join(f"{v or '(empty)'}={n:,}" for v, n in list(values.items())[:5])
             more = f" (+{len(values) - 5} more, see manifest)" if len(values) > 5 else ""
--- a/config/sources.toml
+++ b/config/sources.toml
@@ -62,6 +62,9 @@
 [sources.sec]
 encoding = "utf-8"
 delimiter = "\t"
+# The PDF does not mention quotes, but the files use them around text that contains
+# a tab or a quote (ADR 0006, measured on 2026q1).
+quoted = true
 requires_contact = true
 
 [[sources.sec.files]]
--- a/tests/test_data.py
+++ b/tests/test_data.py
@@ -145,3 +145,47 @@
     monkeypatch.setattr(data, "open_url", lambda *a, **k: pytest.fail("network was used"))
     assert data.main(["plan", "--source", "sec"], root=REPO) == 1
     assert "SEC_CONTACT" in capsys.readouterr().err
+
+
+# ---- quoted fields (ADR 0006)
+
+HEAD = "WHO;ACCOUNT;ORDER;VALUE\n"
+
+
+@pytest.fixture
+def quoted_repo(repo):
+    root, serve, _ = repo
+    config = root / "config" / "sources.toml"
+    config.write_text(CONFIG.replace('delimiter = ";"', 'delimiter = ";"\nquoted = true'), encoding="utf-8")
+    return root, serve
+
+
+def test_delimiter_and_quote_inside_quotes_are_text(quoted_repo, capsys):
+    root, serve = quoted_repo
+    serve(HEAD + '"A;x";1;ÚLTIMO;1\n"B ""y""";1;ÚLTIMO;2\nC;1;ÚLTIMO;3\n')
+    assert run(root, "download", "--confirm") == 0
+    assert "lines with quoted fields: 2" in capsys.readouterr().out
+    entry = json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))["demo-1"]
+    assert entry["tables"]["t_1.csv"]["rows"] == 3
+    source = data.load_sources(root)["demo"]
+    assert data.split_line('"A;x";1;ÚLTIMO;1', source) == (["A;x", "1", "ÚLTIMO", "1"], True)
+    assert data.split_line('"B ""y""";1;ÚLTIMO;2', source)[0][0] == 'B "y"'
+
+
+@pytest.mark.parametrize("line, message", [
+    ('"A;1;ÚLTIMO;1\n', "line 2: broken quotes"),        # never closed
+    ('"A"x;1;ÚLTIMO;1\n', "line 2: broken quotes"),      # text after the closing quote
+    ('"A;x";1;ÚLTIMO;1;extra\n', "line 2: 5 fields, header has 4"),
+])
+def test_broken_quotes_still_stop_the_run(quoted_repo, capsys, line, message):
+    root, serve = quoted_repo
+    serve(HEAD + line)
+    assert run(root, "download", "--confirm") == 1
+    assert message in capsys.readouterr().err
+    assert_nothing_written(root)
+
+
+def test_without_quoted_a_quote_is_plain_text(repo):
+    root, _, _ = repo
+    source = data.load_sources(root)["demo"]
+    assert data.split_line('"A;x";1', source) == (['"A', 'x"', "1"], False)
```
