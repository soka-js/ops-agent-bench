# Tarea 32: unir el examen, el README y el análisis de los fallos

Preparada por Claude desde el chat el 2026-12-31, después de comprobar la tarea 31.

**Qué decidió SOKA el 2026-12-31 en el chat:** unir `examen-v2` a `main`, el README en inglés y la demo como página web.

**Qué aprueba al pedirte esta tarea:**
1. Unir `examen-v2` a `main`, y al terminar unir también esta tarea y subir `main` al repositorio privado.
2. El ADR 0022, el README nuevo, el análisis de los fallos y la licencia MIT para el código. Están en el diff.
3. Cambiar una prueba que falla en Python 3.11, para que se salte donde ese Python no puede leer 9.600 niveles.

**No aprueba:** hacer público el repositorio, cambiar el agente, `prompts/`, `lexical_v2`, el calificador, `benchmark/` o `results/`, la demo (va en otra tarea), instalar programas, gastar dinero, `--force`,
ni borrar las copias de `build/`.

**El reloj:** 2 horas. No hay ronda con Antigravity: no cambia ningún programa. SOKA no está: no esperes revisión entre pasos.

El examen ya está usado: se puede leer. Las 20 reservadas también.

## 1. Unir
1. Estás en `examen-v2`, en `93f3d2c`, igual que en GitHub. `main` está en `9882e01`. `git status --short` solo muestra esta tarea.
2. `git checkout main`, `git merge --ff-only examen-v2` y `git checkout -b publicacion`. `python -m pytest`: 1.562 pasan.

## 2. El README y el análisis
1. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `CLAUDE.md` | `6ad8e4cfcea15a86d3729d2b08ca06b537fb54d8899cd31abf9ce9ecb41c7f0b` |
| `LICENSE` | `801cfda9dbbba5477ad1808839eb9bcc42f79b77c514517042612db1944e3ce7` |
| `README.md` | `6d7c966a9dcc3dfc2587c4798d4cefa5902eea4e69da2fb47996bc71d7045bab` |
| `docs/adr/0022-publicacion.md` | `cb0ec3569109e497e6f2b89da8073eb2acfe3178a8b4a2c0923c336fb0415bbe` |
| `docs/adr/README.md` | `c6219934d0f4d54a9bc572500b46fa8b860de154a776e619f7d49ef4c69e58ee` |
| `docs/exam-v2-analysis.md` | `6d798bf53e9699772186c38183277afe8982138576891875b47836bb1d072061` |
| `docs/exam-v2-causes.json` | `59539f98ce0713700e9a9d2c2042ba18923d4112dbb4df09e3a61bc205a604bf` |
| `docs/img/exam-v2.svg` | `69569316063fd27c0e923583bce5a97635127a6ab8914d1a1d862d19cbf6efb8` |
| `tests/test_local_model.py` | `c163e3739dd6f758bffbf18d6fb150056467c42180fb4b84358bdc5ab3e18e46` |
| `tests/test_readme.py` | `ed3dceb49f6adc0847477f9086f4a0add3e59db7a36e63064cf4d2ab1ce76351` |

2. `python -m pytest`: 1.567 pasan, con las 5 nuevas de `tests/test_readme.py`. En este PC no se salta ninguna nueva.
3. Comprueba que las pruebas nuevas notan un cambio. En una copia dentro de `build/`, cambia de a uno y mira que falle: el 278 de la tabla del README, el valor p, el 141 de la gráfica, un `12` de
   la tabla de causas y una causa del JSON.

## 3. Revisar como quien llega
Un subagente que no haya visto el proyecto lee `README.md` y `docs/exam-v2-analysis.md` y contesta, con archivo y línea:
1. Qué afirmación no se puede comprobar en el repositorio, o dice más de lo que muestran los datos.
2. Qué enlace o ruta no existe.
3. Qué frase no se entiende sin haber visto el proyecto.
4. Si los comandos corren tal como están escritos. Corre `grade.py compare`, `store.py`, `lexical_v2.py` y `grade.py score` del README, con la salida en `build/lectura32/`. No descargues datos ni corras
   el agente.

