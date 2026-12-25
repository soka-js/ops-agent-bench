# Pendientes

Errores reales que no detienen una etapa (ADR 0014, N5). Cada uno trae el caso que lo muestra.

## Etapa C: línea base

### P3. Una fecha rota en una fila de la CVM se puede contestar como `no_answer`
- **Dónde:** `scripts/baseline.py`, `_filter_cvm_rows`. La fila se descarta porque la fecha no coincide, antes de
  revisar si es una fecha.
- **Caso:** `v1-dev-006` con `period_end` = `2025-13-99`, o con ese `period_start` en un saldo, da `no_answer`. Sin
  alterar, da `48487647000`.
- **Por qué no detiene:** ninguna función se traga un error, solo no encuentra la fila. El almacén actual tiene 0
  fechas inválidas en `DT_INI_EXERC` y en `DT_FIM_EXERC`.

### P4. Si no se puede borrar el archivo temporal, queda en la carpeta
- **Dónde:** `scripts/baseline.py`, `_write_output_safely`.
- **Caso:** con un `unlink` que lanza `PermissionError`, la corrida sale con 1 y queda un `.baseline_tmp_*` junto a
  `--out`.
- **Por qué no detiene:** el error se ve y `--out` está completo o no existe, nunca a medias.

## Etapa D: ciclo del agente

### P7. Si no se puede escribir un evento, el total lo cuenta igual
- **Caso:** con un `PermissionError` en `events.jsonl`, la corrida se detiene y `run.json` queda con `steps: 1` sin ese
  evento. Al retomar se recalcula.

### P8. Con `events.jsonl` borrado y sin respuestas, `--resume` empieza los totales de cero sin avisar
- Un corte del proceso no produce ese estado: hay que borrar el archivo a mano.

### P9. `test_h1_real_cut_after_every_write_point` comprueba menos de lo que dice
- El corte es una excepción, no una muerte del proceso, y faltan las dos últimas escrituras. Matar el proceso de verdad
  sí se probó, fuera de las pruebas, y las respuestas salen iguales.

### P12. Un segundo corte con el mismo trozo no queda en `resumed`
- **Dónde:** `scripts/agent.py`, `_load_resume_state`. Compara el trozo solo con la última entrada de `resumed`.
- **Caso:** el proceso muere a media línea, se retoma y vuelve a morir dejando exactamente el mismo trozo. Queda uno
  solo. Pasó en 46 de 3.000 casos de dos muertes; las respuestas y los totales salieron bien en todos.
- Con tres muertes seguidas, las dos últimas entre `run.json` y la reparación, el trozo queda guardado dos veces.

### P13. Dos estados que solo se crean a mano o desde Python
- Si a la última entrada de `resumed` le falta `dropped`, `--resume` da `KeyError`. Ninguna versión la escribe así.
- Las claves `"\ud83d\ude00"`, como dos caracteres sueltos, y el emoji se escriben igual: la corrida termina y luego no
  se puede retomar. Leídas de un JSON son una sola clave.

### P16. Ninguna prueba nota si la descripción de `get_values` deja de decir que las filas de la SEC traen `source_id`
- **Dónde:** `tests/test_tools.py`, `test_tools_definitions_and_accurate_neutral_descriptions`. Pasa también con el
  `tools.py` anterior, porque la palabra ya estaba en la parte de la CVM. Que las filas lo traigan sí se prueba.

### P17. `store.py` no nota una columna `SOURCE_ID`, en mayúsculas, en `sub.txt`
- **Caso:** el almacén se construye y queda con una columna de más. `source_id` sigue siendo correcto. Solo pasaría con
  un ZIP nuevo de la SEC que cambie el formato.

## Antes de la primera corrida con un modelo real

### P15. Si solo uno de los dos tokens es malo, también se pierde el bueno
- **Dónde:** `scripts/agent.py`, `_validate_usage`.
- **Caso:** con `Usage(900, None)` la corrida se detiene y deja un `error`, pero los 900 no quedan en ningún archivo ni
  en la suma.
- **Por qué no detiene hoy:** solo código de Python crea un `Usage`. Con un proveedor real, haría que el costo saliera
  más bajo de lo que fue.
