# Tarea 14: cerrar las herramientas y seguir con la línea base y el agente

Preparada por Claude desde el chat el 2026-12-24, después de revisar el turno de la tarea 09.

**Qué aprueba SOKA al pedirte esta tarea:** las tres pruebas nuevas, la corrección del ADR 0012 (L2 y
L3), la opción `--no-glossary`, repetir el ensayo de la etapa B y hacer las etapas C y D.
**No aprueba:** unir algo a `main`, hacer push, correr el examen, ni elegir modelo, presupuesto o llave.

Rigen los límites de la tarea 09, sección "Límites", con el tiempo contado desde el inicio de esta: no
empieces una etapa nueva si pasaron 3 horas o si `-SoloCuota` muestra menos de 50 % en Gemini. Como en
la 09, no te detengas a esperar revisión entre etapas.

## 1. Preparación
1. Estás en `herramientas`, en `8fd0a5b`. `main` está en `87a02c0`. No hay remoto. `git status --short`
   solo muestra esta tarea. Si algo no coincide, detente.
2. Aplica el diff del final con `patch -p1 --binary` o `git apply`. Comprueba los SHA-256:

| Archivo | Antes | Después |
|---|---|---|
| `CLAUDE.md` | `1abce7ce2358c7cb6476cc3b1bdceb26c14ae16875010ec13b29e275810dd58e` | `4284aa1e86169a55c722d44160d43099e7282fe1b0b816c7bbbbd4df3c9c3e39` |
| `docs/adr/0012-linea-base.md` | `79bdf207400e3125bf7475968bbb4796d26506a4058d1bdd1355be0ef0e6b93f` | `82f4b4aec3731b2e37e82942c2fb15185612482e742b9716d05933a5c40e4456` |
| `docs/tareas/12-linea-base.md` | `f32e45a1f82674da914032441974cc8446e5d395709eaae0eaddacd457fdcef9` | `529514d6d07f128dbecaf59ba96a6af1fad461aaa430c0c63e953f4271549432` |
| `tests/test_store.py` | `175c4d5c208e1ffb682d76b01019e1d3196def7531e226a5978bbc6f64dee6eb` | `70c9c8e8996b14ab993bdd9b38d7991e509fefcae837a552f533b97a69387b13` |
| `tests/test_tools.py` | `9dc1b37b0ed770222b2496c416e1aef2350b37ac2cd197f0132ddd39cb9977bb` | `4fad53915e1e2aa5e2019ed1cc45587c6e90cabbc30938ebd62e40ed7af9329a` |

3. `scripts/store.py` y `scripts/tools.py` no cambian: el código estaba bien, faltaban pruebas.

## 2. Las tres pruebas
`python -m pytest` completo: **316 pasan**, las 312 de antes, dos pruebas nuevas y dos casos nuevos de
`calculate`. Después, esto por la entrada estándar. Debe terminar en `ACEPTADO`:

```python
# Cada prueba nueva tiene que fallar con su error, y todas pasar sin error.
import shutil, subprocess, sys
from pathlib import Path
work = Path("build/mut14")
if work.exists():
    raise SystemExit("FAIL  build/mut14 ya existe")
FIXED = '"utf-8" if source.get("quoted") else "latin-1"'
CASES = {
    "sin error": (None, None, None, None),
    "decimal leido como float": ("tools.py", "raw = str(node.value) if segment is None else segment.strip()", "raw = str(node.value)", "test_calculate_valid_expressions"),
    "temporal fuera de build/": ("store.py", 'tempfile.mkdtemp(prefix="store_tmp_", dir=build_dir)', 'tempfile.mkdtemp(prefix="store_tmp_")', "test_temp_dir_is_created_inside_build"),
    "codificacion fija": ("store.py", 'encoding = _sql_str(source["encoding"])', f"encoding = _sql_str({FIXED})", "test_encoding_of_each_source_comes_from_sources_toml"),
}
bad = []
try:
    for name, (file, old, new, test) in CASES.items():
        if work.exists():
            shutil.rmtree(work)
        for folder in ("scripts", "tests"):
            shutil.copytree(folder, work / folder, ignore=shutil.ignore_patterns("__pycache__"))
        if file:
            path = work / "scripts" / file
            code = path.read_text(encoding="utf-8")
            assert code.count(old) == 1, (name, code.count(old))
            path.write_text(code.replace(old, new), encoding="utf-8", newline="\n")
        p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", ".", "tests/test_store.py", "tests/test_tools.py"], cwd=work, capture_output=True, text=True, encoding="utf-8")
        failed = {line.split("::")[1].split("[")[0].split(" ")[0] for line in p.stdout.splitlines() if line.startswith("FAILED")}
        lines = p.stdout.strip().splitlines() or [p.stderr.strip()[-300:]]
        ok = p.returncode == 0 if test is None else failed == {test}
        print("ok  " if ok else "MAL ", name, "|", lines[-1], "|", sorted(failed))
        if not ok:
            bad.append(name)
finally:
    if work.exists():
        shutil.rmtree(work)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

## 3. Commit
`git add` de los 5 archivos y esta tarea, y esta revisión por la entrada estándar. Debe decir
`6 archivos preparados` y `ACEPTADO`:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md
docs/adr/0012-linea-base.md
docs/tareas/12-linea-base.md
docs/tareas/14-cerrar-b-y-seguir.md
tests/test_store.py
tests/test_tools.py
""".split())
staged = set(git("diff", "--cached", "--name-only", "-z").decode().split("\0")) - {""}
bad = []
if staged != want:
    bad.append(f"sobran {sorted(staged - want)}, faltan {sorted(want - staged)}")
if not os.environ.get("SEC_CONTACT", "").strip():
    print("aviso: SEC_CONTACT no está definida; ese correo no se comparó, solo la forma de correo")
private = [v.lower() for v in (os.environ.get("SEC_CONTACT", "").strip(),
           subprocess.run(["git", "config", "user.email"], capture_output=True, text=True).stdout.strip()) if v]
allowed = {"example.com", "pytest.fixture", "pytest.mark", "users.noreply"}
for name in sorted(staged):
    text = git("show", f":{name}").decode("utf-8")
    if "\r" in text:
        bad.append(f"{name}: tiene CRLF")
    if any(p in text.lower() for p in private):
        bad.append(f"{name}: contiene un correo privado")
    if set(re.findall(r"@([A-Za-z0-9-]+\.[A-Za-z]+)", text)) - allowed:
        bad.append(f"{name}: contiene algo con forma de correo")
    if re.search(r"ghp_\w{10}|github_pat_\w{10}|\bsk-\w{10}|\bhf_\w{10}|AKIA\w{10}|PRIVATE[ ]KEY-", text):
        bad.append(f"{name}: contiene algo con forma de llave")
print(len(staged), "archivos preparados")
if bad:
    raise SystemExit("FAIL  " + "; ".join(bad))
print("ACEPTADO")
```

Mensaje: `Close the test gaps in the store and tools, and correct ADR 0012`. Si `git config user.email` no
es `noreply` de GitHub, detente.

## 4. Repetir el ensayo de la etapa B
1. Repite la revisión de la etapa B de la tarea 09: `ACEPTADO`.
2. Un subagente que no escribió el código ni las pruebas elige **12 errores nuevos** desde la tarea 11 y
   el ADR 0011, antes de abrir los archivos de pruebas. Ninguno puede repetir los de los logs de las
   11:34 y 12:02 de hoy, ni los tres de arriba: pásale solo esa lista, sin decirle cuáles se notaron.
3. Un cambio que no altera ningún resultado no cuenta. Se reemplaza, y el log dice cuál fue y por qué.
4. **Mínimo: 11 de 12**, el mismo de antes. Si se cumple, la etapa B queda aprobada. Si no, escribe el log
   con los que se escaparon y **detente**: no agregues pruebas ni repitas el ensayo.

## 5. Etapas C y D
Como dice la tarea 09 en "Qué hacer en cada etapa", con sus ramas (`linea-base` y `agente`), sus archivos
permitidos, su ronda única de corrección y su log por etapa. Cambia esto:
- C sale de `herramientas`. D sale de `linea-base` si C se aprueba, y si no, de `herramientas`.
- La tarea 12 ya trae `--no-glossary`. Anota el resultado de `dev` de las tres: `floor`, `lexical` y
  `lexical` sin glosario.
- Para C, usa esta revisión en vez de la de la tarea 09:

```python
# Revision de la linea base, solo con las 40 de ajuste.
import ast, json, re, shutil, subprocess, sys
from pathlib import Path
work, bad = Path("build/acc_base"), []
if work.exists():
    raise SystemExit("FAIL  build/acc_base ya existe")
work.mkdir(parents=True)
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
def literals(path):
    """Textos e importaciones del codigo, sin comentarios ni docstrings."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    texts = [repr(n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names] + [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    return "\n".join(texts + names)
def run(*args):
    p = subprocess.run([sys.executable, "-X", "utf8", *args], capture_output=True, text=True, encoding="utf-8")
    if p.returncode:
        print(p.stdout[-800:], p.stderr[-800:])
    return p.returncode
try:
    for system, extra in (("floor", ()), ("lexical", ()), ("lexical-no-glossary", ("--no-glossary",))):
        files = [work / f"{system}{i}.jsonl" for i in (1, 2)]
        codes = [run("scripts/baseline.py", "--system", system.split("-")[0], *extra, "--split", "dev", "--store", "build/store.duckdb", "--out", str(f)) for f in files]
        need(codes == [0, 0] and files[0].read_bytes() == files[1].read_bytes(), f"{system}: dos corridas iguales")
        need(run("scripts/grade.py", "score", "--split", "dev", "--responses", str(files[0]), "--out", str(work / system), "--name", system) == 0, f"{system}: se califica")
        s = json.loads((work / system / "summary.json").read_text(encoding="utf-8"))
        need(s["outcomes"]["bad_format"] == 0 and s["outcomes"]["missing"] == 0, f"{system}: formato completo")
        print("     ", system, s["hits"], "de", s["total"], s["ci95"], json.dumps(s["outcomes"]), json.dumps(s["by_type"]))
        if system == "floor":
            need(s["hits"] == 10, "floor: 10 de 40")
    need(run("scripts/baseline.py", "--system", "floor", "--no-glossary", "--split", "dev", "--store", "build/store.duckdb", "--out", str(work / "y.jsonl")) != 0 and not (work / "y.jsonl").exists(), "floor con --no-glossary: se niega")
    need(run("scripts/baseline.py", "--system", "floor", "--split", "exam", "--store", "build/store.duckdb", "--out", str(work / "x.jsonl")) != 0 and not (work / "x.jsonl").exists(), "examen sin confirmar: se niega")
    code = literals("scripts/baseline.py")
    found = re.findall(r"(?m)answers\.jsonl|v1/inputs|build_benchmark|calc_sql|^calc$|AssetsCurrent|LiabilitiesCurrent|StockholdersEquity|NetIncomeLoss|NetCashProvided|CashAndCashEquivalentsAt|[\"'](?:1\.01|1\.01\.01|2\.01|2\.03|3\.01|3\.11|6\.01)[\"']|\d{2}\.\d{3}\.\d{3}/", code)
    need(not found, f"sin tablas de cuentas ni archivos prohibidos {sorted(set(found))}")
finally:
    shutil.rmtree(work)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

- Para D, la revisión de la tarea 09 sigue igual.

## 6. Cierre
Igual que el cierre de la tarea 09, con `main` en `87a02c0` y el log
`logs/AAAA-MM-DD-HHMM-14-cerrar-b-y-seguir.md`. Incluye la cuota antes y después, y las preguntas de
Antigravity. Después, detente.

## Diff
```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -86,10 +86,9 @@
 - [ ] 4. Evaluación del agente contra la línea base.
 - [ ] 5. Publicación (README, resultados, demo).
 
