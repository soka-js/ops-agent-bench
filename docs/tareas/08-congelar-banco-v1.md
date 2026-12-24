# Tarea 08: congelar el banco v1 y unirlo a `main`

Preparada por Claude desde el chat el 2026-12-23, después de revisar la tarea 07. SOKA aprueba su
contenido al pedir "haz la tarea pendiente". La hace Claude Code; no se delega a Antigravity.

## Qué se aprueba
1. **Reforzar las pruebas antes de unir**, como recomendó el log de la 07. Son 16 pruebas nuevas en
   `tests/test_benchmark_v1.py`; los tres scripts de Antigravity no se tocan.
2. **Congelar el banco** en `benchmark/v1/`, con los dos CSV de los que salió. Pesan 2,1 MB y
   permiten reconstruirlo sin descargar los datos crudos.
3. **Traer el cálculo en SQL** a `scripts/calc_sql.py`.
4. **Un commit en `banco-v1` y unir la rama a `main`** con `--ff-only`.

No está aprobado: agregar un remoto, hacer push, instalar algo, correr un agente, borrar la rama o
la carpeta sellada, ni cambiar algo de esta tarea para que un paso pase. Si un paso no da lo
esperado, **detente** y anótalo.

Usa `.\.venv\Scripts\python.exe`.

## Paso 0. Revisar el punto de partida
- Rama `banco-v1` en `ab86dbb` y `main` en `6d4add0`. `git status --short` solo muestra este archivo.
- `CLAUDE.md` tiene el SHA-256 `1c4aaa429dd8bcbc29a333b1296ea70e5f14caf3684dec67b4c5dd9b35509c7c`.
- Los tres archivos sellados tienen el SHA-256 del log de la tarea 04.

## Paso 1. Copiar el banco
Copia `build/verif_bench/` a `benchmark/v1/`, y `build/verif_calc/companies.csv` y
`build/verif_calc/facts.csv` a `benchmark/v1/inputs/`. Deben quedar 7 archivos.

## Paso 2. Las pruebas
Aplica el diff A. `tests/test_benchmark_v1.py` debe quedar con el SHA-256
`3f5dc8e8a6ea8ead6a3029de9ee115f3e411b038d18f982942286067c3564377`. Trae los SHA-256 de los 7 archivos, así que
también revisa el paso 1. Corre `python -m pytest`: **64 passed**.

## Paso 3. Que las pruebas detectan errores
Corre esto por la entrada estándar, desde la raíz del repo. Copia el código a `build/mut/`, rompe
una cosa a la vez, corre las pruebas y borra la copia. No toca el repo:

```python
import os, shutil, subprocess, sys
from pathlib import Path
work = Path("build/mut")
if work.exists():
    raise SystemExit("FAIL  build/mut ya existe")
B, C, D = "scripts/build_benchmark.py", "scripts/calc.py", "scripts/compare.py"
changes = [
    ("control: sin cambios", C, "", ""),
    ("activo previo negativo como divisor", C, 'and amounts["total_assets_prev"] > 0', 'and amounts["total_assets_prev"] != 0'),
    ("ingreso negativo como divisor", C, 'and amounts["revenue"] > 0', 'and amounts["revenue"] != 0'),
    ("filtro > en vez de >= 1.000.000", B, "ta[1] >= MIN_TOTAL_ASSETS", "ta[1] > MIN_TOTAL_ASSETS"),
    ("falta excluir 945841", B, 'frozenset({"1439725", "945841"})', 'frozenset({"1439725"})'),
    ("orden de empresas al revés", B, '{c.source}:{c.company_id}"),\n    )', '{c.source}:{c.company_id}"), reverse=True,\n    )'),
    ("dev antes de exam", B, '(("exam", exam_count), ("dev", dev_count))', '(("dev", dev_count), ("exam", exam_count))'),
    ("rotación de métricas corrida", B, "_metric_for_question(source, purpose, i)", "_metric_for_question(source, purpose, i + 1)"),
    ("ids sin mezclar", B, "for idx, item in enumerate(ordered, 1)", "for idx, item in enumerate(items, 1)"),
    ("MATCH con los conteos invertidos", D, "{report.companies_count} companies, {report.facts_count} facts", "{report.facts_count} companies, {report.companies_count} facts"),
    ("cero cuenta como valor", B, "entry is not None and entry[1] != 0", "entry is not None"),
    ("definición de net_margin", B, "divided by net revenue from sales", "over net revenue from sales"),
]
bad = []
try:
    for name in ("scripts", "tests", "config", "benchmark"):
        shutil.copytree(name, work / name, ignore=shutil.ignore_patterns("__pycache__"))
    (work / "data").mkdir()
    shutil.copy("data/manifest.json", work / "data")
    shutil.copy("pyproject.toml", work)
    for what, file, old, new in changes:
        path = work / file
        text = path.read_text(encoding="utf-8")
        if old and text.count(old) != 1:
            raise SystemExit(f"FAIL  no se pudo aplicar: {what}")
        path.write_text(text.replace(old, new) if old else text, encoding="utf-8", newline="\n")
        run = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                             cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})
        path.write_text(text, encoding="utf-8", newline="\n")
        ok = (run.returncode == 0) if not old else (run.returncode == 1)
        print("ok  " if ok else "MAL ", what, "|", (run.stdout.strip().splitlines() or ["sin salida"])[-1])
        if not ok:
            bad.append(what)
finally:
    shutil.rmtree(work, ignore_errors=False)
if bad:
    raise SystemExit(f"FAIL  {bad}")
print("ACEPTADO")
```

