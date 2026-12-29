# Tarea 29: el aviso de formato, y las 40 otra vez con Qwen4

Preparada por Claude desde el chat el 2026-12-29, después de comprobar la tarea 28.

**Qué decidió SOKA el 2026-12-29 en el chat:** si la respuesta no cumple el formato, el programa se la pide una vez más, sin decirle si acertó.

**Qué aprueba al pedirte esta tarea:**
1. El modelo del examen, por la regla K6: `Qwen4-35B-A3B`.
2. Unir `agente-local` a `main` y subir las dos al repositorio privado.
3. El ADR 0019, que está en el diff. Gasta el primero de los dos ajustes del agente.
4. Contestar otra vez las 40 de ajuste, una corrida, con `Qwen4-35B-A3B`.

**No aprueba:** medir las 20 reservadas, correr un examen, cambiar `prompts/` fuera del diff, usar el segundo ajuste, tocar `lexical_v2` o `scripts/grade.py`, bajar un modelo,
gastar dinero, usar una llave o una API de internet, instalar o actualizar programas, hacer público el repositorio, `--force`, ni borrar las copias de `build/`.

**El reloj:** 3 horas para empezar un paso, contadas desde que empiezas. No cuenta el tiempo parado por un límite de uso, porque se cerró la sesión o porque el PC se quedó
sin memoria, ni el que el modelo tarde en contestar. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %. SOKA no está: no esperes revisión entre pasos.

**Un error real te detiene solo si N5 dice que detiene.** Los demás van a `docs/pendientes.md`, con su caso, y sigues.

**Siguen las dos reglas:** ninguna carpeta `exam/`, y nada que cite, describa o insinúe las 20 reservadas. Lo que le mandes a Antigravity tampoco cita las 40 ni en qué falló el
modelo: el texto de abajo va literal.

## 1. Unir y subir
1. Estás en `agente-local`, en `34752cb`. `main` y `origin/main` están en `19595ce`. `git status --short` solo muestra esta tarea. `magnitude --version` y los dos modelos, anotados.
2. En `historial.py` y en `revision.py`, los de la tarea 26, agrega `evil.com` a la lista `allowed`: es la dirección trampa de una prueba. Nada más. Después, `historial.py`:
   `HISTORIAL LIMPIO`, y `privado.py`: `PRIVADO`.
3. `git checkout main`, `git merge --ff-only agente-local`, `git checkout agente-local`. `python -m pytest`: 1.521 pasan.
4. `git push origin main` y `git push -u origin agente-local`, con las dos variables de la tarea 26 para que nada espere una contraseña. Compara los commits con
   `git ls-remote origin`. Si no se puede, no lo intentes de otra forma: sigue, y arriba del log va el error.

## 2. La decisión
1. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `CLAUDE.md` | `4e0ce179c3025f4d5305ce0a4110daf91642bfefd20a82d83ffe3b00fbd3bf19` |
| `docs/adr/0018-modelo-local-y-examen.md` | `dfde042710c439de17c9b403ec37521ba73cf28c9943ff179a7fc05ba2cad22d` |
| `docs/adr/0019-formato-y-huellas.md` | `d2363bc6452cc5264874c14d39f558259f62f180174f5cba759d3c98a784a523` |
| `docs/adr/README.md` | `2e02fbaa1b158ffed9341b17f3b76c55de88432cc971b2d02324edfa6b15f752` |
| `prompts/format_retry.md` | `e24d395a6b2fb8b25d5f9a9400af4710d293a84d4ed1c7969e1e28bbf1ecfd8e` |

2. `git add` de esos cinco y esta tarea, y `revision.py` con esa lista: `ACEPTADO`. Mensaje: `Ask once more when the answer breaks the format (ADR 0019)`.

## 3. El cambio, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E9 del proyecto ops-agent-bench: un aviso de formato y las huellas de todos los archivos del modelo. Rama agente-local.
Lee AGENTS.md, docs/adr/0013-ciclo-del-agente.md, docs/adr/0014-calidad-de-las-pruebas.md, docs/adr/0018-modelo-local-y-examen.md y
docs/adr/0019-formato-y-huellas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina con estado bloqueado y la pregunta.

REGLAS
- No abras ninguna carpeta exam/, ni en benchmark/v1/, ni en benchmark/v2/, ni en build/. Tampoco logs/, build/lexical_v2/, build/ajuste_v2/ ni
  %LOCALAPPDATA%\ops-agent-bench. No corras nada con --split exam sobre los datos reales.
- No llames a ningún modelo ni a internet. Las pruebas usan un servidor de mentira en 127.0.0.1.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/agent.py, scripts/local_model.py, tests/test_agent.py, tests/test_local_model.py y tests/mutants_accepted.toml. prompts/ y
  benchmark/ no se tocan: prompts/format_retry.md ya existe.
