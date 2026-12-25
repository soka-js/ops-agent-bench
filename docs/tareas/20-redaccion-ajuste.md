# Tarea 20: la redacción de las 60 preguntas de ajuste

Preparada por Claude desde el chat el 2026-12-25, después de comprobar las tareas 18 y 19.

**Qué aprueba SOKA al pedirte esta tarea:** V10, V11 y V12 del ADR 0015:
1. **Reglas de la casa.** Las definiciones de las razones y las unidades van en un texto aparte, `prompts/house_rules.md`, y no dentro
   de cada pregunta. Las reciben por igual quien escribe, quien comprueba, el agente y la línea base.
2. **Ocho estilos** de pregunta, repartidos por igual.
3. **Primero las 60 de ajuste.** SOKA las lee antes de que se escriba una sola del examen.

**No aprueba:** escribir preguntas del examen, congelar el banco, unir `banco-v2` a `main`, hacer push, correr un examen, ni elegir
modelo, presupuesto o llave.

Rigen los límites de la tarea 09, con 3 horas para empezar un paso. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de
40 %. SOKA no está: no esperes revisión entre pasos. Las listas de archivos se pueden ampliar solo con archivos de `tests/`. De `exam/`,
en cualquier carpeta, solo huellas y conteos.

## 1. Preparación
1. Estás en `banco-v2`, en `eab9ca5`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Antes | Después |
|---|---|---|
| `docs/adr/0015-banco-v2.md` | `e2cc6b176e57baec4eddbd0f8ea71ea726d080eaeeb7ba7ecb2336f29c5632ff` | `40a9e947d7fc7811b71ff89626fd4f7c276c2707117f777af9dfd4a85c5739a9` |
| `prompts/house_rules.md` | nuevo | `696895ffeeb15ad47a7de51ce1f3ed6db4b9a5e29d910945f288d6361d9a5529` |
| `prompts/v2_reader.md` | nuevo | `dfdeefb9857b4d49dde4b2c263e7aedffdbc0013da2b142a68232b17a3272499` |
| `prompts/v2_writer.md` | nuevo | `e1d6fda0506aa6c54f9c2cc1dcb59e4ca937ea023146e5ad176d88a3c763b322` |

3. `git add` de los cuatro y esta tarea, y esta revisión por la entrada estándar: `5 archivos preparados` y `ACEPTADO`. Mensaje:
   `Add the house rules and the instructions to write benchmark v2`.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
docs/adr/0015-banco-v2.md
docs/tareas/20-redaccion-ajuste.md
prompts/house_rules.md
prompts/v2_reader.md
prompts/v2_writer.md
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

## 2. Los programas, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E2 del proyecto ops-agent-bench: los encargos y la revisión de las preguntas del banco v2. Rama banco-v2.
Lee AGENTS.md, docs/adr/0015-banco-v2.md (V3, V4, V5, V10, V11 y V12), prompts/v2_writer.md, prompts/v2_reader.md y
docs/adr/0014-calidad-de-las-pruebas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina con
estado bloqueado y la pregunta. Tú escribes los programas, no las preguntas.

REGLAS
- No abras benchmark/v1/exam/, logs/, %LOCALAPPDATA%\ops-agent-bench ni ninguna carpeta exam/ dentro de build/. Para probar
  usa build/specs_v2/dev/.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/build_briefs_v2.py, scripts/check_questions_v2.py, tests/test_build_briefs_v2.py,
  tests/test_check_questions_v2.py y tests/mutants_accepted.toml. No cambies los scripts que ya existen; puedes importar de
  build_benchmark.py.
- Los dos programas escriben un archivo temporal junto a --out y lo cambian de nombre al final: --out nunca queda a medias.
  Se detienen si --out existe. En pantalla, solo conteos, códigos e ids: nunca una pregunta ni una empresa. Todo en UTF-8,
  con LF y json.dumps(..., ensure_ascii=False), una línea por registro.

