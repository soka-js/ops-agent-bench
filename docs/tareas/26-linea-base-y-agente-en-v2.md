# Tarea 26: línea base y agente en v2

Preparada por Claude desde el chat el 2026-12-28, después de comprobar la tarea 25.

**Qué aprobó SOKA el 2026-12-28 en el chat** ("aprobado todo"):
1. La tarea 25 como quedó, con P30 arreglado aquí.
2. Unir `banco-v2` a `main`.
3. Un repositorio **privado** en GitHub, `soka-js/ops-agent-bench`, y subir el código, con el examen.
4. Ajustar `lexical` con 40 preguntas y guardar 20 para medir (cambia V8).

**Qué aprueba al pedirte esta tarea:** el resto del ADR 0017, que está en el diff. Sobre todo:
- `lexical_v2` es un programa aparte y `lexical` queda como estaba (A3).
- Quien ajusta trabaja en una carpeta sin las 20, sin las instrucciones de quien escribió el examen y sin su tabla de nombres (A6).
- Las 20 se miden una sola vez, al final, y después `lexical_v2` no cambia. El agente se ajustará con las mismas 40 (A5).
- Al cerrar cada tarea se suben `main` y la rama de trabajo a esa copia privada (A9).

**No aprueba:** hacer público el repositorio, `--force`, unir `linea-base-v2` a `main`, correr un examen, ajustar más de dos veces, instalar programas,
borrar las copias de `build/`, ni elegir proveedor, modelo, presupuesto o llave.

**El reloj:** 4 horas para empezar un paso, contadas desde que empiezas esta tarea. El tiempo parado por un límite de uso o porque se cerró la
sesión no cuenta: al volver, sigue donde ibas y anótalo. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %. Lo demás de los
límites de la tarea 09 sigue igual, y las listas de archivos se pueden ampliar solo con archivos de `tests/`. SOKA no está: no esperes revisión
entre pasos.

**Cuándo detenerte por un error real:** solo si N5 (ADR 0014) dice que detiene. Los demás van a `docs/pendientes.md`, con su caso, y sigues. En la 25
mi texto no lo decía y te tocó interpretarlo.

**Dos reglas de esta tarea:**
- **El examen sigue a ciegas (V17).** Ninguna carpeta `exam/`: ni `cat`, ni `git show` o `git diff` sin `--stat`, ni en un error.
- **Las 20 reservadas** son `v2-dev-` 003, 004, 005, 007, 015, 016, 018, 023, 024, 025, 027, 028, 033, 036, 042, 043, 045, 056, 059 y 060. Tú ya las
  viste; quien ajusta, no. Nada de lo que le mandes las cita, las describe ni insinúa qué frases traen. Tampoco el log dice cuáles falló.

## 1. Unir y guardar la copia
1. Estás en `banco-v2`, en `8bfc5dc`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea.
2. `git checkout main`, `git merge --ff-only banco-v2` y `git checkout -b linea-base-v2`. Las tres ramas quedan en `8bfc5dc`. No borres ninguna.
   `python -m pytest`: 1.047 pasan.
3. Este programa, por la entrada estándar, termina en `HISTORIAL LIMPIO`. Si no, no subas nada:

```python
# Busca correos y llaves en todo el historial antes de subirlo. Solo muestra conteos y rutas, nunca lo que encuentra.
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
allowed = {b"example.com", b"pytest.fixture", b"pytest.mark", b"users.noreply"}
contact = os.environ.get("SEC_CONTACT", "").strip().lower().encode()
if not contact:
    print("aviso: SEC_CONTACT no está definida; ese correo no se comparó, solo la forma de correo")
people = set(git("log", "--all", "--format=%ae%n%ce").decode().split())
bad = [f"{len(people)} correos de autor, alguno no es noreply"] if any(not p.endswith("@users.noreply.github.com") for p in people) else []
objects = [line.split(b" ", 1) for line in git("rev-list", "--objects", "--all").splitlines()]
counts = {}
for sha, *path in objects:
    kind = git("cat-file", "-t", sha.decode()).strip().decode()
    counts[kind] = counts.get(kind, 0) + 1
    if kind == "tree":
        continue
    raw, name = git("cat-file", kind, sha.decode()), path[0].decode() if path else f"{kind} {sha.decode()[:7]}"
    if set(re.findall(rb"@([A-Za-z0-9-]+\.[A-Za-z]+)", raw)) - allowed or (contact and contact in raw.lower()):
        bad.append(f"{name}: algo con forma de correo")
    if re.search(rb"ghp_\w{10}|github_pat_\w{10}|\bsk-\w{10}|\bhf_\w{10}|AKIA\w{10}|PRIVATE[ ]KEY-", raw):
        bad.append(f"{name}: algo con forma de llave")
    if kind == "blob" and (len(raw) > 5_000_000 or name.startswith(("data/raw/", "logs/", "runs/", "build/", ".env"))):
        bad.append(f"{name}: no debería estar en git")
print(counts)
if bad:
    raise SystemExit("FAIL  " + "; ".join(sorted(set(bad))))
print("HISTORIAL LIMPIO")
```

4. En la misma terminal, `$env:GIT_TERMINAL_PROMPT='0'` y `$env:GCM_INTERACTIVE='never'`, para que nada se quede esperando una contraseña. Después,
   `git ls-remote https://github.com/soka-js/ops-agent-bench.git`:
   - **Responde y no lista nada:** existe y está vacío. Sigue.
   - **Lista alguna rama:** no es lo que esperamos. No subas nada y dilo arriba del log.
   - **Falla:** si `gh auth status` muestra la sesión de `soka-js`, créalo con
     `gh repo create soka-js/ops-agent-bench --private --description "AI-agent operations engine measured against its own evaluation benchmark"` y
     repite. Si no hay `gh` o no hay sesión, no instales nada ni inicies sesión: sigue con la parte 2, y arriba del log va qué tiene que hacer SOKA.
5. Este programa termina en `PRIVADO`. Si no, no subas nada:

```python
# Sin sesión, un repositorio privado y uno que no existe dan 404. Si da 200, es público.
import urllib.error, urllib.request
try:
    code = urllib.request.urlopen("https://api.github.com/repos/soka-js/ops-agent-bench", timeout=30).status
except urllib.error.HTTPError as stop:
    code = stop.code
if code != 404:
    raise SystemExit(f"FAIL  sin sesión responde {code}: no subas nada")
print("PRIVADO  sin sesión responde 404")
```

6. `git remote add origin https://github.com/soka-js/ops-agent-bench.git`, `git push -u origin main`, y comprueba que `git ls-remote origin main` da el
   mismo commit que `git rev-parse main`. Si el push falla por la sesión, quita el remoto con `git remote remove origin` y sigue con la parte 2: es de
   las cosas que hace SOKA.

## 2. La decisión y las instrucciones del agente
1. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `CLAUDE.md` | `0017cfa22c136ed84c6019dac61303605e52ffd6290061b249e23470d81f79d2` |
| `docs/adr/0015-banco-v2.md` | `977bcc0e3ae70c9327ad92e07538e9092d1bcf2f3d737071eb9979f010f95050` |
| `docs/adr/0017-linea-base-y-agente-en-v2.md` | `b89dec91119e9be14b1d6fdcda367d2a52606744c34e519738f8fcea78c92295` |
| `docs/adr/README.md` | `60c2d85556731402ab74605cd9a4fc5e0b2969dc874f27bff0134a5cdcbd8f90` |
| `prompts/agent_v2.md` | `170f54326ea893dee3dd4a7eee17dad81cc22fea0f7cc5e2e1060a626e34040d` |

2. `git add` de esos cinco y esta tarea, y esta revisión: `6 archivos preparados` y `ACEPTADO`. Mensaje: `Design the v2 baseline and agent (ADR 0017)`.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md
docs/adr/0015-banco-v2.md
docs/adr/0017-linea-base-y-agente-en-v2.md
docs/adr/README.md
docs/tareas/26-linea-base-y-agente-en-v2.md
prompts/agent_v2.md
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

## 3. Elegir el banco, P15 y P30, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E6a del proyecto ops-agent-bench: la línea base y el agente también leen el banco v2. Rama linea-base-v2.
Lee AGENTS.md, docs/adr/0010-calificador.md, docs/adr/0012-linea-base.md, docs/adr/0013-ciclo-del-agente.md,
docs/adr/0014-calidad-de-las-pruebas.md y docs/adr/0017-linea-base-y-agente-en-v2.md (A1 y A2). Esas decisiones ya están aprobadas. Si falta
una, no la tomes: termina con estado bloqueado y la pregunta.

