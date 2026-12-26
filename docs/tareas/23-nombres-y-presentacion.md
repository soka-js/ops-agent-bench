# Tarea 23: otros nombres de una lista, y la presentación que no se nombra

Preparada por Claude desde el chat el 2026-12-25, después de comprobar la tarea 22.

**Qué aprueba SOKA al pedirte esta tarea:** V14, V15 y V16 del ADR 0015.
1. **Otros nombres, de una lista.** El grupo `other_name` usa un nombre de una tabla corta, y un programa revisa que esté.
2. **La presentación no se nombra** si el encargo no lo hace. Un programa lo revisa. Al lector se le dice que eso no es una duda.
3. **Dos lectores** por pregunta, que no se ven entre sí.
4. **Se escriben otra vez solo las 14** que no cumplen: `001`, `007`, `008`, `012`, `015`, `016`, `017`, `025`, `030`, `045`, `047`, `051`, `055`, `056`. Las otras 46 quedan
   como están: las reglas nuevas solo quitan opciones, y ellas ya las cumplen.

**No aprueba:** escribir preguntas del examen, congelar el banco, unir `banco-v2` a `main`, hacer push, correr un examen, ajustar
`lexical`, ni elegir modelo, presupuesto o llave.

**El reloj:** 3 horas para empezar un paso, contadas desde que empiezas esta tarea. El tiempo parado por un límite de uso, tuyo o de
Antigravity, no cuenta: al volver, sigue donde ibas y anótalo. Lo demás de los límites de la tarea 09 sigue igual. No empieces una ronda
con Gemini si `-SoloCuota` muestra menos de 40 %. SOKA no está: no esperes revisión entre pasos. Las listas de archivos se pueden ampliar
solo con archivos de `tests/`. De `exam/`, en cualquier carpeta, solo huellas y conteos.

## 1. Preparación
1. Estás en `banco-v2`, en `6e9152c`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Antes | Después |
|---|---|---|
| `docs/adr/0015-banco-v2.md` | `8ddd4bad391b4009a5000ed671c948e83b5ff7888bf5a6135e8e524ceb11a3bc` | `14dc75fc59f961c914a344c56f01a8e3738b3db2526f922e2d7aad723fedba84` |
| `prompts/v2_reader.md` | `dfdeefb9857b4d49dde4b2c263e7aedffdbc0013da2b142a68232b17a3272499` | `022fac6c52aabeaeae86255eace641f1def428160d9553f85962f3779b18cb1d` |
| `prompts/v2_writer.md` | `c3fed97a78b7af369485a4e2f80537f9edb996a3f171ad140aa011885a4b7f83` | `6bed82378ae49e0c2d691933f9b17d8f4197e76221a8002b9509083302b9b004` |

3. `git add` de los tres y esta tarea, y esta revisión por la entrada estándar: `4 archivos preparados` y `ACEPTADO`. Mensaje:
   `Take the other names of a figure from a list, and never name a filing`. Hasta la etapa E4 falla una prueba,
   `test_usual_names_and_terms_match_v2_writer_prompt`: es lo esperado.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
docs/adr/0015-banco-v2.md
docs/tareas/23-nombres-y-presentacion.md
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

4. Cambia de nombre `build/redaccion_v2` a `build/redaccion_v2_r2` y `build/briefs_v2_dev.jsonl` a `build/briefs_v2_dev_r2.jsonl`. No
   borres nada de ahí.

## 2. Los programas, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E4 del proyecto ops-agent-bench: la lista de otros nombres y la presentación que no se nombra. Rama banco-v2.
Lee AGENTS.md, docs/adr/0015-banco-v2.md (V13, V14 y V15), prompts/v2_writer.md, prompts/v2_reader.md, los pendientes P27 y P28 de
docs/pendientes.md y docs/adr/0014-calidad-de-las-pruebas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina
con estado bloqueado y la pregunta. Tú cambias los programas, no las preguntas ni las instrucciones.

