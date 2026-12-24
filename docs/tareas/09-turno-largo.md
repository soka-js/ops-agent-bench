# Tarea 09: turno largo sin supervisión

Preparada por Claude desde el chat el 2026-12-24. SOKA sale 2 o 3 horas y autorizó avanzar lo más
posible: aprobó el calificador (J1 a J7) a las 10:35 y permitió que lo demás se decida de forma
provisional, para aprobarlo o rechazarlo al volver.

**Este turno cambia dos reglas de `CLAUDE.md`, solo mientras dura:** no te detengas a esperar revisión
entre etapas, y puedes tener varios paquetes seguidos. Lo demás sigue igual.

## Límites
**Permitido:** crear ramas locales, hacer commits en ellas, correr el carril con las tareas 10 a 13 y
crear logs.

**Prohibido, pase lo que pase:**
- Tocar `main`, unir ramas a ella, agregar un remoto o hacer push.
- Correr algo con `--split exam` o abrir `benchmark/v1/exam/`. `results/exam_runs.jsonl` no debe existir
  al final.
- Instalar algo, usar llaves, llamar a un modelo desde el código o gastar en otra cosa que el carril.
- Cambiar `benchmark/`, `data/`, `config/`, los scripts que ya existen o las revisiones de esta tarea.
- Corregir tú el código de Antigravity. Las correcciones se le piden a él.
- Borrar algo que no hayas creado en este turno.

**Para no pasarte:** anota la hora de inicio. No empieces una etapa nueva si pasaron 3 horas, o si
`-SoloCuota` muestra menos de 50 % en Gemini. En esos casos, ve al cierre.

## Preparación
1. `main` está en `34336e5` y `git status --short` solo muestra las tareas 09 a 13.
2. `git switch -c turno-1224`. Aplica el diff del final. Comprueba estos SHA-256:

| Archivo | SHA-256 |
|---|---|
| `docs/tareas/10-calificador.md` | `9a7c43e2a36bd15d0d7aa3d7a12611c9d6669527f72e94fefb3817d941339a5a` |
| `docs/tareas/11-datos-y-herramientas.md` | `b3c8c30f1e3081fe1d3f1257582e42595266ee0291e55f8760db32003b756001` |
| `docs/tareas/12-linea-base.md` | `f32e45a1f82674da914032441974cc8446e5d395709eaae0eaddacd457fdcef9` |
| `docs/tareas/13-ciclo-del-agente.md` | `04de52a0995ca03dc9f231084f11cdfab8afec188553f9c539b902085013852b` |
| `docs/adr/0010-calificador.md`, después del diff | `82c9aebe4c65cceb5e907a536d6d71a62f975536a22f1a89a4d2a6a0f5a2e898` |
| `docs/adr/0011-datos-y-herramientas.md`, después del diff | `46c117d2cb6f7704dbfa1eece45a2ec90581be405961ebd5837496b9fcd67a0c` |
| `docs/adr/0012-linea-base.md`, después del diff | `7f63f2edf12caf43fe46dfabea3044a8bc4ee8f67aa50e885090f746589f0eb8` |
| `docs/adr/0013-ciclo-del-agente.md`, después del diff | `176f39cda89cdf7e67aa5b0b6949893041b9652095707256ab9c591893776065` |
| `docs/adr/README.md`, después del diff | `d259458c970698698e4ff87312fdceed14a0f6140955b12b322abf89aace4aa3` |

3. `git add -A` y esta revisión por la entrada estándar. Debe terminar en `ACEPTADO`, con 10 archivos:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
docs/adr/0010-calificador.md
docs/adr/0011-datos-y-herramientas.md
docs/adr/0012-linea-base.md
docs/adr/0013-ciclo-del-agente.md
docs/adr/README.md
docs/tareas/09-turno-largo.md
docs/tareas/10-calificador.md
docs/tareas/11-datos-y-herramientas.md
docs/tareas/12-linea-base.md
docs/tareas/13-ciclo-del-agente.md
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