-## Estado (2026-12-23)
+## Estado (2026-12-24)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
-- Pruebas en Windows (Python 3.14.7): 64 de 64 en verde.
 - Repo git local en `main`, sin remoto.
 - Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
   [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
@@ -98,6 +97,10 @@
   un cambio crea `v2`. `tests/test_benchmark_v1.py` fija los SHA-256 y lo reconstruye.
 - La respuesta exacta tiene dos cálculos independientes, `scripts/calc.py` (Antigravity) y
   `scripts/calc_sql.py` (Claude Code). Coinciden en 4.620 empresas y 49.417 valores.
+- **Calificador** en `main`: `scripts/grade.py` ([ADR 0010](docs/adr/0010-calificador.md)).
+- Almacén y herramientas en la rama `herramientas`: `scripts/store.py` y `scripts/tools.py`
+  ([ADR 0011](docs/adr/0011-datos-y-herramientas.md)). El almacén se reconstruye en `build/`.
+- El examen no se ha corrido. Cada corrida queda en `results/exam_runs.jsonl`.
 - El agente y la línea base solo pueden ver `questions.jsonl`. Nada que corra un agente debe
   tener acceso al resto de `benchmark/`.
 - DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
@@ -106,6 +109,6 @@
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Meta 1. Falta el calificador: el programa que aplica el criterio de acierto (E5) a las respuestas
-de un agente. Claude trae desde el chat sus reglas para que SOKA las apruebe. Va antes de correr
-la línea base o cualquier agente, porque el criterio también se pre-registra (E6).
+Tarea 14: cerrar las herramientas, y después la línea base (tarea 12) y el ciclo del agente con un
+modelo simulado (tarea 13). Falta que SOKA decida el proveedor, el modelo, el presupuesto y dónde vive
+la llave. El examen no se corre antes de eso.
--- a/docs/adr/0012-linea-base.md
+++ b/docs/adr/0012-linea-base.md
@@ -2,17 +2,18 @@
 
 ## Contexto
 La línea base dice cuánto se logra sin IA. Hay un problema de diseño: las preguntas salen de
-plantillas, así que un programa escrito para esas plantillas acertaría casi todo. Sería el mismo
-programa que generó las respuestas, y no diría nada sobre automatizar una tarea nueva.
+plantillas, así que un programa escrito para esas plantillas se parecería al que generó las
+respuestas, y no diría nada sobre automatizar una tarea nueva.
 
 ## Decisión
 - **L1. Dos referencias.** `floor`, que siempre dice "no se puede", y `lexical`, una búsqueda por
   palabras.
 - **L2. `lexical` es genérica.** Busca la cuenta cuyo nombre se parece más a las palabras de la
   pregunta, con un glosario de palabras sueltas inglés-portugués. No tiene una lista de qué etiqueta
-  o código corresponde a cada pregunta.
-- **L3. Se dice en el README** que un programa a la medida de las plantillas llegaría cerca de
-  100 %. Lo que se compara es resolverlas **sin** codificar cada cuenta a mano.
+  o código corresponde a cada pregunta. Se mide con y sin glosario, porque quien lo escribe ya conoce
+  las preguntas de ajuste.
+- **L3. Se dice en el README** que las preguntas salen de plantillas y que no se midió un programa
+  hecho a su medida. Lo que se compara es resolverlas **sin** codificar cada cuenta a mano.
 - **L4.** Se ajusta solo con las 40 de ajuste. No tiene meta de puntaje: se reporta lo que salga.
 
 ## Alternativa
@@ -24,4 +25,5 @@
   automatización genérica.
 
 ## Estado
-aprobada 2026-12-24
+aprobada 2026-12-24. L2 y L3 se corrigieron ese mismo día, antes de construir la línea base: L3 decía
+que un programa a la medida "llegaría cerca de 100 %", y ese número nunca se midió.
--- a/docs/tareas/12-linea-base.md
+++ b/docs/tareas/12-linea-base.md
@@ -22,11 +22,13 @@
 ```
 scripts/baseline.py --system floor --split dev --store build/store.duckdb --out build/baseline/floor-dev.jsonl
 scripts/baseline.py --system lexical --split dev --store build/store.duckdb --out build/baseline/lexical-dev.jsonl
+scripts/baseline.py --system lexical --no-glossary --split dev --store build/store.duckdb --out build/baseline/lexical-no-glossary-dev.jsonl
 ```
 - Lee solo `benchmark/v1/<split>/questions.jsonl`. **No abre `answers.jsonl` ni `inputs/`.**
 - Escribe el JSONL que recibe `grade.py`: `id` y `response`, con el JSON del ADR 0008 (F5) como texto.
 - Con `--split exam` y sin `--confirm-exam` se niega. **No lo corras con el examen.**
 - Dos corridas dan los mismos bytes. Si `--out` existe, se detiene.
+- `--no-glossary` apaga el glosario y nada más: mismos pesos, mismo umbral. Con `floor`, se niega.
 
 ## `floor`
 Siempre `no_answer`, sin consultar nada.
@@ -56,17 +58,19 @@
 ## Ajuste
 Puedes calificar con `grade.py` sobre `dev` todas las veces que quieras y ajustar pesos, glosario y
 umbral. **No hay meta de puntaje.** Un resultado bajo es un resultado válido: no fuerces la solución.
-En el resumen, di cuántas veces ajustaste, el resultado final de `dev` por tipo y fuente, y qué clase
-de preguntas no puede resolver y por qué.
+Ajusta solo la versión con glosario; la otra se mide una vez, al final, con lo que haya quedado.
+En el resumen, di cuántas veces ajustaste, el resultado final de `dev` por tipo y fuente **con y sin
+glosario**, y qué clase de preguntas no puede resolver y por qué.
 
 ## Criterios de éxito
 1. `floor` acierta exactamente 10 de 40 en `dev`.
-2. `lexical` no tiene ninguna respuesta con mal formato ni faltante.
+2. `lexical`, con y sin glosario, no tiene ninguna respuesta con mal formato ni faltante.
 3. Dos corridas de cada una dan los mismos bytes.
 
 ## Pruebas
 Con herramientas simuladas y datos inventados: cada paso por separado, la escala, el umbral, el caso
-sin fila, una comparación, un cociente y que no se abre `answers.jsonl`.
+sin fila, una comparación, un cociente, que `--no-glossary` no usa el glosario y que no se abre
+`answers.jsonl`.
 
 ## Calidad de las pruebas
 La vez anterior, 9 de 10 errores puestos a propósito pasaron sin que las pruebas los notaran. Esta vez
--- a/tests/test_store.py
+++ b/tests/test_store.py
@@ -4,6 +4,7 @@
 import hashlib
 import json
 import sys
+import tempfile
 import zipfile
 from pathlib import Path
 
@@ -533,6 +534,23 @@
     assert list((root / "build").iterdir()) == []
 
 
+def test_temp_dir_is_created_inside_build(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    root = build_synthetic_repo(tmp_path)
+    parents: list[Path] = []
+    real_mkdtemp = tempfile.mkdtemp
+
+    def recording_mkdtemp(*args: object, **kwargs: object) -> str:
+        created = real_mkdtemp(*args, **kwargs)
+        parents.append(Path(created).resolve().parent)
+        return created
+
+    monkeypatch.setattr(tempfile, "mkdtemp", recording_mkdtemp)
+    assert store.main(["--out", str(root / "build" / "store.duckdb")], root=root) == 0
+    assert parents == [(root / "build").resolve()]
+
+
 def test_broken_sec_quotes_stop_and_clean_temp_files(
     tmp_path: Path, capsys: pytest.CaptureFixture[str]
 ) -> None:
@@ -580,6 +598,36 @@
         assert con.execute("SELECT count(*) FROM sec_sub").fetchone()[0] == 2
 
 
+def test_encoding_of_each_source_comes_from_sources_toml(tmp_path: Path) -> None:
+    # Swapped on purpose: the real config has CVM in latin-1 and SEC in utf-8.
+    swapped = (
+        MINIMAL_SOURCES_TOML
+        .replace('encoding = "latin-1"', 'encoding = "CVM"')
+        .replace('encoding = "utf-8"', 'encoding = "latin-1"')
+        .replace('encoding = "CVM"', 'encoding = "utf-8"')
+    )
+    assert swapped != MINIMAL_SOURCES_TOML
+    sub_lines = [
+        "\t".join(SEC_SUB_HEADER),
+        "0001-26-000001\t123\tCAFÉ CORP\t1000\t10-K\t20251231\t2025\tFY\t20260226\t2026-02-26\t0\t1\t1",
+    ]
+    root = build_synthetic_repo(
+        tmp_path,
+        sources_toml=swapped,
+        sec_sub_lines=sub_lines,
+        encoding_cvm="utf-8",
+        encoding_sec="latin-1",
+    )
+    out = root / "build" / "store.duckdb"
+
+    assert store.main(["--out", str(out)], root=root) == 0
+    with duckdb.connect(str(out), read_only=True) as con:
+        assert con.execute("SELECT DISTINCT DENOM_CIA FROM cvm_line").fetchall() == [
+            (' EMPRESA "AÇÚCAR" S.A. ',)
+        ]
+        assert con.execute("SELECT name FROM sec_sub").fetchall() == [("CAFÉ CORP",)]
+
+
 def test_missing_required_column_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
     bad_sub = [
         "\t".join(c for c in SEC_SUB_HEADER if c != "cik"),
--- a/tests/test_tools.py
+++ b/tests/test_tools.py
@@ -873,6 +873,8 @@
         ("-0.0", "0"),
         ("(1000000000000000000000000000000 + 1) - 1000000000000000000000000000000", "1"),
         ("123456789012345678901234567890 + 0.123456789012", "123456789012345678901234567890.123456789012"),
+        ("12345678901234567.5", "12345678901234567.5"),
+        ("123456789012345678.25 * 2", "246913578024691356.5"),
         ("0", "0"),
     ],
 )
```

FIN DE LA TAREA