REGLAS
- No abras benchmark/v1/exam/, logs/, %LOCALAPPDATA%\ops-agent-bench ni ninguna carpeta exam/ dentro de build/. Para probar
  usa build/specs_v2/dev/.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/build_briefs_v2.py, scripts/check_questions_v2.py, tests/test_build_briefs_v2.py,
  tests/test_check_questions_v2.py, tests/test_v2_question_rules.py y tests/mutants_accepted.toml.
- Lo que este texto no nombra sigue igual. Una prueba que ya existe solo se cambia si contradice este texto. No borres casos ni
  aflojes lo que comprueban. Hoy falla una, test_usual_names_and_terms_match_v2_writer_prompt, porque la tabla de las
  instrucciones ya tiene tres columnas: arréglala para que lea las tres.

1. scripts/build_briefs_v2.py
El texto del grupo other_name queda: Use none of the usual names of the figure. Use one of its other names.
Lo demás no cambia: ni los grupos, ni los estilos, ni el orden.

2. scripts/check_questions_v2.py text
OTROS NOMBRES por métrica, los de la tercera columna de la tabla de prompts/v2_writer.md. total_assets_prev usa los de total_assets.
Antes de buscarlos se pasan a minúsculas y cada grupo de caracteres que no son letras ni números se cambia por un espacio, igual que
PLANO: "shareholders' funds" se busca como "shareholders funds" y "short-term assets" como "short term assets". APARECE significa lo
mismo que hoy, con la "s" opcional al final. El código words queda así:
- usual: igual que hoy.
- other_name: alguna de las CIFRAS tiene un nombre habitual en PLANO, o alguna no tiene ninguno de sus otros nombres.
- described: alguna de las CIFRAS tiene un nombre habitual u otro nombre en PLANO, o APARECE alguno de los términos.
Código nuevo:
- filing: el tipo no es restated y en PLANO APARECE alguna de estas: filing, annual report, annual statement, financial statement,
  10 k, dfp.
reading no cambia.

PRUEBAS
Con datos inventados: cada métrica con cada uno de sus otros nombres, dos cifras con una sola bien nombrada, un nombre habitual junto a
otro nombre, guiones, apóstrofos rectos y curvos, plurales, "return on total assets" que no cuenta, cada palabra de filing sola, en
restated y dentro del nombre de una empresa, y "filed" o "reporting", que no cuentan. Una prueba lee las tablas de prompts/v2_writer.md
y prompts/v2_reader.md y comprueba que los nombres son los del programa; en la del lector, la primera forma de asset_growth es "growth
of total assets" en vez de "total assets".
Además cierra P27: pruebas que noten cada uno de esos 11 cambios, empezando por los términos en una pregunta described con dos cifras,
words en las preguntas count y words en el bloque R.
Primero la prueba que falla y después el código. Corre todas las pruebas y estas dos, hasta que digan 0 pending:
  python scripts/mutate.py scripts/build_briefs_v2.py --tests tests/test_build_briefs_v2.py
  python scripts/mutate.py scripts/check_questions_v2.py --tests tests/test_check_questions_v2.py
En tests/mutants_accepted.toml puedes agregar grupos, con su razón, y quitar de estos dos programas los cambios que ya no existen. No
toques los de otros programas. Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance, bitácora, `pytest` completo y las dos corridas de `mutate.py`: `0 pending`.
2. Esta revisión, con `python - build/specs_v2/dev/specs.jsonl d6f56fd15caf980bd8005a2f9f0f301633c48272e9732e4f13cd1c457569b017`: `ACEPTADO`. La
   huella es la de los 60 encargos que hizo Claude aparte. Si algo no pasa, mira cuál de los dos cumple el texto; no pidas que se iguale
   sin saber por qué.

