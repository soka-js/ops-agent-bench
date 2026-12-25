# Pendientes

Errores reales que no detienen una etapa (ADR 0014, N5). Cada uno trae el caso que lo muestra.

## Etapa B: almacén y herramientas

### P1. Un argumento de más cuyo nombre no se puede escribir como texto no da `ToolError`
- **Dónde:** `scripts/tools.py`, `_validate_args`.
- **Caso:** `box.call("calculate", {"expression": "1", 10**5000: 2})` da
  `ValueError: Exceeds the limit (4300 digits) for integer string conversion`. Con un objeto cuyo
  `__str__` falla, sale ese mismo error.
- **Regla:** la tarea 11 pide `ToolError` si sobra un argumento.
- **Por qué no detiene:** solo lo causa código de Python. En JSON los nombres siempre son texto.

### P2. Un motivo inexacto en `tests/mutants_accepted.toml`
- **Dónde:** el grupo de `cf065fc7ce`, `0537867f8d`, `74de632dbc` y `4c637adc5d`. Dice que esos cambios
  solo importan cuando Python corre con `-P`.
- **Caso:** con cualquiera de los cuatro, `python -c "from scripts import store; store.data.sha256"`, desde
  una carpeta que tiene `data/`, da `AttributeError: module 'data' has no attribute 'sha256'`. Sin el
  cambio, funciona.
- **Por qué no detiene:** ninguna regla pide importar `store` así, y falla con ruido. Falta corregir el
  texto del motivo.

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

**P5 y P6 están por decidir.** Por la letra de N5 pierden parte del registro, y eso detiene. El revisor los dejó en
"se anota" porque hacen falta dos muertes seguidas o una entrada que casi no puede darse. Decide SOKA.

### P5. Dos muertes seguidas pueden perder el trozo de una línea cortada
- **Dónde:** `scripts/agent.py`, `_load_resume_state` quita el trozo del archivo antes de que `run_agent` lo guarde en
  `run.json`.
- **Caso:** el proceso muere a media línea de `events.jsonl` y vuelve a morir al retomar, entre esos dos pasos. El
  trozo ya no está en `events.jsonl` y `resumed` sigue vacío. La tercera vez termina bien y con las mismas respuestas.
- **Arreglo:** guardar `run.json` primero.

### P6. Argumentos que no se pueden escribir como JSON detienen la corrida sin dejar un `error`
- **Dónde:** `scripts/agent.py`, `_sanitize_reply` y `record_event`.
- **Caso:** una clave que es una tupla da `TypeError`; 1.500 niveles de anidamiento, `RecursionError`. La corrida se
  detiene a la vista, pero esa respuesta del modelo y sus tokens no quedan en ningún archivo. Con las claves `1` y
  `"1"` a la vez, la línea queda con una clave repetida y la corrida no se puede retomar.
- Las claves que no son texto no pueden venir de un JSON.

### P7. Si no se puede escribir un evento, el total lo cuenta igual
- **Caso:** con un `PermissionError` en `events.jsonl`, la corrida se detiene y `run.json` queda con `steps: 1` sin ese
  evento. Al retomar se recalcula.

### P8. Con `events.jsonl` borrado y sin respuestas, `--resume` empieza los totales de cero sin avisar
- Un corte del proceso no produce ese estado: hay que borrar el archivo a mano.

### P9. `test_h1_real_cut_after_every_write_point` comprueba menos de lo que dice
- El corte es una excepción, no una muerte del proceso, y faltan las dos últimas escrituras. Matar el proceso de verdad
  sí se probó, fuera de las pruebas, y las respuestas salen iguales.

### P10. Dos motivos imprecisos en `tests/mutants_accepted.toml`
- El de `sys.path` de `agent.py` omite `-I` y la importación desde otro módulo. El de `reconfigure` no vale del todo
  para `a2ddff422d`.

## Antes de la primera corrida con un modelo real

### P11. Un agente no puede saber el nombre de la fuente de la SEC
- **Dónde:** `scripts/grade.py` pide `sec-fsds-2026q1` en la evidencia. Ni el prompt ni las herramientas lo dicen: las
  filas de la CVM traen `source_id` y las de la SEC no.
- **Caso:** las respuestas de `lexical` con `sec` como fuente siguen en 40 de 40 aciertos, pero su evidencia baja de 30
  de 30 a 15 de 30.
- El acierto no cambia. La medida de evidencia saldría mal para cualquier agente.
