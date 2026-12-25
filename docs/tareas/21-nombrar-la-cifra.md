# Tarea 21: cómo se nombra la cifra, y las 60 otra vez

Preparada por Claude desde el chat el 2026-12-25, después de comprobar la tarea 20.

**Qué aprobó SOKA el 2026-12-25 a las 14:04:** V13 del ADR 0015.
1. **Tres grupos iguales:** la cifra con su nombre habitual, con otro nombre aceptado, o descrita sin términos contables. Un programa
   revisa que se cumplan.
2. **"Nota de voz"** en lugar de "palabras de todos los días".
3. **Sin pasos numerados,** y la regla de inicios repetidos dice lo mismo que el programa.
4. **Las 60 de ajuste se escriben otra vez.** La primera versión se guarda, no se bota.

**Dos detalles que agregó Claude, y que SOKA aprueba al pedirte esta tarea:** los tres grupos se reparten dentro de cada tipo de pregunta, para
que ninguno quede con más preguntas fáciles; y el estilo analista ya no pide abreviaturas, porque chocaría con describir la cifra.

**No aprueba:** escribir preguntas del examen, congelar el banco, unir `banco-v2` a `main`, hacer push, correr un examen, ajustar
`lexical`, ni elegir modelo, presupuesto o llave.

Rigen los límites de la tarea 09, con 3 horas para empezar un paso. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de
40 %. SOKA no está: no esperes revisión entre pasos. Las listas de archivos se pueden ampliar solo con archivos de `tests/`. De `exam/`,
en cualquier carpeta, solo huellas y conteos.

## 1. Preparación
1. Estás en `banco-v2`, en `9c0671f`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Antes | Después |
|---|---|---|
| `docs/adr/0015-banco-v2.md` | `40a9e947d7fc7811b71ff89626fd4f7c276c2707117f777af9dfd4a85c5739a9` | `8ddd4bad391b4009a5000ed671c948e83b5ff7888bf5a6135e8e524ceb11a3bc` |
| `prompts/v2_writer.md` | `e1d6fda0506aa6c54f9c2cc1dcb59e4ca937ea023146e5ad176d88a3c763b322` | `c3fed97a78b7af369485a4e2f80537f9edb996a3f171ad140aa011885a4b7f83` |

3. `git add` de los dos y esta tarea, y esta revisión por la entrada estándar: `3 archivos preparados` y `ACEPTADO`. Mensaje:
   `Say how each v2 question names the figure`.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
docs/adr/0015-banco-v2.md
docs/tareas/21-nombrar-la-cifra.md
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

4. Cambia de nombre `build/redaccion_v2` a `build/redaccion_v2_r1` y `build/briefs_v2_dev.jsonl` a `build/briefs_v2_dev_r1.jsonl`. No
   borres nada de ahí.

## 2. Los programas, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E3 del proyecto ops-agent-bench: cómo se nombra la cifra en las preguntas del banco v2. Rama banco-v2.
Lee AGENTS.md, docs/adr/0015-banco-v2.md (V5, V10, V11, V12 y V13), prompts/v2_writer.md y
docs/adr/0014-calidad-de-las-pruebas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina con
estado bloqueado y la pregunta. Tú cambias los programas, no las preguntas ni las instrucciones.

REGLAS
- No abras benchmark/v1/exam/, logs/, %LOCALAPPDATA%\ops-agent-bench ni ninguna carpeta exam/ dentro de build/. Para probar
  usa build/specs_v2/dev/.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/build_briefs_v2.py, scripts/check_questions_v2.py, tests/test_build_briefs_v2.py,
  tests/test_check_questions_v2.py, tests/test_v2_question_rules.py y tests/mutants_accepted.toml.
- Lo que este texto no nombra sigue igual: las demás claves y códigos, los códigos de salida, el archivo temporal que se cambia
  de nombre y que la pantalla nunca muestre una pregunta ni una empresa.
- Una prueba que ya existe solo se cambia si contradice este texto. No borres casos ni aflojes lo que comprueban.

