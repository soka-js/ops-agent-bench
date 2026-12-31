# Tarea 31: el examen de `v2`, una sola vez

Preparada por Claude desde el chat el 2026-12-30, después de comprobar la tarea 30.

**Qué aprueba SOKA al pedirte esta tarea:**
1. **El examen de `v2`:** el agente congelado contra `lexical_v2`, con las 300, una sola vez. No se puede deshacer ni repetir.
2. El ADR 0021, que está en el diff: el plan, que se sube a GitHub **antes** de la primera respuesta.
3. Correr también, solo como dato descriptivo, `lexical_v2` sin glosario y `lexical` en ese examen, y `lexical` en el de `v1`.
4. Unir `agente-local` a `main` y subir `main` y la rama nueva `examen-v2` al repositorio privado.

**No aprueba:** repetir una corrida, cambiar el agente, las instrucciones, `lexical_v2`, el calificador o el banco, usar otro modelo, gastar dinero, usar una llave o una API de internet, instalar o
actualizar programas (Magnitude tampoco), unir `examen-v2` a `main`, hacer público el repositorio, `--force`, ni borrar las copias de `build/`.

**A ciegas hasta calificar (C5).** No abras `benchmark/v2/exam/`, `benchmark/v1/exam/`, `runs/examen/` ni `runs/examen-v2/`, ni con `git show`, `head` o `grep`, ni en un subagente. Para ver cómo va, solo conteos:
cuántas líneas tiene `runs/examen-v2/responses.jsonl`, y de `events.jsonl` solo `kind`, `ms`, `utc` y `question_id`. Si un error trae texto de una pregunta, no lo copies en el log.

**El reloj:** 3 horas para empezar un paso, contadas desde que empiezas, sin contar lo que el modelo tarde ni el tiempo parado por un límite de uso, porque se cerró la sesión o porque se apagó el PC. La
corrida del agente toma unas 6,2 horas. SOKA no está: no esperes revisión entre pasos.

## 1. Unir
1. Estás en `agente-local`, en `9882e01`, igual que en GitHub. `main` está en `bdc223a`. `git status --short` solo muestra esta tarea.
2. `git checkout main`, `git merge --ff-only agente-local` y `git checkout -b examen-v2`. `python -m pytest`: 1.562 pasan.
3. `historial.py`, `privado.py` y `git push origin main`.

## 2. El plan, antes que nada
1. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `CLAUDE.md` | `fa8b1e8e4c08952cfb216938f68e52d5ba306c2dd30a4cefdb21e4a21d6dc5d6` |
| `docs/adr/0021-plan-del-examen.md` | `5ad70d84f69b7ddd573ac8b8bc9bb7b68f442f5651683921f849b821880f70bb` |
| `docs/adr/README.md` | `764431c6f701c1cf109e32ad3ad966658a99b6609562b466993f34c4971bd0ce` |

2. `git add` de esos tres y esta tarea, y `revision.py` con esa lista: `ACEPTADO`. Mensaje: `Exam plan for v2, before running it (ADR 0021)`.
3. `historial.py`, `privado.py` y `git push -u origin examen-v2`. **Si no se puede subir, detente aquí:** el plan tiene que estar en GitHub antes de la primera respuesta. Compara con `git ls-remote origin` y anota
   la hora.

## 3. Antes de correr
1. `python scripts/data.py verify`, las huellas de `benchmark/v1/` y `benchmark/v2/`, y `tests/test_agent_frozen.py` y `tests/test_lexical_v2_frozen.py`. No existen `results/`, `runs/examen/` ni
   `runs/examen-v2/`.
2. `uso.py` y `quien.py`: si hubo pedidos ajenos a Magnitude en los últimos 10 minutos, espera a que pasen 10 sin ninguno. `modelo estado`, `modelo pausa`, memoria libre, y que el PC no se suspenda.
3. `magnitude --version` dice 0.3.34, y Qwen4 tiene 262.144 de contexto. Si no, detente y ponlo arriba del log: no actualices ni cambies nada.
4. Guarda este programa en `build/corre31.py` y no lo cambies:

