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