Corrige solo lo que sea un error de hecho, un enlace roto o un comando que no corre, y anótalo. Lo demás, estilo y sugerencias, va en el log para que lo decida SOKA: el README habla en su nombre.

## 4. Cierre
1. `git add` de los archivos de la tabla y esta tarea, y `revision.py` con esa lista: `ACEPTADO`. Mensaje: `README, exam analysis and licence (ADR 0022)`.
2. `python scripts/data.py verify`, las huellas de `benchmark/v1/` y `benchmark/v2/`, y sin cambios en `scripts/`, `prompts/`, `benchmark/`, `config/` ni `results/` desde `93f3d2c`.
3. `git checkout main`, `git merge --ff-only publicacion`, `historial.py`, `privado.py` y `git push origin main`. Compara con `git ls-remote origin`.
4. Log `logs/AAAA-MM-DD-HHMM-32-readme-y-analisis.md`, con lo de siempre. Arriba:
   - Lo que dijo el lector, punto por punto, y qué cambiaste.
   - Las pruebas nuevas y qué cambios notaron.
   - Si `main` quedó en GitHub.

   Después, detente.

## Diff
````diff
diff --git a/CLAUDE.md b/CLAUDE.md
index 5ae71b5..d00b1bf 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -84,11 +84,11 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - [x] 1. Banco de pruebas pre-registrado (preguntas, respuestas exactas, criterio de acierto). `v1` cerrado el
       2026-12-24 y `v2` el 2026-12-28.
 - [x] 2. Línea base sin IA. Cerrada el 2026-12-28 con `lexical_v2`.
-- [ ] 3. Agente con registro de cada ejecución.
+- [x] 3. Agente con registro de cada ejecución. Cerrada el 2026-12-29, congelado con `Qwen4-35B-A3B`.
 - [x] 4. Evaluación del agente contra la línea base. Cerrada el 2026-12-31 con el examen de `v2`.
 - [ ] 5. Publicación (README, resultados, demo).
 
-## Estado (2026-12-30)
+## Estado (2026-12-31)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
 - `main` tiene todo lo aprobado. Hay una copia en un repositorio **privado** de GitHub, `soka-js/ops-agent-bench` (ADR 0017, A9): al cerrar una
@@ -125,5 +125,5 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-El examen de `v2`, una sola vez ([ADR 0021](docs/adr/0021-plan-del-examen.md)), en la rama `examen-v2` (tarea 31): el agente contra `lexical_v2`, con las 300. Hasta calificarlo nadie
-lo lee. Después viene el análisis de los fallos y la publicación. El agente, `lexical_v2` y el calificador no cambian por lo que salga.
+La publicación ([ADR 0022](docs/adr/0022-publicacion.md)). La tarea 32 trae el README, el análisis de los fallos y la licencia. Después viene la demo, y al final hacer público el
+repositorio, que necesita el sí de SOKA. El agente, `lexical_v2`, el calificador y el banco no cambian.
diff --git a/LICENSE b/LICENSE
new file mode 100644
index 0000000..ae0e606
--- /dev/null
+++ b/LICENSE
@@ -0,0 +1,21 @@
+MIT License
+
+Copyright (c) 2026 SOKA (soka-js)
+
+Permission is hereby granted, free of charge, to any person obtaining a copy
+of this software and associated documentation files (the "Software"), to deal
+in the Software without restriction, including without limitation the rights
+to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
+copies of the Software, and to permit persons to whom the Software is
+furnished to do so, subject to the following conditions:
+
+The above copyright notice and this permission notice shall be included in all
+copies or substantial portions of the Software.
+
+THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
+IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
+FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
+AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
+LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
+OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
+SOFTWARE.
diff --git a/README.md b/README.md
index 86932fd..45eb1d7 100644
--- a/README.md
+++ b/README.md
@@ -1,33 +1,114 @@
 # ops-agent-bench
 