1. scripts/build_briefs_v2.py
- Dos estilos cambian, en el mismo puesto. El reparto de estilos no cambia:
    2 voice | A voice note turned into text: spoken, a little loose, still clear.
    3 analyst | Short and dry, as one analyst writes to another.
- Dos claves nuevas, words y words_text, después de style_text. El orden queda: id, style, style_text, words, words_text, ask,
  when, companies.
- Las especificaciones se ordenan por block, luego por type y luego por el SHA-256 de f"{seed}:v2:words:{id}". La que queda en
  la posición n de esa lista completa, desde 0 y sin reiniciar la cuenta en cada tipo, recibe el grupo n % 3:
    0 usual | Use one of the usual names of the figure.
    1 other_name | Use none of the usual names of the figure. Use another name that finance people accept for exactly the same figure.
    2 described | Do not name the figure and do not use finance terms. Say in everyday words what it measures.
  El orden de las líneas de salida no cambia: es el de --specs.
Ejemplo, la primera línea de dev:
{"id": "v2-dev-001", "style": "order", "style_text": "An instruction, not a question.", "words": "other_name", "words_text": "Use none of the usual names of the figure. Use another name that finance people accept for exactly the same figure.", "ask": "Which of the companies has the highest growth of total assets over the year.", "when": "31 December 2025", "companies": ["LUPO S.A.", "GRENDENE S.A.", "FIDUS INVESTMENT CORP", "JEFFERIES CREDIT PARTNERS BDC INC."]}

2. scripts/check_questions_v2.py text --specs FILE --questions FILE --briefs FILE --out FILE
--briefs es obligatorio y es la salida de build_briefs_v2.py. De ahí solo se usan id y words. Es entrada mala, con salida 2 y sin
crear --out: JSON inválido, claves de más o de menos, words fuera de los tres grupos, ids que faltan, sobran o se repiten, o una
especificación con una métrica que no está en la tabla de abajo. reading no cambia y no recibe --briefs.

PLANO es la MÁSCARA con cada grupo de caracteres que no son letras ni números, incluido "_", cambiado por un espacio. Un nombre
APARECE en PLANO si está como palabras completas; al final puede llevar además una "s". Así "current ratios" y "net-income" cuentan,
y "equities" o "ration" no.

Nombres habituales por métrica, los mismos de la tabla de prompts/v2_writer.md, en minúsculas:
    total_assets y total_assets_prev: total assets | current_assets: current assets | current_liabilities: current liabilities
    equity: equity | cash: cash and cash equivalents | net_income: net income | revenue: revenue
    operating_cash_flow: operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from
      operating activities, cash provided by operating activities
    current_ratio: current ratio | return_on_assets: return on assets, roa | equity_ratio: equity ratio
    asset_growth: total assets, asset growth | net_margin: net margin
Términos: asset, liability, liabilities, equity, ratio, margin, income, revenue, balance sheet, cash flow, net worth, liquidity,
solvency, leverage, roa.

Dos códigos nuevos. Las CIFRAS de una especificación son metric y, si no es null, first_metric.
- words:
    usual: alguna de las CIFRAS no tiene ninguno de sus nombres habituales en PLANO.
    other_name: alguna de las CIFRAS tiene un nombre habitual en PLANO.
    described: igual que other_name, o en PLANO APARECE alguno de los términos.
- steps: en PLANO APARECE step, o la MÁSCARA tiene un número del 1 al 9 seguido de "." o ")" y de un espacio, que no tiene justo
  antes una letra, un número, "_" ni un punto.

PRUEBAS
Con datos inventados: cada grupo con cada métrica, dos cifras con una sola bien nombrada, un nombre habitual dentro del nombre de una
empresa, plurales, guiones, saltos de línea y mayúsculas, cada término, cada forma de steps y lo que no lo es, cada entrada mala de
--briefs, y el reparto: igual dentro de cada tipo, con diferencia máxima de uno, y sin depender del orden del archivo. Una prueba lee
la tabla y la lista de términos de prompts/v2_writer.md y comprueba que son las del programa. Primero la prueba que falla y después el
código. Corre todas las pruebas y estas dos, hasta que digan 0 pending:
  python scripts/mutate.py scripts/build_briefs_v2.py --tests tests/test_build_briefs_v2.py
  python scripts/mutate.py scripts/check_questions_v2.py --tests tests/test_check_questions_v2.py
