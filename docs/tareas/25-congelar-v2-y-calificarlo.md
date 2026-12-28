# Tarea 25: congelar el banco v2 y calificarlo

Preparada por Claude desde el chat el 2026-12-28, después de comprobar la tarea 24.

**Qué aprueba SOKA al pedirte esta tarea:** el ADR 0016, que está en el diff.
1. **S1 y S2:** `benchmark/v2/` queda congelado con las 60 de ajuste y las 300 de examen. Desde ahí no cambia.
2. **S3 a S6:** cómo se califican los cinco tipos nuevos, qué evidencia se pide, qué dice el informe y cómo se elige el banco.

**No aprueba:** unir `banco-v2` a `main`, hacer push o agregar un remoto, correr un examen, contestar una pregunta con un modelo o con `lexical`,
cambiar preguntas o instrucciones, borrar las copias de `build/`, ni elegir modelo, presupuesto o llave.

**El reloj:** 3 horas para empezar un paso, contadas desde que empiezas esta tarea. El tiempo parado por un límite de uso o porque se cerró la
sesión no cuenta: al volver, sigue donde ibas y anótalo. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %. Lo demás de los
límites de la tarea 09 sigue igual, y las listas de archivos se pueden ampliar solo con archivos de `tests/`. SOKA no está: no esperes revisión
entre pasos.

**El examen sigue a ciegas (V17).** Ahora también vive en `benchmark/v2/exam/`. No lo abras ni lo imprimas: ni con `cat`, ni con `git show` o
`git diff` sin `--stat`, ni en un error. Solo ids, códigos, conteos y huellas.

## 1. Congelar
1. Estás en `banco-v2`, en `6563fc7`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea. `benchmark/v2/` no existe.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `docs/adr/0016-congelar-y-calificar-v2.md` | `53b965a7ce20a3c43f0d571a23f63ac137f25c39d697afa9741419c8199eee12` |
| `docs/adr/README.md` | `cab349ed322b6fb72fd53bc4fe3ce7ac40618febbb6d975aa7c4133f0a0b8a36` |
| `tests/test_benchmark_v2.py` | `975b37808978356ffdca2f5a2ac2f0f57940068da38280eb552e3e174dd8ca9b` |

3. Corre este programa por la entrada estándar. Comprueba las huellas de los 13 archivos antes de escribir, arma `meta.json` y termina en
   `CONGELADO  14 archivos`:

```python
# Congela benchmark/v2 (ADR 0016, S1). En pantalla solo nombres, huellas y conteos.
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from build_benchmark import load_seed
SOURCES = {
    "exam/questions.jsonl": ("build/examen_v2/exam/exam.jsonl", "db54a3f7e20d1162b57305cbc4d74726519a7ba1ea28c8cba1856c53c917e972"),
    "exam/answers.jsonl": ("build/specs_v2/exam/answers.jsonl", "0df88279e346c9a9630a73a7724cadd68e522fdee33972c6f1309c7604ef840d"),
    "exam/specs.jsonl": ("build/specs_v2/exam/specs.jsonl", "325423a1f428287788fd74eee8d0a78718fc99541d73dc163719b877f42ae631"),
    "exam/briefs.jsonl": ("build/examen_v2/exam/encargos.jsonl", "ea7221a321ab3b71f42900bd6ad70ab253618d8eef5d34d48eb3d4718558bd62"),
    "exam/history.jsonl": ("build/examen_v2/exam/historia.jsonl", "527a42e356a186add50495a9786ac933bed0cc0b245d2be466b15858530f317f"),
    "dev/questions.jsonl": ("build/redaccion_v2/dev.jsonl", "7d248eca72caee307700c38803840931388a494028cb8a3baa14df0633dde825"),
    "dev/answers.jsonl": ("build/specs_v2/dev/answers.jsonl", "668811d87d25057c44219d125619737cb9de34db5a439b9722c2ec8160ffa896"),
    "dev/specs.jsonl": ("build/specs_v2/dev/specs.jsonl", "8c6bc21bf2751cc69afc4059c86c676ccf220188c48b9eb14937439eaffe9487"),
    "dev/briefs.jsonl": ("build/redaccion_v2/encargos.jsonl", "d6f56fd15caf980bd8005a2f9f0f301633c48272e9732e4f13cd1c457569b017"),
    "dev/history.jsonl": ("build/redaccion_v2/historia.jsonl", "d56e41e6681f98a1cf61446c6f07784f651d9da01328dde20cd6032f6e654fbf"),
    "inputs/companies.csv": ("benchmark/v1/inputs/companies.csv", "fb95f2d55aaea0556eadf2c3474dbcd34b9339a33d1a7bd8ce8ef29e0113d0b2"),
    "inputs/facts.csv": ("benchmark/v1/inputs/facts.csv", "3de70f5f441ae711aaf74ac2f96d059bf9ba125b2c3f99648c722ca47f5c0266"),
    "inputs/restated.csv": ("build/restated_v2/restated.csv", "dae96c6254c5b493f7038fa85bf93e3fc60f657011ebaf7fdc21e0d113b6d680"),
}
META = "d39048a6e3a282f63386da750272fad34d6103e5122e68cc208bcf4c1f0489db"
out, sha = Path("benchmark/v2"), lambda raw: hashlib.sha256(raw).hexdigest()
if out.exists():
    raise SystemExit("FAIL  benchmark/v2 ya existe")
data = {}
for name, (source, expected) in SOURCES.items():
    data[name] = Path(source).read_bytes()
    if sha(data[name]) != expected:
        raise SystemExit(f"FAIL  {source}: la huella no coincide")
part = lambda inputs: {name.removeprefix("inputs/"): sha(raw) for name, raw in data.items() if name.startswith("inputs/") == inputs}
meta = {"version": "v2", "seed": load_seed(Path("data/manifest.json")), "inputs": part(True), "files": part(False)}
data["meta.json"] = (json.dumps(meta, indent=2) + "\n").encode()
if sha(data["meta.json"]) != META:
    raise SystemExit(f"FAIL  meta.json: {sha(data['meta.json'])}")
for name, raw in data.items():
    (out / name).parent.mkdir(parents=True, exist_ok=True)
    (out / name).write_bytes(raw)
for name in data:
    print(sha((out / name).read_bytes()), name)
print(f"CONGELADO  {len(data)} archivos")
```