Debe terminar en `ACEPTADO`: el control pasa y los otros 11 cambios se detectan.

## Paso 4. El cálculo en SQL
Trae `%LOCALAPPDATA%\ops-agent-bench\calc_sql.py` a `scripts/calc_sql.py`. Cambia solo lo necesario
para que:

- corra como `python scripts/calc_sql.py --out build/calc_sql`, desde cualquier carpeta;
- lo que extraiga de los ZIP quede en `build/` y se borre al terminar, también si falla;
- compruebe el SHA-256 de cada ZIP contra `data/manifest.json` antes de leerlo;
- no importe `scripts/data.py` ni `scripts/calc.py`: debe seguir siendo independiente;
- comentarios y mensajes estén en inglés (ADR 0005).

No cambies las consultas. Pon en el log el diff completo contra el original. Después:
```
python scripts/calc_sql.py --out build/calc_sql
python scripts/compare.py build/calc_sql benchmark/v1/inputs     # MATCH  4620 companies, 49417 facts
```
Los dos CSV deben ser además idénticos byte por byte a los de `benchmark/v1/inputs/`.

## Paso 5. CLAUDE.md
Aplica el diff B. Debe quedar con el SHA-256 `1abce7ce2358c7cb6476cc3b1bdceb26c14ae16875010ec13b29e275810dd58e`.

## Paso 6. Commit y unión
`git add -A` y esta revisión por la entrada estándar. Debe terminar en `ACEPTADO`, con 11 archivos:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md docs/tareas/08-congelar-banco-v1.md scripts/calc_sql.py tests/test_benchmark_v1.py
benchmark/v1/meta.json benchmark/v1/inputs/companies.csv benchmark/v1/inputs/facts.csv
benchmark/v1/exam/questions.jsonl benchmark/v1/exam/answers.jsonl
benchmark/v1/dev/questions.jsonl benchmark/v1/dev/answers.jsonl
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

Si `git config user.email` es `noreply` de GitHub, haz el commit con este mensaje; si no, detente:

```
Freeze benchmark v1 and add the SQL calculation

240 questions with exact answers, the values they were built from, and tests
that pin their SHA-256 and rebuild them byte for byte. Two independent
calculations agree on 4,620 companies and 49,417 values.
```

Luego:
```
git switch main
git merge --ff-only banco-v1
python -m pytest                       # 64 passed, en main
git status --short                     # vacío
git remote -v                          # vacío
git log --oneline
git ls-files --eol                     # todo i/lf w/lf
```
Comprueba que los 7 archivos de `benchmark/v1/` siguen con sus SHA-256 después de cambiar de rama.

## Paso 7. Log
Crea `logs/AAAA-MM-DD-HHMM-08-congelar-banco-v1.md` con la salida literal de cada paso y detente.
No copies preguntas ni respuestas del examen.