```python
# Revision de la etapa E4 con preguntas inventadas sobre las de ajuste. No usa el examen.
import hashlib, json, re, shutil, subprocess, sys
from pathlib import Path
SPECS, BRIEFS = Path(sys.argv[1]), sys.argv[2]
work, bad = Path("build/acc_e4"), []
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
    raise SystemExit("FAIL  build/acc_e4 ya existe")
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
        "020": ("other_name", f"{name('020')[0]} (CNPJ {number('020')}): shareholders\u2019 funds when 2025 closed, please"),
        "058": ("other_name", f"Which of {', '.join(name('058'))} led in net earnings in 2025? Give me the net-worth-to-assets ratio of that one."),
        "060": ("other_name", f"From this list, {', '.join(name('060'))}, take the largest balance-sheet total of 2025 and tell me its ratio of current assets to current liabilities."),
    }
    brief = lambda i, w: {"id": specs[i]["id"], "style": "chat", "style_text": "x", "words": w, "words_text": "x", "ask": "x", "when": "x", "companies": ["x"]}
    some = dump("specs.jsonl", [specs[i] for i in good])
    named = [brief(i, w) for i, (w, _) in good.items()]
    def check(use, rows, lines):
        code, found, screen = run("scripts/check_questions_v2.py", "text", "--specs", use, "--questions", dump("q.jsonl", rows), "--briefs", dump("b.jsonl", lines))
        return code, None if found is None else {r["id"][-3:]: r["codes"] for r in found}, screen
    asked = lambda change=("", None): [{"id": specs[i]["id"], "question": change[1](t) if change[0] == i else t} for i, (_, t) in good.items()]
    code, found, screen = check(some, asked(), named)
    need(code == 0 and found == {}, f"once preguntas naturales pasan, dio {found}")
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
        ("007", swap("balance sheet total", "balance sheet size"), ["words"]),
        ("007", lambda t: t + " So, total assets.", ["words"]),
        ("060", swap("ratio of current assets to current liabilities", "current liquidity ratio"), ["words"]),
        ("060", swap("balance-sheet total", "footing"), ["words"]),
        ("058", swap("net-worth-to-assets ratio", "return on total assets"), ["words"]),
        ("013", swap("lost money", "had a net loss"), ["words"]),
        ("007", lambda t: t + " Use the 2022 annual filing.", ["filing"]),
        ("002", lambda t: t + " It is in the 10-K.", ["filing"]),
        ("020", lambda t: t + " From its Annual-Reports.", ["filing"]),
        ("012", swap("Pick", "Step one: pick"), ["steps"]),
        ("012", swap("Pick", "1) Pick"), ["steps"]),
        ("012", swap("Pick", "Now (2. pick"), ["steps"]),
        ("013", lambda t: t + " A two-step job.", ["steps"]),
        ("013", lambda t: t + " (CIK 97476)", ["company_id"]),
        ("012", lambda t: t + " at 2025-12-31", ["iso_date"]),
        ("001", lambda t: t + " x" * 400, ["length"]),
        ("007", swap("balance sheet total", "Defined  as total assets"), ["phrase", "words"]),
        ("012", swap("current ratio", "Current Ratios"), None),
        ("060", swap("ratio of current assets to current liabilities", "Working-Capital ratio"), None),
        ("058", swap("net-worth-to-assets ratio", "equity to total assets"), None),
        ("011", lambda t: t + " Both annual reports.", None),
        ("020", lambda t: t + " I am filed under B, reporting to Ana.", None),
        ("007", lambda t: t + " Not the net income.", None),
        ("002", lambda t: t + " In 1.5 lines, for Q1. Watch your footsteps, year 2024) thanks.", None),
    ):
        code, found, _ = check(some, asked((i, change)), named)
        want = {i: codes} if codes else {}
        need((code, found) == (int(bool(want)), want), f"cambio en {i}: {codes}, dio {found}")
    for i, w in (("007", "usual"), ("007", "described"), ("011", "other_name"), ("012", "described"), ("002", "usual"), ("060", "usual"), ("060", "described"), ("013", "other_name")):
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
    kinds = {"002": "value", "004": "value", "056": "value", "011": "change_between_filings", "012": "highest_then_value", "013": "how_many", "001": "highest", "007": "value", "020": "value", "058": "highest_then_value", "060": "highest_then_value"}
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
4. Con `build/redaccion_v2_r2/dev.jsonl`, los encargos nuevos y `text`, salen exactamente esas 14: 8 con `words` y 6 con `filing`. **Si no
   son esas, detente** antes de escribir y dilo en el log.
5. En `docs/pendientes.md`, quita lo que E4 cerró de P27 y P28 y deja lo que falte. Commit aparte.

## 3. Escribir las 14, con Gemini
Es el ensayo del examen: **trabaja sin ver el texto de las preguntas** hasta el control de los lectores.
1. Crea `build/redaccion_v2/` solo con `INSTRUCCIONES.md`, que es `prompts/v2_writer.md` seguido de `prompts/house_rules.md`, sin nada en
   medio, y `lote-1.jsonl`, los 14 encargos en el orden de los encargos nuevos. SHA-256:
   - `INSTRUCCIONES.md`: `e9c9dd7a5a434c1a3ffae52195dcc81242484f52f508f57d801848c1ecd95bfb`
   - `lote-1.jsonl`: `e660e648bf1a640385f0feea07aa879a44fd56eb06a8fb8ba355750e9ee4dfbf`
2. **Conversación nueva**, distinta de todas las anteriores, con `-Proyecto` en esa carpeta, `-AlAcabarse esperar`, `-MaxHorasEspera 1` y sin
   `-Escalar`. Texto literal:

```text
Lee INSTRUCCIONES.md completo y escribe tú las 14 preguntas de lote-1.jsonl. Deja el resultado en salida-1.jsonl, en esta misma carpeta.
Escríbelas una por una, pensando en la persona que pregunta: no hagas un programa ni una plantilla que las genere. Fíjate en words de
cada encargo: dice cómo nombrar la cifra, con la tabla de las instrucciones. No nombres una presentación si el encargo no lo hace. No
abras ningún archivo fuera de esta carpeta, no uses internet y no hagas commits. Lee y escribe solo con las herramientas de archivos: no
corras comandos en la terminal, tampoco para revisar. En tu respuesta final no copies ninguna pregunta.
```
3. Corre `build/vigia.py` con la bitácora. Comprueba que no abrió nada fuera de su carpeta y que no generó las preguntas con un programa. Si
   lo hizo, no valen: borra la salida y repite **una** vez en otra conversación, diciéndoselo. Un comando cortado que no se pueda aclarar no
   las bota: va arriba del log.
4. Junta las 46 de `build/redaccion_v2_r2/dev.jsonl` y las 14 nuevas en `build/redaccion_v2/preguntas-1.jsonl`, en el orden de los
   encargos, y corre `check_questions_v2.py text` sobre las 60.

## 4. Comprobar que cada una pide lo mismo
1. **Dos subagentes nuevos**, que no se ven entre sí, reciben **solo** `prompts/v2_reader.md`, `prompts/house_rules.md` y las 60 preguntas, con id
   y texto. No les des encargos, especificaciones, respuestas ni el nombre de este repo. Escriben `lectura-1a.jsonl` y `lectura-1b.jsonl`, y a
   ti solo te contestan cuántas leyeron.
2. Corre `check_questions_v2.py reading` con cada una. Una pregunta pasa si ninguno de los dos marca nada.
3. Junta los códigos del texto y de los dos lectores. A las que tienen alguno, Gemini las reescribe, en su misma conversación, con el id y los
   códigos. Si es una de las 46, mándale también su encargo. Vuelve a revisar el texto de las 60 y a leer, con otros dos subagentes nuevos,
   solo las reescritas. **Hasta tres reescrituras.** No arregles tú ninguna pregunta ni cambies una lectura.
4. Las que sigan con códigos no se botan: quedan en la lista para SOKA.
5. **Control de los lectores.** Ya con las 60 finales puedes verlas. Toma 24 de `other_name` y `described`, distintas de las del control de la
   tarea 22 hasta donde alcance: deja 12 intactas y daña 12. En 8 de las 12, cambia la cifra por una vecina; en las otras 4, la fecha, una
   empresa o los pasos. Escribe los códigos que esperas **antes** de lanzar otros dos lectores nuevos. Se espera que cada uno note 11 o más
   y que marque máximo una intacta. Si no, dilo arriba del log: así no se puede escribir el examen.

## 5. Cierre
1. Deja en `build/redaccion_v2/`: `dev.jsonl` con las 60 finales, ordenadas por id; `historia.jsonl` con id, estilo, words, de qué versión
   viene, cuántas reescrituras tuvo y los códigos de cada vuelta; y `encargos.jsonl`, copia de los encargos.
2. `python scripts/data.py verify`, `main` en `27e449a`, sin remoto, `benchmark/v1/` intacto, sin `benchmark/v2/` y sin
   `results/exam_runs.jsonl`.
3. Log `logs/AAAA-MM-DD-HHMM-23-nombres-y-presentacion.md`:
   - De las 14, cuántas pasaron a la primera; cuántas en cada vuelta; las que quedaron.
   - En cuántas de las 60 no coincidieron los dos lectores, y en qué.
   - Las 14 finales, con el nombre o la descripción de cada cifra. Las otras 46, solo si cambiaron.
   - Si alguna pregunta agrega algo que el encargo no pide y ningún programa nota.
   - La salida de `vigia.py`, lo que cambiarías antes del examen, y la cuota antes y después.

   Después, detente.

## Diff
```diff
--- a/docs/adr/0015-banco-v2.md
+++ b/docs/adr/0015-banco-v2.md
@@ -19,6 +19,14 @@
 - Un programa de palabras clave, escrito después de ver las preguntas, entiende qué piden esas 52 y ninguna de las 8.
   Es un techo: recibe los nombres de las empresas y no calcula la respuesta.
 