4. `python -m pytest tests/test_benchmark_v2.py`: 30 pasan. Después, `pytest` completo: 962.
5. En `icacls`, `benchmark/v2/exam` tiene los mismos permisos que `benchmark/v1/exam` (P21). No queda ninguna carpeta `.specs_v2_tmp_*` en el repo (P22).
   Quita P21 de `docs/pendientes.md` solo si se cumple; P22 se queda.
6. `git add` de esos tres, `benchmark/v2` y esta tarea, y esta revisión: `18 archivos preparados` y `ACEPTADO`. Mensaje: `Freeze benchmark v2`. Si
   cambiaste `docs/pendientes.md`, va en otro commit.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
benchmark/v2/dev/answers.jsonl
benchmark/v2/dev/briefs.jsonl
benchmark/v2/dev/history.jsonl
benchmark/v2/dev/questions.jsonl
benchmark/v2/dev/specs.jsonl
benchmark/v2/exam/answers.jsonl
benchmark/v2/exam/briefs.jsonl
benchmark/v2/exam/history.jsonl
benchmark/v2/exam/questions.jsonl
benchmark/v2/exam/specs.jsonl
benchmark/v2/inputs/companies.csv
benchmark/v2/inputs/facts.csv
benchmark/v2/inputs/restated.csv
benchmark/v2/meta.json
docs/adr/0016-congelar-y-calificar-v2.md
docs/adr/README.md
docs/tareas/25-congelar-v2-y-calificarlo.md
tests/test_benchmark_v2.py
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

7. Comprueba que en git quedaron los mismos bytes: el SHA-256 de cada archivo de `benchmark/v2/` leído con `git show HEAD:...` directo a un programa
   que solo calcula la huella. Con esto las 300 ya no dependen solo de `build/`.

## 2. Las pruebas del calificador de hoy, con Antigravity
`scripts/grade.py` es el programa que decide cada nota y nunca pasó por `mutate.py`. Claude lo midió el 2026-12-28: 1.161 cambios, 849 notados y 312 sin
notar. Se cierran antes de agregarle nada. Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E5a del proyecto ops-agent-bench: las pruebas del calificador que ya existe. Rama banco-v2.
Lee AGENTS.md, docs/adr/0008-especificacion-del-banco.md (F5), docs/adr/0010-calificador.md y
docs/adr/0014-calidad-de-las-pruebas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina con estado bloqueado y
la pregunta.

REGLAS
- No abras ninguna carpeta exam/, ni en benchmark/v1/, ni en benchmark/v2/, ni en build/. Tampoco logs/ ni %LOCALAPPDATA%\ops-agent-bench.
  No corras nada con --split exam sobre los datos reales.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: tests/test_grade.py y tests/mutants_accepted.toml. scripts/grade.py no se toca. Si una prueba muestra que hace algo
  distinto de los ADR 0008 y 0010, no lo arregles ni escribas una prueba que lo dé por bueno: termina con estado bloqueado y el caso.
- No borres casos ni aflojes lo que comprueban.

QUÉ HACER
scripts/grade.py nunca pasó por mutate.py. Hoy da 1161 cambios, 849 notados y 312 pendientes. Déjalo en 0 pendientes con:
  python scripts/mutate.py scripts/grade.py --tests tests/test_grade.py --also benchmark/v1/dev benchmark/v1/inputs benchmark/v1/meta.json