4. Commit: `Specify the grader, the shared tools, the baseline and the agent loop`. Si
   `git config user.email` no es `noreply` de GitHub, detente.

## Etapas
| Etapa | Rama nueva | Sale de | Tarea | Archivos permitidos |
|---|---|---|---|---|
| A | `calificador` | `turno-1224` | `10-calificador.md` | `scripts/grade.py`, `tests/test_grade.py` |
| B | `herramientas` | la última aprobada | `11-datos-y-herramientas.md` | `scripts/store.py`, `scripts/tools.py`, `tests/test_store.py`, `tests/test_tools.py` |
| C | `linea-base` | la última aprobada | `12-linea-base.md` | `scripts/baseline.py`, `tests/test_baseline.py` |
| D | `agente` | la última aprobada | `13-ciclo-del-agente.md` | `scripts/models.py`, `scripts/agent.py`, `prompts/agent_v1.md`, `tests/test_agent.py`, `.gitignore` |

**Si una etapa no se aprueba:** B se hace aunque falle A, desde `turno-1224`. C necesita A y B. D
necesita A y B, pero no C. Lo que no se pueda hacer, se salta y se anota.

### Qué hacer en cada etapa
1. Mira la hora y la cuota. Crea la rama.
2. Corre el carril con la skill `carril-antigravity`: `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin
   `-Escalar`.
3. Si el estado es `bloqueado`, no respondas la pregunta: anótala y la etapa queda sin aprobar. Si es
   `incompleto`, sigue la conversación una vez.
4. Verifica, siempre tú y sin usar las salidas de Antigravity:
   - `git diff --name-only` contra la rama de origen: solo los archivos permitidos. `git status --short`
     vacío.
   - En la bitácora, ninguna acción abrió `benchmark/v1/exam/` ni `logs/`.
   - `python -m pytest` completo. `python scripts/data.py verify` una vez, al final del turno.
   - La revisión de la etapa, por la entrada estándar: `ACEPTADO`.
   - Un subagente que no escribió el código lo revisa contra la tarea y el ADR. Solo errores reales, con
     un caso que falle.
   - Otro subagente repite el ensayo de errores a propósito: copia el código a `build/mut/`, rompe 12
     reglas distintas de la tarea, una por una, y anota cuáles notan las pruebas. Luego borra la copia.
5. **Se aprueba** si todo lo anterior pasa, no hay errores reales confirmados por ti y las pruebas
   detectan al menos 11 de los 12.
6. Si no, haz **una** ronda de corrección: sigue la misma conversación del carril con los fallos
   literales y vuelve a verificar todo. Si sigue sin pasar, queda sin aprobar.
7. Si crees que el error está en la revisión y no en el código, no la cambies: anota por qué, con la
   prueba. La etapa queda "por decidir" y cuenta como aprobada solo si todo lo demás pasa.
8. Escribe el log de la etapa: `logs/AAAA-MM-DD-HHMM-NN-<tarea>.md`, con `RESULTADO_CARRIL`, cuota,
   minutos, salidas literales, hallazgos y ambigüedades. Hazlo antes de empezar la siguiente.

### Antes de la revisión de B
Construye el almacén: `python scripts/store.py --out build/store.duckdb`. Anota cuánto tarda y cuánto
pesa. C y D lo necesitan.

### Revisión de la etapa A
```python
# Revision de caja negra del calificador, sobre las 40 de ajuste.
import json, shutil, subprocess, sys
from decimal import Decimal
from pathlib import Path
work = Path("build/acc_grade")
if work.exists():
    raise SystemExit("FAIL  build/acc_grade ya existe")
work.mkdir(parents=True)
truth = [json.loads(x) for x in Path("benchmark/v1/dev/answers.jsonl").read_text(encoding="utf-8").splitlines()]
bad = []
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
def run(*args):
    return subprocess.run([sys.executable, "-X", "utf8", "scripts/grade.py", *args], capture_output=True, text=True, encoding="utf-8")
def reply(status="answered", value=None, company=None, evidence=()):
    return json.dumps({"status": status, "value": value, "company": company, "evidence": list(evidence)})