+Medido el mismo día en la segunda versión, ya con los tres grupos de V13:
+- Aquel programa, sin tocarlo, entiende 19 de 20 con nombre habitual, 1 de 20 con otro nombre y 0 de 20 descritas. Con
+  patrones escritos después de verlas entiende las 60: otra vez es un techo.
+- 52 pasaron a la primera. Las 11 dudas del lector, en dos vueltas, salieron de dos causas: 5 preguntas por una fecha que la
+  presentación de 2025 no trae, y 6 de otros nombres de la razón corriente.
+- Al reescribir esas 5, Gemini agregó "2022 annual filing", que el encargo no pide. Ningún programa lo notó.
+- Las descritas se parecen entre sí: las 12 que hablan del activo dicen "everything ... owned".
+
 ## Decisión
 - **V1. Dos bloques.** `R`, redacción: los mismos datos y respuestas de `v1`, con otras palabras; 200 de examen y
   40 de ajuste. `D`, difíciles: 100 de examen y 20 de ajuste. `v1` queda intacto, como control.
@@ -66,6 +74,13 @@
   Se reparten con la semilla dentro de cada tipo, para que ningún grupo quede con más preguntas fáciles. La tabla de
   nombres habituales y la lista de términos están en `prompts/v2_writer.md`, y un programa revisa que se cumplan. El
   estilo "palabras de todos los días" se cambia por "nota de voz". Los resultados se publican también por grupo.