```python
# El examen de v2 (ADR 0021). A ciegas: en pantalla solo conteos, huellas y codigos.
# Uso: python - lineas | agente MODELO PESOS1 PESOS2 PESOS3 PESOS4 [--resume] | notas
import argparse, contextlib, hashlib, io, json, shutil, subprocess, sys, time, urllib.request
from collections import Counter
from pathlib import Path
sys.path.insert(0, "scripts")
import agent, baseline, grade, lexical_v2
TOTAL = {"v2": 300, "v1": 200}
FILES = ["69d0b85a261668d35177ec19c25cbbc813554febd217c8245ae47c21ed9f03e3", "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e",
         "93d26db1c905ea7fe0635cd85ff7622c477b94dc5d6fbe3f9926a14ad123d69a", "3e70eb0111259b934391ebe70ce2dbb4a9c59426ced9c1a03dd022c5e6f4729f"]
p = argparse.ArgumentParser()
p.add_argument("step", choices=["lineas", "agente", "notas"])
p.add_argument("model", nargs="?")
p.add_argument("weights", nargs="*")
p.add_argument("--resume", action="store_true")
a = p.parse_args()
root, runs, store = Path.cwd(), Path("runs/examen"), str(Path("build/store.duckdb").resolve())
run, done = Path("runs/examen-v2"), Path("results")
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
rows = lambda path: [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
git = lambda *x: subprocess.run(["git", *x], capture_output=True, text=True).stdout.strip()
exam = ["--split", "exam", "--confirm-exam", "--store", store]
LINES = {"lexical_v2": ("v2", lambda out: lexical_v2.main([*exam, "--out", out])), "lexical_v2_sin_glosario": ("v2", lambda out: lexical_v2.main([*exam, "--no-glossary", "--out", out])),
         "lexical": ("v2", lambda out: baseline.main(["--benchmark", "v2", "--system", "lexical", *exam, "--out", out])), "lexical_en_v1": ("v1", lambda out: baseline.main(["--benchmark", "v1", "--system", "lexical", *exam, "--out", out]))}
if git("status", "--short"):
    raise SystemExit("FAIL  hay cambios sin guardar en git")
if not git("rev-parse", "HEAD") or git("rev-parse", "HEAD") != git("rev-parse", "@{upstream}"):
    raise SystemExit("FAIL  el plan no esta en GitHub: primero se sube")
if (done / "exam_runs.jsonl").exists():
    raise SystemExit("FAIL  el examen ya se califico")

if a.step == "lineas":
    if runs.exists():
        raise SystemExit("FAIL  runs/examen ya existe")
    runs.mkdir(parents=True)
    for name, (bench, go) in LINES.items():
        out, start = runs / f"{name}.jsonl", time.time()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = go(str(out))
        if code or len(rows(out)) != TOTAL[bench]:
            raise SystemExit(f"FAIL  {name}: sale {code}")
        print(f"{name}: {TOTAL[bench]} respuestas en {time.time() - start:.0f} s, {sha(out)}", flush=True)
    print("LISTO  sin calificar")

elif a.step == "agente":
    if len(a.weights) != 4:
        raise SystemExit("FAIL  faltan los cuatro archivos")
    if not a.resume and run.exists():
        raise SystemExit("FAIL  el examen ya empezo: solo se puede retomar")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = agent.local_model.DEFAULT_BASE_URL
    version = lambda: subprocess.run("magnitude --version", shell=True, capture_output=True, text=True, check=True).stdout.strip()
    served = {m["id"]: m for m in json.load(opener.open(f"{base}/models", timeout=60))["data"]}
    if a.model not in served or version() != "0.3.34" or served[a.model]["context_length"] != 262144:
        raise SystemExit("FAIL  no es el modelo, la version o el contexto con que se midieron las 20")
    server = f"Magnitude {version()}, contexto {served[a.model]['context_length']}"
    for path, want in zip(a.weights, FILES):
        with open(path, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != want:
                raise SystemExit("FAIL  no son los cuatro archivos del ADR 0020")
    warm = json.dumps({"model": a.model, "messages": [{"role": "user", "content": "Say ok."}], "max_tokens": 16, "temperature": 0, "stream": False}).encode()
    opener.open(urllib.request.Request(f"{base}/chat/completions", warm, {"Content-Type": "application/json"}), timeout=900).read()
    hidden = io.StringIO()  # un error puede traer texto de una pregunta: solo se muestra como empieza
    with contextlib.redirect_stderr(hidden):
        code = agent.main(["run", "--benchmark", "v2", "--split", "exam", "--confirm-exam", "--store", store, "--model", f"local:{a.model}", "--server", server, "--name", run.name, "--weights", *a.weights] + (["--resume"] if a.resume else []))
    if code:
        print("error:", hidden.getvalue()[:32].replace("\n", " "))
    if not (run / "events.jsonl").is_file():
        raise SystemExit(f"FAIL  sale {code}, sin registro")
    events = rows(run / "events.jsonl")
    count = len(rows(run / "responses.jsonl")) if (run / "responses.jsonl").is_file() else 0
    meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
    print(f"contestadas {count} de {TOTAL['v2']} | sale {code} | veces retomada {len(meta['resumed'])} | eventos {dict(Counter(e['kind'] for e in events))}")
    print(f"minutos del modelo {sum(e['ms'] for e in events) / 60000:.0f} | paso mas largo {max(e['ms'] for e in events) / 1000:.0f} s")
    if version() not in server:
        print("OJO  Magnitude cambio de version durante la corrida")
    print("COMPLETO  sin calificar" if not code and count == TOTAL["v2"] else f"SE DETUVO en {events[-1]['question_id']}: retomar con --resume")

else:
    if not (run / "run.json").is_file() or not (run / "responses.jsonl").is_file():
        raise SystemExit("FAIL  el agente no ha empezado")
    meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
    if meta["finished_utc"] is None or len(rows(run / "responses.jsonl")) != TOTAL["v2"] or meta["code_dirty"]:
        raise SystemExit("FAIL  el agente no ha terminado")
    shutil.copyfile(run / "responses.jsonl", runs / "agente.jsonl")
    for name, bench in [("agente", "v2"), *((n, b) for n, (b, _) in LINES.items())]:
        out = done / f"examen_{bench}" / name
        if grade.main(["score", "--benchmark", bench, "--split", "exam", "--confirm-exam", "--responses", str(runs / f"{name}.jsonl"), "--out", str(out), "--name", name]):
            raise SystemExit(f"FAIL  no se pudo calificar {name}")
        shutil.copyfile(runs / f"{name}.jsonl", out / "responses.jsonl")
    out = done / "examen_v2/agente"
    shutil.copyfile(run / "run.json", out / "run.json")
    (out / "events.sha256").write_text(f"{sha(run / 'events.jsonl')}  events.jsonl\n", encoding="utf-8", newline="\n")
    print("\n=== LA COMPARACION PRINCIPAL (C1) ===", flush=True)
    grade.main(["compare", str(out), str(done / "examen_v2/lexical_v2")])
    print("=== descriptivo ===")
    for name in ("lexical_v2_sin_glosario", "lexical"):
        grade.main(["compare", str(out), str(done / "examen_v2" / name)])
    print("CALIFICADO")
```