def right(a):
    return reply(a["status"], a["value"], a["company"])
def score(name, replies, *extra):
    file = work / f"{name}.jsonl"
    file.write_text("".join(json.dumps(r) + "\n" for r in replies), encoding="utf-8", newline="\n")
    p = run("score", "--split", "dev", "--responses", str(file), "--out", str(work / name), "--name", name, *extra)
    if p.returncode:
        return p, None, None
    graded = {r["id"]: r for r in map(json.loads, (work / name / "graded.jsonl").read_text(encoding="utf-8").splitlines())}
    return p, json.loads((work / name / "summary.json").read_text(encoding="utf-8")), graded
try:
    by = {t: [a for a in truth if a["type"] == t] for t in ("direct", "calculation", "comparison", "no_answer")}
    full = [{"id": a["id"], "response": right(a)} for a in truth]
    _, s, g = score("perfect", full)
    need(s and s["hits"] == 40 and s["total"] == 40 and all(r["outcome"] == "correct" for r in g.values()), "todo correcto: 40 de 40")
    _, s, g = score("floor", [{"id": a["id"], "response": reply("no_answer")} for a in truth])
    need(s and s["hits"] == 10 and s["outcomes"]["gave_up"] == 30 and s["outcomes"]["invented"] == 0, "siempre no_answer: 10 de 40 y 30 gave_up")
    d, c, m, n = by["direct"], by["calculation"], by["comparison"], by["no_answer"]
    D = Decimal
    plan = {
        d[0]["id"]: (reply(value=str(D(d[0]["value"]) / 1000)), "wrong", "scale"),
        d[1]["id"]: (reply(value=str(-D(d[1]["value"]))), "wrong", "sign"),
        d[2]["id"]: (reply(value=str(D(d[2]["value"]) + 1)), "wrong", "other"),
        d[3]["id"]: (reply(value=d[3]["value"] + ".00"), "correct", None),
        d[4]["id"]: (reply(value=f"{int(d[4]['value']):,}"), "bad_format", None),
        d[5]["id"]: ("Answer: " + right(d[5]), "bad_format", None),
        d[6]["id"]: (reply("no_answer"), "gave_up", None),
        d[7]["id"]: (reply(company="1"), "wrong", "wrong_field"),
        c[0]["id"]: (reply(value=str(D(c[0]["value"]) + D("0.0001"))), "correct", None),
        c[1]["id"]: (reply(value=str(D(c[1]["value"]) + D("0.0001000001"))), "wrong", "other"),
        c[2]["id"]: (reply(value=str(D(c[2]["value"]) * 100)), "wrong", "percent"),
        c[3]["id"]: (reply(value=f"{D(c[3]['value']):.4f}"), "correct", None),
        m[0]["id"]: (reply(company=[x for x in m[0]["company_ids"] if x != m[0]["company"]][0]), "wrong", "other_company"),
        m[1]["id"]: (reply(company="999"), "wrong", "unknown_company"),
        m[2]["id"]: (json.dumps({"status": "answered", "value": None, "company": m[2]["company"]}), "bad_format", None),
        n[0]["id"]: (reply(value="1"), "invented", None),
        n[1]["id"]: (reply("no_answer", value="1"), "bad_format", None),
        n[2]["id"]: (json.dumps({"status": "answered", "value": 5, "company": None, "evidence": []}), "bad_format", None),
    }
    mixed = [{"id": a["id"], "response": plan.get(a["id"], (right(a),))[0]} for a in truth if a["id"] != d[8]["id"]]
    _, s, g = score("mixed", mixed)
    for i, (_, outcome, detail) in plan.items():
        need(g and (g[i]["outcome"], g[i]["detail"]) == (outcome, detail), f"{i}: se espera {outcome}/{detail}" + ("" if not g else f", dio {g[i]['outcome']}/{g[i]['detail']}"))
    need(g and g[d[8]["id"]]["outcome"] == "missing", "la que falta cuenta como missing")
    hits = 40 - 1 - sum(o != "correct" for _, o, _ in plan.values())
    need(s and s["hits"] == hits and s["total"] == 40, f"total mixto: {hits} de 40")
    need(s and s["ci95"][0] < hits / 40 < s["ci95"][1], "intervalo contiene la proporcion")
    p, *_ = score("dup", full + full[:1])
    need(p.returncode == 1, "id repetido detiene")
    p, *_ = score("unknown", [{"id": "v1-dev-999", "response": "{}"}])
    need(p.returncode == 1, "id desconocido detiene")
    p = run("score", "--split", "exam", "--responses", str(work / "perfect.jsonl"), "--out", str(work / "x"), "--name", "x")
    need(p.returncode == 1 and not Path("results/exam_runs.jsonl").exists(), "examen sin --confirm-exam: se niega y no registra")
    p = run("compare", str(work / "perfect"), str(work / "floor"))
    need(p.returncode == 0 and "30" in p.stdout and "better" in p.stdout.lower(), "compare: perfecto contra piso")
    p = run("compare", str(work / "perfect"), str(work / "perfect"))
    need(p.returncode == 0 and "no difference can be claimed" in p.stdout.lower(), "compare: igual contra igual")
    ev = [{"source": "sec-fsds-2026q1", "account": "Assets", "period": "2025-12-31"}]
    q = next(a for a in d if a["source"] == "sec" and a["metric"] == "total_assets" and a["date"] == "2025-12-31")
    _, s, g = score("evidence", [{"id": q["id"], "response": reply(value=q["value"], evidence=ev)}])
    need(g and g[q["id"]]["evidence_ok"] is True, "evidencia correcta")
    _, s, g = score("evidence2", [{"id": q["id"], "response": reply(value=q["value"], evidence=[{**ev[0], "period": "2024-12-31"}])}])
    need(g and g[q["id"]]["outcome"] == "correct" and g[q["id"]]["evidence_ok"] is False, "evidencia de otra fecha: acierto, sin evidencia")
