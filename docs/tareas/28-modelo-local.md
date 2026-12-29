# Tarea 28: conectar un modelo gratis en este PC y probarlo con las 40

Preparada por Claude desde el chat el 2026-12-29, después de comprobar la tarea 27.

**Qué decidió SOKA el 2026-12-29 en el chat:** el examen queda como estaba, no se gasta dinero en modelos, se usan los que ya tiene instalados, y las preguntas escritas por
personas son un complemento para después de publicar. También dijo que GitHub ya está listo.

**Qué aprueba al pedirte esta tarea:**
1. Unir `linea-base-v2` a `main` y subirla al repositorio privado.
2. El ADR 0018, que está en el diff: un modelo abierto en Magnitude, que ya está instalado en este PC.
3. Contestar las 40 de ajuste con los modelos que ya están instalados, tres como máximo.

**No aprueba:** bajar ningún modelo, ni con Magnitude ni de otra parte; gastar dinero, usar una llave o una API de internet, medir las 20 reservadas, correr un examen, cambiar `prompts/`, tocar `lexical_v2`, instalar o actualizar
programas, unir `agente-local` a `main`, hacer público el repositorio, `--force`, ni borrar las copias de `build/`.

**El reloj:** 4 horas para empezar un paso, contadas desde que empiezas esta tarea. No cuenta el tiempo parado por un límite de uso, porque se cerró la sesión o porque el PC se
quedó sin memoria, ni el que un modelo tarde en contestar. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %. Lo demás
de los límites de la tarea 09 sigue igual, y las listas de archivos se pueden ampliar solo con archivos de `tests/`. SOKA no está: no esperes revisión entre
pasos.

**Un error real te detiene solo si N5 dice que detiene.** Los demás van a `docs/pendientes.md`, con su caso, y sigues.

**Siguen las dos reglas:** ninguna carpeta `exam/`, y nada que cite, describa o insinúe las 20 reservadas. Los modelos solo contestan las 40, desde una carpeta donde las 20 no
están.

## 1. Unir y subir
1. Estás en `linea-base-v2`, en `19595ce`. `main` está en `8bfc5dc`. No hay remoto. `git status --short` solo muestra esta tarea.
2. `git checkout main`, `git merge --ff-only linea-base-v2` y `git checkout -b agente-local`. `python -m pytest`: 1.366 pasan.
3. Los pasos 3 a 6 de la parte 1 de la tarea 26, como están ahí: historial limpio, sin quedarse esperando una contraseña, privado, y `git push -u origin main`.
4. Si no se puede, no lo intentes de otra forma: sigue, y arriba del log va el error exacto y qué falta.

## 2. La decisión
1. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `CLAUDE.md` | `f496eb0d604cad1d2d71572b8d6bf11eb299e25477ebbf0f436d952c58442211` |
| `docs/adr/0018-modelo-local-y-examen.md` | `a8973b4d4a6338b52573b84abc824f9853eaf6a77b886af969f179284a6f2b0d` |
| `docs/adr/README.md` | `85d0fb76ac7ac86bbab0fa0c52fa0e9148189921304995f099740baada863894` |

2. Si la copia de GitHub no quedó hecha, cambia en `CLAUDE.md` la línea que dice que hay una copia: que diga que falta.
3. `git add` de esos tres y esta tarea, y la revisión de lo preparado de la tarea 26 con esa lista: `ACEPTADO`. Mensaje: `Use a free local model for the agent (ADR 0018)`.

## 3. El conector, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E8 del proyecto ops-agent-bench: el agente usa un modelo que corre en este mismo equipo. Rama agente-local.
Lee AGENTS.md, docs/adr/0013-ciclo-del-agente.md, docs/adr/0014-calidad-de-las-pruebas.md y docs/adr/0018-modelo-local-y-examen.md. Esas
decisiones ya están aprobadas. Si falta una, no la tomes: termina con estado bloqueado y la pregunta.

REGLAS
- No abras ninguna carpeta exam/, ni en benchmark/v1/, ni en benchmark/v2/, ni en build/. Tampoco logs/, build/lexical_v2/, build/ajuste_v2/ ni
  %LOCALAPPDATA%\ops-agent-bench. No corras nada con --split exam sobre los datos reales.
- No llames a ningún modelo ni a internet. Las pruebas usan un servidor de mentira en 127.0.0.1, con http.server.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/local_model.py y tests/test_local_model.py, nuevos; scripts/models.py, scripts/agent.py, tests/test_agent.py y
  tests/mutants_accepted.toml. prompts/ y benchmark/ no se tocan.
- Lo que este texto no nombra sigue igual. Una prueba que ya existe solo se cambia si contradice este texto.

1. models.py
- ModelReply tiene dos campos más, con "" por defecto: reasoning y finish_reason.
- ContextFull es un ModelError que no se reintenta: la conversación ya no cabe en el contexto del modelo.

2. local_model.py
- LocalModel cumple Model. Su name es local:<id>. Su settings es un dict con base_url, server, weights_file (solo el nombre del archivo),
  weights_sha256, temperature 0, seed 2027, max_output_tokens 8192 y timeout_s 900.
- Solo acepta una dirección http cuyo equipo sea 127.0.0.1, localhost o ::1. Otra cosa es un error al crearlo. No sigue redirecciones y no usa el
  proxy del sistema.
