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

## Antes de la primera corrida con un modelo real

### P11. Un agente no puede saber el nombre de la fuente de la SEC
- **Dónde:** `scripts/grade.py` pide `sec-fsds-2026q1` en la evidencia. Ni el prompt ni las herramientas lo dicen: las
  filas de la CVM traen `source_id` y las de la SEC no.
- **Caso:** las respuestas de `lexical` con `sec` como fuente siguen en 40 de 40 aciertos, pero su evidencia baja de 30
  de 30 a 15 de 30.
- El acierto no cambia. La medida de evidencia saldría mal para cualquier agente.

### P14. Una respuesta con los tokens en `null` detiene la corrida sin dejar un `error`
- **Dónde:** `scripts/agent.py`, `_call_model_with_retry` revisa el texto y las herramientas pedidas, no `usage`.
- **Caso:** con `Usage(None, None)` da `TypeError`, no se guarda la respuesta y `run.json` queda con `steps: 1` sin ese
  evento. La corrida se puede retomar.
- **Por qué no detiene hoy:** solo código de Python crea un `Usage`. Cuando exista el adaptador de un proveedor, un
  `null` en su JSON podría llegar hasta aquí: el adaptador tiene que revisarlo.