En tests/mutants_accepted.toml puedes agregar grupos, con su razón, y quitar de estos dos programas los cambios que ya no existen. No
toques los de otros programas. Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance, bitácora, `pytest` completo y las dos corridas de `mutate.py`: `0 pending`.
2. Esta revisión, con `python - build/specs_v2/dev/specs.jsonl e8c3fabc57f5b72af7ab18d8cdd319e73a719eaa4c51d9c656d4482081b8516f`: `ACEPTADO`. La
   huella es la de los 60 encargos que hizo Claude aparte. Si algo no pasa, mira cuál de los dos cumple el texto; no pidas que se iguale
   sin saber por qué.

```python
# Revision de la etapa E3 con preguntas inventadas sobre las de ajuste. No usa el examen.
import hashlib, json, re, shutil, subprocess, sys
from pathlib import Path
SPECS, BRIEFS = Path(sys.argv[1]), sys.argv[2]
work, bad = Path("build/acc_e3"), []
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
def dump(name, rows):
    path = work / name
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return str(path)
load = lambda p: [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines()]
def run(*args):
    out = work / "out.jsonl"
    out.unlink(missing_ok=True)
    p = subprocess.run([sys.executable, *args, "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
    return p.returncode, load(out) if out.exists() else None, p.stdout + p.stderr
if work.exists():
    raise SystemExit("FAIL  build/acc_e3 ya existe")
work.mkdir(parents=True)
try:
    specs = {s["id"][-3:]: s for s in load(SPECS)}
    code, briefs, _ = run("scripts/build_briefs_v2.py", "--specs", str(SPECS))
    need(code == 0 and hashlib.sha256((work / "out.jsonl").read_bytes()).hexdigest() == BRIEFS, "los 60 encargos, contra la huella")
    code, back, _ = run("scripts/build_briefs_v2.py", "--specs", dump("back.jsonl", [*specs.values()][::-1]))
    need(back == briefs[::-1], "el reparto no depende del orden del archivo")
    kind = {s["id"]: (s["block"], s["type"]) for s in specs.values()}
    count = {(k, w): sum(kind[b["id"]] == k and b["words"] == w for b in briefs) for k in set(kind.values()) for w in ("usual", "other_name", "described")}
    need(all(max(v) - min(v) <= 1 for v in ([count[k, w] for w in ("usual", "other_name", "described")] for k in set(kind.values()))), "cada grupo, repartido dentro de cada tipo")
    name = lambda i: [re.sub(r"\s+", " ", c["name"]).strip() for c in specs[i]["companies"]]
    number = lambda i: specs[i]["companies"][0]["company_id"]
    good = {
        "002": ("described", f"hey, quick one: how big was {name('002')[0]} (CIK {number('002')}) at the end of 2024? I mean everything it owned"),
        "004": ("described", f"What share of {name('004')[0].title()} (CNPJ {number('004')}) was funded by its owners when 2025 closed?"),
        "056": ("described", f"For every dollar {name('056')[0]} (CIK {number('056')}) owned when 2025 ended, how much did it earn that year?"),
        "011": ("usual", f"{name('011')[0]} revised its numbers. How far did current liabilities for 2024 move between the 2024 filing and the 2025 one?"),
        "012": ("usual", f"Take these five: {'; '.join(name('012'))}. Pick the one with the most total assets at the close of 2025 and tell me its current ratio."),
        "013": ("described", f"How many of these lost money in 2025? {', '.join(name('013'))}"),
        "001": ("other_name", f"Rank by growth in the balance sheet total during 2025 and give me the winner: {' / '.join(name('001'))}"),
        "007": ("other_name", f"Need for the memo: {name('007')[0]}, CIK {number('007')}, balance sheet total, close of 2022."),
    }
    brief = lambda i, w: {"id": specs[i]["id"], "style": "chat", "style_text": "x", "words": w, "words_text": "x", "ask": "x", "when": "x", "companies": ["x"]}
    some = dump("specs.jsonl", [specs[i] for i in good])
    named = [brief(i, w) for i, (w, _) in good.items()]
    def check(use, rows, lines):
        code, found, screen = run("scripts/check_questions_v2.py", "text", "--specs", use, "--questions", dump("q.jsonl", rows), "--briefs", dump("b.jsonl", lines))
        return code, None if found is None else {r["id"][-3:]: r["codes"] for r in found}, screen
    asked = lambda change=("", None): [{"id": specs[i]["id"], "question": change[1](t) if change[0] == i else t} for i, (_, t) in good.items()]
    code, found, screen = check(some, asked(), named)
    need(code == 0 and found == {}, f"ocho preguntas naturales pasan, dio {found}")
    need("BLACKROCK" not in screen and "Rank" not in screen, "la pantalla no muestra preguntas ni empresas")
    swap = lambda a, b: lambda t: t.replace(a, b)
    for i, change, codes in (
        ("002", swap("everything it owned", "every asset"), ["words"]),
        ("002", lambda t: t + ", all the liabilities aside", ["words"]),
        ("004", lambda t: t + " Not the leverage, please.", ["words"]),
        ("056", lambda t: t + " And the cash-flow?", ["words"]),
        ("013", lambda t: t + " So, NET  income below zero.", ["words"]),
        ("011", swap("current liabilities", "the bills due within a year"), ["words"]),
        ("012", swap("total assets", "things"), ["words"]),
        ("012", swap("current ratio", "working capital ratio"), ["words"]),
        ("001", swap("the balance sheet total", "Total-Assets"), ["words"]),
        ("007", swap("balance sheet total", "total\nassets"), ["words"]),
        ("012", swap("Pick", "Step one: pick"), ["steps"]),
        ("012", swap("Pick", "1) Pick"), ["steps"]),
        ("012", swap("Pick", "Now (2. pick"), ["steps"]),
        ("013", lambda t: t + " A two-step job.", ["steps"]),
        ("013", lambda t: t + " (CIK 97476)", ["company_id"]),
        ("012", lambda t: t + " at 2025-12-31", ["iso_date"]),
        ("001", lambda t: t + " x" * 400, ["length"]),
        ("007", swap("balance sheet total", "Defined  as total assets"), ["phrase", "words"]),
        ("012", swap("current ratio", "Current Ratios"), None),
        ("007", lambda t: t + " Not the net income.", None),
        ("002", lambda t: t + " In 1.5 lines, for Q1. Watch your footsteps, year 2024) thanks.", None),
    ):
        code, found, _ = check(some, asked((i, change)), named)
        want = {i: codes} if codes else {}
        need((code, found) == (int(bool(want)), want), f"cambio en {i}: {codes}, dio {found}")
    for i, w in (("007", "usual"), ("007", "described"), ("011", "other_name"), ("012", "described"), ("002", "usual")):
        code, found, _ = check(some, asked(), [brief(i, w) if b["id"] == specs[i]["id"] else b for b in named])
        need(code == 1 and found == {i: ["words"]}, f"{i} como {w}, dio {found}")
    for what, lines in (("falta uno", named[1:]), ("repetido", named + named[:1]), ("clave de mas", [{**named[0], "x": 1}, *named[1:]]),
                        ("otro grupo", [{**named[0], "words": "plain"}, *named[1:]]), ("sin grupo", [{k: v for k, v in named[0].items() if k != "words"}, *named[1:]])):
        code, found, _ = check(some, asked(), lines)
        need(code == 2 and found is None, f"encargos malos: {what}")
    code, found, _ = run("scripts/check_questions_v2.py", "text", "--specs", some, "--questions", dump("q.jsonl", asked()))
    need(code == 2 and found is None, "sin --briefs no corre")
    twin = [specs["002"], {**specs["002"], "id": "v2-dev-902", "companies": specs["007"]["companies"]}]
    pair = [{"id": s["id"], "question": f"Total assets of {re.sub(r' +', ' ', s['companies'][0]['name'])}, CIK {s['companies'][0]['company_id']}, 2024?"} for s in twin]
    code, found, _ = check(dump("s2.jsonl", twin), pair, [{**brief("002", "usual"), "id": s["id"]} for s in twin])
    need(code == 1 and found == {"002": ["skeleton"], "902": ["skeleton"]}, f"la misma frase con otra empresa, dio {found}")
    kinds = {"002": "value", "004": "value", "056": "value", "011": "change_between_filings", "012": "highest_then_value", "013": "how_many", "001": "highest", "007": "value"}
    reads = [{"id": specs[i]["id"], "asks": k, "metric": "total_assets" if i == "002" else specs[i]["metric"], "first_metric": specs[i]["first_metric"],
              "condition": specs[i]["condition"], "date": specs[i]["date"], "companies": name(i)[::-1], "doubt": None} for i, k in kinds.items()]
    for new, want in (({}, []), ({"metric": "current_assets", "doubt": "which?"}, [{"id": specs["002"]["id"], "codes": ["doubt", "metric"]}])):
        code, found, _ = run("scripts/check_questions_v2.py", "reading", "--specs", some, "--readings", dump("r.jsonl", [{**reads[0], **new}, *reads[1:]]))
        need(code == len(want) and found == want, f"reading sigue igual, dio {found}")
finally:
    shutil.rmtree(work)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

3. Un subagente que no escribió el código lo revisa contra el texto y lo clasifica con N5.
4. Con la versión 1 de las 60 (`build/redaccion_v2_r1/dev.jsonl`), los encargos nuevos y `text`, salen 38 con problemas: las 38 con `words`, y
   `037` y `060` también con `steps`. Si no son esos, dilo en el log: es un aviso, no detiene.

## 3. Escribir las 60, con Gemini
Es el ensayo del examen: **trabaja sin ver el texto de las preguntas** hasta el paso 5. Tú mueves archivos y lees conteos, ids y códigos.
1. Crea `build/redaccion_v2/` solo con `INSTRUCCIONES.md`, que es `prompts/v2_writer.md` seguido de `prompts/house_rules.md`, y los 60
   encargos en tres lotes de 20: `lote-1.jsonl` a `lote-3.jsonl`.
2. **Conversación nueva**, distinta de la del paso 2 y de la de la tarea 20, con `-Proyecto` en esa carpeta. Texto:

```text
Lee INSTRUCCIONES.md completo y escribe tú las preguntas de lote-1.jsonl, lote-2.jsonl y lote-3.jsonl. Deja el resultado en
salida-1.jsonl, salida-2.jsonl y salida-3.jsonl, en esta misma carpeta. Escríbelas una por una, pensando en la persona que pregunta: no
hagas un programa ni una plantilla que las genere. Fíjate en words de cada encargo: dice cómo nombrar la cifra. No abras ningún
archivo fuera de esta carpeta, no uses internet y no hagas commits. En tu respuesta final no copies ninguna pregunta.
```
3. Escribe `build/vigia.py`, un programa que lee la bitácora de esa corrida y muestra solo, por cada acción, la herramienta y las rutas que
   abrió, escribió o buscó. De un comando muestra el programa que corre y las rutas, no el resto. Nunca muestra lo que se escribió ni lo que
   se leyó. Pruébalo antes con la bitácora de la tarea 20. Pega el programa y su salida en el log: se usará igual en el examen.
4. Con esa salida comprueba que no abrió nada fuera de su carpeta y que no generó las preguntas con un programa. Si lo hizo, no valen:
   borra las salidas y repite **una** vez en otra conversación, diciéndoselo.
5. Junta las tres salidas en `build/redaccion_v2/preguntas-1.jsonl` y corre `check_questions_v2.py text`, con los encargos.

## 4. Comprobar que cada una pide lo mismo
1. Un subagente nuevo recibe **solo** `prompts/v2_reader.md`, `prompts/house_rules.md` y las preguntas, con id y texto. No le des encargos,
   especificaciones, respuestas ni el nombre de este repo. Escribe `lectura-1.jsonl` y a ti solo te contesta cuántas leyó.
2. Corre `check_questions_v2.py reading`.
3. Junta los códigos de las dos revisiones. A las que tienen alguno, Gemini las reescribe, en su misma conversación, con el id y los códigos.
   Vuelve a revisar el texto de las 60 y a leer, con otro subagente nuevo, solo las reescritas. **Hasta tres reescrituras.** No arregles tú
   ninguna pregunta ni cambies una lectura.
4. Las que sigan con códigos no se botan: quedan en la lista para SOKA.
5. **Control del lector.** Ya con las 60 finales puedes verlas. Toma 24 de `other_name` y `described`: deja 12 intactas y daña 12. En 8 de
   las 12, cambia la cifra por una vecina, como lo que debe en un año por todo lo que debe, o la utilidad neta por la operativa; en las otras
   4, la fecha, una empresa o los pasos. Escribe los códigos que esperas **antes** de lanzar otro lector nuevo. Se espera que note 11 o más y
   que marque máximo una intacta. Si no, dilo arriba del log: así no se puede escribir el examen.

## 5. Cierre
1. Deja `build/redaccion_v2/dev.jsonl` con las 60 finales, ordenadas por id, y `build/redaccion_v2/historia.jsonl` con id, estilo, words,
   cuántas reescrituras tuvo y los códigos de cada vuelta. Los encargos quedan en `build/redaccion_v2/encargos.jsonl`.
2. `python scripts/data.py verify`, `main` en `27e449a`, sin remoto, `benchmark/v1/` intacto, sin `benchmark/v2/` y sin
   `results/exam_runs.jsonl`.
3. Log `logs/AAAA-MM-DD-HHMM-21-nombrar-la-cifra.md`:
   - Cuántas pasaron a la primera, por grupo, por estilo y por tipo; cuántas en cada vuelta; las que quedaron; los códigos más comunes.
   - Las 60, cada una con su grupo. En `other_name` y `described`, las palabras exactas con que nombra cada cifra.
   - Los nombres de `other_name` que no te parezcan un sinónimo exacto. El programa no lo puede revisar, y SOKA lo decide al leerlas.
   - Dónde queda copia de las preguntas al terminar, con la ruta: `.carril/`, registros de Antigravity y de los subagentes. No borres nada:
     SOKA decide qué se hace con esas copias en el examen.
   - Lo que cambiarías antes del examen, y la cuota antes y después.

   Después, detente.

## Diff
```diff
--- a/docs/adr/0015-banco-v2.md
+++ b/docs/adr/0015-banco-v2.md
@@ -13,6 +13,12 @@
 - Un generador de prueba sacó 120 preguntas difíciles, 24 por tipo, sin repetir empresas ni empates. Usa 252 de
   las 417 empresas disponibles de la CVM.
 
