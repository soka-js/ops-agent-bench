# Tarea 17: unir lo aprobado y cerrar el ciclo del agente

Preparada por Claude desde el chat el 2026-12-24, después de revisar los logs de las 21:47, 22:41 y 22:42.

**Qué aprueba SOKA al pedirte esta tarea:**
1. **Unir `linea-base` a `main`**, en local y sin push. Trae las herramientas y la línea base, ya aprobadas.
2. **K6 del ADR 0011:** las filas de la SEC traen `source_id`. Es el pendiente P11.
3. **Una segunda ronda de corrección de la etapa D** con Antigravity, para P5 y P6, y de paso P1.
4. **Lo que fijaste en el ciclo del agente:** el hecho `error`, la clave `resumed` y negarse si cambia
   `max_steps`. Queda en el ADR 0013.
5. **La corrección del ADR 0012:** `lexical` acierta 40 de 40 solo con la redacción de las plantillas.
6. **Una aclaración de N5 en el ADR 0014:** lo que exige dos fallos seguidos, o solo puede causar código de
   Python, se anota y no detiene.

**No aprueba:** unir `agente` a `main`, hacer push, correr el examen, hacer un banco `v2`, ni elegir modelo,
presupuesto o llave.

Rigen los límites de la tarea 09. No empieces el paso 4 si `-SoloCuota` muestra menos de 45 % en Gemini: en
ese caso haz lo demás, escribe el log y detente. SOKA no está: no esperes revisión entre pasos.

## 1. Preparación
Estás en `agente`, en `f5e2286`. `linea-base` está en `5c182af` y `main` en `87a02c0`. No hay remoto.
`git status --short` solo muestra esta tarea. Si algo no coincide, detente.

## 2. Unir `linea-base` a `main`
1. `git switch linea-base`, `python -m pytest`: **432 pasan**. `git diff --stat main linea-base -- benchmark data
   config` está vacío.
2. `git switch main` y `git merge --ff-only linea-base`. `main` queda en `5c182af`. Si no es un avance directo,
   detente.
3. Vuelve a `agente`. Esta tarea no está en git todavía; si estorba al cambiar de rama, detente y anótalo.

## 3. Los ADR
Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Antes | Después |
|---|---|---|
| `CLAUDE.md` | `58a0b92e813315a9c1e33dc8339dc9adf3141e2f375c819e287f471550a13682` | `57bd1f7a7f95c6979a691999aee589a18c363694f96d786a772bacc0ea355aa5` |
| `docs/adr/0011-datos-y-herramientas.md` | `f244e6800614889d47fcf883184fba866d39137799f7c2ef4cb3b596601e847f` | `fae223fd28696919c7fc56a3555c50893ae4136d7048f7fa9634413ab69620c5` |
| `docs/adr/0012-linea-base.md` | `82f4b4aec3731b2e37e82942c2fb15185612482e742b9716d05933a5c40e4456` | `dd9b93ac2a6f7d8aa74dc0ee10e6a67cda3c541c2ddedab05ab016ac322c54f1` |
| `docs/adr/0013-ciclo-del-agente.md` | `5c031aaee1a02c41eb01912c69ea7d673de267921ebda055e954259781cba22c` | `b2cd140c13870c72d0024411c01a4b0556bc4bedf5f7cf53d94b3afaddda4de2` |
| `docs/adr/0014-calidad-de-las-pruebas.md` | `aebfa8c282cf0550a187c56b6cff1c3271cf8146e3676197964959000e555d5a` | `9c8e2052aac1ff76676be86b48b2dc3cfa118b987f82c41e4ff6ae13f71ed0af` |

El ADR 0012 dice que `lexical` acierta 0 de las 30 con otra redacción. Compruébalo con esto, por la entrada
estándar, y pon la salida en el log. En la copia de Claude terminó en
`{'answered: gave_up': 30, 'no_answer: correct': 10}`. Si te da otra cosa, corrige el número en el ADR y dilo.