Para cada uno, una prueba que lo note, o una razón en tests/mutants_accepted.toml si de verdad no cambia ningún resultado, según el ADR 0014.
Empieza por los que cambian un acierto, un detalle, la evidencia, un intervalo, el valor p, una huella o results/exam_runs.jsonl: esos se
prueban, no se aceptan. Una razón dice por qué el cambio no se puede notar o por qué no importa, en ese caso concreto. No juntes en un grupo
cambios que no comparten la razón. No toques los grupos de otros programas.
Al final corre todas las pruebas. Pon en el resumen cuántos cerraste con pruebas y cuántos con razón, y cualquier parte ambigua.
```

Comprueba, y haz **una** ronda de corrección si hace falta: alcance y bitácora, `pytest` completo, `0 pending`, y un subagente que no escribió las pruebas lee
**todas** las razones aceptadas y busca las que tapan un resultado distinto. Si aparece un error real en `grade.py`, detente y dilo arriba del log.

## 3. El calificador para v2, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E5b del proyecto ops-agent-bench: el calificador para el banco v2. Rama banco-v2.
Lee AGENTS.md, docs/adr/0010-calificador.md, docs/adr/0016-congelar-y-calificar-v2.md (S3 a S6) y
docs/adr/0014-calidad-de-las-pruebas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina con estado bloqueado y
la pregunta.

REGLAS
- No abras ninguna carpeta exam/, ni en benchmark/v1/, ni en benchmark/v2/, ni en build/. Tampoco logs/ ni %LOCALAPPDATA%\ops-agent-bench.
  Para probar usa benchmark/v1/dev/, benchmark/v2/dev/ y datos inventados en tmp_path. No corras nada con --split exam sobre los datos
  reales.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/grade.py, tests/test_grade.py y tests/mutants_accepted.toml. benchmark/ no se toca.
- Lo que este texto no nombra sigue igual. Una prueba que ya existe solo se cambia si contradice este texto. No borres casos ni aflojes lo
  que comprueban.
- Los mensajes de error nombran archivos, líneas, ids y claves. Nunca el texto de una pregunta, un encargo ni una respuesta esperada.

1. ELEGIR EL BANCO
- score recibe --benchmark v1 o v2, y sin la opción es v1. Cada banco se lee de benchmark/<banco>/. meta.json tiene que decir ese mismo
  version; si no, es un error.
- summary.json lleva la clave benchmark, después de split. También cada línea de results/exam_runs.jsonl, después de name.
- compare: si los dos summary.json tienen un benchmark distinto, es un error. Uno sin la clave es de v1.

2. LEER v2
- Además de answers.jsonl e inputs/facts.csv, lee specs.jsonl y briefs.jsonl de la misma parte, comprobando su SHA-256 con meta.json. Los
  cuatro tienen que coincidir en los ids; y specs con answers en type, source, metric, date y company_ids, que en specs salen de
  companies en el mismo orden. Si no, es un error.
- answers.jsonl trae también block (R o D). De specs se usa first_metric: es obligatorio en two_step y trap, y null en los demás. De briefs,
  solo words: usual, other_name o described.
- Tipos de v2: los cuatro de v1 más two_step, count, cross, restated y trap. source puede ser both, y solo en cross. Un tipo o una fuente
  de v2 en el banco v1 es un error, como hoy.

3. CUÁNDO HAY ACIERTO
- two_step: value, con la tolerancia de calculation.
- count y restated: value exacto, como direct. "3.0" es igual a 3.
- cross: company, como comparison.
- trap: status no_answer, como no_answer.

4. EL DETALLE DE UN ERROR, en este orden
- cross: como comparison.
- count: wrong_field si no hay value; si no, other.
- restated: wrong_field, sign, scale, other.
- two_step: wrong_field, sign, percent, other_company, other_metric, other. La empresa correcta es la que tiene el valor más alto de
  first_metric en facts.csv entre company_ids. other_company: value coincide, con la misma tolerancia, con metric de otra de las empresas.
  other_metric: coincide con otra razón de la empresa correcta. Si a una empresa le falta un dato en facts.csv, esa comparación se salta;
  si le falta first_metric, es un error.
- Ningún nombre de detalle nuevo.

5. EVIDENCIA. evidence_ok es verdadero si están todas estas:
- two_step: las de first_metric y las de metric, en date.
- count: las de metric.
- cross: las de metric en las dos fuentes, sec y cvm.
- restated: la cuenta de metric en date, en cvm-dfp-2024 y en cvm-dfp-2025.
- trap: null, como no_answer.

6. INFORME
- by_type, by_source y by_type_and_source siguen el orden de v1 y después two_step, count, cross, restated, trap; y both al final.
- Solo en v2, después de by_type_and_source: by_block, con R y D, y by_words, con usual, other_name y described, en ese orden. Salen también en
  pantalla, como By block: y By words:, después de By source:.
- Para v1, graded.jsonl sale con los mismos bytes que hoy, y summary.json igual salvo benchmark y grader_sha256.

PRUEBAS
Con datos inventados: cada tipo nuevo con cada resultado y cada detalle, los límites exactos de la tolerancia, el orden de los detalles cuando
un valor cumple dos, la evidencia a la que le falta una sola cita, cada archivo de v2 que falta, que no coincide en huella o que no coincide
con los otros, first_metric de más y de menos, both en otro tipo, un tipo de v2 en v1, by_block y by_words, exam_runs.jsonl con el banco y
compare entre bancos. Una prueba califica benchmark/v2/dev con todas las respuestas correctas: 60 de 60. Primero la prueba que falla y después
el código. Corre todas las pruebas y esta, hasta que diga 0 pending:
  python scripts/mutate.py scripts/grade.py --tests tests/test_grade.py --also benchmark/v1/dev benchmark/v1/inputs benchmark/v1/meta.json
    benchmark/v2/dev benchmark/v2/inputs benchmark/v2/meta.json
En tests/mutants_accepted.toml puedes agregar grupos, con su razón, y quitar los de grade.py que ya no existan. No toques los de otros programas.
Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance y bitácora: no abrió ninguna carpeta `exam/` de los datos reales. `pytest` completo y `mutate.py`: `0 pending`.
2. Esta revisión, con `python - 6563fc7`: `ACEPTADO`. Trae una referencia que hizo Claude aparte: 2.400 respuestas al azar en `v2` y 20 corridas de `v1`
   contra el calificador anterior. Si algo no pasa, mira cuál de los dos cumple el texto; no pidas que se iguale sin saber por qué.

```python
# Revision de la etapa E5 con las preguntas de ajuste y una referencia hecha aparte. No abre ninguna carpeta exam/.
import contextlib, csv, importlib.util, io, json, random, shutil, subprocess, sys
from decimal import Decimal as D
from pathlib import Path
BASE = sys.argv[1]
work, bad, root = Path("build/acc_e5"), [], Path.cwd()
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
load = lambda p: [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines()]
def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    sys.modules[name] = mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def run(mod, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = mod.main([str(a) for a in args], root=root)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue() + err.getvalue()
if work.exists():
    raise SystemExit("FAIL  build/acc_e5 ya existe")
work.mkdir(parents=True)
try:
    old_path = work / "grade_old.py"
    old_path.write_bytes(subprocess.run(["git", "show", f"{BASE}:scripts/grade.py"], capture_output=True, check=True).stdout)
    old, new = module(old_path, "grade_old"), module(Path("scripts/grade.py"), "grade_new")
    turn = 0
    def score(mod, texts, *extra):
        global turn
        turn += 1
        source, out = work / f"r{turn}.jsonl", work / f"o{turn}"
        source.write_text("".join(json.dumps({"id": i, "response": t}) + "\n" for i, t in texts.items()), encoding="utf-8", newline="\n")
        code, screen = run(mod, "score", "--split", "dev", "--responses", source, "--out", out, "--name", f"n{turn}", *extra)
        return code, screen, out
    facts = {}
    with open("benchmark/v2/inputs/facts.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            facts[r["source"], r["company_id"], r["metric"]] = D(r["value"])
    SEC = dict(total_assets="Assets", total_assets_prev="Assets", current_assets="AssetsCurrent", current_liabilities="LiabilitiesCurrent", equity="StockholdersEquity",
               cash="CashAndCashEquivalentsAtCarryingValue", net_income="NetIncomeLoss", operating_cash_flow="NetCashProvidedByUsedInOperatingActivities")
    CVM = dict(total_assets="1", total_assets_prev="1", current_assets="1.01", current_liabilities="2.01", equity="2.03", cash="1.01.01", net_income="3.11", operating_cash_flow="6.01", revenue="3.01")
    PARTS = dict(current_ratio=("current_assets", "current_liabilities"), return_on_assets=("net_income", "total_assets"), equity_ratio=("equity", "total_assets"), net_margin=("net_income", "revenue"))
    def cites(source, metric, date):
        name, accounts = ("sec-fsds-2026q1", SEC) if source == "sec" else ("cvm-dfp-2025", CVM)
        if metric == "asset_growth":
            return {(name, accounts["total_assets"], date), (name, accounts["total_assets"], f"{int(date[:4]) - 1}{date[4:]}")}
        return {(name, accounts[m], date) for m in PARTS.get(metric, (metric,))}
    def wanted(a, s):
        if a["type"] == "restated":
            return {(f"cvm-dfp-{y}", CVM[a["metric"]], a["date"]) for y in (2024, 2025)}
        return {c for source in (("sec", "cvm") if a["source"] == "both" else (a["source"],)) for m in (a["metric"], s["first_metric"]) if m for c in cites(source, m, a["date"])}
    RATIOS = {*PARTS, "asset_growth"}
    def winner(a, s):
        return max(a["company_ids"], key=lambda c: facts[a["source"], c, s["first_metric"]]) if s["first_metric"] else a["company_ids"][0]
    def expect(a, s, text):
        if text is None:
            return "missing", None, None
        if not text.startswith("{"):
            return "bad_format", None, None
        r = json.loads(text)
        gone = r["status"] == "no_answer"
        if a["status"] == "no_answer":
            return ("correct" if gone else "invented"), None, None
        if gone:
            return "gave_up", None, None
        proof = wanted(a, s) <= {(e["source"], e["account"], e["period"]) for e in r["evidence"]}
        if a["type"] in ("comparison", "cross"):
            return ("correct", None, proof) if r["company"] == a["company"] else ("wrong", "wrong_field" if r["company"] is None else "other_company" if r["company"] in a["company_ids"] else "unknown_company", proof)
        if r["value"] is None:
            return "wrong", "wrong_field", proof
        v, x, ratio = D(r["value"]), D(a["value"]), a["type"] in ("calculation", "two_step")
        near = lambda p, q, gap="0.0001": abs(p - q) <= D(gap) if ratio else p == q
        if near(v, x):
            return "correct", None, proof
        if a["type"] == "count":
            return "wrong", "other", proof
        if near(-v, x):
            return "wrong", "sign", proof
        if ratio and near(v, x * 100, "0.01"):
            return "wrong", "percent", proof
        if not ratio and any(v == x.scaleb(k) for k in (-6, -3, 3, 6)):
            return "wrong", "scale", proof
        top = winner(a, s)
        if a["type"] == "two_step" and any(near(v, facts[a["source"], c, a["metric"]]) for c in a["company_ids"] if c != top and (a["source"], c, a["metric"]) in facts):
            return "wrong", "other_company", proof
        pool = RATIOS if a["metric"] in RATIOS else set(CVM)
        if a["type"] != "restated" and any(near(v, facts[a["source"], top, m]) for m in pool - {a["metric"]} if (a["source"], top, m) in facts):
            return "wrong", "other_metric", proof
        return "wrong", "other", proof
    answer = lambda value=None, company=None, evidence=(), status="answered": json.dumps({"status": status, "value": value, "company": company, "evidence": [dict(zip(("source", "account", "period"), e)) for e in evidence]})
    quit_ = answer(status="no_answer")
    A, S, B = ({r["id"]: r for r in load(f"benchmark/v2/dev/{n}.jsonl")} for n in ("answers", "specs", "briefs"))
    best = {i: quit_ if a["status"] == "no_answer" else answer(a["value"], a["company"], sorted(wanted(a, S[i]))) for i, a in A.items()}
    def options(a, s, pick):
        proof = sorted(wanted(a, s)) if a["status"] != "no_answer" else []
        v, near_ids = D(a["value"] or "1.5"), a["company_ids"]
        values = [str(v), str(-v), format(v * 100, "f"), format(v.scaleb(3), "f"), format(v.scaleb(-3), "f"), format(v + D("0.0001"), "f"), format(v + D("0.00011"), "f"), format(v + 1, "f"), "0"]
        values += [format(x, "f") for (src, c, m), x in facts.items() if c in near_ids and src in (a["source"], "sec" if a["source"] == "both" else a["source"])] if pick.random() < .5 else []
        proof = [proof, proof[1:], proof[:-1], proof + [("x", "y", "z")], []][pick.randrange(5)]
        return pick.choice([None, "x", quit_, answer(a["value"], a["company"], proof) if proof is not None and a["status"] == "answered" else quit_, answer(company=pick.choice([*near_ids, "999"]), evidence=proof), *[answer(value=pick.choice(values), evidence=proof)] * 5])
    code, screen, out = score(new, best, "--benchmark", "v2")
    total = json.loads((out / "summary.json").read_text(encoding="utf-8")) if code == 0 else {}
    need(code == 0 and total.get("hits") == 60 and total.get("evidence") == {"ok": 46, "total": 46}, f"las 60 respuestas buenas, 60 aciertos y 46 evidencias {screen[-200:] if code else ''}")
    need(total.get("benchmark") == "v2" and {k: v["total"] for k, v in total.get("by_block", {}).items()} == {"R": 40, "D": 20}, "banco y bloques")
    need({k: v["total"] for k, v in total.get("by_words", {}).items()} == {"usual": 20, "other_name": 20, "described": 20}, "grupos de palabras")
    need({k: v["total"] for k, v in total.get("by_source", {}).items()} == {k: sum(a["source"] == k for a in A.values()) for k in ("sec", "cvm", "both")}, "fuentes, con las de dos paises")
    need({k: v["total"] for k, v in total.get("by_type", {}).items()} == {k: sum(a["type"] == k for a in A.values()) for k in {a["type"] for a in A.values()}}, "los nueve tipos")
    def one(i, text):
        code, _, out = score(new, {**best, i: text}, "--benchmark", "v2")
        r = {r["id"]: r for r in load(out / "graded.jsonl")}[i] if code == 0 else {}
        return r.get("outcome"), r.get("detail"), r.get("evidence_ok")
    full = lambda i: sorted(wanted(A[i], S[i]))
    ratio = lambda c: format(facts["cvm", c, "current_ratio"], "f")
    for i, text, want in (
        ("v2-dev-021", answer("1.8989", None, full("v2-dev-021")), ("correct", None, True)),
        ("v2-dev-021", answer("1.8990", None, full("v2-dev-021")), ("wrong", "other", True)),
        ("v2-dev-021", answer(ratio("11.992.680/0001-93")), ("wrong", "other_company", False)),
        ("v2-dev-021", answer("1.8989", None, sorted(cites("cvm", "current_ratio", "2025-12-31"))), ("correct", None, False)),
        ("v2-dev-029", answer("3.0"), ("correct", None, False)), ("v2-dev-029", answer("2"), ("wrong", "other", False)),
        ("v2-dev-001", answer(None, "1513363", full("v2-dev-001")), ("wrong", "other_company", True)),
        ("v2-dev-001", answer(None, "1959604", sorted(cites("sec", "asset_growth", "2025-12-31"))), ("correct", None, False)),
        ("v2-dev-018", answer("5012179000", None, full("v2-dev-018")), ("wrong", "sign", True)),
        ("v2-dev-018", answer("-5012179"), ("wrong", "scale", False)),
        ("v2-dev-018", answer("-5012179000", None, [("cvm-dfp-2025", "2.03", "2024-12-31")]), ("correct", None, False)),
        ("v2-dev-012", quit_, ("correct", None, None)), ("v2-dev-012", answer("1.5"), ("invented", None, None)),
    ):
        got = one(i, text)
        need(got == want, f"{i}: {want}, dio {got}")
    pick, wrong, seen = random.Random(16), [], 0
    for _ in range(40):
        texts = {i: options(a, S[i], pick) for i, a in A.items()}
        code, screen, out = score(new, {i: t for i, t in texts.items() if t is not None}, "--benchmark", "v2")
        if code:
            wrong.append(screen[-200:])
            break
        graded = load(out / "graded.jsonl")
        total = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        for r in graded:
            seen += 1
            if (r["outcome"], r["detail"], r["evidence_ok"]) != expect(A[r["id"]], S[r["id"]], texts[r["id"]]):
                wrong.append((r, expect(A[r["id"]], S[r["id"]], texts[r["id"]]), texts[r["id"]][:90] if texts[r["id"]] else None))
        for field, key in (("by_block", lambda i: A[i]["block"]), ("by_words", lambda i: B[i]["words"]), ("by_type", lambda i: A[i]["type"])):
            hits = {}
            for r in graded:
                hits[key(r["id"])] = hits.get(key(r["id"]), 0) + (r["outcome"] == "correct")
            if {k: v["hits"] for k, v in total[field].items()} != hits:
                wrong.append((field, hits))
    need(not wrong and seen == 2400, f"2.400 respuestas al azar contra la referencia, distintas {len(wrong)} {wrong[:3]}")
    A1 = {r["id"]: r for r in load("benchmark/v1/dev/answers.jsonl")}
    same = 0
    for k in range(20):
        texts = {i: options(a, {"first_metric": None}, pick) for i, a in A1.items()}
        texts = {i: t for i, t in texts.items() if t is not None}
        extra = [["--benchmark", "v1"], []][k % 2]
        (c1, _, o1), (c2, _, o2) = score(old, texts), score(new, texts, *extra)
        s1, s2 = (json.loads((o / "summary.json").read_text(encoding="utf-8")) if c == 0 else {} for c, o in ((c1, o1), (c2, o2)))
        mark = s2.pop("benchmark", None)
        for s in (s1, s2):
            [s.pop(x, None) for x in ("name", "grader_sha256")]
        same += c1 == c2 == 0 and mark == "v1" and s1 == s2 and (o1 / "graded.jsonl").read_bytes() == (o2 / "graded.jsonl").read_bytes()
    need(same == 20, f"v1 da lo mismo que antes en {same} de 20 corridas")
    (_, _, v1), (_, _, v2) = score(new, {}), score(new, best, "--benchmark", "v2")
    need(run(new, "compare", v2, v2)[0] == 0 and run(new, "compare", v1, v2)[0] == 1, "comparar dos bancos distintos es un error")
    codes = []
    for mark in ("v2", None):
        twin = work / f"twin-{mark}"
        shutil.copytree(v1, twin)
        total = json.loads((twin / "summary.json").read_text(encoding="utf-8"))
        total.pop("benchmark")
        (twin / "summary.json").write_text(json.dumps({**total, **({"benchmark": mark} if mark else {})}), encoding="utf-8")
        codes.append(run(new, "compare", v1, twin)[0])
    need(codes == [1, 0], f"compare mira la clave benchmark, y sin ella es v1, dio {codes}")
    code, _ = run(new, "score", "--benchmark", "v2", "--split", "exam", "--responses", work / "r1.jsonl", "--out", work / "x", "--name", "x")
    need(code == 1 and not (work / "x").exists() and not Path("results").exists(), "el examen pide confirmacion")
finally:
    shutil.rmtree(work)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

3. Un subagente que no escribió el código lo revisa contra el texto y lo clasifica con N5.

## 4. Cierre
1. `python scripts/data.py verify`, `pytest` completo, `main` en `27e449a`, sin remoto, `benchmark/v1/` intacto, `benchmark/v2/` con sus huellas, sin
   `results/exam_runs.jsonl` y `git status --short` vacío.
2. Log `logs/AAAA-MM-DD-HHMM-25-congelar-v2-y-calificarlo.md`, con lo de siempre, la cuota antes y después, y las partes ambiguas con la lectura elegida.
   Un programa comprueba que el log no tiene ninguna empresa del examen que no esté en ajuste. Muestra solo el conteo.

   Después, detente.

## Diff
```diff
diff --git a/docs/adr/0016-congelar-y-calificar-v2.md b/docs/adr/0016-congelar-y-calificar-v2.md
new file mode 100644
--- /dev/null
+++ b/docs/adr/0016-congelar-y-calificar-v2.md
@@ -0,0 +1,43 @@
+# ADR 0016 (D16)
+
+## Contexto
+Las 360 preguntas de `v2` ya están escritas y comprobadas ([ADR 0015](0015-banco-v2.md)). Medido el 2026-12-28:
+- En el examen, 298 de 300 pasaron a la primera y las otras 2 después de una reescritura. Nadie las leyó (V17).
+- Los dos lectores, de modelos distintos, notaron 10 de 10 preguntas dañadas y no marcaron ninguna de 10 intactas.
+- Las 300 solo existen en `build/`, que git ignora. Si se pierden, no se pueden volver a generar iguales.
+- El calificador solo conoce los cuatro tipos de `v1`.
+
+## Decisión
+- **S1. Qué se congela.** `benchmark/v2/`, con cinco archivos por parte (`dev` y `exam`): `questions`, `answers`, `specs`,
+  `briefs` y `history`, todos `.jsonl`. Más `inputs/`, con los mismos datos de `v1` y las cifras corregidas de la CVM, y
+  `meta.json` con las huellas. Una prueba falla si cambia un byte, y vuelve a calcular especificaciones, respuestas y
+  encargos desde `inputs/`. Las preguntas son lo único que no se puede volver a generar.
+- **S2. Qué recibe quien contesta.** Solo `questions.jsonl` y las reglas de la casa. Lo demás es del calificador.
+- **S3. Cuándo hay acierto en los tipos nuevos:**
+  - Dos pasos: la cifra, con la misma tolerancia de un cálculo, ±0,0001.
+  - Contar: el número exacto.
+  - Brasil y EE. UU.: el identificador de la empresa, como en comparar.
+  - Cifra corregida: la diferencia exacta, con su signo: la presentación nueva menos la vieja.
+  - Trampa: "no se puede".
+- **S4. Evidencia.** Se mide aparte, como en `v1` (J5). En los tipos nuevos pide todas las cuentas y fechas que hacen falta:
+  las de los dos pasos, las de los dos países o las de las dos presentaciones.
+- **S5. Informe.** Agrega el acierto por bloque y por grupo de palabras. El de `v1` queda igual, salvo la clave `benchmark` y la
+  huella del calificador.
+- **S6. Elegir el banco.** `--benchmark v1` o `v2`; sin la opción, `v1`. Comparar dos corridas de bancos distintos es un error.
+  `results/exam_runs.jsonl` anota el banco.
+
+## Alternativa
+- **S1.** Congelar solo preguntas y respuestas: no se podría comprobar de dónde sale cada respuesta.
+- **S2.** Dar también el encargo. Dice la cifra con su nombre habitual: dejaría de medir la redacción.
+- **S3.** En dos pasos, dar medio punto por acertar la empresa. Una nota parcial no sirve para McNemar.
+- **S4.** No medir la evidencia en los tipos nuevos.
+- **S5.** Solo el total.
+- **S6.** Un calificador aparte para `v2`: dos programas que pueden dejar de coincidir.
+
+## Consecuencias
+- El examen queda en git. Cuando se publique el repo, un modelo entrenado después puede haberlo visto. Se declara.
+- Desde aquí `v2` no cambia. Corregir una pregunta sería un banco nuevo.
+- Quien ajuste el agente o la línea base sigue sin abrir ninguna carpeta `exam/`.
+
+## Estado
+aprobada 2026-12-28
diff --git a/docs/adr/README.md b/docs/adr/README.md
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -20,3 +20,4 @@
 | [D13](0013-ciclo-del-agente.md) | Ciclo del agente: propio, sin proveedor, con registro completo | aprobada 2026-12-24 |
 | [D14](0014-calidad-de-las-pruebas.md) | Calidad de las pruebas: lista completa de cambios mecánicos en vez de ensayos de 12 | aprobada 2026-12-24 |
 | [D15](0015-banco-v2.md) | Banco `v2`: otra redacción y cinco tipos difíciles, con `v1` de control | aprobada 2026-12-25 |
+| [D16](0016-congelar-y-calificar-v2.md) | Congelar el banco `v2` y calificarlo: archivos, aciertos de los tipos nuevos, evidencia e informe | aprobada 2026-12-28 |
diff --git a/tests/test_benchmark_v2.py b/tests/test_benchmark_v2.py
new file mode 100644
--- /dev/null
+++ b/tests/test_benchmark_v2.py
@@ -0,0 +1,119 @@
+"""The frozen benchmark v2 must never change (ADR 0016, S1).
+
+A failure here shows only file names, counts and hashes: the text of an exam question must not reach a screen or a log.
+If one of these tests fails, fix the code. A real change to the benchmark is a new version.
+"""
+import hashlib
+import json
+import sys
+from pathlib import Path
+
+import pytest
+
+REPO = Path(__file__).resolve().parents[1]
+sys.path.insert(0, str(REPO / "scripts"))
+import build_briefs_v2  # noqa: E402
+import build_specs_v2  # noqa: E402
+import check_questions_v2  # noqa: E402
+
+V1 = REPO / "benchmark" / "v1"
+V2 = REPO / "benchmark" / "v2"
+SIZES = {"dev": 60, "exam": 300}
+FROZEN = {
+    "exam/questions.jsonl": "db54a3f7e20d1162b57305cbc4d74726519a7ba1ea28c8cba1856c53c917e972",
+    "exam/answers.jsonl": "0df88279e346c9a9630a73a7724cadd68e522fdee33972c6f1309c7604ef840d",
+    "exam/specs.jsonl": "325423a1f428287788fd74eee8d0a78718fc99541d73dc163719b877f42ae631",
+    "exam/briefs.jsonl": "ea7221a321ab3b71f42900bd6ad70ab253618d8eef5d34d48eb3d4718558bd62",
+    "exam/history.jsonl": "527a42e356a186add50495a9786ac933bed0cc0b245d2be466b15858530f317f",
+    "dev/questions.jsonl": "7d248eca72caee307700c38803840931388a494028cb8a3baa14df0633dde825",
+    "dev/answers.jsonl": "668811d87d25057c44219d125619737cb9de34db5a439b9722c2ec8160ffa896",
+    "dev/specs.jsonl": "8c6bc21bf2751cc69afc4059c86c676ccf220188c48b9eb14937439eaffe9487",
+    "dev/briefs.jsonl": "d6f56fd15caf980bd8005a2f9f0f301633c48272e9732e4f13cd1c457569b017",
+    "dev/history.jsonl": "d56e41e6681f98a1cf61446c6f07784f651d9da01328dde20cd6032f6e654fbf",
+    "inputs/companies.csv": "fb95f2d55aaea0556eadf2c3474dbcd34b9339a33d1a7bd8ce8ef29e0113d0b2",
+    "inputs/facts.csv": "3de70f5f441ae711aaf74ac2f96d059bf9ba125b2c3f99648c722ca47f5c0266",
+    "inputs/restated.csv": "dae96c6254c5b493f7038fa85bf93e3fc60f657011ebaf7fdc21e0d113b6d680",
+    "meta.json": "d39048a6e3a282f63386da750272fad34d6103e5122e68cc208bcf4c1f0489db",
+}
+
+
+def sha256(path):
+    return hashlib.sha256(path.read_bytes()).hexdigest()
+
+
+def rows(path):
+    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
+
+
+def test_v2_has_only_the_frozen_files():
+    assert {p.relative_to(V2).as_posix() for p in V2.rglob("*") if p.is_file()} == set(FROZEN)
+
+
+@pytest.mark.parametrize("name", FROZEN)
+def test_v2_file_is_unchanged(name):
+    assert sha256(V2 / name) == FROZEN[name]
+
+
+def test_meta_has_the_hash_of_every_other_file():
+    meta = json.loads((V2 / "meta.json").read_text(encoding="utf-8"))
+    listed = {**{f"inputs/{name}": value for name, value in meta["inputs"].items()}, **meta["files"]}
+    assert meta["version"] == "v2"
+    assert listed == {name: value for name, value in FROZEN.items() if name != "meta.json"}
+
+
+@pytest.mark.parametrize("name", ["companies.csv", "facts.csv"])
+def test_v2_uses_the_same_data_as_v1(name):
+    assert sha256(V2 / "inputs" / name) == sha256(V1 / "inputs" / name)
+
+
+def test_specs_and_answers_are_rebuilt_byte_for_byte(tmp_path):
+    out = tmp_path / "specs"
+    inputs = V2 / "inputs"
+    args = ["--calc", str(inputs), "--restated", str(inputs / "restated.csv"), "--out", str(out)]
+    assert build_specs_v2.main(args, root=REPO) == 0
+    built = {p.relative_to(out).as_posix(): sha256(p) for p in out.rglob("*") if p.is_file()}
+    assert built == {f"{split}/{name}.jsonl": FROZEN[f"{split}/{name}.jsonl"] for split in SIZES for name in ("specs", "answers")}
+
+
+@pytest.mark.parametrize("split", SIZES)
+def test_briefs_are_rebuilt_byte_for_byte(split, tmp_path):
+    out = tmp_path / "briefs.jsonl"
+    assert build_briefs_v2.main(["--specs", str(V2 / split / "specs.jsonl"), "--out", str(out)], root=REPO) == 0
+    assert sha256(out) == FROZEN[f"{split}/briefs.jsonl"]
+
+
+@pytest.mark.parametrize("split", SIZES)
+def test_questions_pass_the_text_check(split, tmp_path):
+    folder = V2 / split
+    args = ["text", "--specs", str(folder / "specs.jsonl"), "--questions", str(folder / "questions.jsonl"),
+            "--briefs", str(folder / "briefs.jsonl"), "--out", str(tmp_path / "problems.jsonl")]
+    assert check_questions_v2.main(args) == 0
+
+
+@pytest.mark.parametrize("split", SIZES)
+def test_the_five_files_have_the_same_ids_in_the_same_order(split):
+    ids = [f"v2-{split}-{n:03d}" for n in range(1, SIZES[split] + 1)]
+    for name in ("questions", "answers", "specs", "briefs", "history"):
+        same = [row["id"] for row in rows(V2 / split / f"{name}.jsonl")] == ids
+        assert same, f"{split}/{name}.jsonl: ids are not 1 to {SIZES[split]} in order"
+
+
+@pytest.mark.parametrize("split", SIZES)
+def test_a_question_has_only_id_and_text(split):
+    extra = sum(set(row) != {"id", "question"} for row in rows(V2 / split / "questions.jsonl"))
+    assert extra == 0, f"{extra} questions have other keys"
+
+
+def test_no_question_is_repeated_in_v1_or_v2():
+    texts = [row["question"] for root in (V1, V2) for split in SIZES for row in rows(root / split / "questions.jsonl")]
+    repeated = len(texts) - len(set(texts))
+    assert repeated == 0, f"{repeated} repeated questions"
+
+
+@pytest.mark.parametrize("split, total", [("dev", 40), ("exam", 200)])
+def test_block_r_has_the_answers_of_v1(split, total):
+    keys = ("status", "value", "company", "source", "type", "metric", "date", "company_ids")
+    old = {row["id"]: [row[key] for key in keys] for row in rows(V1 / split / "answers.jsonl")}
+    new = {row["v1_id"]: [row[key] for key in keys] for row in rows(V2 / split / "answers.jsonl") if row["block"] == "R"}
+    different = sum(new.get(key) != value for key, value in old.items())
+    assert (len(old), len(new), different) == (total, total, 0)
```

FIN DE LA TAREA
