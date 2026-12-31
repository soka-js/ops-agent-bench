# Tarea 34: los últimos ajustes antes de publicar

Preparada por Claude desde el chat el 2026-12-31, después de comprobar la tarea 33.

**Qué resuelve:** la tabla «Para decidir antes de publicar» de tu log de la tarea 33.
- `export_demo.py` se detiene si al registro o a los resultados les falta o les sobra algo.
- La página dice cuándo la herramienta entregó una lista cortada.
- El README y el análisis dicen lo que faltaba: qué programas cubre `mutate.py`, que Claude participó en el diseño del examen y del agente, la regla que se cambió (ADR 0014, N3) y que la idea 2
  ayudaría en un solo caso.
- La prueba de la página cubre más números, y `pytest` queda con versión en GitHub.
- Queda anotado P47: ninguna prueba mira el JavaScript.

**Qué aprueba SOKA al pedirte esta tarea:** todo lo que está en el diff, unirlo a `main` y subir `main` al repositorio privado.

**No aprueba:** hacer público el repositorio, crear la versión `v1.0`, activar GitHub Pages, cambiar el agente, `prompts/`, `lexical_v2`, el calificador, `benchmark/` o los resultados, instalar programas,
gastar dinero, `--force`, ni borrar nada de `build/`.

**El reloj:** 1 hora. No hay ronda con Antigravity: todo está escrito y ensayado. SOKA no está: no esperes revisión entre pasos.

## 1. Aplicar
1. Estás en `main`, en `c1a0b1a`, igual que en GitHub. `git status --short` solo muestra esta tarea. `git checkout -b cierre`.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `.github/workflows/tests.yml` | `e84391b962ad328ef80c95b5dcd353b708687bd0c9958a8185502db7ec92df3d` |
| `CLAUDE.md` | `6c5b4db95195b055668b6de7794636b79371a753d6219f6572cc2f8cac63aa3e` |
| `README.md` | `d87d246d134465ab93c28584ad3e5a34087444ebd43bb64be5b6abb197642cc6` |
| `docs/adr/0023-demo-y-pruebas-automaticas.md` | `00742b528d09fee3656de0c02758e0303ca262f452174e1a143541d73b63f921` |
| `docs/demo/index.html` | `a910318ccd2e1ab0c2eb9bb3cec6a384b3e10445476a690954a195a8aef3b11a` |
| `docs/exam-v2-analysis.md` | `5776d02b18847562d1e6d13d001990e3b52153ce462c15b0acb0e19f13cf6f44` |
| `docs/pendientes.md` | `4c716772ea28a4d71cbd6f71ed2f49edf31658aa214649d7b0fbaaeef53b6dbb` |
| `scripts/export_demo.py` | `d710f33e0747d7a9ad80465ca253226cf66a350c0b41048d0832b8b56188f0c4` |
| `tests/test_demo.py` | `dca4887e00e8711d4c2ebc372be1add4328712192f518693364768fb10008da2` |
| `tests/test_export_demo.py` | `863739cd781d44ecd4fb35386e9a85f4e83cccd029d8a55af57a13ff3dfef980` |

3. `python scripts/export_demo.py --out docs/demo/data`: 300 preguntas, y `git status --short docs/demo/data` no muestra nada. Los datos no cambian.

## 2. Comprobar
1. `python -m pytest`: 1.604 pasan, 20 de ellas nuevas.
2. `python scripts/mutate.py scripts/export_demo.py --tests tests/test_export_demo.py`: 263 cambios, 258 notados, 5 aceptados y 0 pendientes.
3. Abre la página como la abriste en la tarea 33. En la pregunta 014, debajo de una de las listas largas, dice «The tool returned 50 of 522 lines», y las burbujas de agente y programa siguen igual.

No hace falta otra ronda de lectores. Si ves un error de hecho, corrígelo y anótalo.