-An operations-automation engine built on AI agents, measured against its own
-evaluation benchmark. First use case: analysing financial statements from Brazil
-(CVM) and the United States (SEC), graded against exact, non-AI calculations.
+**An AI agent that answers questions about company filings, and the exam that shows whether it can be trusted with them.**
 
-**Status:** in progress. Data download and verification only; no results yet.
+The agent reads annual financial statements from Brazil (CVM) and the United States (SEC) and answers questions written in plain English. Before building it, I built the exam: questions, exact answers worked out without AI, and the rule for winning. Then the agent and the best program I could get without AI took it once each.
 
-## Data
+## Result
 
-Requires Python 3.11+. `scripts/data.py` uses only the standard library; building the
-benchmark also needs DuckDB (`pip install duckdb==2.0.1`).
+![Right answers out of 300: agent 278, tuned rules 238, rules without the glossary 141, first version of the rules 70](docs/img/exam-v2.svg)
+
+<!-- results -->
+| 300 exam questions | AI agent | Tuned rules, no AI |
+|---|---|---|
+| **Right** | **278 (92.7%)** | 238 (79.3%) |
+| 95% interval (Wilson) | 89.1% to 95.1% | 74.4% to 83.5% |
+| Right on the 230 that have an answer | 219 | 168 |
+| Right on the 70 that have none | 59 | 70 |
+| Right when the figure is described in everyday words (100) | 92 | 61 |
+| Only this one got it right | 60 | 20 |
+<!-- /results -->
+
+The agent wins: exact two-sided McNemar test, p = 0.0000086. The rule was p < 0.05, written down and pushed before the first answer.
+
+It runs on an open model, [Qwen4-35B-A3B](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) squeezed to 2 bits, on a gaming PC with an 8 GB graphics card. The exam took seven hours and no API fees.
+
+**Where it loses.** When a question has no answer in the data, the rules always say so. The agent missed 11 of those 70. In ten it kept doubting itself until it ran out of room and handed in nothing. In one it made an answer up. All 22 of its failures are in [the analysis](docs/exam-v2-analysis.md).
+
+Check the headline yourself, with Python and nothing else installed:
 
 ```
-python scripts/data.py plan                 # ask the servers, write nothing
-python scripts/data.py download --confirm   # download, verify, freeze
-python scripts/data.py verify               # re-check what is on disk
+python scripts/grade.py compare results/examen_v2/agente results/examen_v2/lexical_v2
 ```
 
-The SEC asks automated clients to identify themselves: set the `SEC_CONTACT`
-environment variable to your email first.
+## How it works
 
