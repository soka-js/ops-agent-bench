# Tarea 30: el último ajuste, el agente congelado y las 20 reservadas

Preparada por Claude desde el chat el 2026-12-29, después de comprobar la tarea 29.

**Qué decidió SOKA el 2026-12-29 en el chat:** usar el segundo ajuste del agente, y que esta tarea llegue hasta medir las 20 reservadas. Los pedidos que cortaron la corrida de la 29 eran
suyos, y dijo que no vuelve a pasar. Deja el PC prendido toda la noche.

**Qué aprueba al pedirte esta tarea:**
1. Unir `agente-local` a `main` y subir las dos al repositorio privado.
2. El ADR 0020, que está en el diff: la frase nueva en las instrucciones, cuándo se queda y qué queda congelado.
3. Contestar otra vez las 40, una corrida.
4. Medir las 20 reservadas, **una sola vez**.

**No aprueba:** correr un examen, otro ajuste, cambiar `prompts/` o los programas del agente fuera de lo que dice esta tarea, tocar `lexical_v2` o `scripts/grade.py`, bajar un modelo, gastar
dinero, usar una llave o una API de internet, instalar o actualizar programas (Magnitude tampoco), hacer público el repositorio, `--force`, ni borrar las copias de `build/`.

**El reloj:** 3 horas para empezar un paso, contadas desde que empiezas. No cuenta el tiempo parado por un límite de uso, porque se cerró la sesión o porque el PC se quedó sin memoria, ni el que el
modelo tarde en contestar. SOKA no está: no esperes revisión entre pasos. **No hay ronda con Antigravity:** no cambia ningún programa.

**Siguen las dos reglas:** ninguna carpeta `exam/`, y nada que cite, describa o insinúe las 20 reservadas. De ellas, aquí y en el log, solo conteos: ni ids, ni textos, ni cuáles falló. No abras sus
conversaciones, tampoco para el revisor.

## 1. Unir y subir
1. Estás en `agente-local`, en `bdc223a`, igual que su copia en GitHub. `main` está en `34752cb`. `git status --short` solo muestra esta tarea.
2. `git checkout main`, `git merge --ff-only agente-local`, `git checkout agente-local`. `python -m pytest`: 1.554 pasan.
3. `historial.py` y `privado.py`, como quedaron en la 29. Después `git push origin main`, y compara con `git ls-remote origin`. Si no se puede, sigue, y arriba del log va el error.

## 2. La decisión
1. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `CLAUDE.md` | `63021f1a08bcdc8b0ddcaecf5934593a7b2ea1e751af868f265355009c851f0a` |
| `docs/adr/0020-congelar-el-agente.md` | `9830066db376b76913c68ef902c5c9fbf8b3808d909a9c0e2264c3b587f3c971` |
| `docs/adr/README.md` | `35b33f6091d540b140fe6af4940fd327b46884d8fd97694bcc0bc28f1b819634` |
| `docs/pendientes.md` | `247cb8b9ff2475352cdecc6f891d83dde27518fe40fa25420b75392556ef624e` |
| `prompts/agent_v2.md` | `fc01a3090ae81708003803ae03c383a5bd2f1ebb6e7a19286845900a51b268b5` |
| `tests/test_agent_frozen.py` | `fb1855e7a7dd5ef6c056bd2eeabb1f7f5a77172e3db12dfbcc2279edb3810e01` |

2. `python -m pytest`: 1.562 pasan, con las 8 nuevas de `tests/test_agent_frozen.py`.
3. `git add` de esos seis y esta tarea, y `revision.py` con esa lista: `ACEPTADO`. Mensaje: `Last agent adjustment and freeze (ADR 0020)`.

## 3. Antes de correr
1. `uso.py` y `quien.py`: si hubo pedidos ajenos en los últimos 10 minutos, espera a que pasen 10 sin ninguno. No cortes un pedido ajeno.
2. Anota `modelo estado` y la memoria libre, y `modelo pausa`. Que el PC no se suspenda.
3. Los cuatro archivos de Qwen4, en el orden de la 29. El programa comprueba sus huellas, y la versión y el contexto se los pregunta a Magnitude.
4. Este programa corre las dos partes. Guárdalo en `build/corre30.py` y no lo cambies:

```python
# Corre el agente con las 40 de ajuste o con las 20 reservadas y lo califica (ADR 0020). De las 20 solo muestra conteos.
# Uso: python - 40|20 NOMBRE MODELO PESOS1 PESOS2 PESOS3 PESOS4 [--limit N] [--resume]
import argparse, contextlib, io, json, shutil, statistics as st, subprocess, sys, time, urllib.request
from collections import Counter
from pathlib import Path
sys.path.insert(0, "scripts")
import agent, grade, lexical_v2
FILES = ["69d0b85a261668d35177ec19c25cbbc813554febd217c8245ae47c21ed9f03e3", "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e",
         "93d26db1c905ea7fe0635cd85ff7622c477b94dc5d6fbe3f9926a14ad123d69a", "3e70eb0111259b934391ebe70ce2dbb4a9c59426ced9c1a03dd022c5e6f4729f"]
p = argparse.ArgumentParser()
p.add_argument("which", choices=["40", "20"])
p.add_argument("name")
p.add_argument("model")
p.add_argument("weights", nargs=4)
p.add_argument("--limit")
p.add_argument("--resume", action="store_true")
a = p.parse_args()
total = int(a.which)
if total == 20 and a.limit:
    raise SystemExit("FAIL  las 20 no se corren por partes")
root, store = Path("build/ajuste_v2" if total == 40 else "build/reservadas_v2").resolve(), Path("build/store.duckdb").resolve()
if total == 20 and not a.resume and (root / "runs").exists():
    raise SystemExit("FAIL  las 20 ya se corrieron: solo se puede retomar")
for f in ("agent_v2.md", "house_rules.md", "format_retry.md"):
    shutil.copyfile(Path("prompts", f), root / "prompts" / f)
# La version y el contexto los dice Magnitude (T5), y el modelo queda cargado antes de medir tiempos.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = agent.local_model.DEFAULT_BASE_URL
version = lambda: subprocess.run("magnitude --version", shell=True, capture_output=True, text=True, check=True).stdout.strip()
served = {m["id"]: m for m in json.load(opener.open(f"{base}/models", timeout=60))["data"]}
if a.model not in served or not version():
    raise SystemExit("FAIL  Magnitude no tiene ese modelo o no dice su version")
server = f"Magnitude {version()}, contexto {served[a.model]['context_length']}"
start = time.time()
warm = json.dumps({"model": a.model, "messages": [{"role": "user", "content": "Say ok."}], "max_tokens": 16, "temperature": 0, "stream": False}).encode()
opener.open(urllib.request.Request(f"{base}/chat/completions", warm, {"Content-Type": "application/json"}), timeout=900).read()
print(f"{server} | modelo cargado en {time.time() - start:.0f} s", flush=True)
args = ["run", "--benchmark", "v2", "--split", "dev", "--store", str(store), "--model", f"local:{a.model}", "--server", server, "--name", a.name, "--weights", *a.weights]
code = agent.main(args + (["--limit", a.limit] if a.limit else []) + (["--resume"] if a.resume else []), root=root)
rows = lambda path: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
run = root / f"runs/{a.name}"
if not (run / "responses.jsonl").is_file():
    raise SystemExit(f"FAIL  sin respuestas, sale {code}")
meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
if [w["sha256"] for w in meta["model_settings"]["weights"]] != FILES:
    raise SystemExit("FAIL  no son los cuatro archivos del ADR 0020")
now = {r["id"]: r["response"] for r in rows(run / "responses.jsonl")}
if version() not in server.split(",")[0].split():
    print("OJO  Magnitude cambio de version durante la corrida")
if code or (total == 20 and len(now) < 20):
    raise SystemExit(f"SE DETUVO  sale {code}, contestadas {len(now)} de {total}: retomar con --resume")
def score(responses, name):
    out = root / f"notas/{name}"
    shutil.rmtree(out, ignore_errors=True)
    with contextlib.redirect_stdout(io.StringIO()):
        bad = grade.main(["score", "--benchmark", "v2", "--split", "dev", "--responses", str(responses), "--out", str(out), "--name", name], root=root)
    if bad:
        raise SystemExit("FAIL  no se pudo calificar")
    return {r["id"]: r["outcome"] for r in rows(out / "graded.jsonl")}
new, answers, events = score(run / "responses.jsonl", a.name), {r["id"]: r for r in rows(root / "benchmark/v2/dev/answers.jsonl")}, rows(run / "events.jsonl")
hits, known = {i for i in now if new[i] == "correct"}, {i for i in now if answers[i]["status"] == "answered"}
seconds = Counter()
for e in events:
    seconds[e["question_id"]] += e["ms"] / 1000
low, high = grade.wilson_ci95(len(hits), len(now))
print(f"\n{a.name} | contestadas {len(now)} de {total} | aciertos {len(hits)}, {low:.1%} a {high:.1%} | de las que tienen respuesta {len(hits & known)} de {len(known)}")
print("resultados", dict(Counter(new[i] for i in now)), "| avisos de formato", sum(e["kind"] == "format_retry" for e in events), "| eventos", dict(Counter(e["kind"] for e in events)))
print(f"segundos por pregunta: media {st.mean(seconds[i] for i in now):.0f}, mediana {st.median(seconds[i] for i in now):.0f}, maximo {max(seconds[i] for i in now):.0f} | paso mas largo {max(e['ms'] for e in events) / 1000:.0f} | veces retomada {len(meta['resumed'])}")
print(f"tokens por pregunta: entrada {meta['input_tokens'] / len(now):.0f}, salida {meta['output_tokens'] / len(now):.0f}")
if total == 40:
    old = {r["id"]: r["response"] for r in rows(root / "runs/qwen4b/responses.jsonl")}
    was = {r["id"]: r["outcome"] for r in rows(root / "notas/qwen4b/graded.jsonl")}
    print("cambiaron de resultado", {i[-3:]: f"{was[i]} -> {new[i]}" for i in now if was[i] != new[i]}, "| mismo texto que en la 29:", sum(now[i] == old[i] for i in now), "de", len(now))
    print("fallo en", {i[-3:]: (new[i], answers[i]["type"]) for i in now if i not in hits})
    if len(now) == 40:
        print("T2: " + ("SE QUEDA el ajuste" if len(hits) >= 39 else "SE VUELVE a las instrucciones de antes"))
else:
    out = root / "lexical_v2.jsonl"
    out.unlink(missing_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        if lexical_v2.main(["--split", "dev", "--store", str(store), "--out", str(out)], root=root):
            raise SystemExit("FAIL  lexical_v2 no corrio")
    base_hits = {i for i, o in score(out, "lexical_v2").items() if o == "correct"}
    print(f"lexical_v2 en las mismas: {len(base_hits)} de 20 | los dos {len(hits & base_hits)}, solo el agente {len(hits - base_hits)}, solo lexical_v2 {len(base_hits - hits)}, ninguno {20 - len(hits | base_hits)}")
    words = json.loads((root / f"notas/{a.name}/summary.json").read_text(encoding="utf-8"))["by_words"]
    print("por redaccion", {k: f"{v['hits']} de {v['total']}" for k, v in words.items()})
```