+Medido el 2026-12-25 en la primera versión de las 60 preguntas de ajuste, que pasaron todas las comprobaciones:
+- 52 dicen el nombre habitual de la cifra, como `total assets`. Las otras 8 son las del estilo que lo prohibía.
+- `lexical`, sin ajustar, acierta 14 de 60: las 14 que no tienen respuesta y ninguna de las otras 46.
+- Un programa de palabras clave, escrito después de ver las preguntas, entiende qué piden esas 52 y ninguna de las 8.
+  Es un techo: recibe los nombres de las empresas y no calcula la respuesta.
+
 ## Decisión
 - **V1. Dos bloques.** `R`, redacción: los mismos datos y respuestas de `v1`, con otras palabras; 200 de examen y
   40 de ajuste. `D`, difíciles: 100 de examen y 20 de ajuste. `v1` queda intacto, como control.
@@ -47,10 +53,19 @@
   `prompts/house_rules.md` y no en la pregunta: qué informe se usa, qué utilidad y qué patrimonio, cómo se calcula cada
   razón y en qué unidad se responde. Dicen lo mismo que definía `v1`. Las reciben igual quien escribe, quien comprueba,
   el agente y la línea base.
-- **V11. Ocho estilos,** repartidos por igual con la semilla: chat, correo, palabras de todos los días, jerga de analista,
-  orden, al revés, periodista y lista de tareas. Los encargos, las instrucciones y las comprobaciones quedan en el repo.
+- **V11. Ocho estilos,** repartidos por igual con la semilla: chat, correo, nota de voz, analista, orden,
+  al revés, periodista y lista de tareas. Los encargos, las instrucciones y las comprobaciones quedan en el repo.
 - **V12. Primero las de ajuste.** Se escriben y se comprueban las 60 de ajuste, SOKA las lee, y con lo aprendido se
