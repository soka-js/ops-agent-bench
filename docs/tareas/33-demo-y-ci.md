# Tarea 33: la demo, las pruebas automáticas y las correcciones del lector

Preparada por Claude desde el chat el 2026-12-31, después de comprobar la tarea 32.

**Qué decidió SOKA el 2026-12-31 en el chat:** sumarle a la demo una entrada guiada y poner pruebas automáticas en GitHub. El lector de la tarea 32 encontró puntos que corregir en el README y el
análisis: aquí están resueltos los de la primera tabla de ese log y casi todas las sugerencias.

**Qué aprueba al pedirte esta tarea:**
1. El ADR 0023 y todo lo que está en el diff: la página, el programa que arma sus datos, sus pruebas, el flujo de GitHub Actions y los cambios al README y al análisis (X8).
2. Guardar en git el registro completo del examen, comprimido, y los datos de la demo (unos 6 MB en total).
3. Unir a `main` y subir `main` al repositorio privado. Con la subida, GitHub corre las pruebas: gasta minutos incluidos en el plan gratis, no dinero.
4. Borrar `build/clon32/`, `build/cambios32/`, `build/lectura32/`, `build/chat33.tgz` y `build/chat33.html`. Son temporales de la tarea 32 y de la preparación de esta. Nada más de `build/`.

**No aprueba:** hacer público el repositorio, activar GitHub Pages, cambiar el agente, `prompts/`, `lexical_v2`, el calificador, `benchmark/` o los resultados que ya están en `results/`, instalar programas,
gastar dinero, `--force`, ni borrar otra cosa de `build/`.

**El reloj:** 2 horas. No hay ronda con Antigravity: todo está escrito y ensayado. SOKA no está: no esperes revisión entre pasos.

## 1. Aplicar
1. Estás en `main`, en `b2cdc56`, igual que en GitHub. `git status --short` solo muestra esta tarea. `git checkout -b demo`.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Después |
|---|---|
| `.github/workflows/tests.yml` | `d1904c57718722d750e70b012b1ad91bf26124f26cd84473ceb59fedde9ddba8` |
| `CLAUDE.md` | `f28dd2d55cd41fb2dd9d05e117baacabff49a5b0674170710babdb7ecbbb0afe` |
| `README.md` | `f48a80e15ebe400b7087d92c0b72334b15e580470d03f628a288de2d601656ce` |
| `docs/.nojekyll` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `docs/adr/0023-demo-y-pruebas-automaticas.md` | `ffcc2018e1677e427c8ff0a5e3576797b4f06b067b63dad7d41b2824a9d940f2` |
| `docs/adr/README.md` | `4560a2432ab2decc6bf050b9fdf9bfa3b01abd3d60fbc29104a08160043cbd26` |
| `docs/demo/index.html` | `530c7ff9e2b795a3ae83cddaec276d529485c6046a092bc8fc4d4c8eb66c71b1` |
| `docs/exam-v2-analysis.md` | `adac2f51fe6c0ddbac8dbb27806c42a5e5de3d820cb6fce3fa7fa31aa56bbb62` |
| `docs/exam-v2-causes.json` | `5afb48a6e734c90af5deda187e95f9e738c16eb651e4e67867ad14c6c2b1c734` |
| `scripts/export_demo.py` | `dcabc427b8cb494f18cbbcb20497cf8b155abbd35f7c0c963929202c0628ce78` |
| `tests/mutants_accepted.toml` | `0660c3ccceb45946577a8e84d69d37553a3807e82cecf574794ee87028438fa8` |
| `tests/test_demo.py` | `b62ce8c9af0f97ee2597fd92416e80681e1cd786a07f861dc222eef817387169` |
| `tests/test_export_demo.py` | `dcd578a400ec933e59cd44dc859c0685dd2b14aac5576614a129847aa0e85192` |
| `tests/test_readme.py` | `adc4ded448da699a68c71143135f784840ad2a61cc7bdff9d0cfd8399ce1169a` |

3. Comprime el registro del examen. Corre esto desde la raíz con `python`:

```python
import gzip, hashlib
from pathlib import Path
raw = Path("runs/examen-v2/events.jsonl").read_bytes()
folder = Path("results/examen_v2/agente")
assert hashlib.sha256(raw).hexdigest() == (folder / "events.sha256").read_text(encoding="utf-8").split()[0]
(folder / "events.jsonl.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
```

   El archivo pesa menos de 1 MB. Su huella puede ser distinta en cada PC; la del contenido no.
4. `python scripts/export_demo.py --out docs/demo/data`: 300 preguntas y 31 archivos. El SHA-256 de los 31 pegados en orden de nombre es
   `69b941a22fc1853844f1e7e41a87c68daabe0c34461a8770bfd2a6d06893007c`:

```python
import hashlib
from pathlib import Path
print(hashlib.sha256(b"".join(p.read_bytes() for p in sorted(Path("docs/demo/data").iterdir()))).hexdigest())
```

## 2. Comprobar
1. `python -m pytest`: 1.584 pasan, 17 de ellas nuevas.
2. `python scripts/mutate.py scripts/export_demo.py --tests tests/test_export_demo.py`: 227 cambios, 222 notados, 5 aceptados y 0 pendientes.
3. En una copia dentro de `build/`, cambia de a uno y mira que `tests/test_demo.py` falle: el 278 de la página, el 218 de la página y un número de `docs/demo/data/t05.json`. Mira también
   que `tests/test_readme.py` note dos conteos intercambiados en la tabla de causas del análisis: antes no lo notaba.
4. Un subagente que no haya visto el proyecto lee `scripts/export_demo.py`, `tests/test_demo.py` y `.github/workflows/tests.yml`, y contesta con archivo y línea: si algo falla en silencio, si alguna prueba
   pasa sin comprobar nada y si el flujo pide más permisos de los que necesita. Corrige solo errores de verdad, con su prueba, y anótalo. Lo demás va en el log.
5. Otro subagente, también nuevo, lee el README y `docs/exam-v2-analysis.md` ya corregidos y dice si queda alguna afirmación que los datos no sostengan. Corrige solo errores de hecho.

## 3. Cierre
1. `git add` de los archivos de la tabla, `results/examen_v2/agente/events.jsonl.gz`, `docs/demo/data/` y esta tarea, y `revision.py` con esa lista: `ACEPTADO`. El registro comprimido no se puede leer
   así: revísalo descomprimido con las mismas reglas. Mensaje: `Demo page, full exam log and CI (ADR 0023)`.
2. `python scripts/data.py verify`, las huellas de `benchmark/v1/` y `benchmark/v2/`, y sin cambios en `prompts/`, `benchmark/`, `config/`, los programas que ya existían ni los resultados que ya existían.
3. `git checkout main`, `git merge --ff-only demo`, `historial.py`, `privado.py` y `git push origin main`. Compara con `git ls-remote origin`. Si GitHub rechaza la subida porque la llave no tiene permiso para
   `workflows`, no cambies la llave ni busques otra vía: anótalo y detente.
4. Si `gh` está instalado y con sesión, `gh run list --limit 3` y espera a que termine. Si no, no lo instales: Claude lo mira desde el chat. Si las pruebas fallan en GitHub, anota el error y detente.
5. Borra las tres carpetas y los dos archivos del punto 4 de lo aprobado.
6. Log `logs/AAAA-MM-DD-HHMM-33-demo-y-ci.md`, con lo de siempre. Arriba: si los hashes coincidieron, qué dijo el lector y qué cambiaste, y cómo salieron las pruebas en GitHub.

   Después, detente.

## Diff
````diff
diff --git a/.github/workflows/tests.yml b/.github/workflows/tests.yml
new file mode 100644
index 0000000..ffb8dc7
--- /dev/null
+++ b/.github/workflows/tests.yml
@@ -0,0 +1,26 @@
+name: tests
+
+on:
+  push:
+  pull_request:
+
+permissions:
+  contents: read
+
+jobs:
+  pytest:
+    runs-on: ubuntu-latest
+    timeout-minutes: 10
+    strategy:
+      fail-fast: false
+      matrix:
+        python: ["3.11", "3.14"]
+    steps:
+      - uses: actions/checkout@v7
+        with:
+          persist-credentials: false
+      - uses: actions/setup-python@v7
+        with:
+          python-version: ${{ matrix.python }}
+      - run: pip install duckdb==2.0.1 pytest
+      - run: python -m pytest
diff --git a/CLAUDE.md b/CLAUDE.md
index d00b1bf..41e5f3b 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -125,5 +125,5 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-La publicación ([ADR 0022](docs/adr/0022-publicacion.md)). La tarea 32 trae el README, el análisis de los fallos y la licencia. Después viene la demo, y al final hacer público el
-repositorio, que necesita el sí de SOKA. El agente, `lexical_v2`, el calificador y el banco no cambian.
+La publicación ([ADR 0022](docs/adr/0022-publicacion.md)). Ya están el README, el análisis de los fallos, la licencia, la demo en `docs/demo/` y las pruebas automáticas
+([ADR 0023](docs/adr/0023-demo-y-pruebas-automaticas.md)). Falta la última revisión del historial y hacer público el repositorio, que necesita el sí de SOKA. El agente, `lexical_v2`, el calificador y el banco no cambian.
diff --git a/README.md b/README.md
index 3488669..7dd4d29 100644
--- a/README.md
+++ b/README.md
@@ -1,13 +1,28 @@
 # ops-agent-bench
 