1. scripts/build_briefs_v2.py --specs FILE --out FILE
Un encargo por especificación, en el mismo orden, con estas claves: id, style, style_text, ask, when, companies.
- Los ids se ordenan por el SHA-256 de f"{seed}:v2:style:{id}", con seed de build_benchmark.load_seed(data/manifest.json). El
  que queda en la posición n, desde 0, recibe el estilo n % 8:
    0 chat | A short chat message to a coworker. Informal. Two sentences are fine.
    1 email | A polite request inside an email, with one sentence of context first.
    2 plain | Everyday words, for someone without finance training. Do not use accounting terms or the usual name of the figure or ratio: describe it.
    3 analyst | Finance shorthand, as one analyst writes to another. Abbreviations are fine if they have only one meaning.
    4 order | An instruction, not a question.
    5 reversed | First the companies and the date, and the request at the end.
    6 reporter | A journalist who checks a fact before publishing.
    7 form | A line in a task list: a title and the details, in fragments.
- Nombre de cada métrica (NOMBRE). total_assets_prev usa el de total_assets.
    total_assets: total assets | current_assets: total current assets | current_liabilities: total current liabilities
    equity: equity | cash: cash and cash equivalents on the balance sheet | net_income: net income of the year
    operating_cash_flow: net cash from operating activities over the year | revenue: net revenue of the year
    current_ratio: current ratio | return_on_assets: return on assets | equity_ratio: equity ratio
    asset_growth: growth of total assets over the year | net_margin: net margin
- ask, según type:
    direct, calculation, no_answer: The NOMBRE of the company.
    comparison, cross: Which of the companies has the highest NOMBRE.
    two_step, trap: Two steps. First, find the company with the highest NOMBRE de first_metric. Then, the NOMBRE of that company.
    restated: By how much the NOMBRE for 2024 changed between the 2024 filing and the 2025 filing.
    count, según metric: How many of the companies lost money in the year, with negative net income.
      | How many of the companies had negative net cash from operating activities in the year.
      | How many of the companies ended the year with fewer total assets than they started.
  Un encargo de trap no se distingue de uno de two_step, ni uno de no_answer de uno de direct o calculation.
- when es la fecha como "31 December 2025": día sin cero, mes en inglés y año, sin depender del idioma del sistema.
- companies: el nombre, con los espacios repetidos reducidos a uno. En el bloque R se agrega " (CIK 123)" o " (CNPJ ...)", según
  la fuente. En el bloque D, solo el nombre.
Ejemplo, la primera línea de dev:
{"id": "v2-dev-001", "style": "order", "style_text": "An instruction, not a question.", "ask": "Which of the companies has the highest growth of total assets over the year.", "when": "31 December 2025", "companies": ["LUPO S.A.", "GRENDENE S.A.", "FIDUS INVESTMENT CORP", "JEFFERIES CREDIT PARTNERS BDC INC."]}

2. scripts/check_questions_v2.py text --specs FILE --questions FILE --out FILE
questions trae una línea por especificación con id y question. En --out, una línea por pregunta con problemas, ordenadas por id:
{"id": ..., "codes": [códigos sin repetir, en orden alfabético]}. Sale con 0 si no hay ninguna, con 1 si hay y con 2 si la
entrada es mala: JSON inválido, claves de más o de menos, un texto vacío o ids que faltan, sobran o se repiten. Con entrada
mala no se crea --out.
Para comparar, el texto y los nombres se pasan a casefold y los espacios repetidos se reducen a uno. MÁSCARA es ese texto con
cada nombre de empresa, del más largo al más corto, y cada company_id cambiados por "#". Códigos:
- name: falta el nombre completo de alguna empresa.
- company_id: en R, falta el número de alguna empresa; en D, aparece alguno. El número no cuenta si está pegado a otro dígito.
  También si en D la MÁSCARA tiene la palabra cik o cnpj.