## 4. Los programas sin IA
`python build/corre31.py lineas`. Termina en `LISTO  sin calificar`. Si falla, no lo arregles: detente y anótalo.

## 5. El agente
1. `python build/corre31.py agente MODELO PESOS1 PESOS2 PESOS3 PESOS4`, con los cuatro archivos en el orden de la 29. Que corra en segundo plano y míralo cada tanto con los conteos permitidos.
2. **Si se detiene:** comprueba que nadie más use Magnitude y que la versión sea la misma, y retoma con el mismo comando y `--resume`. No se repite ninguna pregunta ya contestada.
3. **Para y deja que decida SOKA (C6)** si cambió la versión, si la misma pregunta lo corta tres veces o si se cae el programa. En ese caso no califiques nada.
4. Termina en `COMPLETO  sin calificar`.

## 6. Calificar, todo junto
1. `quien.py` desde que empezó el agente: si hubo pedidos ajenos, cuántos y cuándo.
2. `python build/corre31.py notas`. Termina en `CALIFICADO`. Corre una sola vez.
3. `results/exam_runs.jsonl` tiene cinco líneas.

## 7. Cierre
1. En `docs/adr/0021-plan-del-examen.md`, antes de `## Estado`, agrega `## Resultado`: la comparación principal con los dos puntajes, sus rangos, cuántas acertó solo cada uno, p y qué dice C1, con sus palabras.
   Después, en una tabla, los descriptivos. En `CLAUDE.md`, marca la meta 4 y una línea con el resultado en `## Estado`.