- Lo que este texto no nombra sigue igual. Una prueba que ya existe solo se cambia si contradice este texto.

1. agent.py, solo con --benchmark v2: el aviso de formato
- Cuando el modelo contesta sin pedir herramientas y no fue cortado (finish_reason "length"), si grade.parse_response(<su texto>) es None se le pide una vez
  más. Se anota un evento format_retry con {"text": <su texto>} y el mismo paso. Después va otra llamada, con el paso siguiente, los mismos ajustes y las mismas
  herramientas. Sus mensajes son los que ya había, más un assistant con su texto (y su reasoning, si lo hubo) y un user con prompts/format_retry.md, tal cual.
- La respuesta es el texto de esa segunda llamada, esté bien o mal, con las reglas de siempre: "" si fue cortada o si no cabe en el contexto. Si pide
  herramientas, no se corren, no se anotan como tool_call y queda el primer texto. No hay una tercera llamada.
- El aviso no gasta pasos: también se da cuando la respuesta llegó en el último. Si se acaban los pasos sin respuesta, no hay aviso.
- Si el servidor falla en el aviso, la corrida se detiene como siempre, y al retomar esa pregunta empieza de nuevo.
- run.json lleva format_retry_sha256 justo después de house_rules_sha256. En v1 es null, no hay aviso y el archivo no hace falta. En v2, sin el archivo o
  vacío, es un error antes de crear la carpeta de la corrida. --resume se niega si cambia. Un run.json sin esa clave es null.

2. Todos los archivos del modelo
- --weights recibe uno o más archivos. El parámetro weights_path de LocalModel acepta una ruta, como hoy, o una lista.
- En settings, weights reemplaza a weights_file y weights_sha256: una lista de {"file": <nombre>, "bytes": <tamaño>, "sha256": <huella>}, en el orden
  recibido. Que falte un archivo, que esté repetido o una lista vacía es ValueError, con el nombre del que falta.
- settings devuelve una copia: cambiarla por fuera no cambia el modelo.

3. local_model.py: lo que escriba el modelo no para la corrida (P41 y P42 de docs/pendientes.md)
- Una llamada cuyo nombre falta, es null, no es texto o está vacío o en blanco sigue con el nombre unnamed_tool: la herramienta la rechaza y el modelo recibe
  ese error.
- Argumentos con demasiados niveles, como objeto o como texto, nunca terminan en una traza: siguen como invalid_arguments o son un ModelError.
- ContextFull es solo un 400 o 413 cuyo cuerpo trae context_length_exceeded o exceed_context_size. Las reglas por palabras sueltas se quitan: un 400 que
  menciona el contexto sin uno de esos códigos es un ModelError que no se reintenta.

PRUEBAS
Primero la prueba que falla y después el código. Cada regla de arriba, con el cuerpo exacto del segundo pedido y los eventos completos. Corre todas las pruebas
y estas dos, hasta que digan 0 pending:
  python scripts/mutate.py scripts/local_model.py --tests tests/test_local_model.py --jobs 6
  python scripts/mutate.py scripts/agent.py --tests tests/test_agent.py tests/test_local_model.py --jobs 6
En tests/mutants_accepted.toml puedes agregar grupos, con su razón, y quitar los de estos programas que ya no existan. No toques los de otros.
Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance y bitácora, `pytest` completo y los dos `mutate.py`: `0 pending`.
2. Mira las pruebas que cambió o quitó, una por una: solo valen las que contradicen el texto. En un prototipo mío fueron 13 casos.
3. Esta revisión, con `python -`: `ACEPTADO`. Usa un servidor de mentira:

```python
# Revision de la etapa E9 con un servidor de mentira en este equipo. No usa ningun modelo ni abre ninguna carpeta exam/.
import contextlib, hashlib, io, json, os, shutil, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT, work, bad = Path.cwd(), Path("build/acc_e9").resolve(), []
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
    raise SystemExit("FAIL  build/acc_e9 ya existe")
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
        args += ["--weights", *map(str, w if isinstance(w, list) else [w])] if w else []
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

    NOTE = (ROOT / "prompts/format_retry.md").read_text(encoding="utf-8")
    extra = FINAL + "\n\nThe reason is this."
    kinds = lambda root, name="r": [e["kind"] for e in events(root, name)]

    # 1. Mal formato y despues bien
    for label, first in (("con texto despues", extra), ("con marcas de codigo", "```json\n" + FINAL + "\n```"), ("vacia", ""), ("null", None), ("falta una clave", '{"status": "no_answer", "value": null, "company": null}'), ("cifra y empresa", '{"status": "answered", "value": "5", "company": "1", "evidence": []}')):
        server = Fake(lambda body, n, first=first: (200, reply(first, used=(100, 10), think="pienso")) if n == 1 else (200, reply(FINAL, used=(130, 20))))
        root = space("a" + "".join(c for c in label if c.isalnum()), 1)
        code, screen = run(root, server.url)
        need(code == 0 and len(server.seen) == 2 and answers(root) == {"q1": FINAL}, f"{label}: la pide una vez mas {screen[-200:] if code else ''}")
        one, two = (b for _, b in server.seen)
        need({k: v for k, v in one.items() if k != "messages"} == {k: v for k, v in two.items() if k != "messages"} and two["messages"][:2] == one["messages"], f"{label}: el resto del pedido no cambia")
        need(two["messages"][2:] == [{"role": "assistant", "content": first or "", "reasoning_content": "pienso"}, {"role": "user", "content": NOTE}], f"{label}: su respuesta, tal cual, y el aviso del archivo")
        ev, m = events(root), meta(root)
        need(kinds(root) == ["model_reply", "format_retry", "model_reply", "final"] and [e["step"] for e in ev] == [1, 1, 2, 2] and ev[1]["content"] == {"text": first or ""} and ev[3]["content"] == FINAL, f"{label}: queda en el registro")
        need((m["steps"], m["input_tokens"], m["output_tokens"]) == (2, 230, 30), f"{label}: cuenta pasos y tokens")

    # 2. Una sola vez, y nunca si ya esta bien
    server = Fake(lambda body, n: (200, reply(extra + str(n))))
    root = space("b1", 1)
    code, _ = run(root, server.url)
    need(code == 0 and len(server.seen) == 2 and answers(root) == {"q1": extra + "2"}, "dos veces mal: queda la segunda y no hay tercera")
    wrong = json.dumps({"status": "no_answer", "value": None, "company": None, "evidence": []})
    server = Fake(lambda body, n: (200, reply(wrong)))
    root = space("b2")
    code, _ = run(root, server.url)
    need(code == 0 and len(server.seen) == 3 and "format_retry" not in kinds(root), "bien escrita, acertada o no: no se vuelve a pedir")
    server = Fake(lambda body, n: (200, reply(extra)) if n == 1 else (200, reply("otra", [("c9", "calculate", '{"expression": "1"}')])))
    root = space("b3", 1)
    code, _ = run(root, server.url)
    need(code == 0 and len(server.seen) == 2 and answers(root) == {"q1": extra} and meta(root)["tool_calls"] == 0, "si pide una herramienta, no se corre y queda la primera")
    server = Fake(lambda body, n: (200, reply(extra, why="length")))
    root = space("b4", 1)
    code, _ = run(root, server.url)
    need(code == 0 and len(server.seen) == 1 and answers(root) == {"q1": ""}, "cortada: es un fallo, no se vuelve a pedir")
    server = Fake(lambda body, n: (200, reply(extra)) if n == 1 else (200, reply(FINAL, why="length")))
    root = space("b5", 1)
    code, _ = run(root, server.url)
    need(code == 0 and answers(root) == {"q1": ""}, "cortada la segunda vez: tambien es un fallo")
    full = {"error": {"code": 400, "message": "the request exceeds the available context size", "type": "exceed_context_size_error"}}
    server = Fake(lambda body, n: (400, full) if n == 2 else (200, reply(extra if n == 1 else FINAL)))
    root = space("b6", 2)
    code, _ = run(root, server.url)
    need(code == 0 and answers(root) == {"q1": "", "q2": FINAL} and kinds(root)[:3] == ["model_reply", "format_retry", "context_full"], "el aviso no cabe en el contexto: fallo, y sigue con la otra")

    # 3. En el ultimo paso, despues de herramientas y al retomar
    tool = lambda n: reply("", [(f"c{n}", "calculate", '{"expression": "2 + 3"}')])
    server = Fake(lambda body, n: (200, tool(n)) if n < 12 else (200, reply(extra if n == 12 else FINAL)))
    root = space("c1", 1)
    code, _ = run(root, server.url)
    need(code == 0 and len(server.seen) == 13 and answers(root) == {"q1": FINAL}, "en el ultimo paso tambien se pide: no gasta uno de los 12")
    server = Fake(lambda body, n: (200, tool(n)))
    root = space("c2", 1)
    code, _ = run(root, server.url)
    need(code == 0 and len(server.seen) == 12 and answers(root) == {"q1": ""} and "format_retry" not in kinds(root), "se acaban los pasos: no se pide")
    agent.time.sleep, sleep = (lambda s: None), agent.time.sleep
    agent.run_agent.__defaults__ = tuple((lambda s: None) if d is sleep else d for d in agent.run_agent.__defaults__)
    server = Fake(lambda body, n: (404, "x") if n == 2 else (200, reply(extra if len(body["messages"]) == 2 else FINAL)))
    root = space("c3", 1)
    code, _ = run(root, server.url)
    need(code == 1 and answers(root) == {} if (root / "runs/r/responses.jsonl").exists() else code == 1, "se cae el servidor en el aviso: la corrida se detiene")
    code, _ = run(root, server.url, "r", "--resume")
    need(code == 0 and answers(root) == {"q1": FINAL} and meta(root)["answered"] == 1, "al retomar, la pregunta empieza de nuevo")

    # 4. El archivo del aviso y v1
    server = Fake(lambda body, n: (200, reply(extra)))
    for label, text in (("sin el archivo", None), ("vacio", " \n")):
        root = space("d" + label[:3], 1)
        path = root / "prompts/format_retry.md"
        path.unlink()
        if text is not None:
            path.write_text(text, encoding="utf-8")
        code, screen = run(root, server.url)
        need(code == 1 and not (root / "runs").exists() and "Traceback" not in screen, f"{label}: se niega antes de crear la corrida")
    server = Fake(lambda body, n: (200, reply(FINAL)))
    root = space("d4")
    need(run(root, server.url, "r", "--limit", "1")[0] == 0 and meta(root)["format_retry_sha256"] == hashlib.sha256((ROOT / "prompts/format_retry.md").read_bytes()).hexdigest(), "run.json guarda su huella")
    keys = list(meta(root))
    need(keys.index("house_rules_sha256") + 1 == keys.index("format_retry_sha256"), "justo despues de la de las reglas")
    (root / "prompts/format_retry.md").write_text("Otro aviso.", encoding="utf-8")
    need(run(root, server.url, "r", "--resume")[0] == 1, "si cambia, no se retoma")
    root = space("d5", 1)
    (root / "benchmark/v2").rename(root / "benchmark/v1")
    (root / "prompts/format_retry.md").unlink()
    server = Fake(lambda body, n: (200, reply(extra)))
    code, screen = run(root, server.url, "r", "--benchmark", "v1")
    need(code == 0 and len(server.seen) == 1 and answers(root) == {"q1": extra} and meta(root)["format_retry_sha256"] is None, f"en v1 no hay aviso {screen[-200:] if code else ''}")

    # 5. Todos los archivos del modelo
    server = Fake(lambda body, n: (200, reply(FINAL)))
    row = lambda p: {"file": p.name, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    root = space("e1", 1)
    need(run(root, server.url)[0] == 0 and meta(root)["model_settings"]["weights"] == [row(weights)] and not {"weights_file", "weights_sha256"} & set(meta(root)["model_settings"]), "un solo archivo: nombre, tamaño y huella")
    (work / "otra").mkdir()
    parts = [work / "m-00001-of-00002.gguf", work / "otra/tabla.gguf", work / "acelera.gguf"]
    for n, part in enumerate(parts):
        part.write_bytes(b"parte" * (n + 1))
    root = space("e2")
    need(run(root, server.url, "r", "--limit", "1", w=parts)[0] == 0 and meta(root)["model_settings"]["weights"] == [row(p) for p in parts], "tres archivos de dos carpetas: los tres, en orden")
    before = {p.name: p.read_bytes() for p in (root / "runs/r").iterdir()}
    for label, files in (("falta uno en la lista", parts[:2]), ("sobra uno", [*parts, weights])):
        need(run(root, server.url, "r", "--resume", w=files)[0] == 1 and {p.name: p.read_bytes() for p in (root / "runs/r").iterdir()} == before, f"retomar cuando {label}: se niega")
    parts[2].write_bytes(b"otra version")
    need(run(root, server.url, "r", "--resume", w=parts)[0] == 1, "retomar cuando cambia el tercero: se niega")
    for label, files, name in (("no existe el segundo", [parts[0], work / "no.gguf"], "no.gguf"), ("uno repetido", [parts[0], parts[0]], "repeated")):
        root = space("e3" + label[:2], 1)
        code, screen = run(root, server.url, w=files)
        need(code == 1 and not (root / "runs").exists() and name in screen and "Traceback" not in screen, f"{label}: se niega antes de crear la corrida")

    # 6. Lo que escriba el modelo no para la corrida, y solo es contexto lleno si el servidor lo dice con su codigo
    for label, name in (("sin nombre", ""), ("con espacios", "  "), ("null", None)):
        server = Fake(lambda body, n, name=name: (200, reply("", [("c1", name, "{}")])) if n == 1 else (200, reply(FINAL)))
        root = space("f" + label[:3] + str(len(name or "")), 1)
        code, screen = run(root, server.url)
        need(code == 0 and answers(root) == {"q1": FINAL} and meta(root)["tool_errors"] == 1 and "error" in json.loads(server.seen[1][1]["messages"][-1]["content"]) and server.seen[1][1]["messages"][2]["tool_calls"][0]["function"]["name"].strip(), f"herramienta {label}: recibe el error y sigue {screen[-200:] if code else ''}")
    deep = json.dumps(reply("", [("c1", "calculate", "HONDO")])).replace('"HONDO"', '{"a": ' * 20000 + "1" + "}" * 20000)
    server = Fake(lambda body, n: (200, deep) if n == 1 else (200, reply(FINAL)))
    root = space("f9", 1)
    code, screen = run(root, server.url)
    need("Traceback" not in screen and code in (0, 1) and (code == 0 or "ERROR" in screen), f"argumentos con 20.000 niveles: sin traza, sale {code}")
    for label, message, good in (("el codigo de Magnitude", {"message": "prompt is too long", "code": "context_length_exceeded"}, True), ("otra falla que menciona el contexto", {"message": "requested context size exceeds available VRAM", "code": "server_error"}, False)):
        server = Fake(lambda body, n, message=message: (400, {"error": message}))
        root = space("g" + str(good), 1)
        code, screen = run(root, server.url)
        need((code == 0) == good and ("context_full" in kinds(root)) == good, f"400 con {label}: {'fallo de esa pregunta' if good else 'la corrida se detiene'}")
finally:
    shutil.rmtree(work, ignore_errors=True)
if bad:
    raise SystemExit(f"FAIL  {len(bad)}")
print("ACEPTADO")
```