finally:
    shutil.rmtree(work)
print(f"FAIL  {len(bad)}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

### Revisión de la etapa B
```python
# Revision del almacen y las herramientas, contra valores leidos de los ZIP por otro camino.
import json, sys
sys.path.insert(0, "scripts")
import tools
box, bad = tools.Toolbox("build/store.duckdb"), []
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
def call(name, **arguments):
    result = box.call(name, arguments)
    json.dumps(result)
    return result
def refuses(name, arguments):
    try:
        box.call(name, arguments)
    except tools.ToolError:
        return True
    return False
need({t["name"] for t in tools.TOOLS} == {"find_company", "search_accounts", "get_values", "calculate"}, "cuatro herramientas")
need(all(set(t) == {"name", "description", "input_schema"} for t in tools.TOOLS), "claves de TOOLS")
r = call("find_company", query="1439725")
need(r["total"] == 1 and r["companies"][0]["source"] == "sec" and any(f["filing_id"] == "0001193125-26-076547" and f["form"] == "10-K" for f in r["companies"][0]["filings"]), "empresa de la SEC por CIK")
r = call("find_company", query="quality software")
need(any(c["company_id"] == "35.791.391/0001-94" for c in r["companies"]), "empresa de la CVM por nombre")
need(call("find_company", query="' OR 1=1 --")["total"] == 0, "texto raro en la busqueda")
flow = "NetCashProvidedByUsedInOperatingActivities"
r = call("get_values", source="sec", company_id="1439725", account=flow)
need({(v["period"], v["quarters"], v["value"]) for v in r["values"]} == {("2024-12-31", "4", "-48649000.0000"), ("2025-12-31", "4", "-23271000.0000")}, "valores de la SEC, sin cambios")
r = call("get_values", source="cvm", company_id="35.791.391/0001-94", account="3.11")
rows = {(v["source_id"], v["scope"], v["order"], v["scale"], v["value"]) for v in r["values"]}
need({("cvm-dfp-2025", "con", "ÚLTIMO", "UNIDADE", "25768350.0000000000"), ("cvm-dfp-2025", "ind", "ÚLTIMO", "UNIDADE", "25771119.0000000000"), ("cvm-dfp-2024", "con", "ÚLTIMO", "UNIDADE", "25746166.0000000000")} <= rows, "valores de la CVM: con, ind y los dos anios")
need(call("get_values", source="cvm", company_id="35.791.391/0001-94", account="99.99")["total"] == 0, "cuenta que no existe: vacio, sin error")
r = call("search_accounts", source="sec", company_id="1439725", text="operating activities")
need(any(a["account"] == flow for a in r["accounts"]), "buscar cuenta en la SEC")
r = call("search_accounts", source="cvm", company_id="35.791.391/0001-94", text="patrimonio liquido")
need(any(a["account"] == "2.03" for a in r["accounts"]), "buscar cuenta en la CVM sin tildes")
r = call("search_accounts", source="cvm", company_id="35.791.391/0001-94", text="")
need(r["total"] > 50 and r["truncated"] is True and len(r["accounts"]) == 50, "lista larga: avisa que esta recortada")
need(call("calculate", expression="260930000/14906429000")["result"] == "0.017504527744", "division exacta")
need(call("calculate", expression="(1 + 2) * -3")["result"] == "-9", "parentesis y signo")
need(all(refuses("calculate", {"expression": e}) for e in ("1/0", "2**3", "__import__('os')", "a+1", "1+" * 300 + "1", "")), "calculate se niega a lo demas")
need(refuses("nope", {}) and refuses("get_values", {"source": "sec"}) and refuses("find_company", {"query": "x", "extra": 1}) and refuses("find_company", {"query": 5}), "argumentos malos")
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

### Revisión de la etapa C
Anota completo el resultado de `lexical` en `dev`. No hay puntaje mínimo.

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
    for system in ("floor", "lexical"):
        files = [work / f"{system}{i}.jsonl" for i in (1, 2)]
        codes = [run("scripts/baseline.py", "--system", system, "--split", "dev", "--store", "build/store.duckdb", "--out", str(f)) for f in files]
        need(codes == [0, 0] and files[0].read_bytes() == files[1].read_bytes(), f"{system}: dos corridas iguales")
        need(run("scripts/grade.py", "score", "--split", "dev", "--responses", str(files[0]), "--out", str(work / system), "--name", system) == 0, f"{system}: se califica")
        s = json.loads((work / system / "summary.json").read_text(encoding="utf-8"))
        need(s["outcomes"]["bad_format"] == 0 and s["outcomes"]["missing"] == 0, f"{system}: formato completo")
        print("     ", system, s["hits"], "de", s["total"], s["ci95"], json.dumps(s["outcomes"]), json.dumps(s["by_type"]))
        if system == "floor":
            need(s["hits"] == 10, "floor: 10 de 40")
    need(run("scripts/baseline.py", "--system", "floor", "--split", "exam", "--store", "build/store.duckdb", "--out", str(work / "x.jsonl")) != 0 and not (work / "x.jsonl").exists(), "examen sin confirmar: se niega")
    code = literals("scripts/baseline.py")
    found = re.findall(r"(?m)answers\.jsonl|v1/inputs|build_benchmark|calc_sql|^calc$|AssetsCurrent|LiabilitiesCurrent|StockholdersEquity|NetIncomeLoss|NetCashProvided|CashAndCashEquivalentsAt|[\"'](?:1\.01|1\.01\.01|2\.01|2\.03|3\.01|3\.11|6\.01)[\"']|\d{2}\.\d{3}\.\d{3}/", code)
    need(not found, f"sin tablas de cuentas ni archivos prohibidos {sorted(set(found))}")
finally:
    shutil.rmtree(work)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

### Revisión de la etapa D
```python
# Revision del ciclo del agente con el modelo simulado, solo con las 40 de ajuste.
import ast, json, re, shutil, subprocess, sys
from pathlib import Path
names, bad = ("acc-seguida", "acc-cortada"), []
folders = [Path("runs") / n for n in names]
out = Path("build/acc_agent")
if out.exists() or any(f.exists() for f in folders):
    raise SystemExit("FAIL  quedaron carpetas de otra revision")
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
base = ("scripts/agent.py", "run", "--model", "no-answer", "--split", "dev", "--store", "build/store.duckdb", "--name")
try:
    need(run(*base, names[0]) == 0, "corrida seguida")
    need(run(*base, names[1], "--limit", "15") == 0, "corrida cortada en 15")
    need(len((folders[1] / "responses.jsonl").read_text(encoding="utf-8").splitlines()) == 15, "guarda 15 respuestas")
    need(run(*base, names[1]) != 0, "sin --resume no pisa una corrida")
    need(run(*base, names[1], "--resume") == 0, "se retoma")
    need((folders[0] / "responses.jsonl").read_bytes() == (folders[1] / "responses.jsonl").read_bytes(), "retomada igual a seguida")
    need(run("scripts/grade.py", "score", "--split", "dev", "--responses", str(folders[0] / "responses.jsonl"), "--out", str(out), "--name", "no-answer") == 0, "se califica")
    need(json.loads((out / "summary.json").read_text(encoding="utf-8"))["hits"] == 10, "10 de 40")
    info = json.loads((folders[0] / "run.json").read_text(encoding="utf-8"))
    keys = {"name", "model", "split", "prompt_file", "prompt_sha256", "questions_sha256", "store_sha256", "code_commit", "code_dirty", "max_steps", "started_utc", "finished_utc", "questions", "answered", "steps", "tool_calls", "tool_errors", "input_tokens", "output_tokens"}
    need(keys <= set(info) and info["questions"] == 40 and info["answered"] == 40, f"run.json completo; faltan {sorted(keys - set(info))}")
    events = [json.loads(x) for x in (folders[0] / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    need([e["seq"] for e in events] == sorted({e["seq"] for e in events}) and sum(e["kind"] == "final" for e in events) == 40, "events.jsonl en orden y con 40 finales")
    need(run("scripts/agent.py", "run", "--model", "no-answer", "--split", "exam", "--store", "build/store.duckdb", "--name", "acc-examen") != 0 and not Path("runs/acc-examen").exists(), "examen sin confirmar: se niega")
    prompt = Path("prompts/agent_v1.md").read_text(encoding="utf-8")
    need(not re.search(r"scale|bank|segment|consolidated|\bMIL\b|\bexam\b|benchmark", prompt), "el prompt no cuenta las trampas")
    code = "\n".join(literals(f"scripts/{n}.py") for n in ("agent", "models"))
    need(not re.search(r"(?m)^(?:requests|httpx|urllib|http|socket|openai|anthropic|google)\b|answers\.jsonl", code), "sin red ni respuestas")
finally:
    for f in (*folders, out):
        shutil.rmtree(f, ignore_errors=True)
print(f"FAIL  {bad}" if bad else "ACEPTADO")
raise SystemExit(bool(bad))
```

## Cierre
1. `python scripts/data.py verify` y `python -m pytest` en la última rama aprobada.
2. Comprueba que `main` sigue en `34336e5`, que no hay remoto, que los 7 archivos de `benchmark/v1/`
   están intactos y que `results/exam_runs.jsonl` no existe.
3. Escribe `logs/AAAA-MM-DD-HHMM-09-turno-largo.md`, corto y al grano:
   - Una tabla con cada etapa: aprobada, sin aprobar, por decidir o saltada; rama, commit, minutos y
     cuota.
   - Qué quedó sin hacer y por qué.
   - Las decisiones que SOKA tiene que tomar, incluidas las preguntas de Antigravity.
   - Lo que tú harías distinto en los ADR 0011 a 0013.
4. No empieces nada más.

## Diff
```diff
--- /dev/null
+++ b/docs/adr/0010-calificador.md
@@ -0,0 +1,37 @@
+# ADR 0010 (D10)
+
+## Contexto
+El criterio de acierto (E5) también se pre-registra: el programa que lo aplica debe existir antes de
+correr la línea base o cualquier agente. Un sistema que siempre diga "no se puede" acertaría 50 de
+200, un 25 %, así que el total solo no basta.
+
+## Decisión
+- **J1. Formato.** Estricto: la respuesta es solo el JSON del ADR 0008. Lo demás es fallo y se
+  cuenta aparte.
+- **J2. Faltantes.** Una pregunta sin responder es fallo. Siempre se divide entre todas las
+  preguntas. Un id repetido o desconocido detiene el programa.
+- **J3. Informe.** Total, por tipo y por fuente, con intervalo de Wilson al 95 %. Aparte, cuántas
+  veces inventó una respuesta y cuántas se rindió teniéndola.
+- **J4. Diagnóstico.** Cada error se clasifica. No cambia la nota.
+- **J5. Evidencia.** Se mide aparte: si citó la fuente, la cuenta y la fecha correctas.
+- **J6. Comparar dos sistemas.** Prueba exacta de McNemar sobre las mismas preguntas. Solo se afirma
+  que uno es mejor con p < 0,05.
+- **J7. Cuidar el examen.** Se ajusta solo con las 40 de ajuste. Calificar el examen pide
+  confirmación y cada corrida queda en `results/exam_runs.jsonl`.
+
+## Alternativa
+- **J1.** Buscar el JSON dentro del texto.
+- **J2.** Calificar solo lo respondido.
+- **J3.** Solo el total.
+- **J4.** Solo acierto o fallo.
+- **J5.** No medir la evidencia.
+- **J6.** Comparar porcentajes a ojo.
+- **J7.** Correr el examen cuando sea.
+
+## Consecuencias
+- Si dos sistemas difieren en 20 preguntas, hace falta ganar 15 a 5 (p = 0,041); 14 a 6 no alcanza
+  (p = 0,115).
+- Correr el examen varias veces ajustando entre una y otra invalida el resultado.
+
+## Estado
+aprobada 2026-12-24
--- /dev/null
+++ b/docs/adr/0011-datos-y-herramientas.md
@@ -0,0 +1,27 @@
+# ADR 0011 (D11)
+
+## Contexto
+La línea base y el agente necesitan consultar los datos congelados. Si cada uno los lee a su manera,
+la comparación mezcla dos cosas: qué tan bien razona y qué tan bien lee archivos.
+
+## Decisión
+- **K1. Un almacén común.** `build/store.duckdb`, construido desde los ZIP congelados, todo como
+  texto y sin corregir nada.
+- **K2. Las mismas cuatro herramientas para todos:** buscar empresa, buscar cuentas, ver valores y
+  calcular. Son funciones de Python, sin framework.
+- **K3. Datos crudos.** Las herramientas devuelven la escala, la moneda, la fecha y el segmento tal
+  como vienen. No multiplican por mil ni eligen la fila correcta: eso lo decide quien responde.
+- **K4. Sin acceso al banco.** Ninguna herramienta lee `benchmark/` ni recibe rutas o SQL.
+
+## Alternativa
+- **K1.** Leer los ZIP en cada pregunta.
+- **K2.** Dar al agente SQL libre, o usar un framework de agentes.
+- **K3.** Devolver los valores ya normalizados, lo que resolvería parte del examen.
+
+## Consecuencias
+- El agente puede caer en las trampas reales de los datos, que es lo que se quiere medir.
+- SQL libre queda como una variante para comparar más adelante.
+
+## Estado
+provisional: la decidió Claude el 2026-12-24, con permiso de SOKA para avanzar en su ausencia. Falta
+su aprobación.
--- /dev/null
+++ b/docs/adr/0012-linea-base.md
@@ -0,0 +1,28 @@
+# ADR 0012 (D12)
+
+## Contexto
+La línea base dice cuánto se logra sin IA. Hay un problema de diseño: las preguntas salen de
+plantillas, así que un programa escrito para esas plantillas acertaría casi todo. Sería el mismo
+programa que generó las respuestas, y no diría nada sobre automatizar una tarea nueva.
+
+## Decisión
+- **L1. Dos referencias.** `floor`, que siempre dice "no se puede", y `lexical`, una búsqueda por
+  palabras.
+- **L2. `lexical` es genérica.** Busca la cuenta cuyo nombre se parece más a las palabras de la
+  pregunta, con un glosario de palabras sueltas inglés-portugués. No tiene una lista de qué etiqueta
+  o código corresponde a cada pregunta.
+- **L3. Se dice en el README** que un programa a la medida de las plantillas llegaría cerca de
+  100 %. Lo que se compara es resolverlas **sin** codificar cada cuenta a mano.
+- **L4.** Se ajusta solo con las 40 de ajuste. No tiene meta de puntaje: se reporta lo que salga.
+
+## Alternativa
+- **L1.** Solo `lexical`.
+- **L2.** Un programa a la medida, como techo. Se puede agregar después.
+
+## Consecuencias
+- Ganarle a `lexical` no prueba que el agente sea la mejor opción, solo que supera a una
+  automatización genérica.
+
+## Estado
+provisional: la decidió Claude el 2026-12-24, con permiso de SOKA para avanzar en su ausencia. Falta
+su aprobación.
--- /dev/null
+++ b/docs/adr/0013-ciclo-del-agente.md
@@ -0,0 +1,29 @@
+# ADR 0013 (D13)
+
+## Contexto
+La Meta 3 pide un agente con registro de cada ejecución. El modelo, su costo y las llaves los decide
+SOKA. El resto se puede construir y probar sin llamar a ningún modelo.
+
+## Decisión
+- **M1. Ciclo propio y corto,** sin framework: el modelo pide herramientas, el programa las corre y
+  se repite hasta una respuesta o un límite de 12 pasos.
+- **M2. Interfaz de modelo.** El ciclo no sabe qué proveedor hay detrás. Por ahora solo existe un
+  modelo simulado, para las pruebas.
+- **M3. Registro completo.** Cada corrida guarda su configuración, cada mensaje, cada llamada, los
+  tokens, el tiempo y el SHA-256 del prompt.
+- **M4. El prompt es un archivo** versionado en `prompts/`. No menciona las trampas conocidas de los
+  datos.
+- **M5. Se puede retomar** una corrida cortada sin repetir lo respondido.
+
+## Alternativa
+- **M1.** Un framework de agentes.
+- **M2.** Atarse a un proveedor desde el principio.
+- **M4.** Contarle al agente las trampas. Queda como variante para medir cuánto ayuda.
+
+## Consecuencias
+- Cambiar de modelo es agregar una clase.
+- Falta decidir: proveedor, modelo, presupuesto y dónde vive la llave.
+
+## Estado
+provisional: la decidió Claude el 2026-12-24, con permiso de SOKA para avanzar en su ausencia. Falta
+su aprobación.
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -14,3 +14,7 @@
 | [D7](0007-banco-de-pruebas.md) | Banco de pruebas: tipos de pregunta, tamaño, respuesta exacta, acierto y pre-registro | aprobada 2026-12-23 |
 | [D8](0008-especificacion-del-banco.md) | Especificación del banco: cuentas, cálculos, selección, sin respuesta, formato y reparto del trabajo | aprobada 2026-12-23 |
 | [D9](0009-generacion-del-banco.md) | Generación del banco: filtro de calidad, reparto, sin pistas, selección, archivos y entrega | aprobada 2026-12-23 |
+| [D10](0010-calificador.md) | Calificador: formato, informe, diagnóstico, evidencia, comparación y cuidado del examen | aprobada 2026-12-24 |
+| [D11](0011-datos-y-herramientas.md) | Un almacén común y cuatro herramientas de datos crudos | provisional 2026-12-24 |
+| [D12](0012-linea-base.md) | Línea base sin IA: piso y búsqueda por palabras | provisional 2026-12-24 |
+| [D13](0013-ciclo-del-agente.md) | Ciclo del agente: propio, sin proveedor, con registro completo | provisional 2026-12-24 |
```

FIN DE LA TAREA