2. `modelo` como estaba antes. `pytest` completo, `verify`, y las huellas de `benchmark/`, el agente y `lexical_v2` sin cambios.
3. Commit con `results/`, el ADR y `CLAUDE.md`: `Exam results for v2 (ADR 0021)`. Antes, `revision.py` con la lista de archivos: `ACEPTADO`. Ningún archivo de más de 5 MB.
4. `historial.py`, `privado.py` y `git push origin examen-v2`. Copia `runs/examen/` y `runs/examen-v2/` a `build/examen_corrida_v2/`: es la única copia del registro completo.
5. Log `logs/AAAA-MM-DD-HHMM-31-examen-v2.md`, con lo de siempre. Arriba:
   - La comparación principal, con los números y lo que dice C1. Sin adornos, salga lo que salga.
   - Una tabla con los cinco sistemas: aciertos con su rango, de las que tienen respuesta, inventadas, fuera de formato, evidencia, y por tipo, bloque, país y redacción.
   - La hora del commit del plan en GitHub y la de la primera respuesta.
   - Horas del agente, segundos por pregunta, el paso más largo, avisos de formato, y cada vez que se detuvo.
   - En qué falló cada uno, solo conteos por tipo y por detalle. El análisis de cada fallo es otra tarea.

   Después, detente.