```python
# Las 40 de ajuste con los mismos datos y otra redaccion. Imprime cuanto acierta lexical.
import collections, json, re, shutil, subprocess, sys
from pathlib import Path
SAY = {
    "stockholders' equity attributable to the parent (excluding non-controlling interests)": "equity attributable to the parent's stockholders, without non-controlling interests",
    "consolidated equity (including non-controlling interests)": "consolidated equity, with non-controlling interests",
    "consolidated net income (including non-controlling interests)": "consolidated net income, with non-controlling interests",
    "total current liabilities": "current liabilities in total",
    "total current assets": "current assets in total",
    "at year end": "at the close of the year",
    "one year earlier, minus one, both as reported in that filing": "twelve months before, and subtract 1",
}
def other(text):
    m = re.match(r"According to (.*?), (what (?:was|were) its|which of these five companies had the highest) (.*?)\? (.*)$", text)
    source, kind, body, tail = m.groups()
    date = re.search(r"\d{4}-\d\d-\d\d", body).group()
    when = ("over the fiscal year that closed on " if "fiscal year ended" in body else "as of ") + date
    body = re.sub(r"(?: at| for the fiscal year ended) " + date, "", body)
    name, _, formula = body.partition(", defined as ")
    what = formula or name
    for old, new in SAY.items():
        what = what.replace(old, new)
    if " divided by " in what:
        what = "the ratio of {} to {}".format(*what.split(" divided by ", 1))
    if kind.startswith("which"):
        companies, answer = tail.rsplit(". Answer", 1)
        return f"Rank these companies by {what} {when}, using {source}, and tell me who comes first: {companies}. Answer{answer}"
    return f"I need {what} {when}, taken from {source}. {tail}"
rows = lambda path: [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
work, dev = Path("build/para"), Path("benchmark/v1/dev")
if work.exists():
    raise SystemExit("FAIL  build/para ya existe")
try:
    shutil.copytree("scripts", work / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    (work / dev).mkdir(parents=True)
    questions = [{**q, "question": other(q["question"])} for q in rows(dev / "questions.jsonl")]
    (work / dev / "questions.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in questions), encoding="utf-8", newline="\n")
    for q in questions[:5]:
        print("  ", q["question"][:200])
    run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True, stdout=subprocess.DEVNULL)
    run(work / "scripts/baseline.py", "--system", "lexical", "--split", "dev", "--store", "build/store.duckdb", "--out", work / "out.jsonl")
    run("scripts/grade.py", "score", "--split", "dev", "--responses", work / "out.jsonl", "--out", work / "graded", "--name", "para")
    status = {a["id"]: a["status"] for a in rows(dev / "answers.jsonl")}
    print(dict(collections.Counter(f"{status[g['id']]}: {g['outcome']}" for g in rows(work / "graded/graded.jsonl"))))
finally:
    shutil.rmtree(work, ignore_errors=True)
```

`git add` de los 5 archivos y esta tarea, y esta revisión por la entrada estándar. Debe decir
`6 archivos preparados` y `ACEPTADO`:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md
docs/adr/0011-datos-y-herramientas.md
docs/adr/0012-linea-base.md
docs/adr/0013-ciclo-del-agente.md
docs/adr/0014-calidad-de-las-pruebas.md
docs/tareas/17-cerrar-el-agente.md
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

Mensaje: `Record the baseline results and the agent loop rules in the ADRs`.

## 4. La ronda con Antigravity
Mira la cuota. Corre el carril como en la etapa D, siguiendo la conversación
`faf2f33e-061a-4862-84c1-74d58a26a7b8`, con este texto. Si la conversación ya no existe, empieza una nueva y
agrégale la tarea 13.