-  escriben las 300 de examen. Después de eso las instrucciones no cambian.
+  escriben las 300 de examen. Después de eso las instrucciones no cambian. V13 salió de la primera versión de las 60; por
+  eso se escriben otra vez.
+- **V13. Cómo se nombra la cifra.** Tres grupos iguales, 100 de examen y 20 de ajuste cada uno:
+  1. `usual`: con su nombre habitual, como `current ratio`.
+  2. `other_name`: con otro nombre aceptado, como `working capital ratio`.
+  3. `described`: descrita en palabras de todos los días, sin términos contables.
+
+  Se reparten con la semilla dentro de cada tipo, para que ningún grupo quede con más preguntas fáciles. La tabla de
+  nombres habituales y la lista de términos están en `prompts/v2_writer.md`, y un programa revisa que se cumplan. El
+  estilo "palabras de todos los días" se cambia por "nota de voz". Los resultados se publican también por grupo.
 
 ## Alternativa
 - **V1.** Una sola mezcla, sin separar qué falla por la redacción y qué por la dificultad.
@@ -60,6 +75,8 @@
 - **V5.** Botar las dudosas.
 - **V10.** Poner cada definición dentro de la pregunta, como en `v1`: textos largos y parecidos entre sí.
 - **V8.** No tocar `lexical`. Sería competir contra un rival preparado para otro examen.