4. Un subagente que no escribió el código lo revisa contra el texto y lo clasifica con N5.

## 4. Las 40 otra vez
1. `magnitude --version` y el contexto de Qwen4. Si la versión ya no es 0.3.34, úsala igual y dilo arriba del log: no la cambies tú.
2. Sus cuatro archivos son los de la tarea 28: `…IQ2_S-00001-of-00002.gguf`, `ngram/…ngram-Q8_0.gguf`, `mmproj-…BF16.gguf` y `…DFlash2-BF16.gguf`, en ese orden. Comprueba que las cuatro
   huellas son las de ese log y que los tamaños suman 36.840.065.664, el `storageBytes` de `metadata` en `magnitude models list --all --json`.
3. Que el PC no se suspenda. Si algo más usa Magnitude, pausa y vuelve a ponerlo al final, como en la 28.
4. Primero 5 y después las demás, con este programa. Se llama con
   `python - qwen4b MODELO "Magnitude VERSION, contexto N" PESOS1 PESOS2 PESOS3 PESOS4 --limit 5`, y después lo mismo con `--resume` en vez de `--limit 5`:

```python
# Corre el modelo local con las 40 de ajuste, las califica y las compara con la corrida de la tarea 28.
# Uso: python - NOMBRE MODELO SERVIDOR PESOS [PESOS ...] [--limit N] [--resume]
import argparse, json, shutil, statistics as st, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, "scripts")
import agent, grade
p = argparse.ArgumentParser()
for n in ("name", "model", "server"):
    p.add_argument(n)
p.add_argument("weights", nargs="+")
p.add_argument("--limit")
p.add_argument("--resume", action="store_true")
a = p.parse_args()
root, store = Path("build/ajuste_v2").resolve(), Path("build/store.duckdb").resolve()
for f in ("agent_v2.md", "house_rules.md"):
    if (root / "prompts" / f).read_bytes() != Path("prompts", f).read_bytes():
        raise SystemExit(f"FAIL  {f} no es el del repo")
shutil.copyfile("prompts/format_retry.md", root / "prompts/format_retry.md")
args = ["run", "--benchmark", "v2", "--split", "dev", "--store", str(store), "--model", f"local:{a.model}", "--server", a.server, "--name", a.name, "--weights", *a.weights]
code = agent.main(args + (["--limit", a.limit] if a.limit else []) + (["--resume"] if a.resume else []), root=root)
rows = lambda path: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
run, old = root / f"runs/{a.name}", root / "runs/qwen4"
if not (run / "responses.jsonl").is_file():
    raise SystemExit(f"FAIL  sin respuestas, sale {code}")
out = root / f"notas/{a.name}"
shutil.rmtree(out, ignore_errors=True)
if grade.main(["score", "--benchmark", "v2", "--split", "dev", "--responses", str(run / "responses.jsonl"), "--out", str(out), "--name", a.name], root=root):
    raise SystemExit("FAIL  no se pudo calificar")
text = lambda folder: {r["id"]: r["response"] for r in rows(folder / "responses.jsonl")}
now, before = text(run), text(old)
mark = lambda name: {r["id"]: r["outcome"] for r in rows(root / f"notas/{name}/graded.jsonl")}
new, was = mark(a.name), mark("qwen4")
answers = {r["id"]: r for r in rows(root / "benchmark/v2/dev/answers.jsonl")}
events, meta = rows(run / "events.jsonl"), json.loads((run / "run.json").read_text(encoding="utf-8"))
seconds, replies = Counter(), Counter()
for e in events:
    seconds[e["question_id"]] += e["ms"] / 1000
    replies[e["question_id"]] += e["kind"] == "model_reply"
hits, known = [i for i in now if new[i] == "correct"], [i for i in now if answers[i]["status"] == "answered"]
print(f"\n{a.name} | sale {code} | contestadas {len(now)} de 40 | aciertos {len(hits)} | de las que tienen respuesta {len(set(hits) & set(known))} de {len(known)}")
print("resultados", dict(Counter(new[i] for i in now)), "| antes, en las mismas", dict(Counter(was[i] for i in now)))
again = {e["question_id"]: e["content"]["text"] for e in events if e["kind"] == "format_retry"}
print("avisos de formato", len(again), {i[-3:]: ("queda en formato" if grade.parse_response(now.get(i, "")) else "sigue mal", new.get(i)) for i in again})
print("cambiaron de resultado", {i[-3:]: f"{was[i]} -> {new[i]}" for i in now if was[i] != new[i]})
print("mismo texto que antes", sum(now[i] == before[i] for i in now), "de", len(now))
print("fallo en", {i[-3:]: (new[i], answers[i]["type"]) for i in now if i not in hits})
print("eventos", dict(Counter(e["kind"] for e in events)))
print(f"segundos por pregunta: media {st.mean(seconds[i] for i in now):.0f}, mediana {st.median(seconds[i] for i in now):.0f}, maximo {max(seconds[i] for i in now):.0f} | paso mas largo {max(e['ms'] for e in events) / 1000:.0f}")
print(f"tokens por pregunta: entrada {meta['input_tokens'] / len(now):.0f}, salida {meta['output_tokens'] / len(now):.0f} | llamadas por pregunta: maximo {max(replies.values())}")
print("archivos del modelo", len(meta["model_settings"]["weights"]), "| bytes", sum(w["bytes"] for w in meta["model_settings"]["weights"]))
```