```text
Segunda ronda de corrección. Rama agente. Rigen las mismas reglas de la tarea 13: no abras
benchmark/v1/exam/ ni logs/, no toques main, sin push, un solo commit y git status vacío al final.

Archivos permitidos: scripts/agent.py, scripts/store.py, scripts/tools.py, tests/test_agent.py,
tests/test_store.py, tests/test_tools.py, tests/test_store_and_tools_rules.py y tests/mutants_accepted.toml.
No toques build/store.duckdb: usa almacenes inventados en las pruebas.

1. P5. Al retomar, lo que se quita de una línea cortada se guarda en run.json ANTES de reparar
   events.jsonl y responses.jsonl. Si el proceso muere entre los dos pasos y se retoma otra vez, el trozo
   sigue en resumed y no se guarda dos veces.
2. P6. Una respuesta del modelo que no se puede escribir como JSON (una clave que no es texto, claves que
   quedan repetidas al convertirlas en texto, o demasiados niveles) detiene la corrida con un hecho error
   en events.jsonl. Ese hecho dice el tipo de error y qué herramientas pidió el modelo, y guarda los tokens
   de esa respuesta, que también se suman en run.json. La corrida se puede retomar después.
3. K6 del ADR 0011. La tabla sec_sub del almacén tiene una columna más, source_id, con el id del archivo en
   config/sources.toml. Cada fila de la SEC en get_values trae source_id, tomado de esa columna. No
   escribas ese nombre en tools.py. Actualiza la descripción de get_values, sin consejos. No cambian el
   orden, el total ni las demás claves.
4. P1. Un argumento de más siempre da ToolError, también si su nombre no se puede convertir en texto. No
   llames str() sobre un nombre que no es texto: di su tipo.

Primero escribe la prueba que falla y después el arreglo. Corre todas las pruebas y estas tres, hasta que
digan 0 pending:
  python scripts/mutate.py scripts/agent.py --tests tests/test_agent.py
  python scripts/mutate.py scripts/tools.py --tests tests/test_tools.py tests/test_store_and_tools_rules.py
  python scripts/mutate.py scripts/store.py --tests tests/test_store.py tests/test_store_and_tools_rules.py
En tests/mutants_accepted.toml puedes agregar grupos, y quitar o reemplazar solo los ids de líneas que
cambiaste.
```

## 5. Comprobar la etapa D
1. Alcance, bitácora, `pytest` y las tres corridas de `mutate.py`: `0 pending`.
2. Construye el almacén nuevo en `build/store_nuevo.duckdb`. Compara las cuatro tablas con el actual: las mismas
   filas y los mismos valores, más `source_id` en `sec_sub`. Si coincide, reemplaza `build/store.duckdb`.
3. Las revisiones de B y D de la tarea 09 y la de C de la tarea 14: `ACEPTADO` las tres.
4. `floor`, `lexical` y `lexical` sin glosario en `dev`: idénticas, byte a byte, a las de `build/baseline/`.
5. Un subagente que no escribió el código revisa **solo lo que cambió**, y lo clasifica con N5.
6. Si queda algo que detiene, no hagas otra ronda: la etapa D sigue sin aprobar y se anota.
7. Corrige tú los motivos inexactos de P2 y P10, y quita de `docs/pendientes.md` lo resuelto. Commit aparte.

## 6. Cierre
1. `python scripts/data.py verify`. `main` en `5c182af`, sin remoto, `benchmark/v1/` intacto y sin
   `results/exam_runs.jsonl`.
2. Puedes borrar `build/store_carril.duckdb`: era una copia de Antigravity y ya no se usa.
3. Log `logs/AAAA-MM-DD-HHMM-17-cerrar-el-agente.md`, con la cuota antes y después. Después, detente.