## Diff A
```diff
--- /dev/null
+++ b/tests/test_benchmark_v1.py
@@ -0,0 +1,74 @@
+"""The frozen benchmark v1 must never change (ADR 0007, E6).
+
+benchmark/v1/inputs holds the exact values it was built from, so this runs without data/raw/.
+If one of these tests fails, fix the code. A real change to the benchmark is a new version.
+"""
+import hashlib
+import sys
+from decimal import Decimal
+from pathlib import Path
+
+import pytest
+
+REPO = Path(__file__).resolve().parents[1]
+sys.path.insert(0, str(REPO / "scripts"))
+import build_benchmark  # noqa: E402
+import calc  # noqa: E402
+import compare  # noqa: E402
+
+V1 = REPO / "benchmark" / "v1"
+FROZEN = {
+    "inputs/companies.csv": "fb95f2d55aaea0556eadf2c3474dbcd34b9339a33d1a7bd8ce8ef29e0113d0b2",
+    "inputs/facts.csv": "3de70f5f441ae711aaf74ac2f96d059bf9ba125b2c3f99648c722ca47f5c0266",
+    "exam/questions.jsonl": "c4a67ec55078726ea98eb3981586983c2d0fa45c9c33531ba09104ec4500ec27",
+    "exam/answers.jsonl": "5734c0dac7542c727c11f415768517146990947515001ce7780748668bf829c7",
+    "dev/questions.jsonl": "c7f95ae778559b22cbf6c6ff797cb09361beb1cdeae386fd42717cb49c956d71",
+    "dev/answers.jsonl": "96341c3601ae7689179346020c604906525fd1dca185ff9fc41cdf3e87b5a580",
+    "meta.json": "81d3ce26a6f012b7e27cb115caa97013f4de29f87a44924ced4b973e1729d9f0",
+}
+
+
+def test_v1_has_only_the_frozen_files():
+    assert {p.relative_to(V1).as_posix() for p in V1.rglob("*") if p.is_file()} == set(FROZEN)
+
+
+@pytest.mark.parametrize("name", FROZEN)
+def test_v1_file_is_unchanged(name):
+    assert hashlib.sha256((V1 / name).read_bytes()).hexdigest() == FROZEN[name]
+
+
+def test_v1_is_rebuilt_byte_for_byte(tmp_path):
+    out = tmp_path / "v1"
+    assert build_benchmark.main(["--calc", str(V1 / "inputs"), "--out", str(out)], root=REPO) == 0
+    built = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
+    assert built == {name: (V1 / name).read_bytes() for name in FROZEN if not name.startswith("inputs/")}
+
+
+# ---- rules that the frozen data does not exercise
+
+def test_company_with_exactly_one_million_in_assets_is_eligible():
+    company = build_benchmark.Company("sec", "1", "EDGE CO", "2025-12-31", 0, 0)
+    for value, expected in (("1000000", [company]), ("999999.99", [])):
+        facts = {("sec", "1", "total_assets"): (value, Decimal(value))}
+        assert build_benchmark.filter_eligible([company], facts, "sec") == expected
+
+
+@pytest.mark.parametrize("ratio, divisor", [
+    ("current_ratio", "current_liabilities"),
+    ("return_on_assets", "total_assets"),
+    ("equity_ratio", "total_assets"),
+    ("asset_growth", "total_assets_prev"),
+    ("net_margin", "revenue"),
+])
+def test_each_ratio_needs_a_positive_divisor(ratio, divisor):
+    names = ("current_assets", "current_liabilities", "net_income", "total_assets", "equity",
+             "total_assets_prev", "revenue")
+    amounts = dict.fromkeys(names, Decimal(10))
+    assert ratio in calc.compute_ratios("cvm", amounts)
+    for value in (0, -10):
+        assert ratio not in calc.compute_ratios("cvm", {**amounts, divisor: Decimal(value)})
+
+
+def test_match_reports_companies_and_values_in_order(capsys):
+    assert compare.main([str(V1 / "inputs"), str(V1 / "inputs")]) == 0
+    assert "MATCH  4620 companies, 49417 facts" in capsys.readouterr().out
```

## Diff B
```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -89,20 +89,23 @@
 ## Estado (2026-12-23)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
-- Pruebas en Windows (Python 3.14.7): 21 de 21 en verde.
+- Pruebas en Windows (Python 3.14.7): 64 de 64 en verde.
 - Repo git local en `main`, sin remoto.
 - Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
   [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
   [ADR 0009](docs/adr/0009-generacion-del-banco.md).
-- El banco se construye en la rama `banco-v1`: tarea 06 (Antigravity) y tarea 07 (correr el
-  carril y verificar la entrega).
+- **Banco v1 congelado** en `benchmark/v1/`: 200 preguntas de examen y 40 de ajuste. No se edita;
+  un cambio crea `v2`. `tests/test_benchmark_v1.py` fija los SHA-256 y lo reconstruye.
+- La respuesta exacta tiene dos cálculos independientes, `scripts/calc.py` (Antigravity) y
+  `scripts/calc_sql.py` (Claude Code). Coinciden en 4.620 empresas y 49.417 valores.
+- El agente y la línea base solo pueden ver `questions.jsonl`. Nada que corra un agente debe
+  tener acceso al resto de `benchmark/`.
 - DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
-- Cálculo en SQL hecho y sellado fuera del repo; su SHA-256 está en el log de la tarea 04.
-  No se abre ni se comenta en el repo hasta que Antigravity entregue el suyo.
 - Carril de Antigravity preparado en el disco: `AGENTS.md` y `.agents/`, copiados de
-  `claude-biblioteca` y fuera de git. Todavía no se ha corrido en este proyecto.
+  `claude-biblioteca` y fuera de git. Primera corrida, tarea 06: 10,1 minutos y la cuota de Gemini
+  pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Meta 1. Tarea 07. Cuando termine, Claude revisa la rama `banco-v1` desde el chat. Después, con
-el sí de SOKA: unirla a `main`, traer el cálculo en SQL al repo y congelar el banco en
-`benchmark/v1/` con su SHA-256, antes de correr cualquier agente.
+Meta 1. Falta el calificador: el programa que aplica el criterio de acierto (E5) a las respuestas
+de un agente. Claude trae desde el chat sus reglas para que SOKA las apruebe. Va antes de correr
+la línea base o cualquier agente, porque el criterio también se pre-registra (E6).
```