+[![tests](https://github.com/soka-js/ops-agent-bench/actions/workflows/tests.yml/badge.svg)](https://github.com/soka-js/ops-agent-bench/actions/workflows/tests.yml)
+
 **An AI agent that answers questions about company filings, and the exam that shows whether it can be trusted with them.**
 
-The agent reads annual financial statements from Brazil (CVM) and the United States (SEC) and answers questions written in plain English. Before building it, I built the exam: questions, exact answers worked out without AI, and the rule for winning. Then the agent and the best program I could get without AI took it once each.
+The agent reads annual financial statements from Brazil (CVM) and the United States (SEC) and answers questions written in plain English. Before building it, I built the exam: questions, exact answers worked out without AI, and the rule for winning. Then the agent and a tuned program with no AI took it once each.
+
+**[Replay all 300 questions](https://soka-js.github.io/ops-agent-bench/demo/)** and see every step the agent took, mistakes included.
+
+<!-- examples -->
+| Some of the questions | Right answer | Agent | Rules |
+|---|---|---|---|
+| What was 2025 net income for VITTIA S.A. (CNPJ 45.365.558/0001-09)? | R$66,151,000 | right | right |
+| Among GRAHAM HOLDINGS CO, GREEN DOT CORP, KFORCE INC, AMICUS THERAPEUTICS, INC., and ONFOLIO HOLDINGS, INC at year-end 2025, take the one with the highest total assets and give its current ratio. | 1.7508 | right | gave up |
+| Look up the 2025 total value of everything AXIA ENERGIA NORTE S.A. (CNPJ 00.357.038/0001-16) owns that is expected to turn into cash or be used up within twelve months. | R$11,787,730,000 | right | wrong |
+| Hi, quick voice note — can you pull the working capital ratio for BCO BTG PACTUAL S.A. (CNPJ 30.306.294/0001-45) at the end of 2025? | No answer: the bank does not report it | never answered | right |
+<!-- /examples -->
 
 ## Result
 
 ![Right answers out of 300: agent 278, tuned rules 238, rules without the glossary 141, first version of the rules 70](docs/img/exam-v2.svg)
 
+The 70 is what you get by always saying "no answer". The first version of the rules did exactly that: it only understood the wording of the first exam. The glossary matches English words with Portuguese account names.
+
 <!-- results -->
 | 300 exam questions | AI agent | Tuned rules, no AI |
 |---|---|---|
@@ -19,13 +34,15 @@ The agent reads annual financial statements from Brazil (CVM) and the United Sta
 | Only this one got it right | 60 | 20 |
 <!-- /results -->
 
-The agent wins: exact two-sided McNemar test, p = 0.0000086. The rule was p < 0.05, written down and pushed before the first answer.
+The agent wins. Only it got 60 questions right, and only the rules got 20: exact two-sided McNemar test, p = 0.0000086. The rule was p < 0.05, written down and pushed before the first answer.
+
+It runs on an open model, [Qwen4-35B-A3B](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) squeezed to 2 bits, on a gaming PC with an 8 GB graphics card and 48 GB of memory. The exam took seven hours and no API fees.
 
-It runs on an open model, [Qwen4-35B-A3B](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) squeezed to 2 bits, on a gaming PC with an 8 GB graphics card. The exam took seven hours and no API fees.
+**Where it loses.** When a question has no answer in the data, the rules always say so. The agent missed 11 of those 70. All 11 asked for a current ratio that the company does not report. In ten the agent went in circles until it ran out of room or steps, and handed in nothing. In one it made an answer up. All 22 of its failures are in [the analysis](docs/exam-v2-analysis.md).
 
-**Where it loses.** When a question has no answer in the data, the rules always say so. The agent missed 11 of those 70. In ten it kept doubting itself until it ran out of room and handed in nothing. In one it made an answer up. All 22 of its failures are in [the analysis](docs/exam-v2-analysis.md).
+**Where the two agree.** The agent and the rules gave the same answer to 218 questions, and all 218 were right. A team could let those through and send the other 82 to a person. This was noticed after the exam, so it needs new questions to confirm it.
 
-Check the headline yourself, with Python and nothing else installed:
+Check the headline yourself, with Python and nothing else installed. It prints p with four decimals:
 
 ```
 python scripts/grade.py compare results/examen_v2/agente results/examen_v2/lexical_v2
@@ -47,19 +64,21 @@ flowchart LR
 - **The tools** only read. The agent cannot see the answers, and the calculator does the arithmetic.
 - **The rules** (`lexical_v2`) use the same four tools and no AI. They match the question against a vocabulary tuned for this job.
 - **The grader** is strict. A figure must match exactly, or within 0.0001 for a ratio. Extra text around the answer counts as a failure.
+- **One reminder.** If the agent's answer is not in the required format, the program says so once, without saying whether it is right. That happened in 10 questions. Without them the agent would still lead, 268 to 238.
 
 ## Why the numbers can be trusted
 
 - **The answers came first.** One program in Python and one in SQL worked out every answer separately and had to agree. Questions and answers were then frozen by SHA-256.
-- **The plan came before the run.** [What would count as winning](docs/adr/0021-plan-del-examen.md) was on GitHub at 07:46 UTC on 31 December 2026. The agent gave its first reply at 08:06.
-- **One attempt.** Nobody read the exam until it was graded, and no system took it twice.
+- **The plan came before the run.** [What would count as winning](docs/adr/0021-plan-del-examen.md) was on GitHub at 07:46 UTC on 31 December 2026, in commit `b07ed3d`. The agent gave its first reply at 08:06.
+- **One attempt.** Two AI readers checked each question before the exam was frozen. After that nobody opened it until it was graded, and each system took it once. A server error stopped the agent on question 014. It started that question again and failed it.
 - **Same preparation.** Both systems were tuned on the same 40 practice questions, twice at most, and then frozen. Twenty more were kept aside and used once.
-- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in the code and checks that some test fails.
+- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in the code and checks that some test fails. The changes that no test notices are [listed with a reason](tests/mutants_accepted.toml).
 
 ## What it does not show
 
 - It is one model and one run. Even at temperature 0 the agent does not always give the same answer twice.
 - Gemini wrote the questions and, in a separate conversation, the rules too. That should favour the rules.
+- Other choices may favour the agent. An AI wrote the questions and an AI answers them. A third of them describe the figure in everyday words, which is harder for rules. The agent is told one habit of the exam: asked which of several companies is highest, answer with the company. The rules were tuned for two rounds and then left with [known gaps](docs/pendientes.md).
 - It covers thirteen figures from annual filings, for two fiscal years and two countries.
 - The exam is now public, so it cannot measure a version tuned after seeing it. That needs new questions.
 
@@ -69,14 +88,19 @@ Requires Python 3.11 or later.
 
 ```
 pip install duckdb==2.0.1 pytest
-python scripts/data.py download --confirm        # set SEC_CONTACT to your email first: the SEC asks for it
-python scripts/store.py --out build/store.duckdb
 python -m pytest
 ```
 
-CVM republishes its files every week. A fresh download will not match the frozen SHA-256, and the script stops instead of using it.
+The tests need no data. For everything else, get the three frozen files from [the first release](https://github.com/soka-js/ops-agent-bench/releases/tag/v1.0). The two `dfp_cia_aberta` files go in `data/raw/cvm/`, and `2026q1` goes in `data/raw/sec/`.
 
-The rules, on the 60 practice questions:
+```
+python scripts/data.py verify
+python scripts/store.py --out build/store.duckdb
+```
+
+CVM republishes its files every week, so a fresh download may not match the frozen SHA-256. If it does not, the scripts stop instead of using it.
+
+The rules, on the 60 practice questions (the 40 and the 20). Expect 59 right:
 
 ```
 python scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/rules.jsonl
@@ -86,24 +110,26 @@ python scripts/grade.py score --benchmark v2 --split dev --responses build/rules
 The agent, with any server on your own machine that speaks the OpenAI chat format:
 
 ```
-python scripts/agent.py run --benchmark v2 --split dev --store build/store.duckdb --name my-run \
-  --model local:MODEL_ID --base-url http://127.0.0.1:PORT/v1 --weights FILE [FILE ...] --server "NAME VERSION"
+python scripts/agent.py run --benchmark v2 --split dev --store build/store.duckdb --name my-run --model local:MODEL_ID --base-url http://127.0.0.1:PORT/v1 --weights FILE [FILE ...] --server "NAME VERSION"
 ```
 
+Its answers and its log go to `runs/my-run/`. To grade them, give its `responses.jsonl` to the same `score` command.
+
 ## What is where
 
 | Folder | What it holds |
 |---|---|
-| `benchmark/` | The exams, `v1` and `v2`, with their answers and hashes |
-| `results/` | What each system answered in the exam, and its grades |
+| `benchmark/` | The exams, with their answers and hashes. `v1` came from templates, and the first rules got 193 of its 200 right. So `v2`, the one reported here, uses natural wording |
+| `results/` | What each system answered in the exam, its grades, and the agent's full log |
 | `scripts/` | Data, store, tools, agent, rules and grader |
 | `prompts/` | What the agent was told in the exam (`agent_v2.md`, `house_rules.md`, `format_retry.md`), its first version, and the instructions for whoever wrote and checked the questions |
+| `docs/demo/` | The replay page, made from the log by `scripts/export_demo.py` |
 | `docs/adr/` | Every design decision, with the options that were rejected (in Spanish) |
 | `docs/tareas/` | The work orders given to the coding agents (in Spanish) |
 
 ## How it was built
 
-I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code and Gemini, through Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.
+I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code, on my PC, and Gemini, through Google's Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.
 
 ## Data and licences
 
diff --git a/docs/.nojekyll b/docs/.nojekyll
new file mode 100644
index 0000000..e69de29
diff --git a/docs/adr/0023-demo-y-pruebas-automaticas.md b/docs/adr/0023-demo-y-pruebas-automaticas.md
new file mode 100644
index 0000000..5cbc231
--- /dev/null
+++ b/docs/adr/0023-demo-y-pruebas-automaticas.md
@@ -0,0 +1,29 @@
+# ADR 0023 (D23)
+
+## Contexto
+SOKA vio la demo y le gustó. La tarea 32 trajo además la lectura de alguien que no conocía el proyecto. Aprobó sumarle una entrada guiada y poner pruebas automáticas en GitHub. Lo demás queda para después de publicar.
+
+## Decisión
+- **X1. La demo vive en `docs/demo/`:** una página y 31 archivos de datos. No llama a ningún modelo.
+- **X2. Los datos salen del registro.** `scripts/export_demo.py` los arma y `tests/test_demo.py` los vuelve a armar y compara byte por byte. También comprueba los números escritos en la página.
+- **X3. El registro completo del examen entra a git,** comprimido, en `results/examen_v2/agente/events.jsonl.gz`. Su contenido tiene que dar la huella de `events.sha256`, que se guardó al calificar.
+- **X4. Entrada guiada:** tres preguntas a un clic. Una que solo acertó el agente (061), una en la que no supo parar (148) y una que leyó mal (164).
+- **X5. Cuando los dos coinciden.** El agente y las reglas dieron la misma respuesta en 218 preguntas, y las 218 están bien. Se vio después del examen: se cuenta como una pista, no como un resultado.
+- **X6. Pruebas automáticas** en cada subida, en Linux, con Python 3.11 y 3.14. Corren sin los datos de la CVM y la SEC, y solo pueden leer el repositorio.
+- **X7. La página se publica con GitHub Pages** desde la carpeta `docs/` de `main`, cuando el repositorio sea público. Hasta ese día el enlace del README no abre.
+- **X8. Correcciones del lector de la tarea 32.** El README dice también lo que favorece al agente, qué son las barras de 70 y 141, el aviso de formato, la memoria del PC y que la corrida se cortó una
+  vez. Trae cuatro preguntas de ejemplo. El análisis ya no dice que la sospecha haga daño, ni que la pregunta 098 sea dudosa. La causa `kept_doubting` pasa a `went_in_circles`, porque en `008` y
+  `057` el modelo repite la misma frase y en `014` no llegó a decidirse. Los conteos no cambian.
+- **X9. Los tres ZIP congelados van en la primera versión publicada, `v1.0`** (ADR 0001). El README ya dice dónde ponerlos. Se suben en la tarea de publicación.
+
+## Alternativa
+- **X2.** Guardar solo los datos ya armados: nadie podría comprobar que son los del examen.
+- **X3.** Dejar el registro en el PC de SOKA. Pesa menos de 1 MB comprimido y es la evidencia de todo lo demás.
+- **X7.** Un flujo propio para publicar solo la demo: más configuración para el mismo resultado.
+
+## Consecuencias
+- El repositorio crece unos 6 MB.
+- La página usa letras de Google Fonts. Sin ellas se ve con las del sistema.
+
+## Estado
+aprobada 2026-12-31. SOKA aprobó la entrada guiada y las pruebas automáticas en el chat. El resto, con X8 y X9, lo aprueba al pedir la tarea 33.
diff --git a/docs/adr/README.md b/docs/adr/README.md
index 118c566..ad5ca08 100644
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -27,3 +27,4 @@ que él responda.
 | [D20](0020-congelar-el-agente.md) | El segundo ajuste, el agente congelado y las 20 reservadas, una sola vez | aprobada 2026-12-29 |
 | [D21](0021-plan-del-examen.md) | El plan del examen de `v2`, escrito antes de correrlo | aprobada 2026-12-30 |
 | [D22](0022-publicacion.md) | Publicación: README en inglés, números atados a los resultados y demo como página fija | aprobada 2026-12-31 |
+| [D23](0023-demo-y-pruebas-automaticas.md) | La demo sale del registro del examen, y pruebas automáticas en GitHub | aprobada 2026-12-31 |
diff --git a/docs/demo/index.html b/docs/demo/index.html
new file mode 100644
index 0000000..a25bef3
--- /dev/null
+++ b/docs/demo/index.html
@@ -0,0 +1,290 @@
+<!DOCTYPE html>
+<html lang="en">
+<head>
+<meta charset="utf-8">
+<meta name="viewport" content="width=device-width,initial-scale=1">
+<title>Agent exam replay</title>
+<meta name="claude:search" content="A replay of a 300-question exam taken by an AI agent and by a program with no AI, on company filings from Brazil and the United States. It looks like a printed answer sheet with two bubbles per question. Pick a question to read what the agent thought, looked up and answered, step by step.">
+<link rel="icon" href="data:,">
+<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&family=Martian+Mono:wdth,wght@75..100,400&display=swap">
+<style>
+:root{color-scheme:light dark;--paper:light-dark(#fff,#1b1217);--tint:light-dark(#fdeaf1,#2b1a22);--ink:light-dark(#c81e5b,#ff8db2);--line:light-dark(#f0b3c8,#5d3245);--lead:light-dark(#26232a,#f3edf0);--soft:light-dark(#655c66,#bfb0b8);--mark:#ffe44d;--on-mark:#26232a}
+:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
+*{box-sizing:border-box;min-width:0}
+body{margin:0;background:var(--paper);color:var(--lead);font:16px/1.55 Archivo,"Helvetica Neue",Arial,sans-serif;overflow-x:clip}
+h1,h2,h3,p{margin:0}h1,h2{font-weight:700;font-stretch:88%;line-height:1.06;text-wrap:balance}
+h2{font-size:clamp(28px,4vw,40px)}h3{font-size:19px;font-weight:650;line-height:1.3}
+.wrap{max-width:1240px;margin:0 auto;padding:0 clamp(16px,3vw,32px)}
+button,select{font:inherit;color:inherit;cursor:pointer}a{color:var(--ink)}
+:focus-visible{outline:3px solid var(--ink);outline-offset:2px}
+.num{font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}
+@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
+</style>
+</head>
+<body>
+
+<style>
+.top{padding-block:clamp(28px,5vw,56px) 24px;display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);gap:28px 56px;align-items:end}
+h1{font-size:clamp(34px,5.4vw,58px)}
+.lede{margin-top:18px;max-width:62ch;font-size:18px}
+.score{border:2px solid var(--ink);display:grid;grid-template-columns:1fr 1fr}
+.score div{padding:12px 16px 14px}.score div+div{border-left:2px solid var(--ink)}
+.score span{display:block;color:var(--ink);font-weight:600}
+.score b{font-size:clamp(44px,6vw,68px);font-stretch:75%;line-height:1;font-weight:700}
+.score p{grid-column:1/-1;border-top:2px solid var(--ink);padding:10px 16px;font-size:15px}
+.start{padding-bottom:28px}.start h2{font-size:22px;font-stretch:100%;margin-bottom:10px}
+.start div{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
+.start button{display:flex;flex-direction:column;justify-content:flex-start;align-items:flex-start;border:0;background:var(--mark);color:var(--on-mark);text-align:left;padding:14px 16px 15px;line-height:1.4}
+.start button b{display:block;font-size:18px;line-height:1.25;margin-bottom:4px}
+.start button:hover{outline:2px solid var(--ink)}
+@media(max-width:820px){.start div{grid-template-columns:minmax(0,1fr)}.top{grid-template-columns:minmax(0,1fr)}.seg{width:100%}.seg button{flex:1 1 40%}.bar select{flex:1 1 240px}}
+</style>
+<header class="wrap top">
+  <div>
+    <h1>An AI agent sat a 300&#8209;question exam. So did a program with no AI.</h1>
+    <p class="lede">The questions are about real company filings from Brazil and the United States. The agent runs on an open model, on a gaming PC with an 8 GB graphics card and 48 GB of memory, with no API fees. Pick any question to see what it did.</p>
+  </div>
+  <div class="score num">
+    <div><span>Agent</span><b>278</b></div>
+    <div><span>Program</span><b>238</b></div>
+    <p>Right answers out of 300. If the two were equally good, a gap this wide would show up less than once in 100,000 exams (exact McNemar test, p = 0.0000086).</p>
+  </div>
+</header>
+<nav class="wrap start" aria-labelledby="go">
+  <h2 id="go">Short on time? Open one of these</h2>
+  <div>
+    <button data-go="061"><b>Only the agent got it</b>Which of four companies, from two countries, grew fastest? The program picked Bank of America.</button>
+    <button data-go="148"><b>It would not stop doubting</b>The bank does not report the figure. The agent saw that, kept arguing and handed in nothing.</button>
+    <button data-go="164"><b>It lost three zeros</b>It read Petrobras’s 1.2 trillion reais as 1.2 billion, and named another company.</button>
+  </div>
+</nav>
+
+<style>
+.sheet{background:var(--tint);border-block:2px solid var(--ink);padding-block:18px 22px}
+.bar{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;margin-bottom:14px}
+.seg{display:flex;flex-wrap:wrap;border:1.5px solid var(--ink)}
+.seg button{border:0;background:var(--paper);padding:9px 14px;min-height:44px;color:var(--lead)}
+.seg button+button{border-left:1.5px solid var(--line)}
+.seg button[aria-pressed=true]{background:var(--ink);color:var(--paper);font-weight:600}
+.bar select{min-height:44px;border:1.5px solid var(--ink);background:var(--paper);padding:0 10px;font-size:16px;border-radius:0}
+.key{display:flex;flex-wrap:wrap;gap:6px 22px;font-size:15px;margin-bottom:12px}
+.key span{display:flex;align-items:center;gap:7px}
+.o{width:13px;height:13px;border-radius:50%;border:1.6px solid var(--ink);flex:none;display:inline-block}
+.o.y{background:var(--lead);border-color:var(--lead)}
+#rows{display:grid;grid-auto-flow:column;grid-template-rows:repeat(25,21px);grid-auto-columns:minmax(84px,1fr);background:var(--paper);border:1.5px solid var(--ink);min-height:530px}
+#rows button{display:flex;align-items:center;justify-content:center;gap:7px;border:0;border-right:1.5px solid var(--line);background:none;padding:0 6px;font-size:13px;color:var(--ink);line-height:1}
+#rows button:nth-child(5n):not(:nth-child(25n)){box-shadow:inset 0 -1px var(--line)}
+#rows button:nth-last-child(-n+25){border-right:0}
+#rows button:hover{background:var(--tint)}
+#rows button.off{opacity:.16}
+#rows button[aria-current=true]{background:var(--mark);color:var(--on-mark);opacity:1;font-weight:700}
+#rows button[aria-current=true] .o{border-color:var(--on-mark)}#rows button[aria-current=true] .y{background:var(--on-mark)}
+#count{font-size:15px;color:var(--soft)}
+</style>
+<section class="sheet" aria-label="Answer sheet">
+  <div class="wrap">
+    <div class="bar">
+      <div class="seg" id="who" role="group" aria-label="Which questions"></div>
+      <select id="type" aria-label="Question type"></select>
+      <select id="words" aria-label="How the figure is named"></select>
+    </div>
+    <div class="key"><span><i class="o y"></i>right</span><span><i class="o"></i>wrong or no answer</span><span>First bubble: agent. Second bubble: program.</span><span id="count" aria-live="polite">Loading the exam…</span></div>
+    <div class="scroll"><div id="rows" class="num"></div></div>
+  </div>
+</section>
+
+<style>
+.play{padding-block:clamp(28px,4vw,48px)}
+.head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px 24px;align-items:center;margin-bottom:18px}
+.head div{display:flex;flex-wrap:wrap;gap:8px}
+.btn{border:1.5px solid var(--ink);background:var(--paper);min-height:44px;padding:0 16px;font-weight:600}
+.btn:hover{background:var(--tint)}.btn.main{background:var(--ink);color:var(--paper)}
+.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.55fr);gap:28px 48px;align-items:start}
+.ask{position:sticky;top:20px}
+#q{font-size:21px;line-height:1.42;font-weight:500}
+#facts{color:var(--soft);margin-top:10px;font-size:15px}
+.ans{margin-top:20px;border:1.5px solid var(--ink)}
+.ans div{padding:10px 14px;display:grid;grid-template-columns:104px minmax(0,1fr);gap:4px 12px;align-items:baseline}
+.ans div+div{border-top:1.5px solid var(--line)}.ans span{color:var(--ink);font-weight:600}
+.ans b{font-weight:650;overflow-wrap:anywhere}.ans i{font-style:normal;color:var(--soft);display:block;font-size:15px}
+#why{margin-top:14px;padding:12px 14px;background:var(--mark);color:var(--on-mark)}
+#turns{list-style:none;margin:0;padding:0;border-left:2px solid var(--ink)}
+#turns>li{padding:0 0 26px 24px;position:relative}
+#turns>li::before{content:"";position:absolute;left:-8px;top:5px;width:14px;height:14px;border-radius:50%;background:var(--paper);border:2px solid var(--ink)}
+#turns>li.end::before{background:var(--lead);border-color:var(--lead)}
+#turns>li[hidden]{display:none}#turns h3 small{font-weight:400;color:var(--soft);font-size:15px}
+.think{margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere;max-width:70ch}
+.think.cut{display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
+.more{border:0;background:none;padding:6px 0;color:var(--ink);font-weight:600;text-decoration:underline;text-underline-offset:3px}
+.call{margin-top:12px;background:var(--tint);padding:10px 14px}
+.call p{font-weight:600;overflow-wrap:anywhere}.call table{border-collapse:collapse;font-size:14px;margin-top:6px;width:100%}
+.call td{padding:3px 12px 3px 0;vertical-align:top;border-top:1px solid var(--line)}.call td.r{text-align:right;white-space:nowrap}
+.call em{font-style:normal;color:var(--soft);font-size:14px}
+code{font:13px/1.5 "Martian Mono",ui-monospace,monospace;font-stretch:75%;overflow-wrap:anywhere}
+@media(max-width:900px){.two{grid-template-columns:minmax(0,1fr)}.ask{position:static}}
+</style>
+<section class="wrap play" id="replay" aria-label="Replay">
+  <div class="head">
+    <h2 id="title">Question</h2>
+    <div><button class="btn" id="prev">Previous</button><button class="btn" id="next">Next</button><button class="btn main" id="run">Replay step by step</button></div>
+  </div>
+  <div class="two">
+    <div class="ask">
+      <p id="q"></p><p id="facts"></p>
+      <div class="ans"><div><span>Correct</span><b id="right"></b></div><div><span>Agent</span><b id="agent"></b></div><div><span>Program</span><b id="program"></b></div></div>
+      <p id="why" hidden></p>
+    </div>
+    <ol id="turns"></ol>
+  </div>
+</section>
+
+<style>
+.band{background:var(--tint);border-block:2px solid var(--ink);padding-block:clamp(32px,5vw,56px)}
+.band p.say{max-width:66ch;margin-top:12px}
+.bars{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 56px;margin-top:26px}
+.bars h3{margin-bottom:8px}
+.b{display:grid;grid-template-columns:minmax(0,11.5em) minmax(0,1fr);gap:2px 14px;padding:9px 0;border-top:1.5px solid var(--line);align-items:center}
+.t{display:grid;grid-template-columns:minmax(0,1fr) 5.4em;white-space:nowrap;gap:10px;align-items:center;font-size:14px;line-height:1.25}
+.t i{display:block;height:11px;border-radius:0 4px 4px 0;background:var(--lead)}.t i.p{background:var(--ink)}
+.lg{display:flex;gap:20px;margin-top:16px;font-size:15px}.lg i{display:inline-block;width:22px;height:11px;border-radius:0 4px 4px 0;margin-right:7px;background:var(--lead)}.lg i.p{background:var(--ink)}
+@media(max-width:820px){.bars{grid-template-columns:minmax(0,1fr)}}
+</style>
+<section class="band">
+  <div class="wrap">
+    <h2>Plain words are where the program breaks</h2>
+    <p class="say">Ask for a figure by its usual name and both do well. Describe it in everyday words, such as “everything it owns”, and the program drops to 61 of 100 while the agent stays at 92. The program wins one thing outright: it never fails to say that a question has no answer.</p>
+    <div class="lg"><span><i></i>Agent</span><span><i class="p"></i>Program</span></div>
+    <div class="bars num"><div><h3>How the figure is named</h3><div id="bw"></div><h3 style="margin-top:26px">Can it be answered at all?</h3><div id="ba"></div></div><div><h3>Kind of question</h3><div id="bt"></div></div></div>
+  </div>
+</section>
+
+<style>
+.miss{padding-block:clamp(32px,5vw,56px)}
+.cause{display:grid;grid-template-columns:76px minmax(0,1fr) minmax(0,1fr);gap:8px 28px;padding:20px 0;border-top:2px solid var(--ink);align-items:start}
+.cause:first-of-type{margin-top:24px}
+.cause>b{font-size:52px;line-height:.9;font-stretch:75%;font-weight:700;color:var(--ink)}
+.chips{display:flex;flex-wrap:wrap;gap:6px}
+.chips button{border:1.5px solid var(--ink);background:var(--paper);min-height:40px;min-width:52px;padding:0 10px}
+.chips button:hover{background:var(--mark);color:var(--on-mark)}
+@media(max-width:760px){.cause{grid-template-columns:60px minmax(0,1fr)}.chips{grid-column:2}}
+</style>
+<section class="wrap miss">
+  <h2>The agent missed 22, and more than half for the same reason</h2>
+  <div id="causes"></div>
+</section>
+
+<style>
+.agree{background:var(--tint);border-top:2px solid var(--ink);padding-block:clamp(32px,5vw,56px)}
+.agree p.say{max-width:66ch;margin-top:12px}
+.split{display:grid;grid-template-columns:218fr 82fr;margin-top:26px;border:2px solid var(--ink)}
+.split div{padding:14px 16px 16px;background:var(--paper)}.split div:first-child{background:var(--lead);color:var(--paper)}
+.split b{display:block;font-size:clamp(34px,5vw,56px);font-stretch:75%;line-height:1}
+@media(max-width:560px){.split{grid-template-columns:minmax(0,1fr)}}
+</style>
+<section class="agree">
+  <div class="wrap">
+    <h2>When both gave the same answer, it was always right</h2>
+    <p class="say">A team could let those answers through and send the rest to a person. This was noticed after the exam, so it is a lead to test on new questions, not a proven rule.</p>
+    <div class="split num"><div><b>218</b>same answer, all of them right</div><div><b>82</b>different answers: the agent was right in 60 and the program in 20</div></div>
+  </div>
+</section>
+
+<style>
+.rules{background:var(--ink);color:var(--paper);padding-block:clamp(32px,5vw,60px)}
+.rules .g{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px 56px;margin-top:24px}
+.rules h3{margin-bottom:4px}.rules p{max-width:60ch}
+@media(max-width:760px){.rules .g{grid-template-columns:minmax(0,1fr)}}
+.end{padding-block:clamp(32px,5vw,56px)}.end ul{padding-left:20px;max-width:74ch;margin:16px 0 0}.end li{margin-bottom:8px}
+.end footer{margin-top:32px;padding-top:16px;border-top:2px solid var(--ink);font-size:15px;color:var(--soft);max-width:84ch}
+</style>
+<section class="rules">
+  <div class="wrap">
+    <h2>The rules were fixed before anyone sat down</h2>
+    <div class="g">
+      <div><h3>The answers came first</h3><p>Two programs, one in Python and one in SQL, worked out every answer separately and had to agree. Questions and answers were then frozen by their SHA-256.</p></div>
+      <div><h3>The plan came before the first reply</h3><p>What would count as winning was written down and pushed to GitHub by 07:46 UTC on 31 December 2026. The agent gave its first reply at 08:06.</p></div>
+      <div><h3>One attempt each</h3><p>Once the exam was frozen, nobody opened it until it was graded, and each system took it once. The agent needed seven hours.</p></div>
+      <div><h3>Both had the same chance to prepare</h3><p>Each was tuned on the same 40 practice questions, twice at most, then frozen. Twenty more were kept aside to check them once.</p></div>
+    </div>
+  </div>
+</section>
+<section class="wrap end">
+  <h2>What this does not show</h2>
+  <ul>
+    <li>It is one model and one run. The agent does not always give the same answer twice.</li>
+    <li>An AI model wrote the questions, and the same model wrote the program in a separate conversation. That should favour the program.</li>
+    <li>Other choices may favour the agent. An AI wrote the questions and an AI answers them, a third of them use everyday words, and the program was tuned for two rounds and then left with known gaps.</li>
+    <li>It covers thirteen figures from annual filings for fiscal years 2024 and 2025, in two countries.</li>
+    <li>The exam is now open to read, so it cannot be used to test a tuned version of either system.</li>
+  </ul>
+  <footer>Data: annual filings (DFP) from CVM, Brazil, under ODbL, and Financial Statement Data Sets from the US SEC. Agent model: Qwen4-35B-A3B, 2-bit, run locally. The agent’s thoughts are shown exactly as the model wrote them, mistakes included. Code and full logs: <a href="https://github.com/soka-js/ops-agent-bench">github.com/soka-js/ops-agent-bench</a></footer>
+</section>
+
+<script>
+{
+const $=i=>document.getElementById(i),el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
+const TYPES={direct:'One figure',calculation:'A ratio or growth',comparison:'Best of five companies',no_answer:'Not in the data',two_step:'Find one, then calculate',count:'Count how many',cross:'Brazil against the US',restated:'Figure later corrected',trap:'Trap: last step missing'};
+const WORDS={usual:'Usual name',other_name:'Another accepted name',described:'Described in plain words'};
+const PLACE={sec:'United States',cvm:'Brazil',both:'both countries'};
+const CAUSES=[['went_in_circles','It went in circles and never answered','In ten of these the right answer was “no answer”. The agent usually wrote that early, then argued with itself until it ran out of room or steps. In 008 and 057 it got stuck repeating the same sentence.'],
+['sub_total','It read a sub-total','It took a line inside operating cash flow or revenue in place of the total.'],
+['wrong_year','It compared the wrong year','The same 2024 figure appears in two filings. Asked how much it changed between them, it subtracted 2024 from 2025.'],
+['number_not_company','It gave the number, not the company','Asked for the highest among five companies, it named the amount.'],
+['misread_scale','It misread a large number','It read Petrobras’s 1.2 trillion reais as 1.2 billion.'],
+['misread_question','It misunderstood the wording','It took “balance sheet total check” as a request to test whether the sheet balances.'],
+['made_up','It made up an answer','The filing has no current ratio, so it built one from other figures.']];
+const LABEL={correct:'right',wrong:'wrong',bad_format:'wrong',invented:'made up an answer',gave_up:'said it could not answer'};
+let I=[],by={},cur='061',cache={},timer=0;
+const A=r=>r.agent==='correct',P=r=>r.program==='correct';
+const SETS=[['All 300',()=>1],['Only the agent',r=>A(r)&&!P(r)],['Only the program',r=>!A(r)&&P(r)],['Neither',r=>!A(r)&&!P(r)]];
+let set=0;
+const nf=s=>{const [a,b]=String(s).replace('-','').split('.');return (String(s)[0]==='-'?'−':'')+a.replace(/\B(?=(\d{3})+$)/g,',')+(b&&+b?'.'+b.replace(/0+$/,'').slice(0,4):'')};
+const say=(r,a)=>!a?'Nothing handed in':a.status==='no_answer'?'No answer possible':a.company?(r.names[a.company]||a.company):nf(a.value);
+
+function options(id,first,map){const s=$(id);s.append(new Option(first,''));for(const k in map)s.append(new Option(map[k],k));s.onchange=filter}
+function filter(){const t=$('type').value,w=$('words').value;let n=0;for(const r of I){const on=SETS[set][1](r)&&(!t||r.type===t)&&(!w||r.words===w);r.on=!!on;n+=r.on;r.b.classList.toggle('off',!on)}
+ $('count').textContent=n===300?'':n+(n===1?' question matches':' questions match')}
+function table(rows){const t=el('table');for(const row of rows){const tr=t.insertRow();row.forEach((c,i)=>{const td=tr.insertCell();td.textContent=c;if(i&&/^[−\d][\d,.]*$/.test(c))td.className='r num'})}return t}
+function callBox(r,c){const d=el('div','call'),a=c.args||{},v=c.result,co=r.names[a.company_id]||a.company_id||'';let title,rows=[],note='';
+ if(c.name==='find_company'){title='Looks for the company “'+a.query+'”';rows=(v?.companies||[]).map(x=>[x.name,(x.source==='sec'?'CIK ':'CNPJ ')+x.company_id]);if(!rows.length)note='Nothing found'}
+ else if(c.name==='search_accounts'){title='Searches '+co+' for “'+a.text+'”';rows=(v?.accounts||[]).map(x=>[x.account,x.label+(x.scope?(x.scope==='con'?', consolidated':', parent only'):'')]);if(!rows.length)note='No such line in the filings'}
+ else if(c.name==='get_values'){title='Reads “'+a.account+'” of '+co;rows=(v?.values||[]).map(x=>[x.period_end,[x.scope==='con'?'consolidated':x.scope==='ind'?'parent only':'',x.source_id,x.scale==='MIL'?'in thousands':''].filter(Boolean).join(', '),nf(x.value)]);if(!rows.length)note='No values'}
+ else if(c.name==='calculate'){title='Calculates '+a.expression;rows=[];note='= '+(v?.result??'error')}
+ else title=c.name;
+ d.append(el('p','',title));const cap=6;if(rows.length){const s=el('div','scroll');s.append(table(rows.slice(0,cap)));d.append(s);if(rows.length>cap){const b=el('button','more','Show all '+rows.length+' lines');b.onclick=()=>{s.replaceChildren(table(rows));b.remove()};d.append(b)}}
+ if(note)d.append(el('em','num',note));return d}
+function turnBox(r,t,n,last){const li=el('li');
+ if(t.note){li.append(el('h3','',{format_retry:'The program asks once for the right format',max_steps:'It has used its 12 steps',error:'The model server failed, and the question started again'}[t.note]));return li}
+ const h=el('h3','',t.calls.length?'Step '+n+' ':t.cut?'It runs out of room ':'It answers ');h.append(el('small','num',Math.round(t.sec)+' s'));li.append(h);
+ if(t.think){const p=el('p','think cut',t.think);li.append(p);if(t.think.length>330){const b=el('button','more','Read the whole thought');b.onclick=()=>{const c=p.classList.toggle('cut');b.textContent=c?'Read the whole thought':'Show less'};li.append(b)}}
+ for(const c of t.calls)li.append(callBox(r,c));
+ if(!t.calls.length){li.className='end';if(t.text){const c=el('div','call');c.append(el('code','',t.text));li.append(c)}}
+ return li}
+async function load(id){const k=String(Math.floor((+id-1)/10)).padStart(2,'0');cache[k]??=fetch('data/t'+k+'.json').then(x=>{if(!x.ok)throw Error(x.status);return x.json()});return (await cache[k]).find(x=>x.id===id).turns}
+async function show(id,move){clearInterval(timer);$('run').textContent='Replay step by step';const r=by[id];if(!r)return;by[cur].b.removeAttribute('aria-current');by[cur].b.tabIndex=-1;cur=id;r.b.setAttribute('aria-current','true');r.b.tabIndex=0;
+ $('title').textContent='Question '+(+id);$('q').textContent=r.q;$('facts').textContent=TYPES[r.type]+', '+PLACE[r.country]+'. '+r.steps+(r.steps===1?' step, ':' steps, ')+(r.sec<90?r.sec+' seconds.':Math.round(r.sec/60)+' minutes.');
+ for(const [box,a,o] of [['right',r.right,''],['agent',r.agent_said,r.agent],['program',r.program_said,r.program]]){const b=$(box);b.className='num';b.textContent=say(r,a);if(o)b.append(el('i','',o==='gave_up'&&a?'wrong, it could be answered':LABEL[o]))}
+ const c=CAUSES.find(x=>x[0]===r.cause);$('why').hidden=!c;if(c)$('why').textContent=c[1]+'. '+(c[0]==='went_in_circles'?'It ran out of room or steps before handing anything in.':c[2]);
+ const box=$('turns');box.replaceChildren(el('li','','Loading the conversation…'));
+ try{const T=await load(id);if(cur!==id)return;let n=0;box.replaceChildren(...T.map((t,i)=>turnBox(r,t,t.note?0:++n,i===T.length-1)))}catch{box.replaceChildren(el('li','','The conversation could not be loaded. Check the connection and pick the question again.'))}
+ if(move){history.replaceState(null,'','#q'+id);$('replay').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})}}
+function go(d){const on=I.filter(r=>r.on),L=on.length?on:I;let i=L.findIndex(r=>r.id===cur);if(i<0)i=L.findIndex(r=>r.id>cur)-(d>0?1:0);show(L[(i+d+L.length)%L.length].id,1)}
+function replay(){const li=[...$('turns').children];if(timer){clearInterval(timer);timer=0;li.forEach(x=>x.hidden=false);$('run').textContent='Replay step by step';return}
+ li.forEach((x,i)=>x.hidden=i>0);let i=1;$('run').textContent='Show everything';timer=setInterval(()=>{if(i>=li.length){clearInterval(timer);timer=0;$('run').textContent='Replay step by step';return}li[i].hidden=false;li[i].scrollIntoView({block:'nearest',behavior:'smooth'});i++},1800)}
+function bars(id,groups){const box=$(id);for(const [name,L] of groups){const d=el('div','b');d.append(el('span','',name));const g=el('div');for(const [f,c] of [[A,''],[P,'p']]){const n=L.filter(f).length,t=el('div','t'),w=el('span'),i=el('i',c);i.style.width=100*n/L.length+'%';w.append(i);t.append(w,el('span','',n+' of '+L.length));g.append(t)}d.append(g);box.append(d)}}
+async function start(){I=await fetch('data/index.json').then(r=>{if(!r.ok)throw Error(r.status);return r.json()});
+ const rows=$('rows');for(const r of I){by[r.id]=r;const b=r.b=el('button');b.tabIndex=-1;b.setAttribute('aria-label','Question '+(+r.id)+': agent '+LABEL[r.agent]+', program '+LABEL[r.program]);b.append(el('span','',r.id),el('i','o'+(A(r)?' y':'')),el('i','o'+(P(r)?' y':'')));b.onclick=()=>show(r.id,1);rows.append(b)}
+ rows.onkeydown=e=>{const d={ArrowDown:1,ArrowUp:-1,ArrowRight:25,ArrowLeft:-25}[e.key];if(!d)return;e.preventDefault();const L=[...rows.children],t=L[L.indexOf(document.activeElement)+d];t?.focus()};
+ SETS.forEach(([n,f],i)=>{const b=el('button','',i?n+' ('+I.filter(f).length+')':n);b.setAttribute('aria-pressed',i===0);b.onclick=()=>{set=i;[...$('who').children].forEach((x,k)=>x.setAttribute('aria-pressed',k===i));filter()};$('who').append(b)});
+ options('type','Every kind of question',TYPES);options('words','Every wording',WORDS);filter();
+ const by_=(m,k)=>Object.entries(m).map(([v,n])=>[n,I.filter(r=>r[k]===v)]);
+ bars('bw',by_(WORDS,'words'));bars('bt',by_(TYPES,'type'));bars('ba',[['Yes',I.filter(r=>r.right.status==='answered')],['No, and it should say so',I.filter(r=>r.right.status!=='answered')]]);
+ for(const [k,t,x] of CAUSES){const L=I.filter(r=>r.cause===k),d=el('div','cause'),m=el('div'),c=el('div','chips');m.append(el('h3','',t),el('p','',x));for(const r of L){const b=el('button','num',r.id);b.setAttribute('aria-label','Open question '+(+r.id));b.onclick=()=>show(r.id,1);c.append(b)}d.append(el('b','num',L.length),m,c);$('causes').append(d)}
+ document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>show(b.dataset.go,1));
+ $('prev').onclick=()=>go(-1);$('next').onclick=()=>go(1);$('run').onclick=replay;
+ const h=()=>/^#q\d{3}$/.test(location.hash)&&by[location.hash.slice(2)]?location.hash.slice(2):null;addEventListener('hashchange',()=>{if(h()&&h()!==cur)show(h(),1)});show(h()||'061',0)}
+start().catch(()=>{$('count').textContent='The exam could not be loaded. Reload the page to try again.'});
+}
+</script>
+</body>
+</html>
diff --git a/docs/exam-v2-analysis.md b/docs/exam-v2-analysis.md
index 500908d..d02db6f 100644
--- a/docs/exam-v2-analysis.md
+++ b/docs/exam-v2-analysis.md
@@ -27,9 +27,9 @@ I read all 22 conversations and gave each one a cause. The list is in [exam-v2-c
 
 | Cause | Questions | What happened |
 |---|---|---|
-| It kept doubting a finished answer | 12 | It ran out of room or steps and handed in nothing |
+| It went in circles and never answered | 12 | It ran out of room or steps and handed in nothing |
 | It read a sub-total | 3 | It took a line inside revenue or operating cash flow instead of the total |
-| It compared the wrong year | 3 | Asked how a 2024 figure was corrected, it subtracted 2024 from 2025 |
+| It compared the wrong year | 3 | The same 2024 figure appears in two filings. Asked how much it changed between them, it subtracted 2024 from 2025 |
 | It gave the number, not the company | 1 | Asked for the highest of five companies, it named the amount |
 | It misread a large number | 1 | It read Petrobras's 1.2 trillion reais as 1.2 billion |
 | It misread the question | 1 | It took "balance sheet total check" as a request to test whether the sheet balances |
@@ -37,19 +37,21 @@ I read all 22 conversations and gave each one a cause. The list is in [exam-v2-c
 
 ### It does not know when to stop
 
-Twelve of the 22 are the same failure. In eight, the model spent its 8,192 tokens in a single thought. In four, it used all 12 steps. Ten of the twelve had no answer in the data. It usually saw that early, wrote "no answer", and then wrote "but wait" until it ran out.
+Twelve of the 22 ended the same way: the agent ran out and handed in nothing. In eight, the model spent its 8,192 tokens in a single thought. In four, it used all 12 steps.
 
-This is also why the agent loses to the rules on questions with no answer, 59 against 70 out of 70. Eleven of those were missed: ten this way and one made up.
+In ten of the twelve the right answer was "no answer". It usually wrote that early, and then wrote "but wait" until it ran out. Two cases look different from the inside. In `008` and `057` the model got stuck repeating the same sentence, 18 and 24 times. In `014` it had the right number, but could not settle which account the question meant.
+
+This is also why the agent loses to the rules on questions with no answer, 59 against 70 out of 70. Eleven of those were missed: ten this way and one made up. All eleven ask for a current ratio that the company does not report. When the question asked for a year that is not in the data, the agent got 25 out of 25.
 
 ### It sometimes suspected a test
 
-In 24 of the 300 conversations the model wrote that the question might be a trap, or was testing something. I found them with a word search, so the count is approximate. Of those 24, 22 had no answer.
+In some conversations the model wrote that the question might be a trap, or was testing something. A search for "trap", "trick", "test", "tests" and "testing" finds 26 of the 300, and 25 of those had no answer.
 
-The suspicion did not help. On questions with no answer it got 14 of 22 right when it suspected a test, and 45 of 48 when it did not. That fits the failure above: the suspicion is one more reason to keep doubting.
+On the questions with no answer, it got 18 of 25 right when those words appear and 41 of 45 when they do not. That does not show that the suspicion does harm. The failed conversations are also far longer, so any word is more likely to appear in them.
 
-### Two of the questions are open to argument
+### Two failures that look like the question's fault
 
-"Highest 2025 cash flow from operations among…" can fairly be read as asking for the amount. "Balance sheet total check" is odd English. Both count as failures, because the rules were fixed first.
+"Highest 2025 cash flow from operations among…" does not say whether it wants the company or the amount. The agent's instructions cover that case, and the answer is the company, so this one is the agent's mistake. "Balance sheet total check" is odd English. It counts as a failure because the rules were fixed first.
 
 ## The format reminder earned its place
 
@@ -63,7 +65,7 @@ On the 20 questions kept aside, the rules got 19. On the exam they got 79.3%. A
 
 None of this was tested, and each idea needs new questions to measure it.
 
-1. Stop the model when it has already reached an answer: a smaller limit per thought, or a prompt to answer with what it has.
+1. Stop the model when it goes in circles: a smaller limit per thought, a check for repeated sentences, or a prompt to answer with what it has.
 2. Return totals before their sub-accounts when the agent searches.
 3. Show amounts in full units instead of thousands, so that a scale cannot be misread.
 4. Ask people to write the questions.
diff --git a/docs/exam-v2-causes.json b/docs/exam-v2-causes.json
index 422e9bc..3f16a03 100644
--- a/docs/exam-v2-causes.json
+++ b/docs/exam-v2-causes.json
@@ -1,24 +1,24 @@
 {
-  "v2-exam-008": "kept_doubting",
-  "v2-exam-014": "kept_doubting",
-  "v2-exam-033": "kept_doubting",
+  "v2-exam-008": "went_in_circles",
+  "v2-exam-014": "went_in_circles",
+  "v2-exam-033": "went_in_circles",
   "v2-exam-034": "sub_total",
-  "v2-exam-057": "kept_doubting",
-  "v2-exam-058": "kept_doubting",
+  "v2-exam-057": "went_in_circles",
+  "v2-exam-058": "went_in_circles",
   "v2-exam-079": "sub_total",
   "v2-exam-098": "number_not_company",
-  "v2-exam-101": "kept_doubting",
+  "v2-exam-101": "went_in_circles",
   "v2-exam-109": "sub_total",
-  "v2-exam-148": "kept_doubting",
-  "v2-exam-159": "kept_doubting",
+  "v2-exam-148": "went_in_circles",
+  "v2-exam-159": "went_in_circles",
   "v2-exam-164": "misread_scale",
-  "v2-exam-166": "kept_doubting",
+  "v2-exam-166": "went_in_circles",
   "v2-exam-180": "wrong_year",
-  "v2-exam-187": "kept_doubting",
+  "v2-exam-187": "went_in_circles",
   "v2-exam-190": "wrong_year",
   "v2-exam-197": "misread_question",
   "v2-exam-257": "made_up",
-  "v2-exam-284": "kept_doubting",
-  "v2-exam-289": "kept_doubting",
+  "v2-exam-284": "went_in_circles",
+  "v2-exam-289": "went_in_circles",
   "v2-exam-292": "wrong_year"
 }
diff --git a/scripts/export_demo.py b/scripts/export_demo.py
new file mode 100644
index 0000000..9ba9969
--- /dev/null
+++ b/scripts/export_demo.py
@@ -0,0 +1,142 @@
+"""Turn the log of the v2 exam into the data files of the demo page (ADR 0023).
+
+Usage:
+    python scripts/export_demo.py --out docs/demo/data
+"""
+from __future__ import annotations
+
+import argparse
+import gzip
+import hashlib
+import json
+import sys
+from collections import defaultdict
+from pathlib import Path
+from typing import Any
+
+ROOT = Path(__file__).resolve().parents[1]
+EXAM = Path("benchmark/v2/exam")
+RESULTS = Path("results/examen_v2")
+CAUSES = Path("docs/exam-v2-causes.json")
+SYSTEMS = {"agent": "agente", "program": "lexical_v2"}
+NOTES = frozenset({"format_retry", "max_steps", "error"})
+TRACES_PER_FILE = 10
+
+
+class ExportError(Exception):
+    """Raised when the log or the causes do not match the graded exam."""
+
+
+def _rows(raw: bytes) -> list[dict[str, Any]]:
+    return [json.loads(line) for line in raw.decode("utf-8").splitlines()]
+
+
+def _by_id(path: Path) -> dict[str, dict[str, Any]]:
+    return {row["id"]: row for row in _rows(path.read_bytes())}
+
+
+def read_log(folder: Path) -> list[dict[str, Any]]:
+    """Read the compressed log and check it against the hash saved with the results."""
+    raw = gzip.decompress((folder / "events.jsonl.gz").read_bytes())
+    expected = (folder / "events.sha256").read_text(encoding="utf-8").split()[0]
+    if hashlib.sha256(raw).hexdigest() != expected:
+        raise ExportError("events.jsonl.gz does not match events.sha256")
+    return _rows(raw)
+
+
+def turns(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
+    """One item per reply of the model, with its tool calls and their results."""
+    out: list[dict[str, Any]] = []
+    waiting: dict[str, dict[str, Any]] = {}
+    for event in events:
+        kind, content = event["kind"], event["content"]
+        if kind == "model_reply":
+            calls = [{"name": c["name"], "args": c["arguments"], "result": None} for c in content["tool_calls"]]
+            waiting.update(zip((c["id"] for c in content["tool_calls"]), calls))
+            out.append({
+                "sec": round(event["ms"] / 1000, 1),
+                "think": content.get("reasoning", ""),
+                "text": content["text"],
+                "cut": content.get("finish_reason") == "length",
+                "calls": calls,
+            })
+        elif kind == "tool_result":
+            waiting[content["id"]]["result"] = content["result"]
+        elif kind in NOTES:
+            out.append({"note": kind})
+    return out
+
+
+def _said(raw: str) -> dict[str, Any] | None:
+    if not raw:
+        return None
+    answer = json.loads(raw)
+    return {key: answer[key] for key in ("status", "value", "company")}
+
+
+def build(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
+    """Return the index of questions and their conversations, both in exam order."""
+    answers, briefs, specs = (_by_id(root / EXAM / f"{n}.jsonl") for n in ("answers", "briefs", "specs"))
+    grades = {k: _by_id(root / RESULTS / folder / "graded.jsonl") for k, folder in SYSTEMS.items()}
+    said = {k: _by_id(root / RESULTS / folder / "responses.jsonl") for k, folder in SYSTEMS.items()}
+    causes = json.loads((root / CAUSES).read_text(encoding="utf-8"))
+    if set(causes) != {i for i, g in grades["agent"].items() if g["outcome"] != "correct"}:
+        raise ExportError("the causes do not match the questions the agent failed")
+    events: dict[str, list[dict[str, Any]]] = defaultdict(list)
+    for event in read_log(root / RESULTS / SYSTEMS["agent"]):
+        events[event["question_id"]].append(event)
+
+    index, traces = [], []
+    for row in _rows((root / EXAM / "questions.jsonl").read_bytes()):
+        qid, answer = row["id"], answers[row["id"]]
+        short = qid.rsplit("-", 1)[1]
+        index.append({
+            "id": short,
+            "q": row["question"],
+            "type": answer["type"],
+            "country": answer["source"],
+            "words": briefs[qid]["words"],
+            "agent": grades["agent"][qid]["outcome"],
+            "program": grades["program"][qid]["outcome"],
+            "cause": causes.get(qid),
+            "right": {key: answer[key] for key in ("status", "value", "company")},
+            "agent_said": _said(said["agent"][qid]["response"]),
+            "program_said": _said(said["program"][qid]["response"]),
+            "names": {c["company_id"]: c["name"] for c in specs[qid]["companies"]},
+            "sec": round(sum(e["ms"] for e in events[qid]) / 1000),
+            "steps": sum(e["kind"] == "model_reply" for e in events[qid]),
+        })
+        traces.append({"id": short, "turns": turns(events[qid])})
+    return index, traces
+
+
+def _write(path: Path, items: list[dict[str, Any]]) -> None:
+    lines = ",\n".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in items)
+    path.write_text(f"[\n{lines}\n]\n", encoding="utf-8", newline="\n")
+
+
+def export(root: Path, out: Path) -> int:
+    """Write index.json and the conversations, ten per file."""
+    index, traces = build(root)
+    out.mkdir(parents=True, exist_ok=True)
+    _write(out / "index.json", index)
+    for start in range(0, len(traces), TRACES_PER_FILE):
+        _write(out / f"t{start // TRACES_PER_FILE:02d}.json", traces[start:start + TRACES_PER_FILE])
+    return len(index)
+
+
+def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
+    parser = argparse.ArgumentParser(description="Export the v2 exam log for the demo page.")
+    parser.add_argument("--out", required=True, help="Folder for the data files.")
+    args = parser.parse_args(argv)
+    try:
+        count = export(root, Path(args.out))
+    except (ExportError, OSError) as exc:
+        print(f"ERROR: {exc}", file=sys.stderr)
+        return 1
+    print(f"Wrote {count} questions to {args.out}")
+    return 0
+
+
+if __name__ == "__main__":
+    sys.exit(main())
diff --git a/tests/mutants_accepted.toml b/tests/mutants_accepted.toml
index 134931a..04f9288 100644
--- a/tests/mutants_accepted.toml
+++ b/tests/mutants_accepted.toml
@@ -1239,3 +1239,13 @@ reason = "No written rule fixes the exact placeholder text inside invalid_argume
 ids = [
   "025c74469e",  # local_model.py _stringify_invalid_args: other text | "<arguments exceeded maximum nesting depth>" -> '<arguments exceeded maximum nesting depth>~'
 ]
+
+[[accepted]]
+reason = "Equivalent in Python for export_demo.py: 'utf-8~' is read as utf_8, and the order inside except."
+ids = [
+  "bfc7aface9",  # export_demo.py _rows: other text | "utf-8" -> 'utf-8~'
+  "db3794e524",  # export_demo.py read_log: other text | "utf-8" -> 'utf-8~'
+  "33c32f4830",  # export_demo.py build: other text | "utf-8" -> 'utf-8~'
+  "7aecda21ad",  # export_demo.py _write: other text | "utf-8" -> 'utf-8~'
+  "2e3d735b22",  # export_demo.py main: swap order | ExportError, OSError -> OSError, ExportError
+]
diff --git a/tests/test_demo.py b/tests/test_demo.py
new file mode 100644
index 0000000..501c99c
--- /dev/null
+++ b/tests/test_demo.py
@@ -0,0 +1,114 @@
+"""The demo page shows the graded exam and nothing else (ADR 0023)."""
+import json
+import re
+import sys
+from collections import Counter
+from collections.abc import Callable
+from pathlib import Path
+
+ROOT = Path(__file__).resolve().parents[1]
+sys.path.insert(0, str(ROOT / "scripts"))
+
+import export_demo  # noqa: E402
+import grade  # noqa: E402
+
+DEMO = ROOT / "docs/demo"
+PAGE = (DEMO / "index.html").read_text(encoding="utf-8")
+README = (ROOT / "README.md").read_text(encoding="utf-8")
+INDEX = json.loads((DEMO / "data/index.json").read_text(encoding="utf-8"))
+BY_ID = {q["id"]: q for q in INDEX}
+ANALYSIS = (ROOT / "docs/exam-v2-analysis.md").read_text(encoding="utf-8")
+TALKS = {t["id"]: t["turns"] for n in range(30) for t in json.loads((DEMO / f"data/t{n:02d}.json").read_text(encoding="utf-8"))}
+
+
+def _count(**wanted: object) -> int:
+    return sum(all(q[k] == v for k, v in wanted.items()) for q in INDEX)
+
+
+ONLY_AGENT = sum(q["agent"] == "correct" != q["program"] for q in INDEX)
+ONLY_PROGRAM = sum(q["program"] == "correct" != q["agent"] for q in INDEX)
+
+
+def test_the_data_files_come_from_the_log(tmp_path: Path) -> None:
+    export_demo.export(ROOT, tmp_path)
+    expected = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
+    assert {p.name: p.read_bytes() for p in (DEMO / "data").iterdir()} == expected
+    assert len(expected) == 31
+
+
+def test_the_score_on_the_page_matches_the_results() -> None:
+    assert re.findall(r"<span>(?:Agent|Program)</span><b>(\d+)</b>", PAGE) == [
+        str(_count(agent="correct")), str(_count(program="correct")),
+    ]
+    assert f"p = {grade.mcnemar_p(ONLY_AGENT, ONLY_PROGRAM):.7f})" in PAGE
+    words = _count(words="described")
+    assert (
+        f"the program drops to {_count(words='described', program='correct')} of {words} "
+        f"while the agent stays at {_count(words='described', agent='correct')}"
+    ) in PAGE
+    assert all(q["program"] == "correct" for q in INDEX if q["right"]["status"] == "no_answer")
+
+
+def test_the_causes_on_the_page_match_the_results() -> None:
+    causes = Counter(q["cause"] for q in INDEX if q["cause"])
+    assert set(re.findall(r"^(?:const CAUSES=\[)?\['(\w+)',", PAGE, re.M)) == set(causes)
+    assert f"The agent missed {sum(causes.values())}, and more than half for the same reason" in PAGE
+    assert causes.most_common(1)[0][1] * 2 > sum(causes.values())
+
+
+def test_equal_answers_are_counted_from_the_results() -> None:
+    same = [q for q in INDEX if q["agent_said"] and q["agent_said"] == q["program_said"]]
+    assert all(q["agent"] == q["program"] == "correct" for q in same)
+    rest = len(INDEX) - len(same)
+    assert f"<b>{len(same)}</b>same answer, all of them right" in PAGE
+    assert f"<b>{rest}</b>different answers: the agent was right in {ONLY_AGENT} and the program in {ONLY_PROGRAM}" in PAGE
+    assert f"gave the same answer to {len(same)} questions, and all {len(same)} were right" in README
+
+
+def test_the_three_shortcuts_open_what_they_say() -> None:
+    assert re.findall(r'data-go="(\d{3})"', PAGE) == ["061", "148", "164"]
+    assert BY_ID["061"]["agent"] == "correct" != BY_ID["061"]["program"]
+    assert BY_ID["061"]["names"][BY_ID["061"]["program_said"]["company"]].upper().startswith("BANK OF AMERICA")
+    assert (BY_ID["148"]["cause"], BY_ID["148"]["right"]["status"], BY_ID["148"]["agent_said"]) == ("went_in_circles", "no_answer", None)
+    assert BY_ID["164"]["cause"] == "misread_scale"
+
+
+def _with(check: Callable[[dict], object]) -> set[str]:
+    return {i for i, turns in TALKS.items() if any(check(t) for t in turns)}
+
+
+def _right(ids: set[str]) -> int:
+    return sum(BY_ID[i]["agent"] == "correct" for i in ids)
+
+
+def _words(question: str) -> str:
+    return "\n".join(t["think"] + "\n" + t["text"] for t in TALKS[question] if "note" not in t)
+
+
+def test_what_the_analysis_says_about_the_conversations() -> None:
+    circles = {q["id"] for q in INDEX if q["cause"] == "went_in_circles"}
+    cut, steps = _with(lambda t: t.get("cut")), _with(lambda t: t.get("note") == "max_steps")
+    assert cut | steps == circles and (len(circles), len(cut), len(steps)) == (12, 8, 4)
+    assert sum(BY_ID[i]["right"]["status"] == "no_answer" for i in circles) == 10
+    reminded = _with(lambda t: t.get("note") == "format_retry")
+    assert len(reminded) == _right(reminded) == 10
+    for question, times in (("008", 18), ("057", 24)):
+        sentences = re.split(r"(?<=[.?!])\s+|\n+", TALKS[question][-1]["think"])
+        assert Counter(s for s in sentences if len(s) > 40).most_common(1)[0][1] == times
+
+
+def test_the_suspicion_counts_in_the_analysis() -> None:
+    none = {q["id"] for q in INDEX if q["right"]["status"] == "no_answer"}
+    said = {i for i in TALKS if re.search(r"\b(trap|trick|tests?|testing)\b", _words(i), re.I)}
+    assert f"finds {len(said)} of the 300, and {len(said & none)} of those had no answer" in ANALYSIS
+    assert (
+        f"it got {_right(said & none)} of {len(said & none)} right when those words appear "
+        f"and {_right(none - said)} of {len(none - said)} when they do not"
+    ) in ANALYSIS
+
+
+def test_the_agent_only_misses_one_kind_of_question_without_answer() -> None:
+    lines = (ROOT / "benchmark/v2/exam/specs.jsonl").read_text(encoding="utf-8").splitlines()
+    metric = {spec["id"][-3:]: spec["metric"] for spec in map(json.loads, lines)}
+    asked = Counter((metric[q["id"]], q["agent"] == "correct") for q in INDEX if q["right"]["status"] == "no_answer")
+    assert asked == {("current_ratio", True): 34, ("current_ratio", False): 11, ("total_assets", True): 25}
diff --git a/tests/test_export_demo.py b/tests/test_export_demo.py
new file mode 100644
index 0000000..606961d
--- /dev/null
+++ b/tests/test_export_demo.py
@@ -0,0 +1,141 @@
+"""Tests for scripts/export_demo.py on a tiny exam (ADR 0023)."""
+import gzip
+import hashlib
+import json
+import subprocess
+import sys
+from pathlib import Path
+
+import pytest
+
+ROOT = Path(__file__).resolve().parents[1]
+sys.path.insert(0, str(ROOT / "scripts"))
+
+import export_demo  # noqa: E402
+
+IDS = [f"v2-exam-{n:03d}" for n in range(1, 12)]
+RIGHT = {"status": "answered", "value": "5", "company": None}
+SAID = json.dumps(RIGHT | {"evidence": []})
+
+
+def _event(qid: str, kind: str, content: dict, ms: float) -> dict:
+    return {"question_id": qid, "kind": kind, "content": content, "ms": ms}
+
+
+def _events() -> list[dict]:
+    """Question 1 has every kind of event; the other ten are answered at once."""
+    first, calls = IDS[0], [
+        {"id": "a", "name": "search_accounts", "arguments": {"text": "ação"}},
+        {"id": "b", "name": "calculate", "arguments": {"expression": "2+3"}},
+        {"id": "c", "name": "read_values", "arguments": {}},
+    ]
+    events = [
+        _event(first, "model_reply", {"reasoning": "Look.", "text": "", "finish_reason": "tool_calls", "tool_calls": calls}, 1_000_060),
+        _event(first, "tool_call", {"id": "a"}, 0),
+        _event(first, "tool_result", {"id": "b", "result": {"value": "5"}}, 100),
+        _event(first, "tool_result", {"id": "a", "result": ["x"]}, 200),
+        _event(first, "model_reply", {"text": "five", "finish_reason": "length", "tool_calls": []}, 2000),
+        _event(first, "format_retry", {}, 0),
+        _event(first, "error", {}, 0),
+        _event(first, "max_steps", {}, 0),
+    ]
+    return events + [
+        _event(i, "model_reply", {"reasoning": "", "text": SAID, "finish_reason": "stop", "tool_calls": []}, 400) for i in IDS[1:]
+    ]
+
+
+def _lines(path: Path, rows: list[dict]) -> None:
+    path.parent.mkdir(parents=True, exist_ok=True)
+    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
+
+
+@pytest.fixture
+def root(tmp_path: Path) -> Path:
+    exam = tmp_path / "benchmark/v2/exam"
+    _lines(exam / "questions.jsonl", [{"id": i, "question": f"¿{i}?"} for i in IDS])
+    _lines(exam / "answers.jsonl", [{"id": i, "type": "direct", "source": "cvm", "evidence": [], **RIGHT} for i in IDS])
+    _lines(exam / "briefs.jsonl", [{"id": i, "words": "usual"} for i in IDS])
+    _lines(exam / "specs.jsonl", [{"id": i, "companies": [{"company_id": "7", "name": "Ação SA", "source": "cvm"}]} for i in IDS])
+    for folder, outcome, response in (("agente", "bad_format", ""), ("lexical_v2", "correct", SAID)):
+        results = tmp_path / "results/examen_v2" / folder
+        _lines(results / "graded.jsonl", [{"id": i, "outcome": outcome if i == IDS[0] else "correct"} for i in IDS])
+        _lines(results / "responses.jsonl", [{"id": i, "response": response if i == IDS[0] else SAID} for i in IDS])
+    raw = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in _events()).encode("utf-8")
+    log = tmp_path / "results/examen_v2/agente"
+    (log / "events.jsonl.gz").write_bytes(gzip.compress(raw))
+    (log / "events.sha256").write_text(hashlib.sha256(raw).hexdigest() + "  events.jsonl\n", encoding="utf-8")
+    (tmp_path / "docs").mkdir()
+    (tmp_path / "docs/exam-v2-causes.json").write_text(json.dumps({IDS[0]: "made_up"}), encoding="utf-8")
+    return tmp_path
+
+
+def _run(root: Path) -> int:
+    return export_demo.main(["--out", str(root / "new/data")], root=root)
+
+
+def test_the_files_hold_the_index_and_ten_conversations_each(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
+    assert _run(root) == 0
+    assert _run(root) == 0  # the folder can already be there
+    out = root / "new/data"
+    assert capsys.readouterr().out == f"Wrote 11 questions to {out}\n" * 2
+    assert sorted(p.name for p in out.iterdir()) == ["index.json", "t00.json", "t01.json"]
+    assert [q["id"] for q in json.loads((out / "t00.json").read_text(encoding="utf-8"))] == [f"{n:03d}" for n in range(1, 11)]
+    assert (out / "t01.json").read_bytes() == (
+        '[\n{"id":"011","turns":[{"sec":0.4,"think":"","text":' + json.dumps(SAID) + ',"cut":false,"calls":[]}]}\n]\n'
+    ).encode()
+    index = (out / "index.json").read_bytes()
+    assert index.count(b"\n") == 13 and b"\r" not in index and "Ação SA".encode() in index
+
+
+def test_each_question_shows_what_both_systems_did(root: Path) -> None:
+    index, traces = export_demo.build(root)
+    assert index[0] == {
+        "id": "001", "q": "¿v2-exam-001?", "type": "direct", "country": "cvm", "words": "usual",
+        "agent": "bad_format", "program": "correct", "cause": "made_up", "right": RIGHT,
+        "agent_said": None, "program_said": RIGHT, "names": {"7": "Ação SA"}, "sec": 1002, "steps": 2,
+    }
+    assert all(list(index[1][key]) == ["status", "value", "company"] for key in ("right", "agent_said", "program_said"))
+    assert (index[1]["cause"], index[1]["agent_said"], index[1]["sec"], index[1]["steps"]) == (None, RIGHT, 0, 1)
+    assert traces[0] == {"id": "001", "turns": [
+        {"sec": 1000.1, "think": "Look.", "text": "", "cut": False, "calls": [
+            {"name": "search_accounts", "args": {"text": "ação"}, "result": ["x"]},
+            {"name": "calculate", "args": {"expression": "2+3"}, "result": {"value": "5"}},
+            {"name": "read_values", "args": {}, "result": None},
+        ]},
+        {"sec": 2.0, "think": "", "text": "five", "cut": True, "calls": []},
+        {"note": "format_retry"}, {"note": "error"}, {"note": "max_steps"},
+    ]}
+
+
+def test_a_log_that_is_not_the_graded_one_stops_the_export(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
+    (root / "results/examen_v2/agente/events.jsonl.gz").write_bytes(gzip.compress(b"{}\n"))
+    assert _run(root) == 1
+    assert capsys.readouterr().err == "ERROR: events.jsonl.gz does not match events.sha256\n"
+    assert not (root / "new").exists()
+
+
+@pytest.mark.parametrize("causes", [{}, {IDS[0]: "made_up", IDS[1]: "made_up"}])
+def test_a_missing_or_extra_cause_stops_the_export(root: Path, causes: dict, capsys: pytest.CaptureFixture[str]) -> None:
+    (root / "docs/exam-v2-causes.json").write_text(json.dumps(causes), encoding="utf-8")
+    assert _run(root) == 1
+    assert "the causes do not match" in capsys.readouterr().err
+
+
+def test_a_missing_file_is_a_clear_error(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
+    (root / "docs/exam-v2-causes.json").rename(root / "moved.json")
+    assert _run(root) == 1
+    assert capsys.readouterr().err.startswith("ERROR: ")
+
+
+def test_the_output_folder_is_required(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
+    with pytest.raises(SystemExit):
+        export_demo.main([], root=root)
+    assert "--out" in capsys.readouterr().err
+
+
+def test_it_runs_from_the_command_line() -> None:
+    script = ROOT / "scripts/export_demo.py"
+    done = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, encoding="utf-8", check=True)
+    assert "Export the v2 exam log for the demo page.\n" in done.stdout
+    assert "Folder for the data files.\n" in done.stdout
+    assert export_demo.ROOT == ROOT
diff --git a/tests/test_readme.py b/tests/test_readme.py
index 23f6453..f20e2d2 100644
--- a/tests/test_readme.py
+++ b/tests/test_readme.py
@@ -3,6 +3,7 @@ import json
 import re
 import sys
 from collections import Counter
+from decimal import Decimal
 from pathlib import Path
 
 ROOT = Path(__file__).resolve().parents[1]
@@ -11,6 +12,16 @@ sys.path.insert(0, str(ROOT / "scripts"))
 import grade  # noqa: E402
 
 SYSTEMS = ("agente", "lexical_v2")
+VERDICTS = {"correct": "right", "wrong": "wrong", "gave_up": "gave up", "bad_format": "never answered"}
+CAUSES = {
+    "went_in_circles": "It went in circles and never answered",
+    "sub_total": "It read a sub-total",
+    "wrong_year": "It compared the wrong year",
+    "number_not_company": "It gave the number, not the company",
+    "misread_scale": "It misread a large number",
+    "misread_question": "It misread the question",
+    "made_up": "It made up an answer",
+}
 
 
 def _rows(path: str) -> list[dict]:
@@ -66,15 +77,15 @@ def test_the_chart_matches_the_results() -> None:
     chart = (ROOT / "docs/img/exam-v2.svg").read_text(encoding="utf-8")
     shown = re.findall(r'font-weight="700" fill="#26232a">(\d+)</text>', chart)
     assert shown == [str(_summary(n)["hits"]) for n in names]
-    assert [int(n) for n in re.findall(r"\d+", README.split("![")[1].split("]")[0])] == [300, *map(int, shown)]
+    assert [int(n) for n in re.findall(r"\d+", README.split("![Right")[1].split("]")[0])] == [300, *map(int, shown)]
 
 
 def test_every_failure_of_the_agent_has_one_cause() -> None:
     causes = json.loads((ROOT / "docs/exam-v2-causes.json").read_text(encoding="utf-8"))
     assert set(causes) == set(ANSWERS) - _hits("agente")
     table = ANALYSIS.split("| Cause | Questions |")[1].split("\n\n")[0]
-    counts = [int(n) for n in re.findall(r"^\| [^|]+ \| (\d+) \|", table, re.M)]
-    assert sorted(counts) == sorted(Counter(causes.values()).values())
+    shown = {label: int(n) for label, n in re.findall(r"^\| ([^|]+) \| (\d+) \|", table, re.M)}
+    assert shown == {CAUSES[cause]: n for cause, n in Counter(causes.values()).items()}
 
 
 def test_the_analysis_tables_match_the_results() -> None:
@@ -84,3 +95,19 @@ def test_the_analysis_tables_match_the_results() -> None:
         row = next(line for line in ANALYSIS.splitlines() if line.startswith(f"| {label} |"))
         assert row.endswith(f"| {agent['by_words'][words]['hits']} | {rules['by_words'][words]['hits']} |")
     assert f"they gave up on {rules['outcomes']['gave_up']} and got {rules['outcomes']['wrong']} wrong" in ANALYSIS
+
+
+def test_the_example_questions_come_from_the_exam() -> None:
+    ids = {r["question"]: r["id"] for r in _rows("benchmark/v2/exam/questions.jsonl")}
+    outcomes = [{r["id"]: r["outcome"] for r in _rows(f"results/examen_v2/{s}/graded.jsonl")} for s in SYSTEMS]
+    table = README.split("<!-- examples -->")[1].split("<!-- /examples -->")[0]
+    rows = re.findall(r"^\| (.+) \| (.+) \| (.+) \| (.+) \|$", table, re.M)[1:]
+    assert len(rows) == 4
+    for question, right, *verdicts in rows:
+        answer = ANSWERS[ids[question]]
+        assert verdicts == [VERDICTS[o[answer["id"]]] for o in outcomes]
+        if answer["status"] == "no_answer":
+            assert right.startswith("No answer")
+        else:
+            shown = right.removeprefix("R$").replace(",", "")
+            assert shown in (answer["value"], f"{Decimal(answer['value']):.4f}")
````