- year: la MÁSCARA no tiene el año de date como número suelto. En restated, tampoco 2025.
- month: date no es 31 de diciembre y la MÁSCARA no tiene el mes en inglés, completo o en tres letras.
- phrase: el texto contiene alguna de las doce frases prohibidas de la regla 6 de prompts/v2_writer.md. Van en una constante.
- iso_date: el texto tiene una fecha como 2025-12-31.
- length: la MÁSCARA tiene menos de 25 caracteres o más de 600.
- skeleton: la MÁSCARA, con cada número cambiado por "0", es igual a la de otra pregunta del archivo.
- start: las primeras cinco palabras de ese mismo texto abren más de max(2, preguntas // 30) preguntas del archivo.

3. scripts/check_questions_v2.py reading --specs FILE --readings FILE --out FILE
readings trae una línea por especificación con las claves de prompts/v2_reader.md. Salida y códigos de salida, como en text.
También es entrada mala un valor de asks, metric, first_metric o condition fuera de las listas de ese archivo. Cada campo que
no coincide con la especificación agrega su nombre como código:
- asks: direct, calculation y no_answer dan value; comparison y cross dan highest; two_step y trap dan highest_then_value; count
  da how_many; restated da change_between_filings.
- metric: total_assets_prev da total_assets. first_metric, condition y date: iguales.
- companies: los mismos nombres, sin importar el orden, las mayúsculas ni los espacios repetidos.
- doubt: no es null.

PRUEBAS
Con datos inventados: cada código, solo y combinado, los límites exactos de length y start, un nombre dentro de otro, un número
dentro de otro, un cierre que no es en diciembre, cada entrada mala, una escritura que falla y que la pantalla no muestre
contenido. Primero la prueba que falla y después el código. Corre todas las pruebas y estas dos, hasta que digan 0 pending:
  python scripts/mutate.py scripts/build_briefs_v2.py --tests tests/test_build_briefs_v2.py
  python scripts/mutate.py scripts/check_questions_v2.py --tests tests/test_check_questions_v2.py
Si tus pruebas leen algo fuera de scripts/, tests/, config/ y prompts/, agrégalo con --also, nunca el examen. En
tests/mutants_accepted.toml solo puedes agregar grupos, con su razón. Pon en el resumen cualquier parte ambigua, con la lectura
que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance, bitácora, `pytest` completo y las dos corridas de `mutate.py`: `0 pending`.
2. Esta revisión, con `python - build/specs_v2/dev/specs.jsonl 424c591f7e466af6da69d8e4b18c1514cf1b55b2384aeb2737e05ee2807c930d`: `ACEPTADO`. La
   huella es la de los 60 encargos que hizo Claude aparte. Si algo no pasa, mira cuál de los dos cumple el texto; no pidas que se iguale
   sin saber por qué.

```python
# Revision de la etapa E2 con preguntas inventadas sobre las de ajuste. No usa el examen.
import hashlib, json, re, shutil, subprocess, sys
from pathlib import Path
SPECS, BRIEFS = Path(sys.argv[1]), sys.argv[2]
work, bad = Path("build/acc_e2"), []
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
def dump(name, rows):
    path = work / name
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return str(path)
def run(*args):
    out = work / "out.jsonl"
    out.unlink(missing_ok=True)
    p = subprocess.run([sys.executable, *args, "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
    found = {r["id"][-3:]: r["codes"] for r in map(json.loads, out.read_text(encoding="utf-8").splitlines())} if out.exists() and args[1] != "--specs" else {}
    return p.returncode, found, p.stdout + p.stderr
if work.exists():
    raise SystemExit("FAIL  build/acc_e2 ya existe")
work.mkdir(parents=True)
try:
    specs = {s["id"][-3:]: s for s in map(json.loads, SPECS.read_text(encoding="utf-8").splitlines())}
    code, _, screen = run("scripts/build_briefs_v2.py", "--specs", str(SPECS))
    need(code == 0 and hashlib.sha256((work / "out.jsonl").read_bytes()).hexdigest() == BRIEFS, "los 60 encargos, contra la huella")
    name = lambda i: [re.sub(r"\s+", " ", c["name"]).strip() for c in specs[i]["companies"]]
    number = lambda i: specs[i]["companies"][0]["company_id"]
    good = {
        "002": f"hey, quick one: how big was {name('002')[0]} (CIK {number('002')}) at the end of 2024? I mean everything it owned",
        "004": f"What share of {name('004')[0].title()} (CNPJ {number('004')}) was funded by its owners when 2025 closed?",
        "011": f"{name('011')[0]} revised its numbers. How far did current liabilities for 2024 move between the 2024 filing and the 2025 one?",
        "012": f"Take these five: {'; '.join(name('012'))}. Pick the biggest by assets at the close of 2025 and tell me its current ratio.",
        "013": f"How many of these lost money in 2025? {', '.join(name('013'))}",
        "001": f"Rank by growth in total assets during 2025 and give me the winner: {' / '.join(name('001'))}",
        "007": f"Need for the memo: {name('007')[0]}, CIK {number('007')}, balance sheet total, close of 2022.",
    }
    some = dump("specs.jsonl", [specs[i] for i in good])
    def text(change=None, use=None):
        rows = [{"id": specs[i]["id"], "question": change[1](t) if change and change[0] == i else t} for i, t in good.items()]
        return run("scripts/check_questions_v2.py", "text", "--specs", use or some, "--questions", dump("q.jsonl", rows))
    code, found, screen = text()
    need(code == 0 and found == {}, "siete preguntas naturales pasan")
    need("BLACKROCK" not in screen and "Rank" not in screen, "la pantalla no muestra preguntas ni empresas")
    for i, change, codes in (
        ("002", lambda t: t.replace(number("002"), "99"), ["company_id"]),
        ("002", lambda t: t.replace(number("002"), number("002") + "7"), ["company_id"]),
        ("002", lambda t: t.replace("2024", "last year"), ["year"]),
        ("011", lambda t: t.replace("2025", "new"), ["year"]),
        ("013", lambda t: t + " (CIK 97476)", ["company_id"]),
        ("013", lambda t: t + " Answer with the CIK", ["company_id", "phrase"]),
        ("013", lambda t: t.replace("BLACKROCK, INC.", "BlackRock"), ["name"]),
        ("012", lambda t: t + " at 2025-12-31", ["iso_date"]),
        ("007", lambda t: t + " Defined  as x", ["phrase"]),
        ("001", lambda t: t + " x" * 400, ["length"]),
    ):
        code, found, _ = text((i, change))
        need(code == 1 and found == {i: codes}, f"dano en {i}: {codes}, dio {found}")
    twin = [specs["002"], {**specs["002"], "id": "v2-dev-902", "companies": specs["007"]["companies"]}]
    pair = [{"id": s["id"], "question": f"Total assets of {re.sub(r' +', ' ', s['companies'][0]['name'])}, CIK {s['companies'][0]['company_id']}, 2024?"} for s in twin]
    code, found, _ = run("scripts/check_questions_v2.py", "text", "--specs", dump("s2.jsonl", twin), "--questions", dump("q2.jsonl", pair))
    need(code == 1 and found == {"002": ["skeleton"], "902": ["skeleton"]}, f"la misma frase con otra empresa, dio {found}")
    june = [{**specs["002"], "date": "2025-06-30"}]
    for tail, codes in (("in 2025?", {"002": ["month"]}), ("on June 30, 2025?", {})):
        q = [{"id": june[0]["id"], "question": f"What did {name('002')[0]} (CIK {number('002')}) own in total {tail}"}]
        code, found, _ = run("scripts/check_questions_v2.py", "text", "--specs", dump("s3.jsonl", june), "--questions", dump("q3.jsonl", q))
        need(found == codes, f"cierre en junio, {tail} dio {found}")
    rows = [{"id": specs[i]["id"], "question": t} for i, t in good.items()]
    for what, change in (("falta una", rows[1:]), ("repetida", rows + rows[:1]), ("clave de mas", [{**rows[0], "x": 1}, *rows[1:]])):
        code, _, _ = run("scripts/check_questions_v2.py", "text", "--specs", some, "--questions", dump("q4.jsonl", change))
        need(code == 2, f"entrada mala: {what}")
    kinds = {"002": "value", "004": "value", "011": "change_between_filings", "012": "highest_then_value", "013": "how_many", "001": "highest", "007": "value"}
    reads = [{"id": specs[i]["id"], "asks": k, "metric": "total_assets" if i == "002" else specs[i]["metric"], "first_metric": specs[i]["first_metric"],
              "condition": specs[i]["condition"], "date": specs[i]["date"], "companies": name(i)[::-1], "doubt": None} for i, k in kinds.items()]
    def reading(n=None, **new):
        return run("scripts/check_questions_v2.py", "reading", "--specs", some, "--readings", dump("r.jsonl", [{**r, **new} if j == n else r for j, r in enumerate(reads)]))
    code, found, _ = reading()
    need(code == 0 and found == {}, f"siete lecturas correctas pasan, dio {found}")
    for n, new, want in ((0, {"date": "2025-12-31"}, {"002": ["date"]}), (2, {"asks": "value", "metric": "total_liabilities"}, {"011": ["asks", "metric"]}),
                         (3, {"first_metric": None, "doubt": "which?"}, {"012": ["doubt", "first_metric"]}), (4, {"condition": "positive"}, {"013": ["condition"]}),
                         (5, {"companies": name("001")[1:]}, {"001": ["companies"]})):
        code, found, _ = reading(n, **new)
        need(code == 1 and found == want, f"lectura mala {want}, dio {found}")
    code, _, _ = reading(0, metric="nada")
    need(code == 2, "una metrica fuera de la lista es entrada mala")
finally:
    shutil.rmtree(work)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

3. Un subagente que no escribió el código lo revisa contra el texto y lo clasifica con N5.

## 3. Escribir las 60, con Gemini
1. Crea `build/redaccion_v2/` solo con `INSTRUCCIONES.md`, que es `prompts/v2_writer.md` seguido de `prompts/house_rules.md`, y los 60
   encargos en tres lotes de 20: `lote-1.jsonl` a `lote-3.jsonl`.
2. **Conversación nueva**, distinta de la del paso 2. Si el carril lo permite, `-Proyecto` es esa carpeta; si no, es el repo, y el texto dice
   que solo puede leer y escribir ahí. Texto:

```text
Lee INSTRUCCIONES.md completo y escribe tú las preguntas de lote-1.jsonl, lote-2.jsonl y lote-3.jsonl. Deja el resultado en
salida-1.jsonl, salida-2.jsonl y salida-3.jsonl, en esta misma carpeta. Escríbelas una por una, pensando en la persona que pregunta: no
hagas un programa ni una plantilla que las genere. No abras ningún archivo fuera de esta carpeta, no uses internet y no hagas commits.
```
3. En la bitácora, comprueba que no abrió `benchmark/`, `scripts/`, `docs/`, `build/specs_v2` ni otra carpeta del repo, y que no las generó con un
   programa. Si lo hizo, esas preguntas no valen: borra las salidas y repite **una** vez en otra conversación, diciéndoselo.
4. Junta las tres salidas en `build/redaccion_v2/preguntas-1.jsonl` y corre `check_questions_v2.py text`.

## 4. Comprobar que cada una pide lo mismo
1. Un subagente nuevo recibe **solo** `prompts/v2_reader.md`, `prompts/house_rules.md` y las preguntas, con id y texto. No le des encargos,
   especificaciones, respuestas ni el nombre de este repo. Escribe `lectura-1.jsonl` y a ti solo te contesta cuántas leyó.
2. Corre `check_questions_v2.py reading`.
3. Junta los códigos de las dos revisiones. A las que tienen alguno, Gemini las reescribe, en su misma conversación, con el id y los códigos.
   Vuelve a revisar el texto de las 60 y a leer, con otro subagente nuevo, solo las reescritas. **Hasta tres reescrituras.** No arregles tú
   ninguna pregunta ni cambies una lectura.
4. Las que sigan con códigos no se botan: quedan en la lista para SOKA.

## 5. Cierre
1. Deja `build/redaccion_v2/dev.jsonl` con las 60 finales, ordenadas por id, y `build/redaccion_v2/historia.jsonl` con id, estilo, cuántas
   reescrituras tuvo y los códigos de cada vuelta.
2. `python scripts/data.py verify`, `main` en `27e449a`, sin remoto, `benchmark/v1/` intacto, sin `benchmark/v2/` y sin
   `results/exam_runs.jsonl`.
3. Log `logs/AAAA-MM-DD-HHMM-20-redaccion-ajuste.md`: cuántas pasaron a la primera, por estilo y por tipo; cuántas en cada vuelta; las que
   quedaron; los códigos más comunes; lo que cambiarías en las instrucciones antes del examen; y la cuota antes y después. Las preguntas de
   ajuste sí se pueden mostrar. Después, detente.

## Diff
```diff
--- a/docs/adr/0015-banco-v2.md
+++ b/docs/adr/0015-banco-v2.md
@@ -43,12 +43,22 @@
 - **V9. Qué se afirma.** Antes del examen se fija una sola comparación principal: un modelo contra `lexical` ajustada,
   sobre las 300 de `v2`, con McNemar y p < 0,05. Lo demás, por bloque o por tipo, es descriptivo.
 
+- **V10. Reglas de la casa.** Una persona no define cada razón cuando pregunta. Las definiciones van en
+  `prompts/house_rules.md` y no en la pregunta: qué informe se usa, qué utilidad y qué patrimonio, cómo se calcula cada
+  razón y en qué unidad se responde. Dicen lo mismo que definía `v1`. Las reciben igual quien escribe, quien comprueba,
+  el agente y la línea base.
+- **V11. Ocho estilos,** repartidos por igual con la semilla: chat, correo, palabras de todos los días, jerga de analista,
+  orden, al revés, periodista y lista de tareas. Los encargos, las instrucciones y las comprobaciones quedan en el repo.
+- **V12. Primero las de ajuste.** Se escriben y se comprueban las 60 de ajuste, SOKA las lee, y con lo aprendido se
+  escriben las 300 de examen. Después de eso las instrucciones no cambian.
+
 ## Alternativa
 - **V1.** Una sola mezcla, sin separar qué falla por la redacción y qué por la dificultad.
 - **V2.** Solo tres tipos, con más preguntas de cada uno.
 - **V3.** Preguntas en portugués para las empresas de Brasil. Queda para después: cambiaría dos cosas a la vez.
 - **V4.** Que las escriba SOKA a mano: 360 preguntas.
 - **V5.** Botar las dudosas.
+- **V10.** Poner cada definición dentro de la pregunta, como en `v1`: textos largos y parecidos entre sí.
 - **V8.** No tocar `lexical`. Sería competir contra un rival preparado para otro examen.
 
 ## Consecuencias
@@ -62,4 +72,4 @@
 - El costo de correr al agente no se ha medido. Se mide con las 60 de ajuste antes de gastar en el examen.
 
 ## Estado
-aprobada 2026-12-25
+aprobada 2026-12-25. V10 a V12 se agregaron ese mismo día, antes de escribir la primera pregunta.
--- /dev/null
+++ b/prompts/house_rules.md
@@ -0,0 +1,18 @@
+# House rules
+
+These rules apply unless the question says otherwise.
+
+1. **Filing.** Use the annual filing for fiscal year 2025: the 10-K in the United States, and the consolidated DFP in Brazil.
+   If the question gives only a year, it means the balance sheet at 31 December of that year, or the fiscal year that ended
+   on that day.
+2. **Net income and equity.** In the United States, the part that belongs to the shareholders of the parent company. In
+   Brazil, the consolidated figure, with minority interests included.
+3. **Ratios** use the balances at the end of the year.
+   - Current ratio: total current assets over total current liabilities.
+   - Return on assets: net income over total assets.
+   - Equity ratio: equity over total assets.
+   - Net margin: net income over net revenue.
+   - Asset growth: total assets over total assets one year earlier, minus one, both from the same filing.
+4. **Changes between two filings** are the figure in the newer filing minus the figure in the older one.
+5. **Answers.** Amounts in full units of the reporting currency, not in thousands. Ratios and growth as a decimal with 4
+   places. A count as a whole number. A company by its CIK or its CNPJ.
--- /dev/null
+++ b/prompts/v2_reader.md
@@ -0,0 +1,24 @@
+# Instructions for the reader of benchmark v2
+
+You get questions about companies, one JSON object per line, with `id` and `question`. Do not answer them and do not look
+anything up. Say what each one asks. The house rules at the end of this text apply.
+
+Read only the text of each question. If two readings are possible, or something is missing, say it in `doubt`. Do not guess
+to be helpful: a wrong guess hides a bad question.
+
+For each question write one JSON object per line, with exactly these keys:
+
+- `id`
+- `asks`: `value` (a figure of one company), `highest`, `lowest` (which company), `highest_then_value` (find the company with
+  the highest figure, then give another figure of that company), `how_many` (count companies), `change_between_filings` (how a
+  figure for one date moved from one filing to the next), `total` (a sum) or `other`
+- `metric`: the figure asked for. In `highest`, `lowest` and `how_many`, the one used to choose or count. One of
+  `total_assets`, `current_assets`, `noncurrent_assets`, `total_liabilities`, `current_liabilities`, `equity`, `cash`,
+  `net_income`, `operating_income`, `gross_profit`, `revenue`, `operating_cash_flow`, `free_cash_flow`, `current_ratio`,
+  `quick_ratio`, `return_on_assets`, `return_on_equity`, `equity_ratio`, `debt_to_equity`, `asset_growth`, `revenue_growth`,
+  `net_margin`, `operating_margin` or `other`
+- `first_metric`: only in `highest_then_value`, the figure used to choose the company, from the same list. Otherwise null
+- `condition`: only in `how_many`, `negative` or `positive`. Otherwise null
+- `date`: the closing date of the figure, as YYYY-MM-DD. In `change_between_filings`, the date of the figure that changed
+- `companies`: the list of company names, as written in the question
+- `doubt`: null if the question is clear; if not, one short sentence
--- /dev/null
+++ b/prompts/v2_writer.md
@@ -0,0 +1,32 @@
+# Instructions for the writer of benchmark v2
+
+You write questions that people could really send to a financial assistant. You get briefs, one JSON object per line. For
+each brief, write one question in English.
+
+A brief has `id`, `style` and `style_text` (how it should sound), `ask` (what is asked), `when` (the closing date) and
+`companies`.
+
+1. Ask exactly what the brief asks, for those companies and that date. Add no hint, no formula and no opinion about how
+   easy it is or whether the figure exists.
+2. Make it sound like `style_text`.
+3. Copy each company name in full, with its accents and its ending, such as `S.A.` or `INC.`. You may change the capital
+   letters. If the brief gives a CIK or a CNPJ, keep the number. If it gives none, do not add one, and do not write the words
+   CIK or CNPJ.
+4. Whoever answers has the house rules at the end of this text. Do not repeat them, and do not contradict them.
+5. Write every year with four digits. If the date is not 31 December, write the day and the month too, with the name of the
+   month. Never write a date like 2025-12-31. If the brief compares two filings, name both years, 2024 and 2025.
+6. Never use these phrases: "according to the 10-K filing of", "according to the consolidated 2025 annual statements",
+   "according to their", "which of these five companies had the highest", "defined as", "divided by", "for the fiscal year
+   ended", "in units, not thousands", "give a decimal rounded to 4 places", "give the exact amount in", "answer with the CIK",
+   "answer with the CNPJ".
+7. Vary the opening, the order, the length and the words for the figure. Do not write the same sentence twice with other
+   names. Do not start more than two questions with the same five words.
+8. Do not add facts about the companies, estimates or made-up reasons with figures.
+9. Keep it under 500 characters, without counting the company names.
+
+Write one JSON object per line, with exactly `id` and `question`, in the same order as the briefs.
+
+If you get a list of problems, rewrite only those questions. Each problem has the `id` and the codes of what failed:
+`name`, `company_id`, `year`, `month`, `phrase`, `iso_date`, `length`, `skeleton` (the same sentence as another question),
+`start` (too many questions open the same way), or what a reader understood differently from the brief: `asks`, `metric`,
+`first_metric`, `condition`, `date`, `companies` or `doubt`. Make the question clearer. Do not copy the words of the brief.
```

FIN DE LA TAREA
