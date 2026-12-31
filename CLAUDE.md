# ops-agent-bench

Motor de automatización de operaciones con agentes de IA, medido contra un banco
de evaluación propio. Es general: no está atado a un país ni a un sector.
Primer caso de uso: un agente que analiza estados financieros de Brasil (CVM, DFP)
y de EE. UU. (SEC Financial Statement Data Sets), calificado contra cálculos
exactos hechos sin IA.

## Cómo se trabaja aquí
- Un paquete de trabajo a la vez. Al terminarlo, muestra la salida de la terminal
  y **detente** hasta que SOKA la revise.
- Las decisiones de arquitectura se presentan como opciones concretas para aprobar
  o rechazar. No las tomes por tu cuenta.
- Antes de escribir, descargar o borrar, muestra qué va a pasar y espera el sí.
- Cada número lleva su fuente o su medición. Nunca estimado.
- Los errores detienen la corrida. Nada de `except: pass` ni valores por defecto
  que escondan un fallo.
- No crees carpetas fuera de este repo (tampoco git worktrees). Lo temporal va en
  `data/tmp/` y se borra al terminar.
- `data/raw/` es inmutable: no se edita, no se extrae, no se sobrescribe.
- El correo de contacto de la SEC va solo en la variable `SEC_CONTACT`. Nunca en
  un archivo del repo.
- Conversación y `DIARIO.md` en español.
- Carril Antigravity: al acabarse la cuota -> esperar

## Logs y tareas
Todo queda anotado en el repo, para que Claude lo revise desde el chat sin que SOKA
pegue nada.
- Al terminar cada paquete, o si algo falla, crea `logs/AAAA-MM-DD-HHMM-<tarea>.md` con:
  comandos corridos, salida literal completa con su exit code, archivos que cambiaron,
  qué quedó sin verificar y la pregunta o decisión pendiente.
- No resumas la salida ni edites un log anterior.
- Nunca escribas ahí el correo de SOKA, contraseñas ni llaves. `logs/` va en `.gitignore`.
- Las tareas que prepara Claude llegan en `docs/tareas/NN-nombre.md`. Cuando SOKA diga
  "haz la tarea pendiente", lee la de número más alto que no tenga log, hazla y detente.
  El log de una tarea usa `NN-nombre` como `<tarea>`, para saber cuáles ya tienen log.
- Que SOKA diga "haz la tarea" aprueba solo lo que está escrito en ella. Lo demás se
  pregunta como siempre.

## Comandos (PowerShell)
Primero se activa el entorno. Sin eso, `python` abre el alias de Microsoft Store.
```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest
python scripts/data.py plan                 # consulta los servidores, no escribe
python scripts/data.py download --confirm   # descarga, verifica y congela
python scripts/data.py verify               # revisa lo que ya está en disco
python scripts/mutate.py scripts/tools.py --tests tests/test_tools.py tests/test_store_and_tools_rules.py
```
`--source cvm` o `--source sec` limita a una fuente. Requiere Python 3.11+.

## Decisiones
[docs/adr/](docs/adr/README.md)

## Medido en los datos de la CVM (2026-12-23)
Sobre los ZIP con SHA-256 `0b0182b1…` (2024) y `fd3336ca…` (2025):
- 5 empresas por año tienen filas repetidas 2 o 3 veces. 43 claves repetidas traen
  datos distintos (17 en 2024, 26 en 2025). La lista queda en `data/manifest.json`.
- `ESCALA_MOEDA` mezcla `MIL` y `UNIDADE`: 8 de 467 balances consolidados de 2024
  están en unidades. Ignorarla da un error de 1.000 veces.
- La utilidad neta consolidada suele ser la cuenta 3.11, pero en algunas empresas
  es la 3.09.
- Activo (BPA cuenta 1) = pasivo + patrimonio (BPP cuenta 2) en 2.288 de 2.288
  balances. El script todavía no lo revisa.

## Medido en los datos de la SEC (2026-12-23)
Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
- 6.169 informes, 4.262 de ellos 10-K; 4.181 de esos 10-K son del año fiscal 2025.
- `Assets` = `LiabilitiesAndStockholdersEquity` en 4.117 de los 4.118 10-K que traen ambas
  etiquetas en USD a la fecha del informe. En el otro difieren en USD 1.000.
- Los archivos usan comillas alrededor de los textos que traen un tabulador o comillas
  (ADR 0006).
- 1 informe tiene 17 claves repetidas en `num.txt`, 16 con `value` distinto:
  `0001918712-26-000018`. Se excluye por D4.
- 1.204 filas de `pre.txt` tienen `stmt` vacío, aunque el PDF de la SEC dice que nunca lo
  está. El `readme.htm` del ZIP dice lo mismo que el PDF.

## Sin verificar
- No se sabe por qué `0001918712-26-000018` repite claves.

## Metas (publicación: 24 de enero de 2027)
- [x] **0. Repo + descarga y verificación de CVM y SEC.** Se cierra cuando
      `download --confirm` y `verify` pasen con ambas fuentes. Cerrada el 2026-12-23.