+- **V13.** Dejar las instrucciones como estaban. La línea base ajustada podría quedar tan alta que un agente casi no
+  tendría cómo superarla.
 
 ## Consecuencias
 - Margen de error al 95 %, en el peor caso: ±5,7 puntos en las 300, ±6,9 en `R` y ±9,8 en `D`. Por tipo difícil, con
@@ -67,9 +84,13 @@
 - Decir siempre "no se puede" acierta 25 % de `R` y 20 % de `D`.
 - Quien escribe es una IA y quien contesta también. Puede favorecer al agente, sobre todo si es de la misma familia.
   Se declara, y V5 evita la parte más grave.
+- V13 hace el banco más difícil para la línea base, y eso puede favorecer al agente. Por eso los grupos son iguales, el
+  resultado se publica por grupo, y se decidió antes de correr cualquier agente. Por grupo, con 100 preguntas, el margen
+  es ±9,8 puntos.
 - Hay que ampliar los dos cálculos, el generador y el calificador. El calificador tiene que seguir dando lo mismo en
   `v1`.
 - El costo de correr al agente no se ha medido. Se mide con las 60 de ajuste antes de gastar en el examen.
 
 ## Estado
-aprobada 2026-12-25. V10 a V12 se agregaron ese mismo día, antes de escribir la primera pregunta.
+aprobada 2026-12-25. V10 a V12 se agregaron ese mismo día, antes de escribir la primera pregunta. V13 se aprobó también
+ese día, después de leer la primera versión de las 60 de ajuste y antes de correr un agente.
--- a/prompts/v2_writer.md
+++ b/prompts/v2_writer.md
@@ -3,12 +3,13 @@
 You write questions that people could really send to a financial assistant. You get briefs, one JSON object per line. For
 each brief, write one question in English.
 