**Si se detiene:** mira en `events.jsonl` el último error, comprueba que nadie más use Magnitude, y retoma con el mismo comando y `--resume`. No se repite ninguna pregunta ya contestada. Si `--resume` se
niega porque cambió la versión, o si se detiene cinco veces, para ahí y ponlo arriba del log.

## 4. Las 40 otra vez
1. `python build/corre30.py 40 qwen4c MODELO PESOS1 PESOS2 PESOS3 PESOS4 --limit 5`, y después lo mismo con `--resume` en vez de `--limit 5`.
2. Una sola corrida, salga lo que salga. La última línea aplica la regla T2:
   - **`SE QUEDA`:** sigue.
   - **`SE VUELVE`:** `git checkout bdc223a -- prompts/agent_v2.md`, y en `tests/test_agent_frozen.py` la huella de ese archivo pasa a ser
     `170f54326ea893dee3dd4a7eee17dad81cc22fea0f7cc5e2e1060a626e34040d`. `pytest` completo y un commit: `Back to the previous agent instructions (ADR 0020, T2)`.
3. No se hace nada más con lo que muestren las 40. Desde aquí el agente no cambia.

## 5. Las 20 reservadas, una sola vez
1. `git status --short` vacío y `tests/test_agent_frozen.py` y `tests/test_lexical_v2_frozen.py` pasan.
2. Arma la carpeta con esto, que termina en `LISTA`:

```python
# Arma build/reservadas_v2/ solo con las 20 reservadas (ADR 0020, T4). En pantalla solo nombres, conteos y huellas.
import hashlib, json, shutil
from pathlib import Path
RESERVED = {f"v2-dev-{n}" for n in "003 004 005 007 015 016 018 023 024 025 027 028 033 036 042 043 045 056 059 060".split()}
SEEN = {"questions": "343ea27554c3480b0a2345c37e4cde85669389e7f982273e065be4579adfb54d", "answers": "f22f4814c733974069cb6901a9e55af4d2fbc620a489fb3a7726f5ea46417231",
        "specs": "57f76c461b7e52dc5522e3ea604a5d9ac975f2562f1992adba19563c225e99d4", "briefs": "981b5fac44a32df455ea005f9ea1344971c76ab024a7c34839b8dc525ee029cf"}
out, source = Path("build/reservadas_v2"), Path("benchmark/v2")
if out.exists():
    raise SystemExit("FAIL  build/reservadas_v2 ya existe")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
data, files = {}, {}
for name, expected in SEEN.items():
    lines = (source / f"dev/{name}.jsonl").read_bytes().decode("utf-8").splitlines(keepends=True)
    data[name] = "".join(line for line in lines if json.loads(line)["id"] in RESERVED).encode("utf-8")
    files[f"dev/{name}.jsonl"] = sha(data[name])
    if files[f"dev/{name}.jsonl"] != expected:
        raise SystemExit(f"FAIL  {name}: no son las 20 del ADR 0017")
(out / "benchmark/v2/dev").mkdir(parents=True)
(out / "benchmark/v2/inputs").mkdir()
for name, raw in data.items():
    (out / f"benchmark/v2/dev/{name}.jsonl").write_bytes(raw)
    print(raw.count(b"\n"), name)
shutil.copyfile(source / "inputs/facts.csv", out / "benchmark/v2/inputs/facts.csv")
for name in ("prompts", "config"):
    (out / name).mkdir()
shutil.copyfile("config/lexical_v2.toml", out / "config/lexical_v2.toml")
small = {"version": "v2", "seed": meta["seed"], "inputs": {"facts.csv": meta["inputs"]["facts.csv"]}, "files": files}
(out / "benchmark/v2/meta.json").write_text(json.dumps(small, indent=2) + "\n", encoding="utf-8", newline="\n")
print("LISTA  solo las 20 reservadas")
```

3. `python build/corre30.py 20 agente MODELO PESOS1 PESOS2 PESOS3 PESOS4`. Si se corta, `--resume`. **No hay segunda corrida,** ni de prueba.
4. `lexical_v2` tiene que dar 19 de 20, como en la 27. Si no, algo está mal en la medición: detente y anótalo.

## 6. Cierre
1. `quien.py` desde que empezaron las 40: si hubo pedidos ajenos, cuántos y cuándo.
2. `modelo` como estaba antes. `python scripts/data.py verify`, `pytest` completo, `benchmark/v1/` y `benchmark/v2/` con sus huellas, sin `results/exam_runs.jsonl`. Ningún peso ni nada de `build/` en git.
3. En `docs/adr/0020-congelar-el-agente.md`, antes de `## Estado`, agrega `## Resultado`: las 40 antes y después, qué dijo T2, y las 20 con su rango y al lado de `lexical_v2`. En `CLAUDE.md`, cambia
   "acierta 39 de las 40 de ajuste" por lo que quedó, con las 20. Un commit.
4. `historial.py`, `privado.py` y `git push origin agente-local`. `main` se queda como quedó en la parte 1.
5. Log `logs/AAAA-MM-DD-HHMM-30-congelar-y-las-20.md`, con lo de siempre. Arriba:
   - Las 40: antes y después, qué preguntas cambiaron y por qué, y qué dijo T2.
   - Las 20: aciertos con su rango, de las que tienen respuesta, inventadas, avisos de formato, por redacción, y la tabla con `lexical_v2` (los dos, solo uno, ninguno).
   - Segundos por pregunta, el paso más largo, y cuánto tardarían las 300.
   - Cada vez que se detuvo y por qué, y si alguien más usó Magnitude.
   - Si las dos ramas quedaron en GitHub.

   Después, detente. **El examen lo aprueba SOKA.**