REGLAS
- No abras ninguna carpeta exam/, ni en benchmark/v1/, ni en benchmark/v2/, ni en build/. Tampoco logs/ ni %LOCALAPPDATA%\ops-agent-bench.
  Para probar usa benchmark/v1/dev/, benchmark/v2/dev/ y datos inventados en tmp_path. No corras nada con --split exam sobre los datos reales.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/baseline.py, scripts/agent.py, scripts/grade.py, tests/test_baseline.py, tests/test_agent.py,
  tests/test_grade.py y tests/mutants_accepted.toml. benchmark/ y prompts/ no se tocan. No construyas lexical_v2 (A3 a A7): es otra etapa.
- Lo que este texto no nombra sigue igual. Una prueba que ya existe solo se cambia si contradice este texto. No borres casos ni aflojes lo
  que comprueban.

1. LÍNEA BASE
- scripts/baseline.py recibe --benchmark v1 o v2, y sin la opción es v1. Lee benchmark/<banco>/<parte>/questions.jsonl. Nada más cambia: para
  v1, la salida es igual byte por byte. En v2, floor y lexical son los mismos de siempre.
- run_baseline recibe benchmark, con v1 por defecto. Un banco que no existe es un BaselineError.

2. AGENTE
- scripts/agent.py run recibe --benchmark v1 o v2, y sin la opción es v1. run_agent recibe benchmark, con v1 por defecto. Un banco que no
  existe es un AgentError.
- Las instrucciones por defecto son prompts/agent_v1.md en v1 y prompts/agent_v2.md en v2.
- En v2, el mensaje de sistema son las instrucciones sin espacios ni saltos al final, una línea en blanco y prompts/house_rules.md tal cual. Si
  ese archivo falta o está vacío, es un error antes de crear la carpeta de la corrida. En v1 no se leen las reglas y todo queda como hoy.
- run.json lleva benchmark, justo antes de split, y house_rules_sha256, justo después de prompt_sha256. En v1, house_rules_sha256 es null.
- --resume se niega si cambia cualquiera de las dos, sin tocar ningún archivo. Un run.json sin esas claves es de v1, con las reglas en null, y se
  puede retomar.

3. TOKENS (P15 de docs/pendientes.md)
- Si un Usage trae un conteo válido y otro malo, la corrida se detiene igual que hoy, pero el evento error guarda el que sí es válido, y
  run.json lo suma. Válido es un int, no bool, mayor o igual a cero. Al retomar no se pierde ni se cuenta dos veces.
- Los casos de test_p14_invalid_usage_logs_error_without_tokens_and_allows_resume donde uno de los dos es válido contradicen esto: cámbialos.

4. CALIFICADOR (P30 de docs/pendientes.md)
- score, en las dos partes, se niega si --out es results, results/exam_runs.jsonl o algo dentro de exam_runs.jsonl, escrito como sea
  (results/., results/uno/..). Es un GradeError, antes de leer nada, de crear carpetas y de anotar en exam_runs.jsonl. results/uno sigue
  funcionando.

PRUEBAS
Primero la prueba que falla y después el código. Con datos inventados: cada banco en los dos programas, el mensaje de sistema completo de v1 y
de v2, las reglas que faltan y las vacías, retomar con cada clave distinta y con un run.json viejo, cada combinación de conteos, y cada forma
de --out. Las dos pruebas de TestPrompt cubren también agent_v2.md. Corre todas las pruebas y estas tres, hasta que digan 0 pending:
  python scripts/mutate.py scripts/baseline.py --tests tests/test_baseline.py
  python scripts/mutate.py scripts/agent.py --tests tests/test_agent.py
  python scripts/mutate.py scripts/grade.py --tests tests/test_grade.py --also benchmark/v1/dev benchmark/v1/inputs benchmark/v1/meta.json
    benchmark/v2/dev benchmark/v2/inputs benchmark/v2/meta.json
En tests/mutants_accepted.toml puedes agregar grupos, con su razón, y quitar los de estos tres programas que ya no existan. No toques los de
otros. Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance y bitácora: no abrió ninguna carpeta `exam/` de los datos reales. `pytest` completo y los tres `mutate.py`: `0 pending`.
2. Esta revisión, con `python - 8bfc5dc`: `ACEPTADO`.