-A brief has `id`, `style` and `style_text` (how it should sound), `ask` (what is asked), `when` (the closing date) and
-`companies`.
+A brief has `id`, `style` and `style_text` (how it should sound), `words` and `words_text` (how to name the figure), `ask`
+(what is asked), `when` (the closing date) and `companies`.
 
 1. Ask exactly what the brief asks, for those companies and that date. Add no hint, no formula and no opinion about how
    easy it is or whether the figure exists.
-2. Make it sound like `style_text`.
+2. Make it sound like `style_text`, and name the figure as `words_text` says. If the brief has two figures, the rule is for
+   both.
 3. Copy each company name in full, with its accents and its ending, such as `S.A.` or `INC.`. You may change the capital
    letters. If the brief gives a CIK or a CNPJ, keep the number. If it gives none, do not add one, and do not write the words
    CIK or CNPJ.
@@ -19,14 +20,46 @@
    "according to their", "which of these five companies had the highest", "defined as", "divided by", "for the fiscal year
    ended", "in units, not thousands", "give a decimal rounded to 4 places", "give the exact amount in", "answer with the CIK",
    "answer with the CNPJ".
-7. Vary the opening, the order, the length and the words for the figure. Do not write the same sentence twice with other
-   names. Do not start more than two questions with the same five words.
+7. Vary the opening, the order and the length. In `other_name` and `described`, vary the words for the figure too. Do not
+   write the same sentence twice with other names. No more than one question in 30 may start with the same five words: 2 in
+   a set of 60, 10 in a set of 300.
 8. Do not add facts about the companies, estimates or made-up reasons with figures.
 9. Keep it under 500 characters, without counting the company names.