5. Una sola corrida, salga lo que salga. Si se corta, se retoma. **No se repite para ver si sale mejor, y no toques las instrucciones ni el aviso.** Si algo es culpa del programa y no del
   modelo, detente y anótalo.
6. `magnitude --version` otra vez. Si cambió en medio de la corrida, dilo arriba del log.

## 5. Cierre
1. En `docs/pendientes.md`, quita P41, P42 y P43. P44 y P45 siguen: se deciden con el examen. En `docs/adr/0019-formato-y-huellas.md`, antes de `## Estado`, agrega `## Resultado` con lo medido:
   antes y después, cuántos avisos hubo y cuántos quedaron en formato. Un commit.
2. `modelo normal`. `python scripts/data.py verify`, `pytest` completo, `benchmark/v1/` y `benchmark/v2/` con sus huellas, `tests/test_lexical_v2_frozen.py` pasa, sin `results/exam_runs.jsonl` y
   `git status --short` vacío. Ningún peso ni nada de `build/` en git.
3. `historial.py`, `privado.py` y `git push origin agente-local`. `main` se queda como quedó en la parte 1.
4. Log `logs/AAAA-MM-DD-HHMM-29-formato-y-las-40.md`, con lo de siempre. Arriba:
   - Antes y después en las 40: aciertos con su rango de Wilson, de las que tienen respuesta, inventadas, y qué preguntas cambiaron y hacia dónde.
   - Cada aviso: qué escribió primero y qué contestó después. Si cambió la respuesta y no solo el formato, dilo.
   - Cuántas respuestas salieron con el mismo texto que en la 28. Dice qué tanto se repite el modelo.
   - En qué falla todavía, por tipo de pregunta, con la conversación resumida.
   - Segundos por pregunta, el paso más largo y cuánto tardarían las 300.
   - Si las dos ramas quedaron en GitHub.

   Después, detente. El segundo ajuste, las 20 y el examen los decide SOKA.