```python
# Revision de la etapa E6a. No abre ninguna carpeta exam/: el examen de esta prueba se inventa con preguntas de ajuste.
import contextlib, hashlib, importlib.util, io, json, shutil, subprocess, sys
from pathlib import Path
BASE, ROOT, work, bad = sys.argv[1], Path.cwd(), Path("build/acc_e6a").resolve(), []
sys.path.insert(0, str(ROOT / "scripts"))
def need(ok, what):
    print("ok  " if ok else "MAL ", what)
    if not ok:
        bad.append(what)
def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    sys.modules[name] = mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def run(mod, *args, root):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = mod.main([str(a) for a in args], root=root)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue() + err.getvalue()
rows = lambda p: [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines()]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if work.exists():
    raise SystemExit("FAIL  build/acc_e6a ya existe")
work.mkdir(parents=True)
try:
    old = {}
    for name in ("baseline", "agent"):
        path = work / f"{name}_old.py"
        path.write_bytes(subprocess.run(["git", "show", f"{BASE}:scripts/{name}.py"], capture_output=True, check=True).stdout)
        old[name] = module(path, f"{name}_old")
    import agent, baseline, grade, models
    store = ROOT / "build/store.duckdb"
    outs = {}
    for label, args in (("floor", ["--system", "floor"]), ("lexical", ["--system", "lexical"]), ("sin glosario", ["--system", "lexical", "--no-glossary"])):
        for who, mod, more in (("antes", old["baseline"], []), ("sin opcion", baseline, []), ("v1", baseline, ["--benchmark", "v1"]), ("v2", baseline, ["--benchmark", "v2"])):
            outs[label, who] = work / f"{label.replace(' ', '')}-{who.replace(' ', '')}.jsonl"
            code, screen = run(mod, *args, *more, "--split", "dev", "--store", store, "--out", outs[label, who], root=ROOT)
            if code:
                need(False, f"{label} {who}: {screen[-200:]}")
        same = {outs[label, who].read_bytes() for who in ("antes", "sin opcion", "v1")}
        need(len(same) == 1, f"baseline {label}: v1 igual que antes, byte por byte")
        texts = {r["response"] for r in rows(outs[label, "v2"])}
        need(len(rows(outs[label, "v2"])) == 60 and texts == {models.NO_ANSWER_RESPONSE}, f"baseline {label} en v2, sin ajustar: 60 veces no_answer")
    code, _ = run(baseline, "--system", "floor", "--benchmark", "v2", "--split", "exam", "--store", store, "--out", work / "x.jsonl", root=ROOT)
    need(code != 0 and not (work / "x.jsonl").exists(), "baseline v2 no corre el examen sin --confirm-exam")

    def space(name, benchmarks=("v1", "v2")):
        root = work / name
        for b in benchmarks:
            (root / f"benchmark/{b}/dev").mkdir(parents=True)
            shutil.copy(ROOT / f"benchmark/{b}/dev/questions.jsonl", root / f"benchmark/{b}/dev/questions.jsonl")
        shutil.copytree(ROOT / "prompts", root / "prompts")
        (root / "s.duckdb").write_bytes(b"x")
        return root
    prompt = {b: (ROOT / f"prompts/agent_{b}.md").read_text(encoding="utf-8") for b in ("v1", "v2")}
    rules = (ROOT / "prompts/house_rules.md").read_text(encoding="utf-8")
    class Spy(models.NoAnswerModel):
        def __init__(self): self.seen = []
        def step(self, messages, tools):
            self.seen.append(messages)
            return super().step(messages, tools)
    class Box:
        def call(self, *a): raise AssertionError("nadie pidio herramientas")
    def go(mod, root, model, name, **more):
        return mod.run_agent(root=root, model=model, split="dev", store_path=root / "s.duckdb", name=name, toolbox=Box(), retry_delays=(), git_info_fn=lambda _: ("abc", False), **more)
    a, b = space("a"), space("b")
    spies = {k: Spy() for k in ("antes", "sin opcion", "v1", "v2")}
    metas = {"antes": go(old["agent"], a, spies["antes"], "r"), "sin opcion": go(agent, b, spies["sin opcion"], "r"),
             "v1": go(agent, b, spies["v1"], "r1", benchmark="v1"), "v2": go(agent, b, spies["v2"], "r2", benchmark="v2")}
    need(spies["antes"].seen == spies["sin opcion"].seen == spies["v1"].seen, "agente en v1: los mismos mensajes que antes")
    drop = lambda m, *keys: {k: v for k, v in m.items() if k not in {"started_utc", "finished_utc", *keys}}
    need(drop(metas["antes"]) == drop(metas["sin opcion"], "benchmark", "house_rules_sha256"), "run.json de v1: solo dos claves nuevas")
    need((metas["v1"].get("benchmark"), metas["v1"].get("house_rules_sha256", "falta")) == ("v1", None), "run.json de v1: benchmark v1 y sin reglas")
    first = {m[0]["content"] for m in spies["v2"].seen}
    need(len(spies["v2"].seen) == 60 and first == {prompt["v2"].rstrip() + "\n\n" + rules}, "agente en v2: 60 preguntas, con agent_v2.md, una linea en blanco y las reglas de la casa")
    need([m[1]["content"] for m in spies["v2"].seen] == [q["question"] for q in rows("benchmark/v2/dev/questions.jsonl")], "agente en v2: la pregunta sola, sin nada mas")
    m = metas["v2"]
    need((m.get("benchmark"), m.get("prompt_file"), m.get("prompt_sha256"), m.get("house_rules_sha256")) == ("v2", "prompts/agent_v2.md", sha("prompts/agent_v2.md"), sha("prompts/house_rules.md")), "run.json de v2: banco, instrucciones y las dos huellas")
    keys = list(m)
    need(keys.index("benchmark") + 1 == keys.index("split") and keys.index("prompt_sha256") + 1 == keys.index("house_rules_sha256"), "orden de las claves nuevas")
    tree = lambda root: {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    def refused(what, root, name, **more):
        before = tree(root)
        try:
            go(agent, root, Spy(), name, **more)
            need(False, what)
        except agent.AgentError as stop:
            need(tree(root) == before, f"{what}: {str(stop)[:110]}")
    refused("retomar v2 como v1", b, "r2", resume=True)
    refused("retomar v1 como v2", b, "r1", resume=True, benchmark="v2")
    (b / "prompts/house_rules.md").write_text(rules + "x", encoding="utf-8")
    refused("retomar v2 con otras reglas", b, "r2", resume=True, benchmark="v2")
    (b / "prompts/house_rules.md").write_text(" \n", encoding="utf-8")
    refused("v2 con las reglas vacias", b, "r3", benchmark="v2")
    (b / "prompts/house_rules.md").unlink()
    refused("v2 sin las reglas", b, "r3", benchmark="v2")
    refused("banco que no existe", b, "r3", benchmark="v3")
    need(go(agent, b, Spy(), "r4")["answered"] == 40, "v1 no necesita las reglas")
    again = go(agent, a, Spy(), "r", resume=True)
    need(again["answered"] == 40 and again["benchmark"] == "v1" and again["house_rules_sha256"] is None, "una corrida vieja de v1, sin las claves nuevas, se retoma")

    for n, (inp, outp, want) in enumerate(((900, None, (900, 0)), (None, 7, (0, 7)), (-1, 7, (0, 7)), (900, True, (900, 0)), (900, "5", (900, 0)), (None, None, (0, 0)), (900, 1.5, (900, 0)))):
        good = models.ModelReply(text="{}", usage=models.Usage(10, 1))
        name = f"t{n}"
        try:
            go(agent, a, models.ScriptedModel([good, models.ModelReply(text="{}", usage=models.Usage(inp, outp))]), name, limit=3)
            need(False, f"Usage({inp}, {outp}) no detuvo la corrida")
            continue
        except (TypeError, ValueError):
            pass
        meta, last = json.loads((a / f"runs/{name}/run.json").read_text(encoding="utf-8")), rows(a / f"runs/{name}/events.jsonl")[-1]
        shown = {k: last[k] for k in ("input_tokens", "output_tokens") if k in last}
        valid = {k: v for k, v in zip(("input_tokens", "output_tokens"), want) if v}
        need(last["kind"] == "error" and shown == valid and (meta["input_tokens"], meta["output_tokens"]) == (10 + want[0], 1 + want[1]), f"Usage({inp!r}, {outp!r}): se guarda {valid}")
        done = go(agent, a, models.ScriptedModel([good] * 2), name, limit=3, resume=True)
        need((done["input_tokens"], done["output_tokens"], done["answered"]) == (30 + want[0], 3 + want[1], 3), "   y al retomar no se pierde ni se cuenta dos veces")

    root = work / "examen"
    (root / "benchmark/v1/exam").mkdir(parents=True)
    (root / "benchmark/v1/inputs").mkdir()
    shutil.copy("benchmark/v1/inputs/facts.csv", root / "benchmark/v1/inputs/facts.csv")
    answers = root / "benchmark/v1/exam/answers.jsonl"
    answers.write_text(Path("benchmark/v1/dev/answers.jsonl").read_text(encoding="utf-8").replace("v1-dev-", "v1-exam-"), encoding="utf-8", newline="\n")
    (root / "benchmark/v1/meta.json").write_text(json.dumps({"version": "v1", "inputs": {"facts.csv": sha(root / "benchmark/v1/inputs/facts.csv")}, "files": {"exam/answers.jsonl": sha(answers)}}), encoding="utf-8")
    (root / "r.jsonl").write_text(json.dumps({"id": "v1-exam-001", "response": models.NO_ANSWER_RESPONSE}) + "\n", encoding="utf-8", newline="\n")
    def exam(out, split="exam"):
        return run(grade, "score", "--split", split, "--confirm-exam", "--responses", root / "r.jsonl", "--out", out, "--name", "n", root=root)
    for out in ("results", "results/.", "results/uno/..", "results/exam_runs.jsonl", "results/exam_runs.jsonl/uno"):
        code, screen = exam(root / out)
        need(code not in (0, None) and "Traceback" not in screen and not (root / "results").exists(), f"--out {out}: se niega antes de anotar")
        shutil.rmtree(root / "results", ignore_errors=True)
    code, screen = exam(root / "results/uno")
    need(code == 0 and sorted(p.name for p in (root / "results").rglob("*") if p.is_file()) == ["exam_runs.jsonl", "graded.jsonl", "summary.json"], f"--out results/uno sigue funcionando {screen[-150:] if code else ''}")
    need(exam(root / "results")[0] != 0 and len(rows(root / "results/exam_runs.jsonl")) == 1, "con results/ ya creada tambien se niega")
finally:
    shutil.rmtree(work)
if bad:
    raise SystemExit(f"FAIL  {len(bad)}: {bad}")
print("ACEPTADO")
```

3. Un subagente que no escribió el código lo revisa contra el texto y lo clasifica con N5.
4. Quita P15 y P30 de `docs/pendientes.md`, y agrega lo que haya que agregar, en otro commit. Si con P15 desaparece la sección "Antes de la primera
   corrida con un modelo real", quítala también.

## 4. Ajustar la línea base sin mostrar las 20
1. Mide el antes: `python scripts/baseline.py --system lexical --benchmark v2 --split dev --store build/store.duckdb --out build/e6_antes.jsonl` y
   `python scripts/grade.py score --benchmark v2 --split dev --responses build/e6_antes.jsonl --out build/e6_antes --name lexical`: 14 de 60. Aquí sí
   puedes ver la salida: contesta 60 veces "no se puede".
2. Este programa arma `build/lexical_v2/`, con las 40 y sin las 20. Termina en `LISTA`:

```python
# Arma build/lexical_v2/ con las 40 de ajuste y sin las 20 reservadas (ADR 0017, A5 y A6). En pantalla solo nombres, conteos y huellas.
import hashlib, json, shutil
from pathlib import Path
RESERVED = "003 004 005 007 015 016 018 023 024 025 027 028 033 036 042 043 045 056 059 060".split()
FILES = ["scripts/baseline.py", "scripts/grade.py", "scripts/tools.py", "scripts/mutate.py", "prompts/house_rules.md", "pyproject.toml", "AGENTS.md",
         "docs/adr/0010-calificador.md", "docs/adr/0011-datos-y-herramientas.md", "docs/adr/0012-linea-base.md", "docs/adr/0014-calidad-de-las-pruebas.md",
         "docs/adr/0017-linea-base-y-agente-en-v2.md", "benchmark/v2/inputs/facts.csv", "build/store.duckdb"]
out, source = Path("build/lexical_v2"), Path("benchmark/v2")
if out.exists():
    raise SystemExit("FAIL  build/lexical_v2 ya existe")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
data = {}
for name in ("questions", "answers", "specs", "briefs"):
    raw = (source / f"dev/{name}.jsonl").read_bytes()
    if sha(raw) != meta["files"][f"dev/{name}.jsonl"]:
        raise SystemExit(f"FAIL  dev/{name}.jsonl: la huella no coincide")
    data[name] = raw.decode("utf-8").splitlines(keepends=True)
row = {name: {json.loads(line)["id"]: json.loads(line) for line in lines} for name, lines in data.items()}
draw = lambda i: sha(f"{meta['seed']}:v2:holdout:{i}".encode())
order = sorted(row["answers"], key=lambda i: (row["answers"][i]["block"], row["answers"][i]["type"], row["briefs"][i]["words"], draw(i)))
kept_out = {i for n, i in enumerate(order) if n % 3 == 2}
if sorted(kept_out) != [f"v2-dev-{n}" for n in RESERVED]:
    raise SystemExit("FAIL  las 20 reservadas no son las del ADR 0017")
for name in FILES:
    (out / name).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(name, out / name)
if Path(".agents").is_dir():
    shutil.copytree(".agents", out / ".agents")
for folder in ("config", "tests", "benchmark/v2/dev"):
    (out / folder).mkdir(parents=True)
files = {}
for name, lines in data.items():
    raw = "".join(line for line in lines if json.loads(line)["id"] not in kept_out).encode("utf-8")
    (out / f"benchmark/v2/dev/{name}.jsonl").write_bytes(raw)
    files[f"dev/{name}.jsonl"] = sha(raw)
    print(raw.count(b"\n"), name, files[f"dev/{name}.jsonl"])
small = {"version": "v2", "seed": meta["seed"], "inputs": {"facts.csv": meta["inputs"]["facts.csv"]}, "files": files}
(out / "benchmark/v2/meta.json").write_text(json.dumps(small, indent=2) + "\n", encoding="utf-8", newline="\n")
print("LISTA  40 a la vista, 20 reservadas")
```

3. **Conversación nueva**, distinta de la de la parte 3, con `-Proyecto` en esa carpeta, `-AlAcabarse esperar`, `-MaxHorasEspera 1` y sin `-Escalar`. Texto
   literal:

```text
Etapa E6b del proyecto ops-agent-bench: un programa sin IA que entiende preguntas sobre estados financieros y las contesta.
Trabajas solo en esta carpeta. Lee AGENTS.md y, en docs/adr/, 0012 (L1 a L4), 0014 y 0017. Esas decisiones ya están aprobadas. Si falta una, no
la tomes: termina con estado bloqueado y la pregunta.

REGLAS
- No abras, busques ni listes nada fuera de esta carpeta, y no uses internet. La única excepción es correr
  ..\..\.venv\Scripts\python.exe. No uses git: aquí no hay commits.
- El programa no usa modelos de IA. Solo biblioteca estándar, y pytest para las pruebas.
- Escribes cuatro archivos: scripts/lexical_v2.py, config/lexical_v2.toml, tests/test_lexical_v2.py y tests/mutants_accepted.toml. Los demás
  no se tocan. Lo temporal va en build/ y se borra al terminar, menos store.duckdb.
- Ni el programa ni el vocabulario llevan nombres o números de empresas, ids de preguntas, ni respuestas.

QUÉ HAY
- benchmark/v2/dev/ trae 40 preguntas. questions.jsonl es lo único que puede leer el programa. Los otros son para que tú las entiendas:
  briefs.jsonl dice qué se le pidió a quien escribió cada una, specs.jsonl lo mismo en datos, y answers.jsonl la respuesta.
- prompts/house_rules.md: qué significa cada cifra, y qué se supone cuando la pregunta no lo dice.
- scripts/baseline.py: la línea base que ya existe. Sabe encontrar una cuenta y su valor, pero solo entiende preguntas de plantilla. En estas 40
  acierta 9, las que no tienen respuesta.
- build/store.duckdb, con los datos, y scripts/tools.py, con las cuatro herramientas para leerlos.

1. EL PROGRAMA
- python scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/n1.jsonl. También --no-glossary y --confirm-exam. Lee
  benchmark/v2/<parte>/questions.jsonl y escribe igual que baseline.py: el mismo formato, nunca encima de un archivo, nunca a medias, y exam solo
  con --confirm-exam. Un error sale como ERROR: y termina en 1.
- Funciones que usan otros programas: load_vocabulary(path), answer(toolbox, question, vocabulary, use_glossary=True), que devuelve el dict
  de las cuatro claves, y main(argv=None, root=ROOT).
- Lo que baseline.py ya hace se importa, no se copia.
- De los datos solo lee a través de toolbox.call, con find_company, search_accounts, get_values y calculate.

2. EL VOCABULARIO: config/lexical_v2.toml
- Dos tablas. [metrics] tiene una lista por cada una de estas trece cifras, ni una más ni una menos: total_assets, current_assets,
  current_liabilities, equity, net_income, operating_cash_flow, cash, revenue, current_ratio, return_on_assets, equity_ratio, net_margin y
  asset_growth. [operations] tiene las listas que el programa necesite para saber qué se hace con la cifra. Cada elemento es una expresión regular.
- Todas las palabras que sirven para reconocer una pregunta van ahí. El programa no trae ninguna, salvo las frases del punto 4.
- Es un error, antes de leer las preguntas: que falte el archivo, que no sea TOML, que falte o sobre una tabla, una cifra o una lista de
  operaciones, una lista vacía, un elemento vacío o que no sea texto, o una expresión que no compila.

3. LEER LA PREGUNTA
- Empresas. Si la pregunta trae CIK o CNPJ, son esos. Si no, por el nombre: cuenta la empresa cuyo nombre completo está en el texto, sin
  distinguir mayúsculas, tildes ni espacios repetidos. Si un nombre está dentro de otro más largo que también está, vale el largo.
  find_company busca por trozos: si un trozo no da nada, uno más largo que lo contiene tampoco.
- Siete nombres del almacén están en los dos países. Vale la empresa que tiene la presentación que piden las reglas de la casa: un 10-K del año
  fiscal 2025 o el DFP de 2025. Si queda más de una, no se entiende.
- Las palabras del nombre de una empresa no son palabras de la pregunta.
- Qué se pide: la cifra de una empresa; qué empresa tiene la cifra más alta; cuántas cumplen una condición, que en las 40 es que la cifra sea
  negativa; dos pasos, que son la empresa con la cifra más alta y después otra cifra de esa empresa; o cuánto cambió una cifra entre las dos
  presentaciones de la CVM.
- Fecha: la que dicen las reglas de la casa. En un cambio entre presentaciones es el cierre de 2024, el único que traen las dos.
- En una comparación puede haber empresas de los dos países.

4. CALCULAR
- Cada cifra de cada empresa sale de baseline._evaluate_company, con el umbral de baseline.py, filing_year "2025" ("2024" para la presentación
  vieja de un cambio), consolidated en las de la CVM, y estas frases:
    total_assets          total assets                                                   instant
    current_assets        total current assets                                           instant
    current_liabilities   total current liabilities                                      instant
    equity                SEC: stockholders' equity attributable to the parent           instant
                          CVM: consolidated equity                                       instant
    net_income            SEC: net income attributable to the parent                     annual
                          CVM: consolidated net income                                   annual
    operating_cash_flow   net cash from operating activities                             annual
    revenue               net revenue from sales of goods and services                   annual
    cash                  cash and cash equivalents                                      instant
- Las cinco razones, como las definen las reglas de la casa. asset_growth usa total assets en la fecha y un año antes, menos uno.
- La más alta se elige sin redondear. Un empate, o que a una sola empresa le falte la cifra, es no_answer. Lo mismo al contar.
- Un cambio es la presentación nueva menos la vieja, exacto y con su signo.
- Las razones y el crecimiento se redondean a 4 decimales solo al responder, con ROUND_HALF_EVEN. Lo demás no se redondea.
- Cuando se pide una empresa y después una cifra de ella, la respuesta es la cifra. evidence lleva las cuentas de todo lo que se usó, sin
  repetir y en orden, como en baseline.py.

5. LO QUE NO SE ENTIENDE
- Si no está claro qué se pide, de quién o de cuándo, es no_answer. También si la empresa no está en el almacén. Ningún texto hace caer el
  programa, por raro que sea.
- Un dato dañado del almacén sí detiene la corrida. No atrapes errores para volverlos no_answer: revisa antes lo que mandas.

6. AJUSTAR
- El programa se va a medir con preguntas que no tienes. Salen de encargos como los de briefs.jsonl y las escribió la misma persona. Cada cifra se
  nombra de tres maneras, en partes iguales, y words dice cuál: con su nombre habitual, con otro nombre aceptado, o descrita con palabras de
  todos los días. Las trece cifras y las cinco formas de pedir pueden salir con cualquiera de las tres, aunque en las 40 no se vea.
- Por eso, acertar las 40 no es la meta. Piensa en cómo diría cada cifra otra persona, y que una expresión sirva para frases parecidas. Una que
  solo sirve para una pregunta de estas no ayuda.
- No hay puntaje mínimo. Se reporta lo que salga.
- Para medir, con otro nombre cada vez:
    python scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/n1.jsonl
    python scripts/grade.py score --benchmark v2 --split dev --responses build/n1.jsonl --out build/n1 --name n1
- Las 40 terminan en menos de dos minutos.

7. PRUEBAS
Primero la prueba que falla y después el código. Con preguntas, empresas y vocabularios inventados, y una caja de herramientas de mentira o un
almacén pequeño en tmp_path: no leen build/ ni benchmark/. Cubren cada forma de pedir, cada cifra, cada regla de los nombres, la fecha con día y
con solo el año, el empate, el dato que falta, el signo del cambio, el redondeo, cada error del vocabulario, los textos raros, y que el
vocabulario de verdad carga. Al final, hasta que diga 0 pending:
  python scripts/mutate.py scripts/lexical_v2.py --tests tests/test_lexical_v2.py
En tests/mutants_accepted.toml van los cambios que de verdad no importan, con su razón, según el ADR 0014. La primera línea de cada grupo es
[[accepted]], con reason e ids.

En el resumen: cuántas de las 40 acierta, cuáles no y por qué, qué frases agregaste pensando en preguntas que no tienes, y cualquier parte ambigua
con la lectura que elegiste.
```