- step hace un POST a <base_url>/chat/completions con model, messages, tools, temperature, seed, max_tokens y stream false. Nada más.
- Mensajes: system y user, tal cual. assistant lleva content, tool_calls si pidió herramientas, con los argumentos como texto JSON, y
  reasoning_content si hubo razonamiento. tool lleva tool_call_id y content. Las herramientas van como function, con name, description y su
  input_schema en parameters.
- Respuesta: text es content, o "" si es null. Usage sale de usage.prompt_tokens y usage.completion_tokens. reasoning, de reasoning_content.
  finish_reason, de finish_reason. Una llamada sin id recibe uno.
- Argumentos que no son un objeto JSON no son un error del programa. La llamada sigue con {"invalid_arguments": <el texto>}: la herramienta la rechaza y
  el modelo recibe ese error.
- Errores: 400 o 413 cuyo texto habla del contexto es ContextFull. 429, 5xx, tiempo agotado y conexión rechazada se reintentan. Otro 4xx, una respuesta que no es
  JSON o a la que le falta choices, message o usage, no. Siempre un ModelError, con el código y máximo 500 caracteres del cuerpo.

3. agent.py
- --model acepta también local:<id>, con --base-url (por defecto http://127.0.0.1:10100/inference/v1), --weights, la ruta del archivo de pesos, y
  --server, el nombre y la versión del servidor. Los dos últimos son obligatorios con local: y no se aceptan con no-answer. Que falte uno, esté vacío, no
  exista el archivo o la dirección no sirva es un error antes de crear la carpeta de la corrida.
- run.json lleva model_settings justo después de model: el settings del modelo, o null si no tiene. --resume se niega si cambia. Un run.json sin esa clave
  es null.
- El evento model_reply guarda reasoning y finish_reason solo si no están vacíos.
- El razonamiento vuelve al modelo dentro de la misma pregunta: el mensaje assistant lleva reasoning si lo hubo. Entre preguntas no pasa nada.
- Con ContextFull, la pregunta termina: se anota un evento context_full con el error, su respuesta es "" y la corrida sigue con la siguiente. Al retomar cuenta
  como contestada, igual que max_steps.
- Con los demás modelos, los mensajes, los eventos y run.json quedan igual que hoy, salvo model_settings.

PRUEBAS
Primero la prueba que falla y después el código. Contra el servidor de mentira: el cuerpo exacto de cada pedido en una conversación de dos pasos con dos
herramientas y con razonamiento, cada error y cuántas veces se intenta, los argumentos malos, el contexto lleno en la mitad de una corrida y al
retomarla, cada dirección que se rechaza, la redirección, el proxy, cada opción que falta y retomar con otros pesos u otro servidor. Las esperas entre
reintentos no se esperan de verdad. Corre todas las pruebas y estas tres, hasta que digan 0 pending:
  python scripts/mutate.py scripts/local_model.py --tests tests/test_local_model.py --jobs 6
  python scripts/mutate.py scripts/agent.py --tests tests/test_agent.py tests/test_local_model.py --jobs 6
  python scripts/mutate.py scripts/models.py --tests tests/test_agent.py tests/test_local_model.py --jobs 6
En tests/mutants_accepted.toml puedes agregar grupos, con su razón, y quitar los de estos programas que ya no existan. No toques los de otros.
Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance y bitácora, `pytest` completo y los tres `mutate.py`: `0 pending`.
2. Esta revisión, con `python - 19595ce`: `ACEPTADO`. Usa un servidor de mentira:

```python
# Revision de la etapa E8 con un servidor de mentira en este equipo. No usa ningun modelo ni abre ninguna carpeta exam/.
import contextlib, hashlib, importlib.util, io, json, os, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
BASE, ROOT, work, bad = sys.argv[1], Path.cwd(), Path("build/acc_e8").resolve(), []
sys.path.insert(0, str(ROOT / "scripts"))
def need(ok, what):
    print("ok  " if ok else "MAL ", what, flush=True)
    if not ok:
        bad.append(what)
class Fake(ThreadingHTTPServer):
    """Contesta lo que diga plan(cuerpo, turno): (codigo, cuerpo) o (codigo, cuerpo, cabeceras)."""
    def __init__(self, plan):
        self.plan, self.seen = plan, []
        super().__init__(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}/v1"
        threading.Thread(target=self.serve_forever, daemon=True).start()
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        body = json.loads(raw) if raw else None
        self.server.seen.append((self.path, body))
        code, text, *more = self.server.plan(body, len(self.server.seen))
        data = (text if isinstance(text, str) else json.dumps(text)).encode()
        self.send_response(code)
        for k, v in (more[0] if more else {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    do_GET = do_POST
    def log_message(self, *a): pass
FINAL = json.dumps({"status": "answered", "value": "5", "company": None, "evidence": []})
def reply(text=None, calls=(), used=(100, 10), why="stop", think=None):
    m = {"role": "assistant", "content": text}
    if think:
        m["reasoning_content"] = think
    if calls:
        m["tool_calls"] = [{"id": i, "type": "function", "function": {"name": n, "arguments": a}} for i, n, a in calls]
    return {"choices": [{"index": 0, "message": m, "finish_reason": why}], "usage": {"prompt_tokens": used[0], "completion_tokens": used[1]}}
rows = lambda p: [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines()]
if work.exists():
    raise SystemExit("FAIL  build/acc_e8 ya existe")
work.mkdir(parents=True)
try:
    import agent, models, tools
    weights = work / "pesos.gguf"
    weights.write_bytes(b"pesos de mentira")
    def space(name, count=3):
        root = work / name
        (root / "benchmark/v2/dev").mkdir(parents=True)
        (root / "benchmark/v2/dev/questions.jsonl").write_text("".join(json.dumps({"id": f"q{n}", "question": f"Pregunta {n}: ¿cuánto?"}, ensure_ascii=False) + "\n" for n in range(1, count + 1)), encoding="utf-8", newline="\n")
        shutil.copytree(ROOT / "prompts", root / "prompts")
        return root
    def run(root, url, name="r", *more, model="local:mi-modelo", w=weights, server="Falso 1.0"):
        args = ["run", "--benchmark", "v2", "--model", model, "--split", "dev", "--store", str(ROOT / "build/store.duckdb"), "--name", name, *more]
        args += ["--base-url", url] if url else []
        args += ["--weights", str(w)] if w else []
        args += ["--server", server] if server is not None else []
        out, err, slept = io.StringIO(), io.StringIO(), agent.run_agent.__kwdefaults__ or {}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = agent.main(args, root=root)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue() + err.getvalue()
    meta = lambda root, name="r": json.loads((root / f"runs/{name}/run.json").read_text(encoding="utf-8"))
    events = lambda root, name="r": rows(root / f"runs/{name}/events.jsonl")
    answers = lambda root, name="r": {r["id"]: r["response"] for r in rows(root / f"runs/{name}/responses.jsonl")}

    # 1. Una conversacion completa
    ask = [("c1", "calculate", '{"expression": "2 + 3"}'), ("c2", "find_company", '{"query": "ZZZ não existe"}')]
    server = Fake(lambda body, n: (200, reply(None, ask, (900, 40), "tool_calls", "pienso")) if n == 1 else (200, reply(FINAL, used=(1500, 60))))
    root = space("a", 1)
    code, screen = run(root, server.url)
    need(code == 0 and len(server.seen) == 2, f"una pregunta con dos herramientas {screen[-200:] if code else ''}")
    first, second = (b for _, b in server.seen)
    system = (ROOT / "prompts/agent_v2.md").read_text(encoding="utf-8").rstrip() + "\n\n" + (ROOT / "prompts/house_rules.md").read_text(encoding="utf-8")
    need(all(p == "/v1/chat/completions" for p, _ in server.seen), "llama a chat/completions")
    need(first["messages"] == [{"role": "system", "content": system}, {"role": "user", "content": "Pregunta 1: ¿cuánto?"}], "primer mensaje: instrucciones, reglas y la pregunta")
    need(first["tools"] == [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}} for t in tools.TOOLS], "las cuatro herramientas, tal cual")
    need({k: first.get(k) for k in ("model", "temperature", "seed", "stream", "max_tokens")} == {"model": "mi-modelo", "temperature": 0, "seed": 2027, "stream": False, "max_tokens": 8192} and set(first) == {"model", "messages", "tools", "temperature", "seed", "stream", "max_tokens"}, "ajustes fijos y nada mas")
    asked, *results = second["messages"][2:]
    need(asked["role"] == "assistant" and [(c["id"], c["type"], c["function"]["name"], json.loads(c["function"]["arguments"])) for c in asked["tool_calls"]] == [(i, "function", n, json.loads(a)) for i, n, a in ask], "devuelve lo que pidio el modelo")
    need(asked.get("reasoning_content") == "pienso", "devuelve su razonamiento dentro de la misma pregunta")
    need([(m["role"], m["tool_call_id"]) for m in results] == [("tool", "c1"), ("tool", "c2")] and json.loads(results[0]["content"]) == {"result": "5"}, "resultados de las herramientas, en orden")
    m, ev = meta(root), events(root)
    want = {"base_url": server.url, "server": "Falso 1.0", "weights_file": "pesos.gguf", "weights_sha256": hashlib.sha256(b"pesos de mentira").hexdigest(), "temperature": 0, "seed": 2027, "max_output_tokens": 8192, "timeout_s": 900}
    need(m["model"] == "local:mi-modelo" and m.get("model_settings") == want and list(m).index("model") + 1 == list(m).index("model_settings"), "run.json: modelo, ajustes y huella de los pesos")
    need((m["input_tokens"], m["output_tokens"], m["answered"]) == (2400, 100, 1) and answers(root) == {"q1": FINAL}, "tokens sumados y respuesta tal cual")
    need(ev[0]["content"].get("reasoning") == "pienso" and ev[0]["content"].get("finish_reason") == "tool_calls" and "reasoning" not in ev[-2]["content"], "el registro guarda el razonamiento y por que paro")

    # 2. Argumentos malos: es un error del modelo, no de la corrida
    for label, text in (("cortados", '{"expression": "2 +'), ("una lista", '["2 + 3"]'), ("vacios", ""), ("otra clave", '{"expr": "1"}')):
        server = Fake(lambda body, n, text=text: (200, reply("", [("c1", "calculate", text)])) if n == 1 else (200, reply(FINAL)))
        root = space("b" + label.replace(" ", ""), 1)
        code, screen = run(root, server.url)
        need(code == 0 and meta(root)["tool_errors"] == 1 and "error" in json.loads(server.seen[1][1]["messages"][-1]["content"]), f"argumentos {label}: el modelo recibe el error y sigue {screen[-160:] if code else ''}")

    # 3. No cabe en el contexto: esa pregunta queda sin respuesta y la corrida sigue
    full = {"error": {"code": 400, "message": "the request exceeds the available context size", "type": "exceed_context_size_error"}}
    server = Fake(lambda body, n: (400, full) if "Pregunta 2" in body["messages"][1]["content"] else (200, reply(FINAL)))
    root = space("c")
    code, screen = run(root, server.url)
    need(code == 0 and answers(root) == {"q1": FINAL, "q2": "", "q3": FINAL} and [e["question_id"] for e in events(root) if e["kind"] == "context_full"] == ["q2"], f"contexto lleno en una de tres {screen[-160:] if code else ''}")
    count = len(server.seen)
    code, screen = run(root, server.url, "r", "--resume")
    need(code == 0 and len(server.seen) == count, "al retomar no la vuelve a preguntar")

    # 4. Fallos del servidor
    agent.time.sleep, sleep = (lambda s: None), agent.time.sleep
    agent.run_agent.__defaults__ = tuple((lambda s: None) if d is sleep else d for d in agent.run_agent.__defaults__)
    for label, plan, good, calls in (("dos 500 y despues bien", lambda b, n: (500, "x") if n < 3 else (200, reply(FINAL)), True, 3), ("un 429 y despues bien", lambda b, n: (429, "x") if n < 2 else (200, reply(FINAL)), True, 2),
                                     ("siempre 500", lambda b, n: (500, "x"), False, 4), ("404", lambda b, n: (404, "model not found"), False, 1), ("400 de otra cosa", lambda b, n: (400, "bad tools"), False, 1),
                                     ("no es JSON", lambda b, n: (200, "<html>"), False, 1), ("sin usage", lambda b, n: (200, {"choices": reply(FINAL)["choices"]}), False, 1), ("sin choices", lambda b, n: (200, {"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}), False, 1)):
        server = Fake(plan)
        root = space("d" + "".join(c for c in label if c.isalnum()), 1)
        code, screen = run(root, server.url)
        need((code == 0) == good and len(server.seen) == calls and "Traceback" not in screen and (good or "ERROR" in screen), f"{label}: sale {code} con {len(server.seen)} llamadas")
    root = space("e", 1)
    code, screen = run(root, "http://127.0.0.1:9/v1")
    need(code == 1 and "ERROR" in screen and "Traceback" not in screen, "servidor apagado: error claro")

    # 5. Nada sale de este equipo
    trap = Fake(lambda body, n: (200, reply(FINAL)))
    for url in ("http://example.com/v1", "https://api.openai.com/v1", "http://127.0.0.1.example.com/v1", "http://127.0.0.1@example.com/v1", "http://192.168.0.5:10100/v1", "http://0.0.0.0:80/v1", "ftp://127.0.0.1/v1", "127.0.0.1:80", ""):
        root = space("f" + hashlib.md5(url.encode()).hexdigest()[:6], 1)
        code, screen = run(root, None, "r", "--base-url", url)
        need(code not in (0, None) and not (root / "runs").exists() and "Traceback" not in screen, f"se niega a {url!r} antes de crear la corrida")
    server = Fake(lambda body, n: (307, "", {"Location": trap.url + "/chat/completions"}))
    code, _ = run(space("g", 1), server.url)
    need(code == 1 and not trap.seen, "no sigue una redireccion")
    old = {k: os.environ.get(k) for k in ("http_proxy", "HTTP_PROXY", "no_proxy", "NO_PROXY")}
    os.environ.update(http_proxy=f"http://127.0.0.1:{trap.server_port}", HTTP_PROXY=f"http://127.0.0.1:{trap.server_port}", no_proxy="", NO_PROXY="")
    server = Fake(lambda body, n: (200, reply(FINAL)))
    code, _ = run(space("h", 1), server.url)
    for k, v in old.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    need(code == 0 and len(server.seen) == 1 and not trap.seen, "no usa un proxy del sistema")

    # 6. Opciones y retomar
    for label, kw in (("sin pesos", dict(w=None)), ("sin servidor", dict(server=None)), ("servidor vacio", dict(server=" ")), ("pesos que no existen", dict(w=work / "no.gguf")), ("sin nombre", dict(model="local:")), ("modelo desconocido", dict(model="otro"))):
        root = space("i" + label.replace(" ", ""), 1)
        code, screen = run(root, server.url, **kw)
        need(code == 1 and not (root / "runs").exists() and "Traceback" not in screen, f"{label}: se niega")
    server = Fake(lambda body, n: (200, reply(FINAL)))
    root = space("j")
    need(run(root, server.url, "r", "--limit", "1")[0] == 0, "una corrida corta")
    before = {p.name: p.read_bytes() for p in (root / "runs/r").iterdir()}
    other = work / "otros.gguf"
    other.write_bytes(b"otros pesos")
    for label, kw in (("otros pesos", dict(w=other)), ("otro servidor", dict(server="Falso 2.0")), ("otro modelo", dict(model="local:x"))):
        code, _ = run(root, server.url, "r", "--resume", **kw)
        need(code == 1 and {p.name: p.read_bytes() for p in (root / "runs/r").iterdir()} == before, f"retomar con {label}: se niega sin tocar nada")
    need(run(root, server.url, "r", "--resume")[0] == 0 and meta(root)["answered"] == 3, "retomar igual: termina")

    # 7. Lo de antes sigue igual
    path = work / "agent_old.py"
    path.write_bytes(subprocess.run(["git", "show", f"{BASE}:scripts/agent.py"], capture_output=True, check=True).stdout)
    spec = importlib.util.spec_from_file_location("agent_old", path)
    before_agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(before_agent)
    class Box:
        def call(self, name, arguments): return {"result": "5"}
    said = [models.ModelReply("", (models.ToolCall("t", "calculate", {"expression": "1"}),), models.Usage(5, 2)), models.ModelReply(FINAL, usage=models.Usage(7, 3))]
    left, right = space("k1", 1), space("k2", 1)
    got = []
    for mod, root in ((before_agent, left), (agent, right)):
        spy = models.ScriptedModel(said)
        m = mod.run_agent(root=root, model=spy, split="dev", store_path=weights, name="r", toolbox=Box(), benchmark="v2", git_info_fn=lambda _: ("x", False))
        got.append((spy.calls, {k: v for k, v in m.items() if k not in ("started_utc", "finished_utc", "model_settings")}, [{k: v for k, v in e.items() if k not in ("utc", "ms")} for e in events(root)]))
    need(got[0] == got[1] and meta(right).get("model_settings", "falta") is None, "con otro modelo: mismos mensajes, registro y run.json, salvo model_settings en null")
    data = meta(right)
    del data["model_settings"]
    (right / "runs/r/run.json").write_text(json.dumps(data), encoding="utf-8")
    need(agent.run_agent(root=right, model=models.ScriptedModel([]), split="dev", store_path=weights, name="r", toolbox=Box(), benchmark="v2", resume=True, git_info_fn=lambda _: ("x", False))["answered"] == 1, "una corrida vieja, sin esa clave, se retoma")
finally:
    shutil.rmtree(work, ignore_errors=True)
if bad:
    raise SystemExit(f"FAIL  {len(bad)}")
print("ACEPTADO")
```

3. Un subagente que no escribió el código lo revisa contra el texto y lo clasifica con N5.

## 4. Conocer el servidor de verdad
Todo en este PC y sin instalar nada. Magnitude cambia de comandos entre versiones: míralos con `magnitude --help`. Atiende en `http://127.0.0.1:10100`, y el formato de OpenAI está en
`/inference/v1`.
1. Anota la versión de Magnitude, la memoria libre del PC y de la tarjeta, y **todos** los modelos instalados: los de Magnitude (`GET /inference/v1/models` y su lista de comandos) y los de
   Ollama, si `ollama list` existe. De cada uno: nombre, archivo, tamaño y quién lo hizo. No bajes, actualices ni borres ninguno. Cuidado: algunos comandos bajan el modelo si no está.
2. Uno de ellos lo usa el comando `modelo` de SOKA (`pi-casa`). No cambies su configuración. Si es candidato, sirve tal como está. Si estorba porque no cabe junto a otro, `modelo pausa` y, al
   terminar, `modelo normal`.
3. Los candidatos salen de la regla K5, no de tu criterio. De cada uno, el SHA-256 de su archivo de pesos. Uno que solo esté en Ollama vale si Magnitude lo carga desde ahí; si no, usa el servidor de
   Ollama, `http://127.0.0.1:11434/v1`, y anótalo como servidor.
4. Contexto: pide 65.536 tokens. Si no cabe, el mayor que cargue, con mínimo 32.768. Con menos, ese modelo no sirve. Anota cuál quedó.
5. Con cada uno, por el conector y con preguntas inventadas por ti, comprueba:
   - Que pide una herramienta cuando la necesita, y que `usage` llega.
   - Que una conversación más larga que su contexto da `ContextFull`. Si el error del servidor no nombra el contexto, ajusta el conector a lo que dice de verdad, con su prueba, en
     un commit aparte. Si el servidor la recorta en silencio, detente: así no se puede medir.
   - Si la misma pregunta dos veces da la misma respuesta. Solo se anota.
6. Si ninguno sirve, ve al cierre y dilo arriba del log, con la razón de cada uno. No bajes otro.

## 5. Las 40
1. Este programa arma `build/ajuste_v2/`, con las 40 y sin las 20. Termina en `LISTA`:

```python
# Arma build/ajuste_v2/ con las 40 de ajuste y sin las 20 reservadas (ADR 0017, A5). En pantalla solo nombres, conteos y huellas.
import hashlib, json, shutil
from pathlib import Path
RESERVED = {f"v2-dev-{n}" for n in "003 004 005 007 015 016 018 023 024 025 027 028 033 036 042 043 045 056 059 060".split()}
SEEN = {"questions": "19cf146c1e158732447a8477e69bdbdc5386bd01b9d706fd13ccf246b8ac732a", "answers": "b49bb85cc7c31f3adda732d145f53630f549eac70e0665957adf321ff878ee9c",
        "specs": "fdbcd570246f175aa7a10e54f1c089df45ba4d1bd8e7ff6dce57c92d7ff11c23", "briefs": "02f1298ce3b110975fac84e750d4f28ef0f828b9e5543ea6651219635d881bb2"}
out, source = Path("build/ajuste_v2"), Path("benchmark/v2")
if out.exists():
    raise SystemExit("FAIL  build/ajuste_v2 ya existe")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
data, files = {}, {}
for name, expected in SEEN.items():
    lines = (source / f"dev/{name}.jsonl").read_bytes().decode("utf-8").splitlines(keepends=True)
    data[name] = "".join(line for line in lines if json.loads(line)["id"] not in RESERVED).encode("utf-8")
    files[f"dev/{name}.jsonl"] = sha(data[name])
    if files[f"dev/{name}.jsonl"] != expected:
        raise SystemExit(f"FAIL  {name}: no son las 40 de la tarea 26")
(out / "benchmark/v2/dev").mkdir(parents=True)
(out / "benchmark/v2/inputs").mkdir()
for name, raw in data.items():
    (out / f"benchmark/v2/dev/{name}.jsonl").write_bytes(raw)
    print(raw.count(b"\n"), name)
shutil.copyfile(source / "inputs/facts.csv", out / "benchmark/v2/inputs/facts.csv")
shutil.copytree("prompts", out / "prompts", ignore=lambda _, names: [n for n in names if n.startswith("v2_")])
small = {"version": "v2", "seed": meta["seed"], "inputs": {"facts.csv": meta["inputs"]["facts.csv"]}, "files": files}
(out / "benchmark/v2/meta.json").write_text(json.dumps(small, indent=2) + "\n", encoding="utf-8", newline="\n")
print("LISTA  40 a la vista, 20 reservadas")
```

2. Con cada candidato, las primeras 5 preguntas con el programa de abajo: `python - NOMBRE MODELO PESOS "Magnitude VERSION" 5`. Si el servidor es Ollama, agrega `ollama` al final. Mira que las conversaciones tengan sentido: que use las herramientas
   y conteste en el formato. Si algo es culpa del conector, arréglalo antes de seguir. **Si es que el modelo se equivoca, no es un error: no toques las instrucciones.**
3. Si a ese ritmo las 40 tardan menos de 5 horas, sigue con el mismo comando y `retomar` en vez del 5. Si tardan más, no las corras y anótalo.
   Primero un candidato completo y después el otro. Que el PC no se suspenda mientras corre.

```python
# Corre un modelo local con las 40 de ajuste y las califica. Uso: python - NOMBRE MODELO PESOS SERVIDOR [N preguntas] [retomar] [ollama]
import json, shutil, statistics as st, sys, time
from collections import Counter
from pathlib import Path
sys.path.insert(0, "scripts")
import agent, grade
name, model, weights, server, *more = sys.argv[1:]
root, store = Path("build/ajuste_v2").resolve(), Path("build/store.duckdb").resolve()
args = ["run", "--benchmark", "v2", "--split", "dev", "--store", str(store), "--model", f"local:{model}", "--weights", weights, "--server", server, "--name", name]
limit = next((m for m in more if m.isdigit()), None)
args += ["--limit", limit] if limit else []
args += ["--resume"] if "retomar" in more else []
args += ["--base-url", "http://127.0.0.1:11434/v1"] if "ollama" in more else []
start = time.time()
code = agent.main(args, root=root)
run, rows = root / f"runs/{name}", lambda p: [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
if not (run / "responses.jsonl").is_file():
    raise SystemExit(f"FAIL  sin respuestas, sale {code}")
out = root / f"notas/{name}"
shutil.rmtree(out, ignore_errors=True)
if grade.main(["score", "--benchmark", "v2", "--split", "dev", "--responses", str(run / "responses.jsonl"), "--out", str(out), "--name", name], root=root):
    raise SystemExit("FAIL  no se pudo calificar")
done = {r["id"] for r in rows(run / "responses.jsonl")}
graded = {r["id"]: r for r in rows(out / "graded.jsonl") if r["id"] in done}
answers = {r["id"]: r for r in rows(root / "benchmark/v2/dev/answers.jsonl")}
events = rows(run / "events.jsonl")
seconds, peak, steps = Counter(), Counter(), Counter()
for e in events:
    seconds[e["question_id"]] += e["ms"] / 1000
    steps[e["question_id"]] += e["kind"] == "model_reply"
    peak[e["question_id"]] = max(peak[e["question_id"]], e.get("input_tokens", 0) + e.get("output_tokens", 0))
meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
hits = [i for i, r in graded.items() if r["outcome"] == "correct"]
known = [i for i in done if answers[i]["status"] == "answered"]
print(f"\n{name} | sale {code} | contestadas {len(done)} de 40 | aciertos {len(hits)} | de las que tienen respuesta {len(set(hits) & set(known))} de {len(known)}")
print("resultados", dict(Counter(r["outcome"] for r in graded.values())), "| detalles", dict(Counter(r["detail"] for r in graded.values() if r["detail"])))
print("como terminaron", dict(Counter(e["kind"] for e in events if e["kind"] in ("final", "max_steps", "context_full"))), "| por que paro", dict(Counter(e["content"].get("finish_reason", "") for e in events if e["kind"] == "model_reply")))
print(f"segundos por pregunta: mediana {st.median(seconds[i] for i in done):.0f}, maximo {max(seconds[i] for i in done):.0f} | pasos: mediana {st.median(steps[i] for i in done)} | errores de herramienta {meta['tool_errors']}")
print(f"tokens por pregunta: entrada {meta['input_tokens'] / len(done):.0f}, salida {meta['output_tokens'] / len(done):.0f} | conversacion mas larga {max(peak.values())}")
print("fallo en", {i[-3:]: (graded[i]["outcome"], graded[i]["detail"], answers[i]["type"]) for i in sorted(done - set(hits))})
```

4. Una sola corrida por candidato. Si se corta, se retoma; no se repite para ver si sale mejor.
5. Para comparar, la línea base acierta 40 de 40 aquí, pero esas las vio quien la ajustó. No escojas tú el modelo: el log trae los números y lo que dice K6.

## 6. Cierre
1. `modelo normal`. `python scripts/data.py verify`, `pytest` completo, `benchmark/v1/` y `benchmark/v2/` con sus huellas, `tests/test_lexical_v2_frozen.py` pasa, sin `results/exam_runs.jsonl` y
   `git status --short` vacío. Ningún peso ni nada de `build/` en git.
2. Si la copia de GitHub quedó lista: el programa del historial, el de privado, y `git push -u origin agente-local`. Compara el commit con `git ls-remote origin`.
3. Log `logs/AAAA-MM-DD-HHMM-28-modelo-local.md`, con lo de siempre. Arriba:
   - La lista de modelos instalados y por qué cada uno es candidato o no.
   - Una tabla con los candidatos: archivo, contexto, aciertos de 40, de las que tienen respuesta, inventadas, cómo terminaron, segundos por pregunta, y tokens de entrada y de salida.
   - Cuánto tardarían las 300 a ese ritmo.
   - En qué falla cada uno, por tipo de pregunta y con dos o tres conversaciones de ejemplo de las 40, resumidas.
   - Si la copia de GitHub quedó hecha.

   Después, detente. El examen lo aprueba SOKA.

## Diff
```diff
diff --git a/CLAUDE.md b/CLAUDE.md
index e18404f..5fcd6ff 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -88,10 +88,10 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - [ ] 4. Evaluación del agente contra la línea base.
 - [ ] 5. Publicación (README, resultados, demo).
 
-## Estado (2026-12-28)
+## Estado (2026-12-29)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
-- `main` tiene todo lo aprobado. **Falta hacer la copia** en un repositorio privado de GitHub (ADR 0017, A9). Cuando exista, al cerrar una
+- `main` tiene todo lo aprobado. Hay una copia en un repositorio **privado** de GitHub, `soka-js/ops-agent-bench` (ADR 0017, A9): al cerrar una
   tarea se suben `main` y la rama de trabajo. Nunca `--force`, y no se hace público sin el sí de SOKA.
 - Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
   [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
@@ -106,7 +106,7 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - **Almacén y herramientas** en `main`: `scripts/store.py` y `scripts/tools.py`
   ([ADR 0011](docs/adr/0011-datos-y-herramientas.md)). El almacén se reconstruye en `build/`.
 - **Línea base** en `main`: `scripts/baseline.py`. Acierta 40 de 40 en ajuste, pero solo con la redacción de
-  las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)). Para `v2` está `scripts/lexical_v2.py`, en la rama `linea-base-v2`: acierta 19 de
+  las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)). Para `v2` está `scripts/lexical_v2.py`: acierta 19 de
   las 20 que no vio quien la ajustó, y quedó congelada ([ADR 0017](docs/adr/0017-linea-base-y-agente-en-v2.md)).
 - **Ciclo del agente** en `main`: `scripts/agent.py`, con un modelo simulado
   ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)).
@@ -122,7 +122,7 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Línea base y agente en `v2` ([ADR 0017](docs/adr/0017-linea-base-y-agente-en-v2.md)), en la rama `linea-base-v2` (tarea 26). `lexical_v2` se ajusta
-con 40 preguntas; las otras 20 se miden una sola vez y no se le muestran ni se le describen a quien ajusta. Después, SOKA decide el proveedor, el
-modelo, el presupuesto y dónde vive la llave. Ningún examen se corre antes de eso. Nadie que ajuste el agente o la línea base lee el examen de
-`v1` ni el de `v2`.
+El agente con un modelo de verdad ([ADR 0018](docs/adr/0018-modelo-local-y-examen.md)), en la rama `agente-local` (tarea 28): un modelo abierto en este PC,
+con Magnitude, sin gastar dinero ni bajar otros. Se conecta y los que ya están instalados contestan las 40 de ajuste. Después, SOKA aprueba el examen. Las
+20 reservadas se miden una sola vez por sistema y no se le muestran a quien ajusta. Ningún examen se corre sin el sí de SOKA. Nadie que ajuste el
+agente o la línea base lee el examen de `v1` ni el de `v2`.
diff --git a/docs/adr/0018-modelo-local-y-examen.md b/docs/adr/0018-modelo-local-y-examen.md
new file mode 100644
index 0000000..7bd088c
--- /dev/null
+++ b/docs/adr/0018-modelo-local-y-examen.md
@@ -0,0 +1,48 @@
+# ADR 0018 (D18)
+
+## Contexto
+Medido el 2026-12-28: `lexical_v2` acierta 19 de las 20 preguntas reservadas ([ADR 0017](0017-linea-base-y-agente-en-v2.md)). Con esa línea base, ganar el
+examen es difícil. Si acierta 95 % de las 300, en una simulación con errores independientes el agente gana 17 % de las veces si acierta 97 %, 44 % si
+acierta 98 % y 80 % si acierta 99 %. Todavía no se ha corrido ningún agente ni ningún examen.
+
+SOKA decidió el 2026-12-29 dejar el examen como estaba, no gastar dinero en modelos y dejar las preguntas escritas por personas para después de
+publicar.
+
+Lo gratis, revisado ese día:
+- Groq permite 100 pedidos al día por modelo. Una pregunta necesita unos cinco: serían 15 días para las 300.
+- Cerebras pide una tarjeta. El nivel gratis de Gemini usa lo que recibe para mejorar sus productos, y Gemini escribió las preguntas.
+- El PC de SOKA ya tiene Magnitude, que corre modelos abiertos sin costo, sin llaves y sin internet.
+
+## Decisión
+- **K1. El examen no cambia (V9).** Un modelo contra `lexical_v2`, con las 300 de `v2`, McNemar y p < 0,05. Se publica lo que salga, también un empate o
+  que gane el programa sin IA.
+- **K2. Un modelo abierto en el PC de SOKA,** con Magnitude. El conector habla el formato de OpenAI, así que después sirve para otro servidor.
+- **K3. Solo este equipo.** El conector se niega a cualquier dirección que no sea la del propio PC, no sigue redirecciones y no usa proxy. Nada del
+  examen sale de aquí y no se puede gastar dinero por error.
+- **K4. Qué se congela.** `run.json` guarda el SHA-256 del archivo de pesos, la versión del servidor y los ajustes: temperatura 0, semilla 2027 y
+  8.192 tokens por respuesta. Si cambia algo, la corrida no se retoma.
+- **K5. Solo los modelos que ya están instalados,** sin bajar otros. Son candidatos los que saben usar herramientas y cargan con 32.768 tokens de contexto o
+  más. Si son más de tres, van tres: primero los que no son de Google ni de Anthropic, porque Gemini escribió las preguntas y la línea base y Claude revisó
+  las preguntas; después, los de archivo más grande. Un modelo derivado de otro cuenta como de la familia de los dos. Si solo hay de esas familias, se
+  usan y se declara.
+- **K6. Cómo se elige.** Si hay un solo candidato, es ese. Si no, cada uno contesta una vez las 40 de ajuste, con `prompts/agent_v2.md` como está. Va el que más acierte y, si empatan, el más
+  rápido. Ajustar las instrucciones sería otra decisión, con el límite de dos de A5.
+- **K7. Qué es un fallo del modelo.** Si la conversación no cabe en su contexto, si llega a los 12 pasos o si su respuesta sale cortada, esa pregunta queda sin
+  respuesta y cuenta como fallo. La corrida sigue. Si el servidor falla, la corrida se detiene y se retoma.
+- **K8. Preguntas de personas, después de publicar.** Son un complemento, con su propia medición. No cambian este examen.
+
+## Alternativa
+- **K1.** Cambiar la meta a "no es peor por más de 5 puntos". Sería mover la regla después de ver un resultado.
+- **K2.** Un modelo de pago. Acertaría más, y se puede medir después como dato descriptivo.
+- **K2.** `llama.cpp` directo: más control, pero hay que instalarlo.
+- **K5.** Bajar `gpt-oss-20b` y `Qwen3.6-35B-A3B`, 32,6 GB. SOKA prefirió usar los que ya tiene.
+- **K6.** Ajustar las instrucciones a cada modelo antes de elegir.
+
+## Consecuencias
+- Un modelo que cabe en una tarjeta de 8 GB es más débil que los de pago. Lo más probable es que gane `lexical_v2`. Eso dice algo útil: en una tarea cerrada, un
+  programa bien hecho le puede ganar a un agente. No dice que un modelo más grande también perdería.
+- Temperatura 0 y semilla fija no aseguran la misma respuesta siempre: el servidor puede cambiar el orden de las cuentas.
+- Cuando se publique, el examen queda usado y a la vista. Medir una versión ajustada después necesita preguntas nuevas.
+
+## Estado
+aprobada 2026-12-29. SOKA decidió K1, K2, K8 y que no se bajen modelos (K5). El resto lo aprueba al pedir la tarea 28.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index a6afe21..d63206b 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -22,3 +22,4 @@ que él responda.
 | [D15](0015-banco-v2.md) | Banco `v2`: otra redacción y cinco tipos difíciles, con `v1` de control | aprobada 2026-12-25 |
 | [D16](0016-congelar-y-calificar-v2.md) | Congelar el banco `v2` y calificarlo: archivos, aciertos de los tipos nuevos, evidencia e informe | aprobada 2026-12-28 |
 | [D17](0017-linea-base-y-agente-en-v2.md) | Línea base y agente en `v2`: 40 preguntas para ajustar, 20 para medir una vez, y copia privada | aprobada 2026-12-28 |
+| [D18](0018-modelo-local-y-examen.md) | El examen no cambia, y el agente usa un modelo abierto en el PC de SOKA, sin costo | aprobada 2026-12-29 |
```