## Diff
```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -99,8 +99,13 @@
 - La respuesta exacta tiene dos cálculos independientes, `scripts/calc.py` (Antigravity) y
   `scripts/calc_sql.py` (Claude Code). Coinciden en 4.620 empresas y 49.417 valores.
 - **Calificador** en `main`: `scripts/grade.py` ([ADR 0010](docs/adr/0010-calificador.md)).
-- Almacén y herramientas en la rama `herramientas`: `scripts/store.py` y `scripts/tools.py`
+- **Almacén y herramientas** en `main`: `scripts/store.py` y `scripts/tools.py`
   ([ADR 0011](docs/adr/0011-datos-y-herramientas.md)). El almacén se reconstruye en `build/`.
+- **Línea base** en `main`: `scripts/baseline.py`. Acierta 40 de 40 en ajuste, pero solo con la redacción de
+  las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)).
+- **Ciclo del agente** en la rama `agente`: `scripts/agent.py`, con un modelo simulado
+  ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)).
+- Errores conocidos que no detienen nada: `docs/pendientes.md`.
 - **Calidad de las pruebas:** `scripts/mutate.py` cambia una cosa a la vez en un script y las pruebas
   tienen que notarlo ([ADR 0014](docs/adr/0014-calidad-de-las-pruebas.md)). Reemplaza los ensayos de 12.
 - El examen no se ha corrido. Cada corrida queda en `results/exam_runs.jsonl`.
@@ -112,6 +117,6 @@
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Tarea 16: cerrar las herramientas, y después la línea base (tarea 12) y el ciclo del agente con un
-modelo simulado (tarea 13). Falta que SOKA decida el proveedor, el modelo, el presupuesto y dónde vive
-la llave. El examen no se corre antes de eso.
+Tarea 17: cerrar el ciclo del agente. Falta que SOKA decida si se hace un banco `v2` con preguntas
+redactadas de otra forma y, después, el proveedor, el modelo, el presupuesto y dónde vive la llave. El
+examen no se corre antes de eso.
--- a/docs/adr/0011-datos-y-herramientas.md
+++ b/docs/adr/0011-datos-y-herramientas.md
@@ -14,12 +14,16 @@
 - **K4. Sin acceso al banco.** Ninguna herramienta lee `benchmark/` ni recibe rutas o SQL.
 - **K5. Filas siguientes.** Las listas se cortan en 50. `get_values` acepta un argumento opcional,
   `offset`, para pedir las que siguen. No cambia qué filas hay ni su orden.
+- **K6. El nombre de la fuente.** Las filas de la SEC en `get_values` traen `source_id`, como las de la
+  CVM. El calificador lo pide en la evidencia y, sin él, ningún agente puede saberlo. El almacén lo toma de
+  `config/sources.toml`; no se escribe a mano en `tools.py`.
 
 ## Alternativa
 - **K1.** Leer los ZIP en cada pregunta.
 - **K2.** Dar al agente SQL libre, o usar un framework de agentes.
 - **K3.** Devolver los valores ya normalizados, lo que resolvería parte del examen.
 - **K5.** Subir el límite, o dejarlo así y declararlo como limitación.
+- **K6.** Decirle el nombre al agente en el prompt.
 
 ## Consecuencias
 - El agente puede caer en las trampas reales de los datos, que es lo que se quiere medir.
@@ -28,4 +32,4 @@
   alcance de quien responde. Medido el 2026-12-24 sobre las siete etiquetas del ADR 0008.
 
 ## Estado
-aprobada 2026-12-24
+aprobada 2026-12-24. K6 se agregó ese mismo día, después de probar el ciclo del agente.
--- a/docs/adr/0012-linea-base.md
+++ b/docs/adr/0012-linea-base.md
@@ -12,18 +12,35 @@
   pregunta, con un glosario de palabras sueltas inglés-portugués. No tiene una lista de qué etiqueta
   o código corresponde a cada pregunta. Se mide con y sin glosario, porque quien lo escribe ya conoce
   las preguntas de ajuste.
-- **L3. Se dice en el README** que las preguntas salen de plantillas y que no se midió un programa
-  hecho a su medida. Lo que se compara es resolverlas **sin** codificar cada cuenta a mano.
+- **L3. Se dice en el README** que `lexical` quedó ajustada a la redacción de las plantillas, y cuánto
+  acierta cuando cambia la redacción.
 - **L4.** Se ajusta solo con las 40 de ajuste. No tiene meta de puntaje: se reporta lo que salga.
 
 ## Alternativa
 - **L1.** Solo `lexical`.
 - **L2.** Un programa a la medida, como techo. Se puede agregar después.
 
+## Resultado en las 40 de ajuste
+Medido el 2026-12-24. Decir siempre "no se puede" acierta 10.
+
+| Sistema | Aciertos |
+|---|---|
+| `floor` | 10 de 40 |
+| `lexical` | 40 de 40 |
+| `lexical` sin glosario | 25 de 40 |
+
+`lexical` no es tan genérica como pide L2. Encuentra la cuenta por parecido, pero lee la pregunta con
+expresiones hechas a la medida de las plantillas: `defined as`, `divided by`, `highest`, `what was its`,
+fechas `AAAA-MM-DD`. Claude reescribió las 40 con los mismos datos y otra redacción: acierta **0 de las 30**
+que tienen respuesta. En otra prueba, con las paráfrasis del revisor, 2 de 19.
+
 ## Consecuencias
+- En el banco `v1`, un agente solo puede empatar con `lexical`. Para medir si entender la pregunta sirve de
+  algo hace falta otra redacción.
 - Ganarle a `lexical` no prueba que el agente sea la mejor opción, solo que supera a una
   automatización genérica.
 
 ## Estado
 aprobada 2026-12-24. L2 y L3 se corrigieron ese mismo día, antes de construir la línea base: L3 decía
-que un programa a la medida "llegaría cerca de 100 %", y ese número nunca se midió.
+que un programa a la medida "llegaría cerca de 100 %", y ese número nunca se midió. L3 cambió otra vez después
+de ver el resultado.
--- a/docs/adr/0013-ciclo-del-agente.md
+++ b/docs/adr/0013-ciclo-del-agente.md
@@ -10,10 +10,12 @@
 - **M2. Interfaz de modelo.** El ciclo no sabe qué proveedor hay detrás. Por ahora solo existe un
   modelo simulado, para las pruebas.
 - **M3. Registro completo.** Cada corrida guarda su configuración, cada mensaje, cada llamada, los
-  tokens, el tiempo y el SHA-256 del prompt.
+  tokens, el tiempo y el SHA-256 del prompt. El error que detiene una corrida también se guarda, como un
+  hecho de tipo `error`.
 - **M4. El prompt es un archivo** versionado en `prompts/`. No menciona las trampas conocidas de los
   datos.
-- **M5. Se puede retomar** una corrida cortada sin repetir lo respondido.
+- **M5. Se puede retomar** una corrida cortada sin repetir lo respondido. `run.json` guarda en `resumed` cada
+  vez que se retomó y con qué código. Si cambia `max_steps`, se niega.
 
 ## Alternativa
 - **M1.** Un framework de agentes.
--- a/docs/adr/0014-calidad-de-las-pruebas.md
+++ b/docs/adr/0014-calidad-de-las-pruebas.md
@@ -25,7 +25,8 @@
 - **N5. Qué detiene una etapa.** Un error real la detiene si da un dato, una respuesta o un puntaje
   incorrecto; si calla un error o deja un archivo a medias; si abre las respuestas o el examen; o si
   pierde parte del registro de una corrida. Los demás se anotan en `docs/pendientes.md`, con el caso que los
-  muestra, y no la detienen. Se agregó después de que la tarea 15 se detuviera por un tipo de excepción
+  muestra, y no la detienen. También se anota lo que solo pasa con dos fallos seguidos, o con algo que solo
+  puede causar código de Python y nunca un JSON. Se agregó después de que la tarea 15 se detuviera por un tipo de excepción
   equivocado que ningún modelo puede provocar.
 
 ## Alternativa
```

FIN DE LA TAREA