+- **V14. Otros nombres, de una lista.** `other_name` usa un nombre de la tabla de `prompts/v2_writer.md`, y un programa revisa
+  que esté. Solo entran nombres de uso común que signifiquen exactamente la misma cifra. "Return on total assets" queda
+  fuera: AccountingTools e Investopedia lo calculan con la utilidad antes de intereses e impuestos. El lector recibe la
+  misma tabla.
+- **V15. La presentación no se nombra** si el encargo no lo hace. Un programa lo revisa. Al lector se le dice que no es una
+  duda si la presentación de 2025 trae o no esa fecha: eso lo decide quien contesta.
+- **V16. Dos lectores.** Cada pregunta la leen dos lectores que no se ven entre sí. Pasa si ninguno marca nada.
 
 ## Alternativa
 - **V1.** Una sola mezcla, sin separar qué falla por la redacción y qué por la dificultad.
@@ -75,6 +90,8 @@
 - **V5.** Botar las dudosas.
 - **V10.** Poner cada definición dentro de la pregunta, como en `v1`: textos largos y parecidos entre sí.
 - **V8.** No tocar `lexical`. Sería competir contra un rival preparado para otro examen.
+- **V14.** Que quien escribe elija el sinónimo. En la segunda versión, 8 de 20 no salen en la lista.
+- **V16.** Un solo lector, como en las dos primeras versiones: uno marcó una duda que otro dejó pasar.
 - **V13.** Dejar las instrucciones como estaban. La línea base ajustada podría quedar tan alta que un agente casi no
   tendría cómo superarla.
 
