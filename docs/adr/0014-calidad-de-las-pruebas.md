# ADR 0014 (D14)

## Contexto
Para aprobar una etapa se rompían 12 reglas a propósito y las pruebas tenían que notar 11. En las
herramientas hubo cuatro ensayos: 11, 4, 10 y 9 de 12. Cada ensayo prohíbe los errores anteriores, así
que el siguiente busca en lugares menos probados y nunca se termina. Tampoco dice qué falta: solo da
una muestra.

El código sí estaba bien. Claude leyó 79.561 filas de los ZIP por otro camino, sin DuckDB ni código del
repo, y las herramientas devolvieron exactamente lo mismo.

## Decisión
- **N1. Una lista completa en vez de una muestra.** `scripts/mutate.py` cambia una cosa a la vez con
  reglas fijas: comparaciones, condiciones, números, textos, orden de columnas, líneas borradas y partes
  del SQL. Nadie elige los cambios, y dos corridas dan la misma lista.
- **N2. Una etapa se aprueba si no queda ningún cambio pendiente.** Los que no se notan y no rompen
  nada van en `tests/mutants_accepted.toml`, con su razón. Un cambio que rompe una regla escrita en la
  tarea o en un ADR no se acepta: se escribe la prueba. La lista la revisa alguien que no la escribió: la
  primera vez, 6 de los 136 cambios que Claude había aceptado sí rompían una regla.
- **N3. Reemplaza al ensayo de 12** en las herramientas, la línea base y el agente. Esta regla se cambió
  **después** de ver que las herramientas no llegaban al mínimo. Ese mínimo no se cumplió, y los cuatro
  resultados quedan aquí.
- **N4. Las pruebas que falten las puede escribir Claude Code.** El código de una etapa lo sigue
  corrigiendo quien lo escribió.
- **N5. Qué detiene una etapa.** Un error real la detiene si da un dato, una respuesta o un puntaje
  incorrecto; si calla un error o deja un archivo a medias; si abre las respuestas o el examen; o si
  pierde parte del registro de una corrida. Los demás se anotan en `docs/pendientes.md`, con el caso que los
  muestra, y no la detienen. También se anota lo que solo pasa con dos fallos seguidos, o con algo que solo
  puede causar código de Python y nunca un JSON. Se agregó después de que la tarea 15 se detuviera por un tipo de excepción
  equivocado que ningún modelo puede provocar.

## Alternativa
- **N1.** Una herramienta externa: otra dependencia, y no cambia el SQL que va dentro del código.
- **N3.** Repetir el ensayo de 12 hasta que pase, o aceptar las herramientas con 9 de 12.
- **N5.** Que cualquier error real detenga la etapa, por pequeño que sea.

## Consecuencias
- La lista solo tiene errores de forma. Un error de otra clase, como redondear `offset` a múltiplos de
  50, no sale de estas reglas: esa prueba existe porque un ensayo lo encontró. Por eso siguen la revisión
  independiente y las comprobaciones contra los datos.
- En la línea base, los pesos, el glosario y el umbral no tienen regla que los fije. Sus cambios se
  aceptan con esa razón.

## Estado
aprobada 2026-12-24