-| Source | Dataset |
-|---|---|
-| CVM (Brazil) | [DFP annual statements](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp), ODbL |
-| SEC (USA) | [Financial Statement Data Sets](https://www.sec.gov/dera/data/financial-statement-data-sets) |
+```mermaid
+flowchart LR
+  Q[Question] --> A[Agent]
+  A <--> T["Four tools:<br/>find a company, search accounts,<br/>read values, calculate"]
+  T <--> D[("Filings,<br/>frozen by SHA-256")]
+  A --> R[Answer with its evidence]
+  R --> G[Grader]
+  E["Exact answers,<br/>worked out twice without AI"] --> G
+```
+
+- **The agent** is a short loop of its own, with no framework. It has 12 steps per question. Every thought, tool call, result, token count and time is logged.
+- **The tools** only read. The agent cannot see the answers, and the calculator does the arithmetic.
+- **The rules** (`lexical_v2`) use the same four tools and no AI. They match the question against a vocabulary tuned for this job.
+- **The grader** is strict. A figure must match exactly, or within 0.0001 for a ratio. Extra text around the answer counts as a failure.
 
-## Tests
+## Why the numbers can be trusted
+
+- **The answers came first.** One program in Python and one in SQL worked out every answer separately and had to agree. Questions and answers were then frozen by SHA-256.
+- **The plan came before the run.** [What would count as winning](docs/adr/0021-plan-del-examen.md) was on GitHub at 07:46 UTC on 31 December 2026. The agent gave its first reply at 08:06.
+- **One attempt.** Nobody read the exam until it was graded, and no system took it twice.
+- **Same preparation.** Both systems were tuned on the same 40 practice questions, twice at most, and then frozen. Twenty more were kept aside and used once.
+- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in the code and checks that some test fails.
+
+## What it does not show
+
+- It is one model and one run. Even at temperature 0 the agent does not always give the same answer twice.
+- Gemini wrote the questions and, in a separate conversation, the rules too. That should favour the rules.
+- It covers thirteen figures from annual filings, for two fiscal years and two countries.
+- The exam is now public, so it cannot measure a version tuned after seeing it. That needs new questions.
+
+## Run it
+
+Requires Python 3.11 or later.
 
 ```
-pip install pytest
+pip install duckdb==2.0.1 pytest
+python scripts/data.py download --confirm        # set SEC_CONTACT to your email first: the SEC asks for it
+python scripts/store.py --out build/store.duckdb
 python -m pytest
 ```
+
+CVM republishes its files every week. A fresh download will not match the frozen SHA-256, and the script stops instead of using it.
+
+The rules, on the 60 practice questions:
+
+```
+python scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/rules.jsonl
+python scripts/grade.py score --benchmark v2 --split dev --responses build/rules.jsonl --out build/graded/rules --name rules
+```
+
+The agent, with any server on your own machine that speaks the OpenAI chat format:
+
+```
+python scripts/agent.py run --benchmark v2 --split dev --store build/store.duckdb --name my-run \
+  --model local:MODEL_ID --base-url http://127.0.0.1:PORT/v1 --weights FILE [FILE ...] --server "NAME VERSION"
+```
+
+## What is where
+
+| Folder | What it holds |
+|---|---|
+| `benchmark/` | The exams, `v1` and `v2`, with their answers and hashes |
+| `results/` | What each system answered in the exam, and its grades |
+| `scripts/` | Data, store, tools, agent, rules and grader |
+| `prompts/` | Exactly what the agent is told |
+| `docs/adr/` | Every design decision, with the options that were rejected (in Spanish) |
+| `docs/tareas/` | The work orders given to the coding agents (in Spanish) |
+
+## How it was built
+
+I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code and Gemini, through Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.
+
+## Data and licences
+
+- **Code:** [MIT](LICENSE).
+- **CVM (Brazil):** [annual statements, DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp), under the Open Database License. The figures in `benchmark/` that come from it keep that licence.
+- **SEC (United States):** [Financial Statement Data Sets](https://www.sec.gov/dera/data/financial-statement-data-sets).
+
+This is a research project, not investment advice.
diff --git a/docs/adr/0022-publicacion.md b/docs/adr/0022-publicacion.md
new file mode 100644
index 0000000..1f0fc55
--- /dev/null
+++ b/docs/adr/0022-publicacion.md
@@ -0,0 +1,27 @@
+# ADR 0022 (D22)
+
+## Contexto
+El examen de `v2` se corrió y se calificó ([ADR 0021](0021-plan-del-examen.md)). Falta la meta 5: README, resultados y demo, para el 24 de enero de 2027. Quien lo va a leer
+contrata afuera y tiene poco tiempo.
+
+## Decisión
+- **W1. En inglés lo que lee quien llega:** el README, el análisis del examen y la demo. Los ADR y las tareas siguen en español (ADR 0005).
+- **W2. Los números salen de `results/`.** `tests/test_readme.py` vuelve a calcular la tabla del README, el valor p, la gráfica y los conteos del análisis, y falla si no coinciden.
+- **W3. Los fallos se cuentan todos.** `docs/exam-v2-causes.json` le pone una causa a cada uno de los 22 fallos del agente. Las causas las puso Claude leyendo las conversaciones: es un juicio, no una
+  medición, y por eso la lista está a la vista.
+- **W4. La demo es una página fija** que reproduce las 300 conversaciones del examen, con aciertos y fallos. No llama a ningún modelo ni cuesta nada. Va en otra tarea, cuando SOKA la vea.
+- **W5. Licencias.** El código, MIT. Las cifras que salen de la CVM siguen con la suya, ODbL.
+- **W6. Se dice cómo se hizo:** qué hicieron las IA y qué decidió SOKA.
+- **W7. Antes de hacerlo público,** otra revisión del historial, los ZIP congelados en la primera versión publicada (ADR 0001) y el sí de SOKA. Publicar no se puede deshacer.
+
+## Alternativa
+- **W1.** Todo en inglés: habría que traducir 22 ADR y 32 tareas, y cambiaría lo que se decidió en su momento.
+- **W2.** Escribir los números a mano y revisarlos. Un número viejo en el README no lo nota nadie.
+- **W4.** Un video corto, o el agente corriendo en vivo. En vivo cuesta dinero o necesita el PC de SOKA prendido.
+
+## Consecuencias
+- El examen queda usado y a la vista. Medir una versión nueva necesita preguntas nuevas.
+- El README dice "MIT" y "ODbL" según las fuentes. Nadie con formación legal lo revisó.
+
+## Estado
+aprobada 2026-12-31. SOKA eligió el README en inglés y la demo como página. El resto lo aprueba al pedir la tarea 32.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index a645199..118c566 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -26,3 +26,4 @@ que él responda.
 | [D19](0019-formato-y-huellas.md) | Un aviso si la respuesta no cumple el formato, y la huella de todos los archivos del modelo | aprobada 2026-12-29 |
 | [D20](0020-congelar-el-agente.md) | El segundo ajuste, el agente congelado y las 20 reservadas, una sola vez | aprobada 2026-12-29 |
 | [D21](0021-plan-del-examen.md) | El plan del examen de `v2`, escrito antes de correrlo | aprobada 2026-12-30 |
+| [D22](0022-publicacion.md) | Publicación: README en inglés, números atados a los resultados y demo como página fija | aprobada 2026-12-31 |
diff --git a/docs/exam-v2-analysis.md b/docs/exam-v2-analysis.md
new file mode 100644
index 0000000..500908d
--- /dev/null
+++ b/docs/exam-v2-analysis.md
@@ -0,0 +1,69 @@
+# What the exam showed
+
+The `v2` exam was taken once by each system on 31 December 2026 and graded together at the end ([plan and result, in Spanish](adr/0021-plan-del-examen.md)). This page explains the failures. Nothing in the agent, the rules or the grader changed because of it.
+
+| | Agent | Tuned rules |
+|---|---|---|
+| Right out of 300 | 278 | 238 |
+| Right only in this one | 60 | 20 |
+
+Both got 218 right, and 2 beat them both.
+
+## Everyday words are where the rules break
+
+The same figure can be asked for in three ways. There are 100 questions of each.
+
+| How the figure is named | Example | Agent | Rules |
+|---|---|---|---|
+| Usual name | total assets | 94 | 91 |
+| Another accepted name | balance sheet total | 92 | 86 |
+| Described | everything it owns | 92 | 61 |
+
+Of the 62 questions the rules missed, they gave up on 47 and got 15 wrong. Giving up is what they were built to do when a question does not match their vocabulary.
+
+## The 22 the agent missed
+
+I read all 22 conversations and gave each one a cause. The list is in [exam-v2-causes.json](exam-v2-causes.json).
+
+| Cause | Questions | What happened |
+|---|---|---|
+| It kept doubting a finished answer | 12 | It ran out of room or steps and handed in nothing |
+| It read a sub-total | 3 | It took a line inside revenue or operating cash flow instead of the total |
+| It compared the wrong year | 3 | Asked how a 2024 figure was corrected, it subtracted 2024 from 2025 |
+| It gave the number, not the company | 1 | Asked for the highest of five companies, it named the amount |
+| It misread a large number | 1 | It read Petrobras's 1.2 trillion reais as 1.2 billion |
+| It misread the question | 1 | It took "balance sheet total check" as a request to test whether the sheet balances |
+| It made up an answer | 1 | The filing has no current ratio, so it built one from other figures |
+
+### It does not know when to stop
+
+Twelve of the 22 are the same failure. In eight, the model spent its 8,192 tokens in a single thought. In four, it used all 12 steps. Ten of the twelve had no answer in the data. It usually saw that early, wrote "no answer", and then wrote "but wait" until it ran out.
+
+This is also why the agent loses to the rules on questions with no answer, 59 against 70 out of 70. Eleven of those were missed: ten this way and one made up.
+
+### It sometimes suspected a test
+
+In 24 of the 300 conversations the model wrote that the question might be a trap, or was testing something. I found them with a word search, so the count is approximate. Of those 24, 22 had no answer.
+
+The suspicion did not help. On questions with no answer it got 14 of 22 right when it suspected a test, and 45 of 48 when it did not. That fits the failure above: the suspicion is one more reason to keep doubting.
+
+### Two of the questions are open to argument
+
+"Highest 2025 cash flow from operations among…" can fairly be read as asking for the amount. "Balance sheet total check" is odd English. Both count as failures, because the rules were fixed first.
+
+## The format reminder earned its place
+
+If an answer is not in the required format, the program says so once, without saying whether it is right. That happened in 10 questions, and all 10 ended up right. If they had all failed, the agent would still have led 268 to 238 (McNemar p = 0.0016).
+
+## Twenty questions were too few
+
+On the 20 questions kept aside, the rules got 19. On the exam they got 79.3%. A system that is right 79.3% of the time gets 19 or more out of 20 about 6% of the time, so it can be luck. The exam was also written in other sessions, so its wording may be less familiar. Either way, the lesson is the same: a small check says that something is not broken, not how good it is.
+
+## What I would try next
+
+None of this was tested, and each idea needs new questions to measure it.
+
+1. Stop the model when it has already reached an answer: a smaller limit per thought, or a prompt to answer with what it has.
+2. Return totals before their sub-accounts when the agent searches.
+3. Show amounts in full units instead of thousands, so that a scale cannot be misread.
+4. Ask people to write the questions.
diff --git a/docs/exam-v2-causes.json b/docs/exam-v2-causes.json
new file mode 100644
index 0000000..422e9bc
--- /dev/null
+++ b/docs/exam-v2-causes.json
@@ -0,0 +1,24 @@
+{
+  "v2-exam-008": "kept_doubting",
+  "v2-exam-014": "kept_doubting",
+  "v2-exam-033": "kept_doubting",
+  "v2-exam-034": "sub_total",
+  "v2-exam-057": "kept_doubting",
+  "v2-exam-058": "kept_doubting",
+  "v2-exam-079": "sub_total",
+  "v2-exam-098": "number_not_company",
+  "v2-exam-101": "kept_doubting",
+  "v2-exam-109": "sub_total",
+  "v2-exam-148": "kept_doubting",
+  "v2-exam-159": "kept_doubting",
+  "v2-exam-164": "misread_scale",
+  "v2-exam-166": "kept_doubting",
+  "v2-exam-180": "wrong_year",
+  "v2-exam-187": "kept_doubting",
+  "v2-exam-190": "wrong_year",
+  "v2-exam-197": "misread_question",
+  "v2-exam-257": "made_up",
+  "v2-exam-284": "kept_doubting",
+  "v2-exam-289": "kept_doubting",
+  "v2-exam-292": "wrong_year"
+}
diff --git a/docs/img/exam-v2.svg b/docs/img/exam-v2.svg
new file mode 100644
index 0000000..e1961ea
--- /dev/null
+++ b/docs/img/exam-v2.svg
@@ -0,0 +1,16 @@
+<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 250" width="760" height="250" role="img" aria-label="Right answers out of 300: AI agent 278, Tuned rules 238, Tuned rules, no glossary 141, First version of the rules 70" font-family="Archivo, Helvetica Neue, Arial, sans-serif">
+<rect width="760" height="250" fill="#ffffff"/>
+<text x="24" y="36" font-size="17" font-weight="700" fill="#26232a">Right answers out of 300</text>
+<text x="200" y="77" font-size="14" text-anchor="end" fill="#26232a">AI agent</text>
+<path d="M214 60H651.1a4 4 0 0 1 4 4v16a4 4 0 0 1 -4 4H214z" fill="#c81e5b"/>
+<text x="665.1" y="78" font-size="16" font-weight="700" fill="#26232a">278</text>
+<text x="200" y="121" font-size="14" text-anchor="end" fill="#26232a">Tuned rules</text>
+<path d="M214 104H587.6a4 4 0 0 1 4 4v16a4 4 0 0 1 -4 4H214z" fill="#b9aeb5"/>
+<text x="601.6" y="122" font-size="16" font-weight="700" fill="#26232a">238</text>
+<text x="200" y="165" font-size="14" text-anchor="end" fill="#26232a">Tuned rules, no glossary</text>
+<path d="M214 148H433.7a4 4 0 0 1 4 4v16a4 4 0 0 1 -4 4H214z" fill="#b9aeb5"/>
+<text x="447.7" y="166" font-size="16" font-weight="700" fill="#26232a">141</text>
+<text x="200" y="209" font-size="14" text-anchor="end" fill="#26232a">First version of the rules</text>
+<path d="M214 192H321.1a4 4 0 0 1 4 4v16a4 4 0 0 1 -4 4H214z" fill="#b9aeb5"/>
+<text x="335.1" y="210" font-size="16" font-weight="700" fill="#26232a">70</text>
+<path d="M214 52V228" stroke="#26232a" stroke-width="1"/></svg>
diff --git a/tests/test_local_model.py b/tests/test_local_model.py
index 1021a42..81b5747 100644
--- a/tests/test_local_model.py
+++ b/tests/test_local_model.py
@@ -2938,6 +2938,10 @@ class TestE9LocalModel:
         ws = _setup_workspace(tmp_path, questions=[{"id": "q1", "question": "Q1"}], real_store=True)
         weights = _make_weights(tmp_path)
         deep_obj = '{"a":' * 9600 + "1" + "}" * 9600
+        try:
+            json.loads(deep_obj)
+        except RecursionError:
+            pytest.skip("this Python cannot read 9,600 nested levels")
         body1 = (
             '{"choices":[{"message":{"role":"assistant","content":"","tool_calls":['
             '{"id":"tc_deep","type":"function","function":{"name":"calculate","arguments":'
diff --git a/tests/test_readme.py b/tests/test_readme.py
new file mode 100644
index 0000000..23f6453
--- /dev/null
+++ b/tests/test_readme.py
@@ -0,0 +1,86 @@
+"""Every figure of the README and of the exam analysis comes from results/ (ADR 0022, W2)."""
+import json
+import re
+import sys
+from collections import Counter
+from pathlib import Path
+
+ROOT = Path(__file__).resolve().parents[1]
+sys.path.insert(0, str(ROOT / "scripts"))
+
+import grade  # noqa: E402
+
+SYSTEMS = ("agente", "lexical_v2")
+
+
+def _rows(path: str) -> list[dict]:
+    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]
+
+
+def _summary(name: str) -> dict:
+    return json.loads((ROOT / f"results/examen_v2/{name}/summary.json").read_text(encoding="utf-8"))
+
+
+def _hits(name: str) -> set[str]:
+    return {r["id"] for r in _rows(f"results/examen_v2/{name}/graded.jsonl") if r["outcome"] == "correct"}
+
+
+ANSWERS = {r["id"]: r for r in _rows("benchmark/v2/exam/answers.jsonl")}
+UNANSWERABLE = {i for i, r in ANSWERS.items() if r["status"] == "no_answer"}
+README = (ROOT / "README.md").read_text(encoding="utf-8")
+ANALYSIS = (ROOT / "docs/exam-v2-analysis.md").read_text(encoding="utf-8")
+
+
+def _expected_table() -> str:
+    sums, hits = [_summary(s) for s in SYSTEMS], [_hits(s) for s in SYSTEMS]
+    head = [f"{s['hits']} ({s['accuracy']:.1%})" for s in sums]
+    cells = [
+        ("**Right**", f"**{head[0]}**", head[1]),
+        ("95% interval (Wilson)", *(f"{s['ci95'][0]:.1%} to {s['ci95'][1]:.1%}" for s in sums)),
+        (f"Right on the {len(ANSWERS) - len(UNANSWERABLE)} that have an answer", *(len(h - UNANSWERABLE) for h in hits)),
+        (f"Right on the {len(UNANSWERABLE)} that have none", *(len(h & UNANSWERABLE) for h in hits)),
+        (
+            f"Right when the figure is described in everyday words ({sums[0]['by_words']['described']['total']})",
+            *(s["by_words"]["described"]["hits"] for s in sums),
+        ),
+        ("Only this one got it right", len(hits[0] - hits[1]), len(hits[1] - hits[0])),
+    ]
+    lines = [f"| {len(ANSWERS)} exam questions | AI agent | Tuned rules, no AI |", "|---|---|---|"]
+    return "\n".join(lines + [f"| {a} | {b} | {c} |" for a, b, c in cells])
+
+
+def test_the_readme_table_matches_the_results() -> None:
+    match = re.search(r"<!-- results -->\n(.*?)\n<!-- /results -->", README, re.S)
+    assert match is not None
+    assert match.group(1) == _expected_table()
+
+
+def test_the_p_value_matches_the_results() -> None:
+    agent, rules = (_hits(s) for s in SYSTEMS)
+    p = grade.mcnemar_p(len(agent - rules), len(rules - agent))
+    assert f"p = {p:.7f}." in README
+
+
+def test_the_chart_matches_the_results() -> None:
+    names = ("agente", "lexical_v2", "lexical_v2_sin_glosario", "lexical")
+    chart = (ROOT / "docs/img/exam-v2.svg").read_text(encoding="utf-8")
+    shown = re.findall(r'font-weight="700" fill="#26232a">(\d+)</text>', chart)
+    assert shown == [str(_summary(n)["hits"]) for n in names]
+    assert [int(n) for n in re.findall(r"\d+", README.split("![")[1].split("]")[0])] == [300, *map(int, shown)]
+
+
+def test_every_failure_of_the_agent_has_one_cause() -> None:
+    causes = json.loads((ROOT / "docs/exam-v2-causes.json").read_text(encoding="utf-8"))
+    assert set(causes) == set(ANSWERS) - _hits("agente")
+    table = ANALYSIS.split("| Cause | Questions |")[1].split("\n\n")[0]
+    counts = [int(n) for n in re.findall(r"^\| [^|]+ \| (\d+) \|", table, re.M)]
+    assert sorted(counts) == sorted(Counter(causes.values()).values())
+
+
+def test_the_analysis_tables_match_the_results() -> None:
+    agent, rules = (_summary(s) for s in SYSTEMS)
+    assert f"| Right out of 300 | {agent['hits']} | {rules['hits']} |" in ANALYSIS
+    for words, label in (("usual", "Usual name"), ("other_name", "Another accepted name"), ("described", "Described")):
+        row = next(line for line in ANALYSIS.splitlines() if line.startswith(f"| {label} |"))
+        assert row.endswith(f"| {agent['by_words'][words]['hits']} | {rules['by_words'][words]['hits']} |")
+    assert f"they gave up on {rules['outcomes']['gave_up']} and got {rules['outcomes']['wrong']} wrong" in ANALYSIS
````
