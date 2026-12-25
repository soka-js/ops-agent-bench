# Tarea 18: el nombre de la fuente y unir el agente a `main`

Preparada por Claude desde el chat el 2026-12-25, después de revisar el log de la 1:38. K6 quedó en espera por
un descuido de la tarea 17: faltaba `tests/test_baseline.py` en los archivos permitidos. Esta vez Claude hizo
K6 en una copia y miró qué pruebas fallan. Son tres, una en cada uno de estos archivos: `tests/test_baseline.py`,
`tests/test_store.py` y `tests/test_tools.py`.

**Qué aprueba SOKA al pedirte esta tarea:**
1. **K6 del ADR 0011**, con permiso para cambiar `tests/test_baseline.py`, solo en su almacén inventado.
2. **P14:** si un modelo devuelve tokens que no son números, la corrida se detiene y deja un `error`, como en P6.
3. **Una aclaración en el prompt:** que `source`, en la evidencia, es el `source_id` de las filas usadas.
   Ningún modelo real ha usado todavía ese prompt.
4. **Unir `agente` a `main`**, en local y sin push, si pasa todo el paso 3.

**No aprueba:** hacer push, correr el examen, hacer un banco `v2`, ni elegir modelo, presupuesto o llave.

Rigen los límites de la tarea 09. No empieces el paso 2 si `-SoloCuota` muestra menos de 45 % en Gemini. SOKA no
está: no esperes revisión entre pasos. Si una lista de archivos se queda corta, puedes ampliarla **solo** con
archivos de `tests/`, y solo para que coincidan con lo aprobado aquí. Anótalo en el log.

## 1. Preparación
1. Estás en `agente`, en `810dce2`. `main` está en `5c182af`. No hay remoto. `git status --short` solo muestra
   esta tarea. Si algo no coincide, detente.
2. Haz un commit con esta tarea: `Specify the SEC source name and the last agent fixes`.

## 2. La ronda con Antigravity
Mira la cuota. Sigue la conversación `faf2f33e-061a-4862-84c1-74d58a26a7b8` con este texto. Si ya no existe,
empieza una nueva y agrégale la tarea 13.

```text
Tercera ronda. Rama agente. Rigen las mismas reglas de la tarea 13: no abras benchmark/v1/exam/ ni logs/, no
toques main, sin push, un solo commit y git status vacío al final.

Archivos permitidos: scripts/store.py, scripts/tools.py, scripts/agent.py, prompts/agent_v1.md,
tests/test_store.py, tests/test_tools.py, tests/test_store_and_tools_rules.py, tests/test_baseline.py,
tests/test_agent.py y tests/mutants_accepted.toml. En tests/test_baseline.py cambia solo el almacén
inventado, para que sec_sub tenga la columna nueva. No toques build/store.duckdb.

1. K6 del ADR 0011. La tabla sec_sub del almacén tiene una columna más, source_id, con el id del archivo en
   config/sources.toml. Las demás columnas no cambian. Cada fila de la SEC en get_values trae source_id,
   tomado de esa columna. No escribas ese nombre en tools.py. Si el almacén no tiene la columna, falla: sin
   valor por defecto. Actualiza la descripción de get_values, sin consejos. No cambian el orden, el total ni
   las demás claves.
2. P14 de docs/pendientes.md. Si input_tokens u output_tokens no son enteros mayores o iguales que cero (un
   bool no cuenta como entero), la corrida se detiene con un hecho error, igual que en P6: el tipo de error y
   las herramientas que pidió el modelo. Los tokens que no son números no se guardan ni se suman. La corrida
   se puede retomar.
3. En prompts/agent_v1.md, donde describe evidence, aclara que "source" es el source_id de las filas usadas.
   No cambies nada más del prompt.

Primero escribe la prueba que falla y después el arreglo. Corre todas las pruebas y estas tres, hasta que
digan 0 pending:
  python scripts/mutate.py scripts/store.py --tests tests/test_store.py tests/test_store_and_tools_rules.py
  python scripts/mutate.py scripts/tools.py --tests tests/test_tools.py tests/test_store_and_tools_rules.py
  python scripts/mutate.py scripts/agent.py --tests tests/test_agent.py
En tests/mutants_accepted.toml puedes agregar grupos, y quitar o reemplazar solo los ids de líneas que
cambiaste.
```

## 3. Comprobar
1. Alcance, bitácora, `pytest` y las tres corridas de `mutate.py`: `0 pending`.
2. Construye el almacén nuevo en `build/store_nuevo.duckdb`. Compara las cuatro tablas con el actual, sin contar
   `source_id`: ninguna fila de más ni de menos. Si coincide, reemplaza `build/store.duckdb`.
3. Las revisiones de B y D de la tarea 09 y la de C de la tarea 14: `ACEPTADO` las tres.
4. `floor`, `lexical` y `lexical` sin glosario en `dev`: idénticas, byte a byte, a las de `build/baseline/`.
5. Una fila real de la SEC trae `source_id` igual a `sec-fsds-2026q1`, lo que pide `scripts/grade.py`.
6. Un subagente que no escribió el código revisa **solo lo que cambió**, y lo clasifica con N5.
7. Si algo falla o queda algo que detiene, haz **una** ronda más. Si sigue, detente sin unir nada.

## 4. Cerrar la etapa D y unir
1. Quita P11 y P14 de `docs/pendientes.md` y aplica el diff del final a `CLAUDE.md`. Antes:
   `57bd1f7a7f95c6979a691999aee589a18c363694f96d786a772bacc0ea355aa5`. Después:
   `59d83ab01897664c8a9f3c3a8a6a45bd2b0fade96ad5650d62d5fdb6817647fc`. Commit: `Close the agent loop stage`.
2. `git switch main` y `git merge --ff-only agente`. Si no es un avance directo, detente. Corre `pytest` en `main`.
3. `python scripts/data.py verify`. Sin remoto, `benchmark/v1/` intacto y sin `results/exam_runs.jsonl`.
4. Log `logs/AAAA-MM-DD-HHMM-18-fuente-y-unir.md`, con la cuota antes y después. Después, detente.

## Diff
```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -103,7 +103,7 @@
   ([ADR 0011](docs/adr/0011-datos-y-herramientas.md)). El almacén se reconstruye en `build/`.
 - **Línea base** en `main`: `scripts/baseline.py`. Acierta 40 de 40 en ajuste, pero solo con la redacción de
   las plantillas ([ADR 0012](docs/adr/0012-linea-base.md)).
-- **Ciclo del agente** en la rama `agente`: `scripts/agent.py`, con un modelo simulado
+- **Ciclo del agente** en `main`: `scripts/agent.py`, con un modelo simulado
   ([ADR 0013](docs/adr/0013-ciclo-del-agente.md)).
 - Errores conocidos que no detienen nada: `docs/pendientes.md`.
 - **Calidad de las pruebas:** `scripts/mutate.py` cambia una cosa a la vez en un script y las pruebas
@@ -117,6 +117,5 @@
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Tarea 17: cerrar el ciclo del agente. Falta que SOKA decida si se hace un banco `v2` con preguntas
-redactadas de otra forma y, después, el proveedor, el modelo, el presupuesto y dónde vive la llave. El
-examen no se corre antes de eso.
+Falta que SOKA decida si se hace un banco `v2` con preguntas redactadas de otra forma y, después, el
+proveedor, el modelo, el presupuesto y dónde vive la llave. El examen no se corre antes de eso.
```

FIN DE LA TAREA