## 3. Cierre
1. `git add` de los archivos de la tabla y esta tarea, y `revision.py` con esa lista: `ACEPTADO`. Mensaje: `Last fixes before publishing (ADR 0023)`.
2. `python scripts/data.py verify`, las huellas de `benchmark/v1/` y `benchmark/v2/`, y sin cambios en `prompts/`, `benchmark/`, `config/`, `results/` ni en los programas, salvo `export_demo.py`.
3. `git checkout main`, `git merge --ff-only cierre`, `historial.py` como en la tarea 33, `privado.py` y `git push origin main`. Compara con `git ls-remote origin`.
4. Log `logs/AAAA-MM-DD-HHMM-34-antes-de-publicar.md`, con lo de siempre.

   Después, detente. Lo que sigue lo hace SOKA en GitHub.

## Diff
````diff
diff --git a/.github/workflows/tests.yml b/.github/workflows/tests.yml
index ffb8dc7..c2c90b5 100644
--- a/.github/workflows/tests.yml
+++ b/.github/workflows/tests.yml
@@ -22,5 +22,5 @@ jobs:
       - uses: actions/setup-python@v7
         with:
           python-version: ${{ matrix.python }}
-      - run: pip install duckdb==2.0.1 pytest
+      - run: pip install duckdb==2.0.1 pytest==9.2.0
       - run: python -m pytest
diff --git a/CLAUDE.md b/CLAUDE.md
index 41e5f3b..656b8e9 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -126,4 +126,5 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 
 ## Siguiente paso
 La publicación ([ADR 0022](docs/adr/0022-publicacion.md)). Ya están el README, el análisis de los fallos, la licencia, la demo en `docs/demo/` y las pruebas automáticas
-([ADR 0023](docs/adr/0023-demo-y-pruebas-automaticas.md)). Falta la última revisión del historial y hacer público el repositorio, que necesita el sí de SOKA. El agente, `lexical_v2`, el calificador y el banco no cambian.
+([ADR 0023](docs/adr/0023-demo-y-pruebas-automaticas.md)). Faltan los pasos que hace SOKA en GitHub: la versión `v1.0` con los tres ZIP, hacer público el repositorio y activar Pages en `docs/`. La meta 5 se cierra cuando la
+demo y los enlaces del README abran sin sesión. El agente, `lexical_v2`, el calificador y el banco no cambian.
diff --git a/README.md b/README.md
index 37f808f..d2a1129 100644
--- a/README.md
+++ b/README.md
@@ -72,13 +72,13 @@ flowchart LR
 - **The plan came before the run.** [What would count as winning](docs/adr/0021-plan-del-examen.md) was on GitHub at 07:46 UTC on 31 December 2026, in commit `b07ed3d`. The agent gave its first reply at 08:06.
 - **One attempt.** Two AI readers checked each question before the exam was frozen. After that nobody opened it until it was graded, and each system took it once. A server error stopped the agent on question 014. It started that question again and failed it.
 - **Same preparation.** Both systems were tuned on the same 40 practice questions, twice at most, and then frozen. Twenty more were kept aside and used once.
-- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in the code and checks that some test fails. The changes that no test notices are [listed with a reason](tests/mutants_accepted.toml).
+- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in 13 of the 21 programs, among them the agent, the tools, the rules and the grader, and checks that some test fails. The changes it makes that no test notices are [listed with a reason](tests/mutants_accepted.toml). The two programs that work out the answers are not among the 13: they check each other.
 
 ## What it does not show
 
 - It is one model and one run. Even at temperature 0 the agent does not always give the same answer twice.
 - Gemini wrote the questions and, in a separate conversation, the rules too. That should favour the rules.