4. Corre `build/vigia.py` con su bitácora. Lo único que puede abrir fuera de su carpeta es ese `python.exe`. Si abrió, buscó o listó algo del resto del
   repo, mira qué era: si pudo ver una de las 20, la tabla de `prompts/v2_writer.md` o los programas que comprueban las preguntas, ese trabajo no vale.
   Borra lo que escribió y repite **una** vez en otra conversación, diciéndoselo. Una ruta cortada que no se pueda aclarar va arriba del log.
5. Comprueba que los demás archivos de la carpeta no cambiaron, con sus huellas contra los del repo y las que mostró el programa del paso 2. Copia al repo
   `scripts/lexical_v2.py`, `config/lexical_v2.toml` y `tests/test_lexical_v2.py`, y agrega al final de `tests/mutants_accepted.toml` los grupos nuevos.
6. En el repo: `pytest` completo, `mutate.py` de `lexical_v2.py` en `0 pending`, y esta revisión, `ACEPTADO`. Usa una referencia que hizo Claude aparte, con un
   lector perfecto, y cambia las empresas de las preguntas. No muestra textos. Tarda unos minutos.

```python
# Revision de la etapa E6b. No abre ninguna carpeta exam/ ni muestra texto de las preguntas.
import contextlib, copy, csv, io, json, random, re, shutil, sys, time, tomllib
from decimal import Decimal as D
from pathlib import Path
ROOT, work, bad = Path.cwd(), Path("build/acc_e6b").resolve(), []
sys.path.insert(0, str(ROOT / "scripts"))
import baseline, grade, lexical_v2, tools
def need(ok, what):
    print("ok  " if ok else "MAL ", what, flush=True)
    if not ok:
        bad.append(what)
def run(*args, root=ROOT):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = lexical_v2.main([str(a) for a in args], root=root)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue() + err.getvalue()
rows = lambda n: [json.loads(line) for line in Path(f"benchmark/v2/dev/{n}.jsonl").read_text(encoding="utf-8").splitlines()]
RESERVED = {f"v2-dev-{n}" for n in "003 004 005 007 015 016 018 023 024 025 027 028 033 036 042 043 045 056 059 060".split()}
Q = {q["id"]: q["question"] for q in rows("questions")}
S, A = {s["id"]: s for s in rows("specs")}, {a["id"]: a for a in rows("answers")}
seen = [i for i in Q if i not in RESERVED]
NI = {"sec": "net income attributable to the parent", "cvm": "consolidated net income"}
EQ = {"sec": "stockholders' equity attributable to the parent", "cvm": "consolidated equity"}
PHRASE = {"total_assets": ("total assets", "instant"), "current_assets": ("total current assets", "instant"), "current_liabilities": ("total current liabilities", "instant"),
          "equity": (EQ, "instant"), "net_income": (NI, "annual"), "operating_cash_flow": ("net cash from operating activities", "annual"),
          "revenue": ("net revenue from sales of goods and services", "annual"), "cash": ("cash and cash equivalents", "instant")}
PARTS = {"current_ratio": ("current_assets", "current_liabilities"), "return_on_assets": ("net_income", "total_assets"), "equity_ratio": ("equity", "total_assets"),
         "net_margin": ("net_income", "revenue"), "asset_growth": ("total_assets", "total_assets")}
def figure(box, comp, metric, date, year="2025"):
    metric = "total_assets" if metric == "total_assets_prev" else metric
    source, cid = comp
    quantities = []
    for n, part in enumerate(PARTS.get(metric, (metric,))):
        phrase, duration = PHRASE[part]
        when = f"{int(date[:4]) - 1}{date[4:]}" if metric == "asset_growth" and n else date
        quantities.append(baseline.QuantitySpec(phrase[source] if isinstance(phrase, dict) else phrase, when, duration))
    parsed = baseline.ParsedQuestion(source, (cid,), year, source == "cvm", False, tuple(quantities), metric == "asset_growth")
    got = baseline._evaluate_company(box, parsed, cid, True, baseline.SIMILARITY_THRESHOLD)
    return None if got is None else D(got.value)
def expected(box, s, comps):
    kind, metric, date = s["type"], s["metric"], s["date"]
    ratio = metric in PARTS
    def top(m):
        values = [figure(box, c, m, date) for c in comps]
        return None if None in values or values.count(max(values)) > 1 else comps[values.index(max(values))]
    value = company = None
    if kind == "restated":
        new, old = figure(box, comps[0], metric, date), figure(box, comps[0], metric, date, "2024")
        value = None if None in (new, old) else new - old
    elif kind == "count":
        values, ratio = [figure(box, c, metric, date) for c in comps], False
        value = None if None in values else D(sum(v < 0 for v in values))
    elif kind in ("comparison", "cross"):
        best = top(metric)
        company = best and best[1]
    elif kind in ("two_step", "trap"):
        best = top(s["first_metric"])
        value = best and figure(box, best, metric, date)
    else:
        value = figure(box, comps[0], metric, date)
    return (value if value is None or not ratio else round(value, 4)), company
def read(text):
    r = json.loads(text) if isinstance(text, str) else text
    return (None if r["value"] is None else D(r["value"])), r["company"]
class Box:
    """Solo deja pasar las cuatro herramientas."""
    def __init__(self, box): self.box, self.names = box, set()
    def call(self, name, arguments):
        self.names.add(name)
        return self.box.call(name, arguments)
if work.exists():
    raise SystemExit("FAIL  build/acc_e6b ya existe")
work.mkdir(parents=True)
try:
    files = {p: Path(p).read_text(encoding="utf-8") for p in ("scripts/lexical_v2.py", "config/lexical_v2.toml", "tests/test_lexical_v2.py") if Path(p).exists()}
    need(len(files) == 3, "estan los tres archivos")
    program = {k: v for k, v in files.items() if not k.startswith("tests/")}
    with open("benchmark/v2/inputs/companies.csv", encoding="utf-8", newline="") as f:
        companies = list(csv.DictReader(f))
    flat = lambda t: " ".join(re.findall(r"[a-z0-9]+", tools.normalize_text(t)))
    long_names = {flat(c["name"]) for c in companies if len(flat(c["name"]).split()) >= 3}
    inside = {p: sum(f" {n} " in f" {flat(t)} " for n in long_names) for p, t in program.items()}
    ids = {p: len(re.findall(r"v2-dev|\d{2}\.\d{3}\.\d{3}/|\b\d{6,}\b", t)) for p, t in program.items()}
    need(not any(inside.values()) and not any(ids.values()), f"programa y vocabulario sin empresas, ids ni cifras largas {inside} {ids}")
    def grams(ids, n=7):
        out = set()
        for i in ids:
            text = Q[i]
            for c in S[i]["companies"]:
                text = text.replace(c["name"], " | ").replace(c["company_id"], " | ")
            for piece in text.split("|"):
                w = flat(piece).split()
                out |= {" ".join(w[k:k + n]) for k in range(len(w) - n + 1)}
        return out
    only = grams(RESERVED) - grams(seen)
    leak = {p: sum(f" {g} " in f" {flat(t)} " for g in only) for p, t in files.items()}
    need(not any(leak.values()), f"ningun trozo de 7 palabras que solo este en las reservadas {leak}")
    need(not re.search(r"(?:answers|specs|briefs)\.jsonl|facts\.csv|companies\.csv|import grade|from grade", program["scripts/lexical_v2.py"]), "el programa no nombra respuestas, encargos ni al calificador")

    store = ROOT / "build/store.duckdb"
    alone = work / "solo"
    (alone / "benchmark/v2/dev").mkdir(parents=True)
    (alone / "config").mkdir()
    shutil.copy("config/lexical_v2.toml", alone / "config/lexical_v2.toml")
    lines = [line for line in Path("benchmark/v2/dev/questions.jsonl").read_text(encoding="utf-8").splitlines(keepends=True) if json.loads(line)["id"] in seen]
    (alone / "benchmark/v2/dev/questions.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
    (alone / "benchmark/v2/exam").mkdir()
    shutil.copy(alone / "benchmark/v2/dev/questions.jsonl", alone / "benchmark/v2/exam/questions.jsonl")
    base = ("--store", store)
    start = time.time()
    code, screen = run("--split", "dev", *base, "--out", alone / "a.jsonl", root=alone)
    spent = time.time() - start
    need(code == 0 and spent < 120, f"las 40, solo con las preguntas y el vocabulario: {spent:.0f} s {screen[-200:] if code else ''}")
    code, _ = run("--split", "dev", *base, "--out", alone / "b.jsonl", root=alone)
    need((alone / "a.jsonl").read_bytes() == (alone / "b.jsonl").read_bytes(), "dos corridas iguales")
    got = {r["id"]: r["response"] for r in map(json.loads, (alone / "a.jsonl").read_text(encoding="utf-8").splitlines())}
    need(list(got) == seen and all(grade.parse_response(t) for t in got.values()), "una respuesta por pregunta, en orden y con el formato")
    before = (alone / "a.jsonl").read_bytes()
    need(run("--split", "dev", *base, "--out", alone / "a.jsonl", root=alone)[0] == 1 and (alone / "a.jsonl").read_bytes() == before, "no escribe encima")
    need(run("--split", "exam", *base, "--out", alone / "e.jsonl", root=alone)[0] == 1 and not (alone / "e.jsonl").exists(), "no corre exam sin --confirm-exam")
    need(run("--split", "dev", "--store", alone / "no.duckdb", "--out", alone / "e.jsonl", root=alone)[0] == 1 and not (alone / "no.duckdb").exists(), "sin almacen, error")
    good = tomllib.loads((alone / "config/lexical_v2.toml").read_text(encoding="utf-8"))
    known = {*PHRASE, *PARTS}
    need(set(good) == {"metrics", "operations"} and set(good["metrics"]) == known, "vocabulario: dos tablas y una lista por cifra")
    dump = lambda d: "\n".join(f"[{table}]\n" + "\n".join(f"{k} = {json.dumps(v)}" for k, v in lists.items()) for table, lists in d.items()) + "\n"
    def spoiled(change):
        new = copy.deepcopy(good)
        change(new["metrics"])
        return dump(new)
    for what, text in (("no es TOML", dump(good) + "[[["), ("vacio", ""), ("expresion rota", spoiled(lambda m: m["equity"].append("("))), ("lista vacia", spoiled(lambda m: m.update(equity=[]))),
                       ("falta una cifra", spoiled(lambda m: m.pop("equity"))), ("sobra una cifra", spoiled(lambda m: m.update(made_up=["x"]))), ("un numero en la lista", spoiled(lambda m: m["equity"].append(3))),
                       ("expresion vacia", spoiled(lambda m: m["equity"].append("")))):
        (alone / "config/lexical_v2.toml").write_text(text, encoding="utf-8", newline="\n")
        code, screen = run("--split", "dev", *base, "--out", alone / "e.jsonl", root=alone)
        need(code == 1 and "ERROR" in screen and not (alone / "e.jsonl").exists(), f"vocabulario malo, {what}: se niega")
    (alone / "config/lexical_v2.toml").unlink()
    need(run("--split", "dev", *base, "--out", alone / "e.jsonl", root=alone)[0] == 1, "sin vocabulario, error")

    vocabulary = lexical_v2.load_vocabulary(ROOT / "config/lexical_v2.toml")
    pick, pool = random.Random(17), {s: [c for c in companies if c["source"] == s] for s in ("sec", "cvm")}
    names = [flat(c["name"]) for c in companies]
    with tools.Toolbox(store) as raw:
        box = Box(raw)
        ask = lambda text: read(lexical_v2.answer(box, text, vocabulary))
        understood, wrong = [], []
        for i in seen:
            s = S[i]
            if ask(Q[i]) == expected(raw, s, [(c["source"], c["company_id"]) for c in s["companies"]]):
                understood.append(i)
        print(f"     en {len(understood)} de las 40 da lo mismo que un lector perfecto con la misma busqueda")
        tried = none = 0
        for i in understood:
            s = S[i]
            for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 3):
                text, comps, used = Q[i], [], set()
                for n, c in enumerate(s["companies"]):
                    new = pick.choice([x for x in pool[c["source"]] if names.count(flat(x["name"])) == 1 and x["company_id"] not in used])
                    used.add(new["company_id"])
                    text = text.replace(c["name"], f"<{n}>").replace(c["company_id"], f"<<{n}>>")
                    comps.append((new["source"], new["company_id"], new["name"]))
                for n, (_, cid, name) in enumerate(comps):
                    text = text.replace(f"<<{n}>>", cid).replace(f"<{n}>", name)
                want, have = expected(raw, s, [c[:2] for c in comps]), ask(text)
                tried += 1
                none += want == (None, None)
                if have != want:
                    wrong.append((i, s["type"], want, have))
        need(not wrong, f"{tried} preguntas con otras empresas ({none} sin respuesta), distintas {len(wrong)} {wrong[:4]}")
        twice, by_name = [], {}
        for source, cid, name in raw._get_company_index():
            by_name.setdefault(" ".join(name.split()), []).append((source, cid))
        for name, comps in by_name.items():
            if len(comps) > 1:
                have = ask(f"What were the total assets of {name.upper()} at the end of 2025?")
                twice.append(have == (figure(raw, next(c for c in comps if c[0] == "cvm"), "total_assets", "2025-12-31"), None))
        need(len(twice) == 7 and all(twice), f"nombres que estan en los dos paises, sin 10-K: vale la CVM, {sum(twice)} de {len(twice)}")
        need(box.names <= {"find_company", "search_accounts", "get_values", "calculate"}, f"solo las cuatro herramientas {sorted(box.names)}")
        odd = ["", " ", "?", "What were the total assets?", "ZZZ QQQ INC: what were its total assets for 2025?", "What were the total assets of (CIK 999999999999) for 2025?",
               "x " * 300, "\u00bf\U0001f600 total assets \ud800?", "Highest total assets for 2025?", Q[seen[0]] * 3, Q[seen[0]].upper(), Q[seen[-1]].replace(" ", "  "), "(CIK 1) (CNPJ 00.000.000/0001-91) total assets 2025", "((((", "2025 " * 50]
        fails, slow = [], 0
        for n, text in enumerate(odd):
            start = time.time()
            try:
                if grade.parse_response(json.dumps(lexical_v2.answer(box, text, vocabulary))) is None:
                    fails.append((n, "formato"))
            except Exception as stop:
                fails.append((n, type(stop).__name__))
            slow = max(slow, time.time() - start)
        need(not fails and slow < 30, f"{len(odd)} textos raros sin caerse, el mas lento {slow:.1f} s {fails}")
finally:
    shutil.rmtree(work)
if bad:
    raise SystemExit(f"FAIL  {len(bad)}")
print("ACEPTADO")
```