## Diff
```diff
diff --git a/CLAUDE.md b/CLAUDE.md
index d062481..bf05fce 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -88,7 +88,7 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - [ ] 4. Evaluación del agente contra la línea base.
 - [ ] 5. Publicación (README, resultados, demo).
 
-## Estado (2026-12-29)
+## Estado (2026-12-30)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
 - `main` tiene todo lo aprobado. Hay una copia en un repositorio **privado** de GitHub, `soka-js/ops-agent-bench` (ADR 0017, A9): al cerrar una
@@ -124,6 +124,5 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-El segundo y último ajuste del agente, dejarlo congelado y medir las 20 reservadas una sola vez ([ADR 0020](docs/adr/0020-congelar-el-agente.md)), en la rama
-`agente-local` (tarea 30). Después, SOKA aprueba el examen de `v2`: el agente contra `lexical_v2`, con las 300. Ningún examen se corre sin el sí de SOKA. Nadie
-ha leído el examen de `v2`, y nadie que ajuste algo lo lee.
+El examen de `v2`, una sola vez ([ADR 0021](docs/adr/0021-plan-del-examen.md)), en la rama `examen-v2` (tarea 31): el agente contra `lexical_v2`, con las 300. Hasta calificarlo nadie
+lo lee. Después viene el análisis de los fallos y la publicación. El agente, `lexical_v2` y el calificador no cambian por lo que salga.
diff --git a/docs/adr/0021-plan-del-examen.md b/docs/adr/0021-plan-del-examen.md
new file mode 100644
index 0000000..fdc2762
--- /dev/null
+++ b/docs/adr/0021-plan-del-examen.md
@@ -0,0 +1,34 @@
+# ADR 0021 (D21)
+
+## Contexto
+El agente quedó congelado ([ADR 0020](0020-congelar-el-agente.md)): acierta 40 de 40 en ajuste y 20 de 20 en las reservadas. `lexical_v2`, el programa sin IA, acierta 19 de
+las mismas 20. Con tan pocas preguntas eso no dice cuál es mejor. Ningún examen se ha corrido y nadie ha leído el de `v2`.
+
+Este plan se escribe y se sube a GitHub antes de la primera respuesta del examen.
+
+## Decisión
+- **C1. La comparación principal (V9, K1).** El agente contra `lexical_v2`, con las 300 del examen de `v2`. Gana quien acierte más si la prueba exacta de McNemar, a dos lados, da
+  p < 0,05. Si no, se dice que no se pudo demostrar una diferencia, que no es lo mismo que decir que son iguales. Se publica lo que salga.
+- **C2. Una corrida de cada sistema.** Si se corta, se retoma sin repetir lo contestado. Nunca se empieza de cero.
+- **C3. Lo demás es descriptivo:** por tipo, bloque, país y redacción, evidencia, inventadas y tiempo. También `lexical_v2` sin glosario y `lexical` sin ajustar en `v2`, y
+  `lexical` en el examen de `v1`, que tiene los mismos datos del bloque `R` con frases de plantilla. Dice cuánto cae un programa cuando cambian las palabras.
+- **C4. Todo se califica junto y al final.** Mientras corre el agente nadie sabe cómo les fue a los otros.
+- **C5. A ciegas hasta calificar.** Antes, solo ids, códigos y conteos. Después el examen queda usado, y se puede leer para explicar los fallos. Nada del agente, de la línea base
+  ni del calificador cambia por lo que muestre.
+- **C6. Qué detiene la corrida,** y entonces decide SOKA: que cambie la versión de Magnitude (T5), que la misma pregunta la corte tres veces, o que se caiga un programa. Si pasa, se publica.
+- **C7. Qué queda en git:** `results/exam_runs.jsonl`, y de cada sistema sus respuestas, sus notas y su resumen, más el `run.json` del agente y la huella de su registro completo.
+  El registro no va en git por su tamaño. Cómo mostrarlo se decide al publicar.
+
+## Alternativa
+- **C1.** Bajar la vara, por ejemplo a "no es peor por más de 5 puntos". Se descartó en K1.
+- **C2.** Correr el agente tres veces y tomar la mayoría. No contesta siempre igual, pero serían unas 19 horas y otro sistema distinto del que se midió.
+- **C3.** Correr también el agente en el examen de `v1`. Son 200 preguntas más, unas 4 horas, con otras instrucciones que nunca se han medido con este modelo.
+
+## Consecuencias
+- En la simulación del [ADR 0018](0018-modelo-local-y-examen.md), si `lexical_v2` acierta 95 %, el agente gana 44 % de las veces si acierta 98 % y 80 % si acierta 99 %. Un "no se pudo
+  demostrar" es un resultado posible aunque el agente acierte más.
+- Gemini escribió las preguntas y también `lexical_v2`, en otra conversación. Favorece a la línea base. Se declara.
+- Dice cómo les va a estos dos sistemas en este banco. No dice cómo le iría a otro modelo ni con otros informes.
+
+## Estado
+aprobada 2026-12-30. SOKA aprueba el examen al pedir la tarea 31.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index 99fc483..a645199 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -25,3 +25,4 @@ que él responda.
 | [D18](0018-modelo-local-y-examen.md) | El examen no cambia, y el agente usa un modelo abierto en el PC de SOKA, sin costo | aprobada 2026-12-29 |
 | [D19](0019-formato-y-huellas.md) | Un aviso si la respuesta no cumple el formato, y la huella de todos los archivos del modelo | aprobada 2026-12-29 |
 | [D20](0020-congelar-el-agente.md) | El segundo ajuste, el agente congelado y las 20 reservadas, una sola vez | aprobada 2026-12-29 |
+| [D21](0021-plan-del-examen.md) | El plan del examen de `v2`, escrito antes de correrlo | aprobada 2026-12-30 |
```