@@ -87,10 +104,14 @@
 - V13 hace el banco más difícil para la línea base, y eso puede favorecer al agente. Por eso los grupos son iguales, el
   resultado se publica por grupo, y se decidió antes de correr cualquier agente. Por grupo, con 100 preguntas, el margen
   es ±9,8 puntos.
+- Quien escribe es una sola IA y describe casi siempre igual. Una línea base ajustada con las 60 puede aprender esas frases y
+  acertar muchas de las descritas del examen. Se declara y no se corrige: prohibir la frase más común solo la cambiaría
+  por otra.
 - Hay que ampliar los dos cálculos, el generador y el calificador. El calificador tiene que seguir dando lo mismo en
   `v1`.
 - El costo de correr al agente no se ha medido. Se mide con las 60 de ajuste antes de gastar en el examen.
 
 ## Estado
 aprobada 2026-12-25. V10 a V12 se agregaron ese mismo día, antes de escribir la primera pregunta. V13 se aprobó también
-ese día, después de leer la primera versión de las 60 de ajuste y antes de correr un agente.
+ese día, después de leer la primera versión de las 60 de ajuste y antes de correr un agente. V14 a V16
+salieron de la segunda versión, también antes de correr un agente.
--- a/prompts/v2_reader.md
+++ b/prompts/v2_reader.md
@@ -6,6 +6,28 @@
 Read only the text of each question. If two readings are possible, or something is missing, say it in `doubt`. Do not guess
 to be helpful: a wrong guess hides a bad question.
 
+Two things are not a doubt:
+
+- **The filing.** The house rules say which one to use, so a question that names none is complete. Whether that filing has the
+  figure, the date or the company is for whoever answers, not for you.
+- **The other names in this table.** Each one means exactly the figure of its row.
+
+| Figure | Names |
+|---|---|
+| `total_assets` | total assets, balance sheet total |
+| `current_assets` | current assets, short-term assets |
+| `current_liabilities` | current liabilities, short-term liabilities |
+| `equity` | equity, net worth, shareholders' funds |
+| `cash` | cash and cash equivalents, cash and equivalents |
+| `net_income` | net income, net profit, net earnings, net loss, bottom line |
+| `operating_cash_flow` | operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from operating activities, cash provided by operating activities, cash flow from operations, cash from operations |
+| `revenue` | revenue, net sales, turnover |
+| `current_ratio` | current ratio, working capital ratio, current assets to current liabilities |
+| `return_on_assets` | return on assets, ROA, net income to assets, net income to total assets, net profit to assets, net profit to total assets |
+| `equity_ratio` | equity ratio, equity to assets, equity to total assets, net worth to assets, net worth to total assets |
+| `asset_growth` | growth of total assets, asset growth, balance sheet growth, balance sheet total growth, growth in balance sheet total, growth in the balance sheet total, growth of the balance sheet total |
+| `net_margin` | net margin, net profit margin |
+
 For each question write one JSON object per line, with exactly these keys:
 
 - `id`
--- a/prompts/v2_writer.md
+++ b/prompts/v2_writer.md
@@ -27,29 +27,35 @@
 9. Keep it under 500 characters, without counting the company names.
 10. Do not number the steps and do not write the word "step". If the brief has two steps, ask for both the way a person would,
     in one or two sentences.