- [x] 1. Banco de pruebas pre-registrado (preguntas, respuestas exactas, criterio de acierto). `v1` cerrado el
      2026-12-24 y `v2` el 2026-12-28.
- [x] 2. Línea base sin IA. Cerrada el 2026-12-28 con `lexical_v2`.
- [x] 3. Agente con registro de cada ejecución. Cerrada el 2026-12-29, congelado con `Qwen4-35B-A3B`.
- [x] 4. Evaluación del agente contra la línea base. Cerrada el 2026-12-31 con el examen de `v2`.
- [ ] 5. Publicación (README, resultados, demo).

## Estado (2026-12-31)
- Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
- CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
- `main` tiene todo lo aprobado. Hay una copia en un repositorio **privado** de GitHub, `soka-js/ops-agent-bench` (ADR 0017, A9): al cerrar una
  tarea se suben `main` y la rama de trabajo. Nunca `--force`, y no se hace público sin el sí de SOKA.
- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
  [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
  [ADR 0009](docs/adr/0009-generacion-del-banco.md).
- **Banco v1 congelado** en `benchmark/v1/`: 200 preguntas de examen y 40 de ajuste. No se edita;
  un cambio crea `v2`. `tests/test_benchmark_v1.py` fija los SHA-256 y lo reconstruye.
- La respuesta exacta tiene dos cálculos independientes, `scripts/calc.py` (Antigravity) y
  `scripts/calc_sql.py` (Claude Code). Coinciden en 4.620 empresas y 49.417 valores.
- **Banco v2 congelado** en `benchmark/v2/`: 300 de examen y 60 de ajuste, con otra redacción y cinco tipos difíciles
  ([ADR 0015](docs/adr/0015-banco-v2.md) y [ADR 0016](docs/adr/0016-congelar-y-calificar-v2.md)). El examen se escribió a ciegas: quien dirigía solo vio ids, códigos y conteos hasta que se calificó.
- **Calificador** en `main`: `scripts/grade.py` ([ADR 0010](docs/adr/0010-calificador.md)), para `v1` y `v2`.
- **Almacén y herramientas** en `main`: `scripts/store.py` y `scripts/tools.py`
  ([ADR 0011](docs/adr/0011-datos-y-herramientas.md)). El almacén se reconstruye en `build/`.
- **Línea base** en `main`: `scripts/baseline.py`. Acierta 40 de 40 en ajuste, pero solo con la redacción de
  las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)). Para `v2` está `scripts/lexical_v2.py`: acierta 19 de
  las 20 que no vio quien la ajustó, y quedó congelada ([ADR 0017](docs/adr/0017-linea-base-y-agente-en-v2.md)).
- **Agente** en `main`: `scripts/agent.py` ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)) y `scripts/local_model.py`, que habla con un modelo abierto en
  este PC, con Magnitude, sin costo ([ADR 0018](docs/adr/0018-modelo-local-y-examen.md)). Va `Qwen4-35B-A3B`: con el aviso de
  formato ([ADR 0019](docs/adr/0019-formato-y-huellas.md)) acierta las 40 de ajuste, y 20 de las 20 reservadas, que se midieron una sola vez con el agente ya congelado
  ([ADR 0020](docs/adr/0020-congelar-el-agente.md)).
- Errores conocidos que no detienen nada: `docs/pendientes.md`.
- **Calidad de las pruebas:** `scripts/mutate.py` cambia una cosa a la vez en un script y las pruebas
  tienen que notarlo ([ADR 0014](docs/adr/0014-calidad-de-las-pruebas.md)). Reemplaza los ensayos de 12.
- **Examen de `v2`, corrido una sola vez el 2026-12-31** ([ADR 0021](docs/adr/0021-plan-del-examen.md)): el agente acierta 278 de 300 y `lexical_v2` 238 de 300
  (McNemar exacta, p = 0,0000086). Gana el agente. Cada corrida queda en `results/exam_runs.jsonl`.
- El agente y la línea base solo pueden ver `questions.jsonl`. Nada que corra un agente debe
  tener acceso al resto de `benchmark/`.
- DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
- Carril de Antigravity preparado en el disco: `AGENTS.md` y `.agents/`, copiados de
  `claude-biblioteca` y fuera de git. Primera corrida, tarea 06: 10,1 minutos y la cuota de Gemini
  pasó de 99 % a 92,4 %.

## Siguiente paso
La publicación ([ADR 0022](docs/adr/0022-publicacion.md)). Ya están el README, el análisis de los fallos, la licencia, la demo en `docs/demo/` y las pruebas automáticas
([ADR 0023](docs/adr/0023-demo-y-pruebas-automaticas.md)). Faltan los pasos que hace SOKA en GitHub: la versión `v1.0` con los tres ZIP, hacer público el repositorio y activar Pages en `docs/`. La meta 5 se cierra cuando la
demo y los enlaces del README abran sin sesión. El agente, `lexical_v2`, el calificador y el banco no cambian.