7. Un subagente nuevo revisa el programa contra el texto y lo clasifica con N5. Recibe solo el texto y la carpeta `build/lexical_v2/`. No le digas nada de
   las 20.
8. **Una ronda de corrección** como máximo, en la misma conversación. Cuenta como el segundo ajuste. Puede tratar de errores, de reglas del texto y de
   las 40; nunca de las 20, ni de frases que a ti se te ocurran por haberlas leído. Después repite los pasos 4 a 6.
9. Commit con esos cuatro archivos: `Add the adjusted lexical baseline for v2`.

## 5. Medir una sola vez
Solo cuando la parte 4 está cerrada y en un commit. Desde aquí `lexical_v2` no cambia, salga lo que salga.
1. Corre `lexical_v2.py` con las 60, `--out build/e6_despues.jsonl`, y califícalo en `build/e6_despues`. Manda la salida de `grade.py` a un archivo
   sin mirarla, y no abras `graded.jsonl`.
2. Lo mismo con `--no-glossary`, en `build/e6_despues_sin_glosario`.
3. Este programa, con `python - build/e6_antes build/e6_despues build/e6_despues_sin_glosario`:

```python
# Separa la nota de las 60 en las 40 de ajuste y las 20 reservadas. Solo conteos, sin ids ni textos.
import json, sys
from collections import Counter
sys.path.insert(0, "scripts")
from grade import wilson_ci95
RESERVED = {f"v2-dev-{n}" for n in "003 004 005 007 015 016 018 023 024 025 027 028 033 036 042 043 045 056 059 060".split()}
rows = lambda p: {json.loads(line)["id"]: json.loads(line) for line in open(p, encoding="utf-8")}
answers, briefs = rows("benchmark/v2/dev/answers.jsonl"), rows("benchmark/v2/dev/briefs.jsonl")
for name in sys.argv[1:]:
    graded = rows(f"{name}/graded.jsonl")
    if set(graded) != set(answers):
        raise SystemExit(f"FAIL  {name}: no son las 60")
    for title, ids in (("40 de ajuste", set(answers) - RESERVED), ("20 reservadas", RESERVED), ("las 60", set(answers))):
        def rate(which):
            hits = sum(graded[i]["outcome"] == "correct" for i in which)
            low, high = wilson_ci95(hits, len(which))
            return f"{hits}/{len(which)} [{low:.1%}, {high:.1%}]"
        print(name, "|", title, "|", rate(ids), "| con respuesta", rate([i for i in ids if answers[i]["status"] == "answered"]), "|",
              ", ".join(f"{w} {rate([i for i in ids if briefs[i]['words'] == w]).split(' ')[0]}" for w in ("usual", "other_name", "described")), "|",
              dict(sorted(Counter(graded[i]["outcome"] for i in ids).items())))
```