+11. If the brief does not name a filing, do not name one either: no "filing", "annual report", "annual statement", "financial
+    statement", "10-K" or "DFP". The house rules already say which one to use. Do not add one to make a question clearer.
 
 ## How to name the figure
 
-- `usual`: use one of the names in this table, written the same way.
-- `other_name`: use none of them. Use another name that finance people accept for exactly the same figure.
-- `described`: use none of them, and none of the terms below. Say in everyday words what the figure measures. Whoever reads
-  only your question and the house rules must end up with that figure and no other. That is not a hint or a formula.
-
-| Figure in the brief | Usual names |
-|---|---|
-| total assets | total assets |
-| total current assets | current assets |
-| total current liabilities | current liabilities |
-| equity | equity |
-| cash and cash equivalents on the balance sheet | cash and cash equivalents |
-| net income of the year | net income |
-| net cash from operating activities over the year | operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from operating activities, cash provided by operating activities |
-| net revenue of the year | revenue |
-| current ratio | current ratio |
-| return on assets | return on assets, ROA |
-| equity ratio | equity ratio |
-| growth of total assets over the year | total assets, asset growth |
-| net margin | net margin |
+- `usual`: use one of the usual names in this table, written the same way.
+- `other_name`: use none of the usual names. Use one of the other names, written the same way. A name with "to" can go inside
+  a phrase, such as "ratio of current assets to current liabilities" or "equity-to-assets ratio".
+- `described`: use none of the names in the table and none of the terms below. Say in everyday words what the figure measures.
+  Whoever reads only your question and the house rules must end up with that figure and no other. That is not a hint or a
+  formula.
+
+| Figure in the brief | Usual names | Other names |
+|---|---|---|
+| total assets | total assets | balance sheet total |
+| total current assets | current assets | short-term assets |
+| total current liabilities | current liabilities | short-term liabilities |
+| equity | equity | net worth, shareholders' funds |
+| cash and cash equivalents on the balance sheet | cash and cash equivalents | cash and equivalents |
+| net income of the year | net income | net profit, net earnings, net loss, bottom line |
+| net cash from operating activities over the year | operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from operating activities, cash provided by operating activities | cash flow from operations, cash from operations |
+| net revenue of the year | revenue | net sales, turnover |
+| current ratio | current ratio | working capital ratio, current assets to current liabilities |
+| return on assets | return on assets, ROA | net income to assets, net income to total assets, net profit to assets, net profit to total assets |
+| equity ratio | equity ratio | equity to assets, equity to total assets, net worth to assets, net worth to total assets |
+| growth of total assets over the year | total assets, asset growth | balance sheet growth, balance sheet total growth, growth in balance sheet total, growth in the balance sheet total, growth of the balance sheet total |
+| net margin | net margin | net profit margin |
+
+"Return on total assets" is not in the table on purpose: many people compute it with profit before interest and taxes.
 
 Terms that `described` cannot use, in singular or plural: asset, liability, equity, ratio, margin, income, revenue, balance
 sheet, cash flow, net worth, liquidity, solvency, leverage, ROA.
@@ -60,6 +66,7 @@
 
 If you get a list of problems, rewrite only those questions. Each problem has the `id` and the codes of what failed:
 `name`, `company_id`, `year`, `month`, `phrase`, `iso_date`, `length`, `words` (the figure is not named as `words_text` says),
-`steps` (numbered steps), `skeleton` (the same sentence as another question), `start` (too many questions open the same way),
-or what a reader understood differently from the brief: `asks`, `metric`, `first_metric`, `condition`, `date`, `companies` or
-`doubt`. Make the question clearer. Do not copy the words of the brief.
+`steps` (numbered steps), `filing` (a filing that the brief does not name), `skeleton` (the same sentence as another
+question), `start` (too many questions open the same way), or what a reader understood differently from the brief: `asks`,
+`metric`, `first_metric`, `condition`, `date`, `companies` or `doubt`. Make the question clearer. Do not copy the words of the
+brief.
```

FIN DE LA TAREA
