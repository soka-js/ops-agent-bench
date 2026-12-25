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