## Diff
```diff
diff --git a/CLAUDE.md b/CLAUDE.md
index 23b7010..86fbc6c 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -109,7 +109,8 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)). Para `v2` está `scripts/lexical_v2.py`: acierta 19 de
   las 20 que no vio quien la ajustó, y quedó congelada ([ADR 0017](docs/adr/0017-linea-base-y-agente-en-v2.md)).
 - **Agente** en `main`: `scripts/agent.py` ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)) y `scripts/local_model.py`, que habla con un modelo abierto en
-  este PC, con Magnitude, sin costo ([ADR 0018](docs/adr/0018-modelo-local-y-examen.md)). Va `Qwen4-35B-A3B`: acierta 37 de las 40 de ajuste.
+  este PC, con Magnitude, sin costo ([ADR 0018](docs/adr/0018-modelo-local-y-examen.md)). Va `Qwen4-35B-A3B`: con el aviso de
+  formato ([ADR 0019](docs/adr/0019-formato-y-huellas.md)) acierta 39 de las 40 de ajuste.
 - Errores conocidos que no detienen nada: `docs/pendientes.md`.
 - **Calidad de las pruebas:** `scripts/mutate.py` cambia una cosa a la vez en un script y las pruebas
   tienen que notarlo ([ADR 0014](docs/adr/0014-calidad-de-las-pruebas.md)). Reemplaza los ensayos de 12.
@@ -122,7 +123,6 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Un aviso de formato y las huellas de todos los archivos del modelo ([ADR 0019](docs/adr/0019-formato-y-huellas.md)), en la rama `agente-local` (tarea 29), y
-las 40 de ajuste otra vez con `Qwen4-35B-A3B`. Es el primero de los dos ajustes del agente. Después, SOKA decide si usa el segundo, se miden las 20
-reservadas una sola vez y aprueba el examen. Las 20 no se le muestran a quien ajusta. Ningún examen se corre sin el sí de SOKA. Nadie que ajuste el agente o
-la línea base lee el examen de `v1` ni el de `v2`.
+El segundo y último ajuste del agente, dejarlo congelado y medir las 20 reservadas una sola vez ([ADR 0020](docs/adr/0020-congelar-el-agente.md)), en la rama
+`agente-local` (tarea 30). Después, SOKA aprueba el examen de `v2`: el agente contra `lexical_v2`, con las 300. Ningún examen se corre sin el sí de SOKA. Nadie
+ha leído el examen de `v2`, y nadie que ajuste algo lo lee.
diff --git a/docs/adr/0020-congelar-el-agente.md b/docs/adr/0020-congelar-el-agente.md
new file mode 100644
index 0000000..d40362c
--- /dev/null
+++ b/docs/adr/0020-congelar-el-agente.md
@@ -0,0 +1,44 @@
+# ADR 0020 (D20)
+
+## Contexto
+Medido el 2026-12-29 con las 40 de ajuste: con el aviso de formato, `Qwen4-35B-A3B` acierta 39 ([ADR 0019](0019-formato-y-huellas.md)). El fallo que queda salió igual
+en las dos corridas. Le preguntan por el valor más alto entre cinco empresas, sin decir si quieren la empresa o la cifra. Encuentra la empresa correcta y entrega la cifra.
+De las 40, 10 comparan empresas, y en las otras 9 entrega la empresa.
+
+Falta decidir qué pasa si Magnitude se actualiza en medio de una corrida (P44) o si un paso no termina en 900 segundos (P45). En la última corrida, además, otro
+programa pidió otro modelo y sacó a Qwen4 de la memoria. Era de SOKA, y dijo que no vuelve a pasar.
+
+## Decisión
+- **T1. El segundo y último ajuste del agente** (A5). Una frase en `prompts/agent_v2.md`: si piden el mayor, el menor o el primero entre varias empresas y no
+  dicen si quieren la empresa o la cifra, la respuesta es la empresa.
+- **T2. Cuándo se queda.** Se contestan otra vez las 40, una corrida. Si acierta 39 o más, se queda. Si acierta menos, se vuelve a las instrucciones de antes. La
+  regla se fija antes de medir, y de las dos formas no hay más ajustes.
+- **T3. El agente queda congelado.** `tests/test_agent_frozen.py` fija las huellas de sus tres textos, sus cuatro programas y el calificador. El modelo, con sus
+  cuatro archivos, está en la tabla de abajo. Arreglar una caída no es un ajuste, con las condiciones de A5.
+- **T4. Las 20 reservadas se miden una sola vez,** con el agente congelado y en una carpeta donde solo están ellas. Si la corrida se corta, se retoma. De ellas se
+  publican conteos, no cuáles falló. Con 20 el margen es grande: no deciden nada, dicen si el agente se cae con preguntas que nadie usó para ajustar.
+- **T5. La versión del servidor no se escribe a mano** (P44). El programa que corre le pregunta a Magnitude su versión y su contexto cada vez que empieza o retoma. Si cambió,
+  `--resume` se niega. En ese caso no se mezcla: se detiene y decide SOKA.
+- **T6. Un paso que agota los 900 segundos es una falla del equipo, no del modelo** (P45). La corrida se detiene y se retoma. Con Qwen4 solo en el equipo, la respuesta más larga
+  permitida, 8.192 tokens, tarda unos 671 segundos a la velocidad más lenta que se midió en respuestas de 800 tokens o más, 12,2 por segundo.
+- **T7. Nadie más usa Magnitude durante una corrida.** Se mira el registro de pedidos antes y después, y se publica si hubo pedidos de otros.
+
+| Archivo de `Qwen4-35B-A3B` | Bytes | SHA-256 |
+|---|---|---|
+| `Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf` | 13.386.391.840 | `69d0b85a261668d35177ec19c25cbbc813554febd217c8245ae47c21ed9f03e3` |
+| `Qwen4-35B-A3B-ngram-Q8_0.gguf` | 21.760.487.616 | `537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e` |
+| `mmproj-Qwen4-35B-A3B-BF16.gguf` | 902.822.048 | `93d26db1c905ea7fe0635cd85ff7622c477b94dc5d6fbe3f9926a14ad123d69a` |
+| `Qwen4-35B-A3B-DFlash2-BF16.gguf` | 790.364.160 | `3e70eb0111259b934391ebe70ce2dbb4a9c59426ced9c1a03dd022c5e6f4729f` |
+
+## Alternativa
+- **T1.** No usar el segundo ajuste, porque sale de una sola pregunta. Lo recomendó Claude Code. SOKA eligió usarlo: la frase es general y el ajuste ya estaba permitido.
+- **T2.** Quedarse con la regla salga lo que salga. O repetir varias veces y promediar: cada corrida toma casi una hora y las 40 ya están muy vistas.
+- **T6.** Contar ese paso como fallo del modelo. Un equipo ocupado bajaría la nota sin que el modelo tenga la culpa.
+
+## Consecuencias
+- Si el aviso y esta frase suben el puntaje de las 40, no dice cuánto suben en otras preguntas. Eso lo dicen las 20 y el examen.
+- La frase le dice al agente una costumbre del banco: en una comparación, la respuesta es la empresa. `lexical_v2` la aprendió de las mismas 40. Se declara.
+- P44 y P45 quedan cerrados.
+
+## Estado
+aprobada 2026-12-29. SOKA eligió T1 y que se midan las 20. El resto lo aprueba al pedir la tarea 30.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index ab551a0..99fc483 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -24,3 +24,4 @@ que él responda.
 | [D17](0017-linea-base-y-agente-en-v2.md) | Línea base y agente en `v2`: 40 preguntas para ajustar, 20 para medir una vez, y copia privada | aprobada 2026-12-28 |
 | [D18](0018-modelo-local-y-examen.md) | El examen no cambia, y el agente usa un modelo abierto en el PC de SOKA, sin costo | aprobada 2026-12-29 |
 | [D19](0019-formato-y-huellas.md) | Un aviso si la respuesta no cumple el formato, y la huella de todos los archivos del modelo | aprobada 2026-12-29 |
+| [D20](0020-congelar-el-agente.md) | El segundo ajuste, el agente congelado y las 20 reservadas, una sola vez | aprobada 2026-12-29 |
diff --git a/docs/pendientes.md b/docs/pendientes.md
index 60de0ae..36f4006 100644
--- a/docs/pendientes.md
+++ b/docs/pendientes.md
@@ -183,18 +183,6 @@ Las encontró Claude Code con preguntas inventadas para hacerla fallar, antes de
 
 ## Conector del modelo local
 
-### P44. La versión del servidor se escribe a mano
-- **Dónde:** `--server`. Nada la compara con la versión que de verdad está corriendo.
-- **Caso:** Magnitude 0.3.58 ya está bajada en este PC y se instala al reiniciar el programa. Si eso pasa en medio de una corrida, `run.json` sigue
-  diciendo 0.3.34 y se retoma, contra K4.
-- **Por qué no detiene:** en la tarea 28 se miró la versión antes y después de cada corrida, y fue 0.3.34 siempre. En el examen hay que hacer lo mismo o
-  arreglarlo antes.
-
-### P45. Un paso que no termina en 900 segundos
-- **Caso:** Qwen3.8, `v2-dev-008`, paso 5. Agotó el tiempo tres veces y a la cuarta el servidor se quedó sin memoria. K7 no dice si eso es un fallo del
-  modelo o del servidor. Hoy cuenta como del servidor: gasta hasta una hora, para la corrida y, con temperatura 0, al retomar puede repetirse.
-- **Por qué no detiene:** con Qwen4 el paso más largo de las 40 duró 104 segundos y no hubo ningún reintento.
-
 ### P46. Dos restos de la etapa E9
 - **Un aviso que no es UTF-8:** `prompts/format_retry.md` con otros bytes da una traza de `UnicodeDecodeError` y no un `ERROR:`. `house_rules.md` y `agent_v2.md`
   ya hacían lo mismo.
diff --git a/prompts/agent_v2.md b/prompts/agent_v2.md
index 94d951e..8254d7f 100644
--- a/prompts/agent_v2.md
+++ b/prompts/agent_v2.md
@@ -3,7 +3,7 @@ You are a financial data analyst. Answer each question using only the provided t
 Respond with a single JSON object and nothing else (no markdown fences or extra text). The JSON object must have exactly four keys:
 - "status": either "answered" or "no_answer".
 - "value": a decimal string with the figure the question asks for: an amount, a ratio or growth (for instance "0.1525", not a percentage), a count or a change. Put a minus sign in front of a negative figure. Set to null when the answer is a company or when status is "no_answer".
-- "company": the identifier string (CIK or CNPJ) of the company when the answer is a company, or null otherwise. When the question asks for a company and then for a figure of that company, the answer is the figure.
+- "company": the identifier string (CIK or CNPJ) of the company when the answer is a company, or null otherwise. When the question asks for a company and then for a figure of that company, the answer is the figure. When the question asks for the highest, the lowest or the leader among several companies and does not say whether it wants the company or the figure, the answer is the company.
 - "evidence": a list of objects with keys "source" (the source_id of the rows used), "account", and "period" (YYYY-MM-DD) documenting every figure used, or an empty list when status is "no_answer".
 
 If the available data does not allow answering the question, respond with status "no_answer".
diff --git a/tests/test_agent_frozen.py b/tests/test_agent_frozen.py
new file mode 100644
index 0000000..0b57e37
--- /dev/null
+++ b/tests/test_agent_frozen.py
@@ -0,0 +1,22 @@
+"""The agent is frozen before the held-out questions and the exam (ADR 0020, T3)."""
+import hashlib
+from pathlib import Path
+
+import pytest
+
+ROOT = Path(__file__).resolve().parents[1]
+FROZEN = {
+    "prompts/agent_v2.md": "fc01a3090ae81708003803ae03c383a5bd2f1ebb6e7a19286845900a51b268b5",
+    "prompts/house_rules.md": "696895ffeeb15ad47a7de51ce1f3ed6db4b9a5e29d910945f288d6361d9a5529",
+    "prompts/format_retry.md": "e24d395a6b2fb8b25d5f9a9400af4710d293a84d4ed1c7969e1e28bbf1ecfd8e",
+    "scripts/agent.py": "92edd0a1f1708a13fcc1bc4474b0c15efabe423d0788dc4a3d04522ac1738fad",
+    "scripts/local_model.py": "73582c9375f4575ef6cbf28d381c69a1bd5c9a6645124dccd371c4810ce333aa",
+    "scripts/models.py": "275119091b670e5fd9a1ee6c7e413c406634d38d160d6ac75e2392e67a036ff4",
+    "scripts/tools.py": "2985e6e1d201d93dee6ea48e91efada8e93af7767dbcb84aada7859d708ba5c9",
+    "scripts/grade.py": "a09832e8ae6bd64f6a142db058ae98715ff5c2bef051b503ce2128e381aa6913",
+}
+
+
+@pytest.mark.parametrize("name", FROZEN)
+def test_the_agent_does_not_change(name: str) -> None:
+    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == FROZEN[name]
```