-- Other choices may favour the agent. An AI wrote the questions and an AI answers them. A third of them describe the figure in everyday words, which is harder for rules. The agent is told two habits of the exam: asked which of several companies is highest, answer with the company; asked for a company and then for one of its figures, answer with the figure. The rules were tuned for two rounds and then left with [known gaps](docs/pendientes.md).
+- Other choices may favour the agent. An AI wrote the questions and an AI answers them. Claude took part in the design of both the exam and the agent, although it did not read the exam questions before they were graded. A third of them describe the figure in everyday words, which is harder for rules. The agent is told two habits of the exam: asked which of several companies is highest, answer with the company; asked for a company and then for one of its figures, answer with the figure. The rules were tuned for two rounds and then left with [known gaps](docs/pendientes.md).
 - It covers thirteen figures from annual filings, for two fiscal years and two countries.
 - The exam is now public, so it cannot measure a version tuned after seeing it. That needs new questions.
 
@@ -129,7 +129,7 @@ Its answers and its log go to `runs/my-run/`. To grade them, give its `responses
 
 ## How it was built
 
-I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code, on my PC, and Gemini, through Google's Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.
+I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code, on my PC, and Gemini, through Google's Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. One of those rules changed on the way: the first way of checking the tests fell short of its minimum on the tools, and [another one replaced it](docs/adr/0014-calidad-de-las-pruebas.md). Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.
 
 ## Data and licences
 
diff --git a/docs/adr/0023-demo-y-pruebas-automaticas.md b/docs/adr/0023-demo-y-pruebas-automaticas.md
index 5cbc231..b064da4 100644
--- a/docs/adr/0023-demo-y-pruebas-automaticas.md
+++ b/docs/adr/0023-demo-y-pruebas-automaticas.md
@@ -5,7 +5,8 @@ SOKA vio la demo y le gustó. La tarea 32 trajo además la lectura de alguien qu
 
 ## Decisión
 - **X1. La demo vive en `docs/demo/`:** una página y 31 archivos de datos. No llama a ningún modelo.
-- **X2. Los datos salen del registro.** `scripts/export_demo.py` los arma y `tests/test_demo.py` los vuelve a armar y compara byte por byte. También comprueba los números escritos en la página.
+- **X2. Los datos salen del registro.** `scripts/export_demo.py` los arma y `tests/test_demo.py` los vuelve a armar y compara byte por byte. También comprueba los números del resultado que están escritos en la página. Las horas, el equipo y las preguntas de práctica
+  se revisaron a mano. Si al registro o a los resultados les falta o les sobra una pregunta, un resultado o un tipo de evento, el programa se detiene.
 - **X3. El registro completo del examen entra a git,** comprimido, en `results/examen_v2/agente/events.jsonl.gz`. Su contenido tiene que dar la huella de `events.sha256`, que se guardó al calificar.
 - **X4. Entrada guiada:** tres preguntas a un clic. Una que solo acertó el agente (061), una en la que no supo parar (148) y una que leyó mal (164).
 - **X5. Cuando los dos coinciden.** El agente y las reglas dieron la misma respuesta en 218 preguntas, y las 218 están bien. Se vio después del examen: se cuenta como una pista, no como un resultado.
diff --git a/docs/demo/index.html b/docs/demo/index.html
index c1c64be..37d8455 100644
--- a/docs/demo/index.html
+++ b/docs/demo/index.html
@@ -252,7 +252,7 @@ function callBox(r,c){const d=el('div','call'),a=c.args||{},v=c.result,co=r.name
  else if(c.name==='calculate'){title='Calculates '+a.expression;rows=[];note='= '+(v?.result??'error')}
  else title=c.name;
  d.append(el('p','',title));const cap=6;if(rows.length){const s=el('div','scroll');s.append(table(rows.slice(0,cap)));d.append(s);if(rows.length>cap){const b=el('button','more','Show all '+rows.length+' lines');b.onclick=()=>{s.replaceChildren(table(rows));b.remove()};d.append(b)}}
- if(note)d.append(el('em','num',note));return d}
+ if(v?.truncated)note='The tool returned '+rows.length+' of '+nf(v.total)+' lines';if(note)d.append(el('em','num',note));return d}
 function turnBox(r,t,n,last){const li=el('li');
  if(t.note){li.append(el('h3','',{format_retry:'The program asks once for the right format',max_steps:'It has used its 12 steps',error:'The model server failed, and the question started again'}[t.note]));return li}
  const h=el('h3','',t.calls.length?'Step '+n+' ':t.cut?'It runs out of room ':'It answers ');h.append(el('small','num',Math.round(t.sec)+' s'));li.append(h);
diff --git a/docs/exam-v2-analysis.md b/docs/exam-v2-analysis.md
index b168722..d4dc932 100644
--- a/docs/exam-v2-analysis.md
+++ b/docs/exam-v2-analysis.md
@@ -66,6 +66,6 @@ On the 20 questions kept aside, the rules got 19. On the exam they got 79.3%. A
 None of this was tested, and each idea needs new questions to measure it.
 
 1. Stop the model when it goes in circles: a smaller limit per thought, a check for repeated sentences, or a prompt to answer with what it has.
-2. Return totals before their sub-accounts when the agent searches.
+2. Return totals before their sub-accounts when the agent searches. That would help in one of the three cases. In the other two the search never returned the total.
 3. Show amounts in full units instead of thousands, so that a scale cannot be misread.
 4. Ask people to write the questions.
diff --git a/docs/pendientes.md b/docs/pendientes.md
index 36f4006..f79ecd8 100644
--- a/docs/pendientes.md
+++ b/docs/pendientes.md
@@ -190,3 +190,9 @@ Las encontró Claude Code con preguntas inventadas para hacerla fallar, antes de
   de la E9 lo permite. Con menos, o si llegan como texto, siguen como `invalid_arguments`.
 - **Por qué no detiene:** el primero se ve antes de crear la corrida, y los tres archivos están en git con su huella en `run.json`. El segundo se ve y no da un dato falso,
   y Magnitude manda los argumentos como texto.
+
+## Demo
+
+### P47. Ninguna prueba mira el JavaScript de la página
+- `tests/test_demo.py` lee el texto y los datos, no lo que se dibuja. Si se cambiaran agente y programa en las burbujas, pasaría.
+- **Por qué no detiene:** se revisó en Chrome con las 300 preguntas. Hay que volver a mirarla si cambia `docs/demo/index.html`.
diff --git a/scripts/export_demo.py b/scripts/export_demo.py
index 9ba9969..320b94f 100644
--- a/scripts/export_demo.py
+++ b/scripts/export_demo.py
@@ -10,7 +10,7 @@ import gzip
 import hashlib
 import json
 import sys
-from collections import defaultdict
+from collections import Counter, defaultdict
 from pathlib import Path
 from typing import Any
 
@@ -20,19 +20,23 @@ RESULTS = Path("results/examen_v2")
 CAUSES = Path("docs/exam-v2-causes.json")
 SYSTEMS = {"agent": "agente", "program": "lexical_v2"}
 NOTES = frozenset({"format_retry", "max_steps", "error"})
+KNOWN = NOTES | {"model_reply", "tool_call", "tool_result", "final"}
 TRACES_PER_FILE = 10
 
 
 class ExportError(Exception):
-    """Raised when the log or the causes do not match the graded exam."""
+    """Raised when the log, the results or the causes do not match the exam."""
 
 
 def _rows(raw: bytes) -> list[dict[str, Any]]:
     return [json.loads(line) for line in raw.decode("utf-8").splitlines()]
 
 
-def _by_id(path: Path) -> dict[str, dict[str, Any]]:
-    return {row["id"]: row for row in _rows(path.read_bytes())}
+def _by_id(path: Path, ids: list[str]) -> dict[str, dict[str, Any]]:
+    rows = _rows(path.read_bytes())
+    if Counter(row["id"] for row in rows) != Counter(ids):
+        raise ExportError(f"{path.name} does not have the same questions as the exam")
+    return {row["id"]: row for row in rows}
 
 
 def read_log(folder: Path) -> list[dict[str, Any]]:
@@ -50,8 +54,10 @@ def turns(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
     waiting: dict[str, dict[str, Any]] = {}
     for event in events:
         kind, content = event["kind"], event["content"]
+        if kind not in KNOWN:
+            raise ExportError(f"the log has an event of an unknown kind: {kind}")
         if kind == "model_reply":
-            calls = [{"name": c["name"], "args": c["arguments"], "result": None} for c in content["tool_calls"]]
+            calls = [{"name": c["name"], "args": c["arguments"]} for c in content["tool_calls"]]
             waiting.update(zip((c["id"] for c in content["tool_calls"]), calls))
             out.append({
                 "sec": round(event["ms"] / 1000, 1),
@@ -61,12 +67,20 @@ def turns(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
                 "calls": calls,
             })
         elif kind == "tool_result":
-            waiting[content["id"]]["result"] = content["result"]
+            if content["id"] not in waiting:
+                raise ExportError("the log has a tool result without its call")
+            waiting.pop(content["id"])["result"] = content["result"]
         elif kind in NOTES:
             out.append({"note": kind})
+    if waiting:
+        raise ExportError("the log has a tool call without its result")
     return out
 
 
+def _final(events: list[dict[str, Any]]) -> str:
+    return next((e["content"] for e in events if e["kind"] == "final"), "")
+
+
 def _said(raw: str) -> dict[str, Any] | None:
     if not raw:
         return None
@@ -76,18 +90,24 @@ def _said(raw: str) -> dict[str, Any] | None:
 
 def build(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
     """Return the index of questions and their conversations, both in exam order."""
-    answers, briefs, specs = (_by_id(root / EXAM / f"{n}.jsonl") for n in ("answers", "briefs", "specs"))
-    grades = {k: _by_id(root / RESULTS / folder / "graded.jsonl") for k, folder in SYSTEMS.items()}
-    said = {k: _by_id(root / RESULTS / folder / "responses.jsonl") for k, folder in SYSTEMS.items()}
+    questions = _rows((root / EXAM / "questions.jsonl").read_bytes())
+    ids = [row["id"] for row in questions]
+    answers, briefs, specs = (_by_id(root / EXAM / f"{n}.jsonl", ids) for n in ("answers", "briefs", "specs"))
+    grades = {k: _by_id(root / RESULTS / folder / "graded.jsonl", ids) for k, folder in SYSTEMS.items()}
+    said = {k: _by_id(root / RESULTS / folder / "responses.jsonl", ids) for k, folder in SYSTEMS.items()}
     causes = json.loads((root / CAUSES).read_text(encoding="utf-8"))
     if set(causes) != {i for i, g in grades["agent"].items() if g["outcome"] != "correct"}:
         raise ExportError("the causes do not match the questions the agent failed")
     events: dict[str, list[dict[str, Any]]] = defaultdict(list)
     for event in read_log(root / RESULTS / SYSTEMS["agent"]):
         events[event["question_id"]].append(event)
+    if set(events) != set(ids):
+        raise ExportError("the log does not have the same questions as the exam")
+    if any(_final(events[i]) != said["agent"][i]["response"] for i in ids):
+        raise ExportError("the log and responses.jsonl do not end in the same answers")
 
     index, traces = [], []
-    for row in _rows((root / EXAM / "questions.jsonl").read_bytes()):
+    for row in questions:
         qid, answer = row["id"], answers[row["id"]]
         short = qid.rsplit("-", 1)[1]
         index.append({
diff --git a/tests/test_demo.py b/tests/test_demo.py
index 2ec4399..9b6a0c4 100644
--- a/tests/test_demo.py
+++ b/tests/test_demo.py
@@ -47,6 +47,8 @@ def test_the_score_on_the_page_matches_the_results() -> None:
         f"while the agent stays at {_count(words='described', agent='correct')}"
     ) in PAGE
     assert all(q["program"] == "correct" for q in INDEX if q["right"]["status"] == "no_answer")
+    assert "it never fails to say that a question has no answer" in PAGE
+    assert "less than once in 100,000 exams" in PAGE and grade.mcnemar_p(ONLY_AGENT, ONLY_PROGRAM) < 1e-5
 
 
 def test_the_causes_on_the_page_match_the_results() -> None:
@@ -60,6 +62,7 @@ def test_equal_answers_are_counted_from_the_results() -> None:
     same = [q for q in INDEX if q["agent_said"] and q["agent_said"] == q["program_said"]]
     assert all(q["agent"] == q["program"] == "correct" for q in same)
     rest = len(INDEX) - len(same)
+    assert f"grid-template-columns:{len(same)}fr {rest}fr" in PAGE
     assert f"<b>{len(same)}</b>same answer, all of them right" in PAGE
     assert f"<b>{rest}</b>different answers: the agent was right in {ONLY_AGENT} and the program in {ONLY_PROGRAM}" in PAGE
     assert f"gave the same answer to {len(same)} questions, and all {len(same)} were right" in README
diff --git a/tests/test_export_demo.py b/tests/test_export_demo.py
index 606961d..b8d35c1 100644
--- a/tests/test_export_demo.py
+++ b/tests/test_export_demo.py
@@ -4,6 +4,7 @@ import hashlib
 import json
 import subprocess
 import sys
+from collections.abc import Callable
 from pathlib import Path
 
 import pytest
@@ -18,7 +19,7 @@ RIGHT = {"status": "answered", "value": "5", "company": None}
 SAID = json.dumps(RIGHT | {"evidence": []})
 
 
-def _event(qid: str, kind: str, content: dict, ms: float) -> dict:
+def _event(qid: str, kind: str, content: dict | str, ms: float) -> dict:
     return {"question_id": qid, "kind": kind, "content": content, "ms": ms}
 
 
@@ -34,14 +35,16 @@ def _events() -> list[dict]:
         _event(first, "tool_call", {"id": "a"}, 0),
         _event(first, "tool_result", {"id": "b", "result": {"value": "5"}}, 100),
         _event(first, "tool_result", {"id": "a", "result": ["x"]}, 200),
+        _event(first, "tool_result", {"id": "c", "result": {}}, 0),
         _event(first, "model_reply", {"text": "five", "finish_reason": "length", "tool_calls": []}, 2000),
         _event(first, "format_retry", {}, 0),
         _event(first, "error", {}, 0),
         _event(first, "max_steps", {}, 0),
     ]
-    return events + [
-        _event(i, "model_reply", {"reasoning": "", "text": SAID, "finish_reason": "stop", "tool_calls": []}, 400) for i in IDS[1:]
-    ]
+    for i in IDS[1:]:
+        events.append(_event(i, "model_reply", {"reasoning": "", "text": SAID, "finish_reason": "stop", "tool_calls": []}, 400))
+        events.append(_event(i, "final", SAID, 0))
+    return events
 
 
 def _lines(path: Path, rows: list[dict]) -> None:
@@ -49,6 +52,13 @@ def _lines(path: Path, rows: list[dict]) -> None:
     path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
 
 
+def _log(root: Path, events: list[dict]) -> None:
+    raw = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events).encode("utf-8")
+    folder = root / "results/examen_v2/agente"
+    (folder / "events.jsonl.gz").write_bytes(gzip.compress(raw))
+    (folder / "events.sha256").write_text(hashlib.sha256(raw).hexdigest() + "  events.jsonl\n", encoding="utf-8")
+
+
 @pytest.fixture
 def root(tmp_path: Path) -> Path:
     exam = tmp_path / "benchmark/v2/exam"
@@ -60,10 +70,7 @@ def root(tmp_path: Path) -> Path:
         results = tmp_path / "results/examen_v2" / folder
         _lines(results / "graded.jsonl", [{"id": i, "outcome": outcome if i == IDS[0] else "correct"} for i in IDS])
         _lines(results / "responses.jsonl", [{"id": i, "response": response if i == IDS[0] else SAID} for i in IDS])
-    raw = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in _events()).encode("utf-8")
-    log = tmp_path / "results/examen_v2/agente"
-    (log / "events.jsonl.gz").write_bytes(gzip.compress(raw))
-    (log / "events.sha256").write_text(hashlib.sha256(raw).hexdigest() + "  events.jsonl\n", encoding="utf-8")
+    _log(tmp_path, _events())
     (tmp_path / "docs").mkdir()
     (tmp_path / "docs/exam-v2-causes.json").write_text(json.dumps({IDS[0]: "made_up"}), encoding="utf-8")
     return tmp_path
@@ -100,7 +107,7 @@ def test_each_question_shows_what_both_systems_did(root: Path) -> None:
         {"sec": 1000.1, "think": "Look.", "text": "", "cut": False, "calls": [
             {"name": "search_accounts", "args": {"text": "ação"}, "result": ["x"]},
             {"name": "calculate", "args": {"expression": "2+3"}, "result": {"value": "5"}},
-            {"name": "read_values", "args": {}, "result": None},
+            {"name": "read_values", "args": {}, "result": {}},
         ]},
         {"sec": 2.0, "think": "", "text": "five", "cut": True, "calls": []},
         {"note": "format_retry"}, {"note": "error"}, {"note": "max_steps"},
@@ -121,6 +128,37 @@ def test_a_missing_or_extra_cause_stops_the_export(root: Path, causes: dict, cap
     assert "the causes do not match" in capsys.readouterr().err
 
 
+@pytest.mark.parametrize(("keep", "extra", "message"), [
+    (lambda e: True, [_event(IDS[1], "tool_error", {}, 0)], "the log has an event of an unknown kind: tool_error"),
+    (lambda e: True, [_event(IDS[1], "tool_result", {"id": "z", "result": {}}, 0)], "the log has a tool result without its call"),
+    (lambda e: e["content"] != {"id": "c", "result": {}}, [], "the log has a tool call without its result"),
+    (lambda e: e["question_id"] != IDS[3], [], "the log does not have the same questions as the exam"),
+    (lambda e: True, [_event("v2-exam-999", "error", {}, 0)], "the log does not have the same questions as the exam"),
+    (lambda e: e["kind"] != "final", [], "the log and responses.jsonl do not end in the same answers"),
+])
+def test_an_incomplete_log_stops_the_export(
+    root: Path, keep: Callable[[dict], bool], extra: list[dict], message: str, capsys: pytest.CaptureFixture[str],
+) -> None:
+    _log(root, [e for e in _events() if keep(e)] + extra)
+    assert _run(root) == 1
+    assert capsys.readouterr().err == f"ERROR: {message}\n"
+    assert not (root / "new").exists()
+
+
+@pytest.mark.parametrize("name", [
+    *(f"benchmark/v2/exam/{n}.jsonl" for n in ("answers", "briefs", "specs")),
+    *(f"results/examen_v2/{s}/{n}.jsonl" for s in ("agente", "lexical_v2") for n in ("graded", "responses")),
+])
+@pytest.mark.parametrize("change", [lambda lines: lines[1:], lambda lines: [*lines, lines[-1]]])
+def test_a_file_with_other_questions_stops_the_export(
+    root: Path, name: str, change: Callable[[list[str]], list[str]], capsys: pytest.CaptureFixture[str],
+) -> None:
+    path = root / name
+    path.write_text("".join(change(path.read_text(encoding="utf-8").splitlines(keepends=True))), encoding="utf-8")
+    assert _run(root) == 1
+    assert capsys.readouterr().err == f"ERROR: {path.name} does not have the same questions as the exam\n"
+
+
 def test_a_missing_file_is_a_clear_error(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
     (root / "docs/exam-v2-causes.json").rename(root / "moved.json")
     assert _run(root) == 1
````