## Diff
```diff
diff --git a/CLAUDE.md b/CLAUDE.md
index 5fcd6ff..23b7010 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -108,8 +108,8 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - **Línea base** en `main`: `scripts/baseline.py`. Acierta 40 de 40 en ajuste, pero solo con la redacción de
   las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)). Para `v2` está `scripts/lexical_v2.py`: acierta 19 de
   las 20 que no vio quien la ajustó, y quedó congelada ([ADR 0017](docs/adr/0017-linea-base-y-agente-en-v2.md)).
-- **Ciclo del agente** en `main`: `scripts/agent.py`, con un modelo simulado
-  ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)).
+- **Agente** en `main`: `scripts/agent.py` ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)) y `scripts/local_model.py`, que habla con un modelo abierto en
+  este PC, con Magnitude, sin costo ([ADR 0018](docs/adr/0018-modelo-local-y-examen.md)). Va `Qwen4-35B-A3B`: acierta 37 de las 40 de ajuste.
 - Errores conocidos que no detienen nada: `docs/pendientes.md`.
 - **Calidad de las pruebas:** `scripts/mutate.py` cambia una cosa a la vez en un script y las pruebas
   tienen que notarlo ([ADR 0014](docs/adr/0014-calidad-de-las-pruebas.md)). Reemplaza los ensayos de 12.
@@ -122,7 +122,7 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-El agente con un modelo de verdad ([ADR 0018](docs/adr/0018-modelo-local-y-examen.md)), en la rama `agente-local` (tarea 28): un modelo abierto en este PC,
-con Magnitude, sin gastar dinero ni bajar otros. Se conecta y los que ya están instalados contestan las 40 de ajuste. Después, SOKA aprueba el examen. Las
-20 reservadas se miden una sola vez por sistema y no se le muestran a quien ajusta. Ningún examen se corre sin el sí de SOKA. Nadie que ajuste el
-agente o la línea base lee el examen de `v1` ni el de `v2`.
+Un aviso de formato y las huellas de todos los archivos del modelo ([ADR 0019](docs/adr/0019-formato-y-huellas.md)), en la rama `agente-local` (tarea 29), y
+las 40 de ajuste otra vez con `Qwen4-35B-A3B`. Es el primero de los dos ajustes del agente. Después, SOKA decide si usa el segundo, se miden las 20
+reservadas una sola vez y aprueba el examen. Las 20 no se le muestran a quien ajusta. Ningún examen se corre sin el sí de SOKA. Nadie que ajuste el agente o
+la línea base lee el examen de `v1` ni el de `v2`.
diff --git a/docs/adr/0018-modelo-local-y-examen.md b/docs/adr/0018-modelo-local-y-examen.md
index 7bd088c..ba617ea 100644
--- a/docs/adr/0018-modelo-local-y-examen.md
+++ b/docs/adr/0018-modelo-local-y-examen.md
@@ -44,5 +44,17 @@ Lo gratis, revisado ese día:
 - Temperatura 0 y semilla fija no aseguran la misma respuesta siempre: el servidor puede cambiar el orden de las cuentas.
 - Cuando se publique, el examen queda usado y a la vista. Medir una versión ajustada después necesita preguntas nuevas.
 
+## Resultado
+Medido el 2026-12-29 con las 40 de ajuste, una corrida, en el commit `34374e8`, con Magnitude 0.3.34. Los dos modelos instalados son de Alibaba.
+
+| Modelo | Aciertos | Mediana por pregunta | Las 300 a ese ritmo |
+|---|---|---|---|
+| **`Qwen4-35B-A3B`, IQ2_S** | **37 de 40**, 80,1 a 97,4 % (Wilson 95 %) | 77 segundos | 6,7 horas |
+| `Qwen3.8-Flash-Next`, Q2_0 | 3 de 3; no terminó las primeras 5 | 283 segundos | 99 horas o más |
+
+- **Por K6 va `Qwen4-35B-A3B`:** es el único que contestó las 40. El otro pesa 67,3 GB y este PC tiene 48 GB de memoria.
+- Sus tres fallos son de forma: en dos agregó texto después del JSON y en uno dio la cifra en vez de la empresa.
+- Con temperatura 0, la misma pregunta dos veces dio la misma respuesta en 3 de 4.
+
 ## Estado
 aprobada 2026-12-29. SOKA decidió K1, K2, K8 y que no se bajen modelos (K5). El resto lo aprueba al pedir la tarea 28.
diff --git a/docs/adr/0019-formato-y-huellas.md b/docs/adr/0019-formato-y-huellas.md
new file mode 100644
index 0000000..2e966d2
--- /dev/null
+++ b/docs/adr/0019-formato-y-huellas.md
@@ -0,0 +1,39 @@
+# ADR 0019 (D19)
+
+## Contexto
+Medido el 2026-12-29 con las 40 de ajuste: `Qwen4-35B-A3B` acierta 37. Falla 3, y en 2 contestó bien, "no se puede", pero agregó una explicación después
+del JSON. `prompts/agent_v2.md` ya dice que no se agrega nada, así que decirlo otra vez en las instrucciones promete poco.
+
+`run.json` guarda la huella de un solo archivo de pesos, y Magnitude usa cuatro para ese modelo: los pesos, una tabla de n-gramas, la parte que lee imágenes y
+la que acelera la escritura. Suman 36.840.065.664 bytes. K4 pide que quede fijo el modelo entero (P43). Además, dos cosas podrían parar un examen a la
+mitad o contar mal un fallo (P41 y P42).
+
+## Decisión
+- **R1. Un aviso de formato, una sola vez.** Si la respuesta final no pasa la lectura del calificador (`parse_response`), el programa le manda al modelo
+  `prompts/format_retry.md`. El aviso habla del formato y nada más: no dice si acertó ni menciona la pregunta. `parse_response` solo recibe el texto; no
+  ve las respuestas correctas.
+- **R2. Vale lo que conteste la segunda vez,** esté bien o mal escrito. Si pide una herramienta, no se corre y queda la primera. El aviso no gasta uno de los 12
+  pasos. Una respuesta cortada o que no cabe en el contexto sigue siendo un fallo (K7) y no se vuelve a pedir.
+- **R3. Solo en `v2`,** y ahí está siempre, sin una opción que se pueda olvidar en el examen. `run.json` guarda la huella del aviso, y si cambia no se
+  retoma. En `v1` no hay aviso.
+- **R4. Todos los archivos del modelo.** `--weights` recibe la lista completa, y `run.json` guarda nombre, tamaño y huella de cada uno. La suma se compara con
+  la que dice Magnitude.
+- **R5. Es el primero de los dos ajustes del agente** (A5). Se queda sin importar cuántas de las 40 suban: solo actúa sobre respuestas que ya eran un
+  fallo, así que no puede dañar un acierto. Se decide antes de volver a medir.
+- **R6. Lo que escriba el modelo no para la corrida.** Una herramienta sin nombre le devuelve un error, como cualquier otra que no existe. Y solo es "no cabe
+  en el contexto" si el servidor lo dice con su código; lo demás es una falla del servidor y detiene la corrida.
+
+## Alternativa
+- **R1.** Cambiar las instrucciones, o dejarlo como está y contar esos fallos. SOKA eligió el aviso.
+- **R1.** Sacar el JSON de en medio del texto. Sería aceptar lo que la regla prohíbe, y el modelo no se entera.
+- **R2.** Avisar hasta que cumpla. Más llamadas, y ya no sería un solo ajuste.
+- **R4.** Buscar las partes por el nombre (`-00001-of-00002`). Con Qwen4 falla: su segunda parte está en otra carpeta y se llama distinto.
+
+## Consecuencias
+- En la segunda respuesta el modelo puede cambiar de opinión. Es su respuesta, sin ninguna pista de si la primera estaba bien.
+- `lexical_v2` no recibe aviso: siempre escribe el formato bien. Se declara en la publicación.
+- Las corridas de la tarea 28 no se pueden retomar con este código. Ya están terminadas y quedan como el "antes".
+- P44, la versión del servidor escrita a mano, y P45, un paso que no termina en 900 segundos, se deciden con el examen.
+
+## Estado
+aprobada 2026-12-29. SOKA eligió el aviso (R1). El resto lo aprueba al pedir la tarea 29.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index d63206b..ab551a0 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -23,3 +23,4 @@ que él responda.
 | [D16](0016-congelar-y-calificar-v2.md) | Congelar el banco `v2` y calificarlo: archivos, aciertos de los tipos nuevos, evidencia e informe | aprobada 2026-12-28 |
 | [D17](0017-linea-base-y-agente-en-v2.md) | Línea base y agente en `v2`: 40 preguntas para ajustar, 20 para medir una vez, y copia privada | aprobada 2026-12-28 |
 | [D18](0018-modelo-local-y-examen.md) | El examen no cambia, y el agente usa un modelo abierto en el PC de SOKA, sin costo | aprobada 2026-12-29 |
+| [D19](0019-formato-y-huellas.md) | Un aviso si la respuesta no cumple el formato, y la huella de todos los archivos del modelo | aprobada 2026-12-29 |
diff --git a/prompts/format_retry.md b/prompts/format_retry.md
new file mode 100644
index 0000000..3f0f84d
--- /dev/null
+++ b/prompts/format_retry.md
@@ -0,0 +1,3 @@
+Your last message is not in the required format. Send your final answer again as a single JSON object with exactly the keys "status", "value", "company" and "evidence", as described in your instructions, with nothing before or after it. Do not call any tool.
+
+This notice is only about the format. It says nothing about whether your answer is right.
```
