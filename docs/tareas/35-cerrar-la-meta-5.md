# Tarea 35: cerrar la meta 5

Preparada por Claude desde el chat el 2026-12-31. SOKA hizo público el repositorio, publicó `v1.0` con los tres ZIP y encendió GitHub Pages. Claude lo comprobó sin sesión: clon, pruebas, descarga con las
mismas huellas, almacén, 59 de 60 con las reglas, demo y enlaces.

**Qué aprueba SOKA al pedirte esta tarea:** poner `CLAUDE.md` al día y subir ese cambio a `main`, que ahora es público.

**No aprueba** nada más. **El reloj:** 15 minutos.

1. Estás en `main`, en `f0720cb`. `git status --short` solo muestra esta tarea.
2. Aplica el diff con `git apply`. SHA-256 de `CLAUDE.md` después: `613fb8232cb677e239834c1ed44ae44c9f72c280cff36a4b240eead91cd2a71e`.
3. `python -m pytest`: 1.604 pasan.
4. `git add CLAUDE.md docs/tareas/35-cerrar-la-meta-5.md`, `revision.py` con esa lista e `historial.py`. `privado.py` ya no aplica: no lo corras. Mensaje: `Close the publication stage`.
5. `git push origin main` y compara con `git ls-remote origin`.
6. Log `logs/AAAA-MM-DD-HHMM-35-cerrar-la-meta-5.md`, corto. Después, detente.

## Diff
````diff
diff --git a/CLAUDE.md b/CLAUDE.md
index 13291e2..ab5ad77 100644
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -86,13 +86,13 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
 - [x] 2. Línea base sin IA. Cerrada el 2026-12-28 con `lexical_v2`.
 - [x] 3. Agente con registro de cada ejecución. Cerrada el 2026-12-29, congelado con `Qwen4-35B-A3B`.
 - [x] 4. Evaluación del agente contra la línea base. Cerrada el 2026-12-31 con el examen de `v2`.
-- [ ] 5. Publicación (README, resultados, demo).
+- [x] 5. Publicación (README, resultados, demo). Cerrada el 2026-12-31: repositorio público, versión `v1.0` con los datos congelados y demo en GitHub Pages.
 
 ## Estado (2026-12-31)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
-- `main` tiene todo lo aprobado. Hay una copia en un repositorio **privado** de GitHub, `soka-js/ops-agent-bench` (ADR 0017, A9): al cerrar una
-  tarea se suben `main` y la rama de trabajo. Nunca `--force`, y no se hace público sin el sí de SOKA.
+- `main` tiene todo lo aprobado. Está en GitHub, `soka-js/ops-agent-bench`, **público desde el 2026-12-31**: subir algo es publicarlo, y la demo se
+  actualiza sola con cada cambio de `docs/` en `main`. Solo se sube `main`, cuando SOKA aprueba la tarea, y antes pasan `revision.py` e `historial.py`. Nunca `--force`.
 - Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
   [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
   [ADR 0009](docs/adr/0009-generacion-del-banco.md).
@@ -125,6 +125,5 @@ Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-La publicación ([ADR 0022](docs/adr/0022-publicacion.md)). Ya están el README, el análisis de los fallos, la licencia, la demo en `docs/demo/` y las pruebas automáticas
-([ADR 0023](docs/adr/0023-demo-y-pruebas-automaticas.md)). Faltan los pasos que hace SOKA en GitHub: la versión `v1.0` con los tres ZIP, hacer público el repositorio y activar Pages en `docs/`. La meta 5 se cierra cuando la
-demo y los enlaces del README abran sin sesión. El agente, `lexical_v2`, el calificador y el banco no cambian.
+Ninguno pendiente. Ideas para otra etapa, cada una con su ADR: preguntas escritas por personas, un límite para que el agente no dé vueltas, y otro caso de uso. El examen de `v2` ya
+está usado, así que medir una versión nueva necesita preguntas nuevas. El agente, `lexical_v2`, el calificador y los bancos no cambian.
````