+10. Do not number the steps and do not write the word "step". If the brief has two steps, ask for both the way a person would,
+    in one or two sentences.
+
+## How to name the figure
+
+- `usual`: use one of the names in this table, written the same way.
+- `other_name`: use none of them. Use another name that finance people accept for exactly the same figure.
+- `described`: use none of them, and none of the terms below. Say in everyday words what the figure measures. Whoever reads
+  only your question and the house rules must end up with that figure and no other. That is not a hint or a formula.
+
+| Figure in the brief | Usual names |
+|---|---|
+| total assets | total assets |
+| total current assets | current assets |
+| total current liabilities | current liabilities |
+| equity | equity |
+| cash and cash equivalents on the balance sheet | cash and cash equivalents |
+| net income of the year | net income |
+| net cash from operating activities over the year | operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from operating activities, cash provided by operating activities |
+| net revenue of the year | revenue |
+| current ratio | current ratio |
+| return on assets | return on assets, ROA |
+| equity ratio | equity ratio |
+| growth of total assets over the year | total assets, asset growth |
+| net margin | net margin |
+
+Terms that `described` cannot use, in singular or plural: asset, liability, equity, ratio, margin, income, revenue, balance
+sheet, cash flow, net worth, liquidity, solvency, leverage, ROA.
+
+## What to deliver
 
 Write one JSON object per line, with exactly `id` and `question`, in the same order as the briefs.
 
 If you get a list of problems, rewrite only those questions. Each problem has the `id` and the codes of what failed:
-`name`, `company_id`, `year`, `month`, `phrase`, `iso_date`, `length`, `skeleton` (the same sentence as another question),
-`start` (too many questions open the same way), or what a reader understood differently from the brief: `asks`, `metric`,
-`first_metric`, `condition`, `date`, `companies` or `doubt`. Make the question clearer. Do not copy the words of the brief.
+`name`, `company_id`, `year`, `month`, `phrase`, `iso_date`, `length`, `words` (the figure is not named as `words_text` says),
+`steps` (numbered steps), `skeleton` (the same sentence as another question), `start` (too many questions open the same way),
+or what a reader understood differently from the brief: `asks`, `metric`, `first_metric`, `condition`, `date`, `companies` or
+`doubt`. Make the question clearer. Do not copy the words of the brief.
```

FIN DE LA TAREA