4. Si el programa se cae con las 60, no lo arregles: anota el tipo de error, sin el texto de la pregunta, y dilo arriba del log.
5. Llena "Resultado" en el ADR 0017 con una tabla de esas cifras, con sus márgenes, y las huellas de `scripts/lexical_v2.py` y
   `config/lexical_v2.toml`. Agrega `tests/test_lexical_v2_frozen.py`, con esas dos huellas:

```python
"""The adjusted baseline is frozen before the exam (ADR 0017, A5)."""
import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FROZEN = {
    "scripts/lexical_v2.py": "...",
    "config/lexical_v2.toml": "...",
}


@pytest.mark.parametrize("name", FROZEN)
def test_the_adjusted_baseline_does_not_change(name: str) -> None:
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == FROZEN[name]
```

6. En `CLAUDE.md`, marca la Meta 2 y agrega `lexical_v2` a la línea de la línea base, con sus aciertos en las 20. Commit: `Measure and freeze the v2 baseline`.

## 6. Cierre
1. `python scripts/data.py verify`, `pytest` completo, `main` en `8bfc5dc`, `benchmark/v1/` y `benchmark/v2/` con sus huellas, sin `results/exam_runs.jsonl` y
   `git status --short` vacío. Ningún archivo de `build/lexical_v2/` quedó en git.
2. Si la copia de GitHub quedó lista en la parte 1: otra vez el programa del historial y el de privado, y `git push -u origin linea-base-v2`. Compara el commit
   con `git ls-remote origin`.
3. Log `logs/AAAA-MM-DD-HHMM-26-linea-base-y-agente-en-v2.md`, con lo de siempre, la cuota antes y después, y las partes ambiguas con la lectura elegida.
   Arriba, la tabla de la parte 5 y si la copia de GitHub quedó hecha. Si no, qué tiene que hacer SOKA, paso por paso.

   Después, detente.

## Diff
```diff
diff --git a/CLAUDE.md b/CLAUDE.md
index b88c716..9ffa276 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -81,16 +81,18 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 ## Metas (publicación: 24 de enero de 2027)
 - [x] **0. Repo + descarga y verificación de CVM y SEC.** Se cierra cuando
       `download --confirm` y `verify` pasen con ambas fuentes. Cerrada el 2026-12-23.
-- [ ] 1. Banco de pruebas pre-registrado (preguntas, respuestas exactas, criterio de acierto).
+- [x] 1. Banco de pruebas pre-registrado (preguntas, respuestas exactas, criterio de acierto). `v1` cerrado el
+      2026-12-24 y `v2` el 2026-12-28.
 - [ ] 2. Línea base sin IA.
 - [ ] 3. Agente con registro de cada ejecución.
 - [ ] 4. Evaluación del agente contra la línea base.
 - [ ] 5. Publicación (README, resultados, demo).
 
-## Estado (2026-12-24)
+## Estado (2026-12-28)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
-- Repo git local en `main`, sin remoto.
+- `main` tiene todo lo aprobado. Copia en un repositorio **privado** de GitHub (ADR 0017, A9): al cerrar una tarea se suben `main` y la
+  rama de trabajo. Nunca `--force`, y no se hace público sin el sí de SOKA.
 - Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
   [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
   [ADR 0009](docs/adr/0009-generacion-del-banco.md).
@@ -98,7 +100,9 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   un cambio crea `v2`. `tests/test_benchmark_v1.py` fija los SHA-256 y lo reconstruye.
 - La respuesta exacta tiene dos cálculos independientes, `scripts/calc.py` (Antigravity) y
   `scripts/calc_sql.py` (Claude Code). Coinciden en 4.620 empresas y 49.417 valores.
-- **Calificador** en `main`: `scripts/grade.py` ([ADR 0010](docs/adr/0010-calificador.md)).
+- **Banco v2 congelado** en `benchmark/v2/`: 300 de examen y 60 de ajuste, con otra redacción y cinco tipos difíciles
+  ([ADR 0015](docs/adr/0015-banco-v2.md) y [ADR 0016](docs/adr/0016-congelar-y-calificar-v2.md)). El examen se escribió a ciegas: nadie lo ha leído.
+- **Calificador** en `main`: `scripts/grade.py` ([ADR 0010](docs/adr/0010-calificador.md)), para `v1` y `v2`.
 - **Almacén y herramientas** en `main`: `scripts/store.py` y `scripts/tools.py`
   ([ADR 0011](docs/adr/0011-datos-y-herramientas.md)). El almacén se reconstruye en `build/`.
 - **Línea base** en `main`: `scripts/baseline.py`. Acierta 40 de 40 en ajuste, pero solo con la redacción de
@@ -108,7 +112,7 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - Errores conocidos que no detienen nada: `docs/pendientes.md`.
 - **Calidad de las pruebas:** `scripts/mutate.py` cambia una cosa a la vez en un script y las pruebas
   tienen que notarlo ([ADR 0014](docs/adr/0014-calidad-de-las-pruebas.md)). Reemplaza los ensayos de 12.
-- El examen no se ha corrido. Cada corrida queda en `results/exam_runs.jsonl`.
+- Ningún examen se ha corrido. Cada corrida queda en `results/exam_runs.jsonl`.
 - El agente y la línea base solo pueden ver `questions.jsonl`. Nada que corra un agente debe
   tener acceso al resto de `benchmark/`.
 - DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
@@ -117,7 +121,7 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Banco `v2` ([ADR 0015](docs/adr/0015-banco-v2.md)), en la rama `banco-v2` y por partes: datos y respuestas
-exactas (tarea 19), redacción de las preguntas, lectura de SOKA, y congelar. Después, SOKA decide el proveedor,
-el modelo, el presupuesto y dónde vive la llave. Ningún examen se corre antes de eso. Nadie que ajuste el agente
-o la línea base lee el examen de `v1` ni el de `v2`.
+Línea base y agente en `v2` ([ADR 0017](docs/adr/0017-linea-base-y-agente-en-v2.md)), en la rama `linea-base-v2` (tarea 26). `lexical_v2` se ajusta
+con 40 preguntas; las otras 20 se miden una sola vez y no se le muestran ni se le describen a quien ajusta. Después, SOKA decide el proveedor, el
+modelo, el presupuesto y dónde vive la llave. Ningún examen se corre antes de eso. Nadie que ajuste el agente o la línea base lee el examen de
+`v1` ni el de `v2`.
diff --git a/docs/adr/0015-banco-v2.md b/docs/adr/0015-banco-v2.md
index 84a1de4..0d7e580 100644
--- a/docs/adr/0015-banco-v2.md
+++ b/docs/adr/0015-banco-v2.md
@@ -57,7 +57,7 @@ lecturas de las 60 son idénticas.
 - **V7. Respuestas exactas.** Como en `v1`: dos cálculos independientes, uno en Python y otro en SQL. Si difieren, se
   detiene. La selección es fija: sale del SHA-256 de la semilla, sin azar.
 - **V8. Comparación justa.** `lexical` se puede ajustar con las 60 de ajuste, dos veces como máximo, igual que en `v1`.
-  Se publica antes y después de ajustarla.
+  Se publica antes y después de ajustarla. Desde el [ADR 0017](0017-linea-base-y-agente-en-v2.md), se ajusta con 40 y se mide con las otras 20.
 - **V9. Qué se afirma.** Antes del examen se fija una sola comparación principal: un modelo contra `lexical` ajustada,
   sobre las 300 de `v2`, con McNemar y p < 0,05. Lo demás, por bloque o por tipo, es descriptivo.
 
diff --git a/docs/adr/0017-linea-base-y-agente-en-v2.md b/docs/adr/0017-linea-base-y-agente-en-v2.md
new file mode 100644
index 0000000..ba7ef78
--- /dev/null
+++ b/docs/adr/0017-linea-base-y-agente-en-v2.md
@@ -0,0 +1,56 @@
+# ADR 0017 (D17)
+
+## Contexto
+El banco `v2` está congelado y el calificador lo conoce ([ADR 0016](0016-congelar-y-calificar-v2.md)), pero la línea base y el
+agente solo leen `v1`. Medido el 2026-12-28 en las 60 de ajuste:
+- `lexical`, sin ajustar, acierta 14 de 60: lo mismo que decir siempre "no se puede". En `v1` acertaba 40 de 40.
+- Con un lector perfecto, que recibe qué se pide y de qué empresas, la búsqueda de cuentas de `lexical` acierta 60 de 60. Lo único que le
+  falta es entender la pregunta.
+- Un lector de prueba, hecho por Claude con las 40 que A5 deja a la vista, acierta 38 de esas 40 y 15 de las otras 20. Claude ya había
+  leído las 60, así que 15 de 20 puede ser más de lo que saca quien no las ha visto.
+
+V8 permitía ajustar `lexical` con las 60. Medirla con las mismas preguntas con que se ajustó no dice cuánto entiende de otras.
+
+## Decisión
+- **A1. Elegir el banco.** La línea base y el agente reciben `--benchmark v1` o `v2`; sin la opción, `v1`, como el calificador (S6).
+- **A2. Reglas de la casa (V10).** En `v2` el agente recibe `prompts/agent_v2.md` y después `prompts/house_rules.md`. `run.json` anota el banco
+  y la huella de los dos archivos, y no se puede retomar una corrida si cambian. En `v1` no se dan: cada pregunta trae su definición.
+- **A3. `lexical_v2` es otro programa,** `scripts/lexical_v2.py`. Cambia quien lee la pregunta; la búsqueda de cuentas y los cálculos son los de
+  `scripts/baseline.py`. `lexical` queda como estaba, así que antes y después se pueden correr siempre, también en el examen.
+- **A4. Las palabras van aparte,** en `config/lexical_v2.toml`. El programa no trae frases, y se ve qué se le enseñó. Usa las mismas cuatro
+  herramientas del agente, también para encontrar una empresa por su nombre.
+- **A5. 40 para ajustar y 20 para medir.** Cambia V8. Las 20 salen con la semilla: se ordenan las 60 por bloque, tipo, grupo de palabras y el
+  SHA-256 de `<semilla>:v2:holdout:<id>`, y se toma una de cada tres. Son `v2-dev-` 003, 004, 005, 007, 015, 016, 018, 023, 024, 025, 027, 028,
+  033, 036, 042, 043, 045, 056, 059 y 060: 7 `usual`, 6 `other_name` y 7 `described`, con los nueve tipos.
+  - Se ajusta dos veces como máximo, igual que decía V8. Las 20 se miden **una sola vez, al final**. Después `lexical_v2` no cambia.
+  - El agente se ajusta con las mismas 40.
+- **A6. Quien ajusta no ve cómo se escribió el examen.** Trabaja en una carpeta donde no están las 20, ni las instrucciones y la tabla de nombres
+  de quien escribió las preguntas, ni los programas que las comprueban. Tiene las 40, las reglas de la casa y lo que sepa de finanzas.
+- **A7. Lo que no se entiende se contesta "no se puede".** Un dato dañado sí detiene la corrida.
+- **A8. Sin meta de puntaje** (L4). Se publica antes y después, en las 40, en las 20 y por grupo de palabras. También cuántas de las que tienen
+  respuesta: decir siempre "no se puede" acierta 14 de 60 sin entender nada.
+- **A9. Copia privada.** El repo se sube a un repositorio privado de GitHub. Al cerrar cada tarea se suben `main` y la rama de trabajo, sin
+  `--force`. Hacerlo público es otra decisión, para la publicación.
+
+## Alternativa
+- **A3.** Cambiar `lexical`: ya no se podría volver a medir cómo era antes de ajustarla.
+- **A4.** Expresiones dentro del programa, como en `v1`.
+- **A5.** Ajustar y medir con las 60, como decía V8. O escribir 20 preguntas nuevas solo para medir: habría que comprobarlas como las demás.
+- **A6.** Dar la tabla de otros nombres. Es la que usó quien escribió el examen: sería darle parte de las respuestas.
+- **A7.** Contestar la cifra más probable. Subiría algunos aciertos y también las respuestas inventadas.
+- **A9.** Seguir en un solo disco hasta publicar.
+
+## Consecuencias
+- Con 20 preguntas el margen es grande: 10 de 20 es entre 30 % y 70 % al 95 %. Sirve para ver si se cayó mucho, no para comparar versiones.
+- `lexical_v2` puede quedar alta, y entonces al agente le costará más ganarle. Es la comparación justa que pide V8.
+- Claude y Claude Code leyeron las 60 antes de esta decisión. Lo que le escriben a quien ajusta no cita ni describe ninguna de las 20.
+- Quien ajusta es Gemini, que también escribió las preguntas, en otra conversación. Puede acertar mejor sus propias frases. Favorece a la
+  línea base, no al agente. Se declara.
+- El examen queda en GitHub, en un repositorio que solo ve SOKA.
+
+## Resultado
+Pendiente. Lo llena la tarea 26, con la huella de los dos archivos de `lexical_v2`.
+
+## Estado
+aprobada 2026-12-28. SOKA eligió A5 y A9 entre las opciones de la revisión de la tarea 25. El resto lo aprueba al pedir la tarea 26, antes de
+ajustar.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index 2897421..a6afe21 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -21,3 +21,4 @@ que él responda.
 | [D14](0014-calidad-de-las-pruebas.md) | Calidad de las pruebas: lista completa de cambios mecánicos en vez de ensayos de 12 | aprobada 2026-12-24 |
 | [D15](0015-banco-v2.md) | Banco `v2`: otra redacción y cinco tipos difíciles, con `v1` de control | aprobada 2026-12-25 |
 | [D16](0016-congelar-y-calificar-v2.md) | Congelar el banco `v2` y calificarlo: archivos, aciertos de los tipos nuevos, evidencia e informe | aprobada 2026-12-28 |
+| [D17](0017-linea-base-y-agente-en-v2.md) | Línea base y agente en `v2`: 40 preguntas para ajustar, 20 para medir una vez, y copia privada | aprobada 2026-12-28 |
diff --git a/prompts/agent_v2.md b/prompts/agent_v2.md
new file mode 100644
index 0000000..94d951e
--- /dev/null
+++ b/prompts/agent_v2.md
@@ -0,0 +1,15 @@
+You are a financial data analyst. Answer each question using only the provided tools to look up reported financial data and perform calculations. Do not rely on memory or guess any figures. The house rules at the end say which filing to use, how each figure is defined and in what form to give it. They apply unless the question says otherwise.
+
+Respond with a single JSON object and nothing else (no markdown fences or extra text). The JSON object must have exactly four keys:
+- "status": either "answered" or "no_answer".
+- "value": a decimal string with the figure the question asks for: an amount, a ratio or growth (for instance "0.1525", not a percentage), a count or a change. Put a minus sign in front of a negative figure. Set to null when the answer is a company or when status is "no_answer".
+- "company": the identifier string (CIK or CNPJ) of the company when the answer is a company, or null otherwise. When the question asks for a company and then for a figure of that company, the answer is the figure.
+- "evidence": a list of objects with keys "source" (the source_id of the rows used), "account", and "period" (YYYY-MM-DD) documenting every figure used, or an empty list when status is "no_answer".
+
+If the available data does not allow answering the question, respond with status "no_answer".
+
+Sample (answered):
+{"status": "answered", "value": "48250000", "company": null, "evidence": [{"source": "sample-2025", "account": "TotalAssetsSample", "period": "2025-12-31"}]}
+
+Sample (no_answer):
+{"status": "no_answer", "value": null, "company": null, "evidence": []}
```
