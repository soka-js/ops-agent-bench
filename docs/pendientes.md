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

## Banco `v2`

### P18. `build_specs_v2.py` no revisa que `restated.csv` esté completo ni que sus filas sean conocidas
- **Dónde:** `scripts/build_specs_v2.py`, `load_restated_data`.
- **Caso:** una fila con una empresa o una métrica desconocida, o con una columna de más, se acepta sin aviso y no cambia
  la salida. Un archivo cortado dentro del último número se lee con esa cifra mal.
- **Por qué no detiene:** solo pasa si alguien altera el archivo a mano. `restated.py` ya no lo deja a medias, y el
  `restated.csv` usado es idéntico al que calcula `restated_sql.py`.

### P19. Una fila corta da un error de Python en vez de `FAIL`
- **Caso:** en `restated.csv`, `TypeError`; en un CSV de la CVM, `IndexError` en `scripts/restated.py`.
- **Por qué no detiene:** el programa se detiene, se ve el error y no escribe nada. Los ZIP están fijados por SHA-256.

### P20. Una fila repetida en `companies.csv` o en `facts.csv` no se nota
- **Dónde:** `load_calc_data`, en `scripts/build_benchmark.py`. Con una empresa repetida, una pregunta de contar puede
  traerla dos veces; con un dato repetido, gana el último.
- **Por qué no detiene:** los dos archivos están congelados en `benchmark/v1/inputs/`, con su SHA-256 en una prueba.

### P21. La carpeta que crea `build_specs_v2.py` no hereda los permisos de Windows
- **Dónde:** `scripts/build_specs_v2.py`, `build_specs`. `tempfile.mkdtemp` crea la carpeta con permisos cerrados y el
  cambio de nombre los conserva.
- **Caso:** en `icacls`, la salida solo da acceso a `SYSTEM`, a los administradores y al dueño. `restated.csv` sí hereda.
- **Por qué no detiene:** los bytes son los mismos y quien la crea la puede leer. Revisarlo antes de congelar el banco.

### P22. Si el proceso muere a media escritura, queda una carpeta `.specs_v2_tmp_*` junto a `--out`
- **Caso:** también queda si fallan la escritura y la limpieza, y entonces el `FAIL` no la nombra. Trae preguntas y
  respuestas del examen, y `.gitignore` solo cubre `build/`.
- **Por qué no detiene:** `--out` no se crea, así que nada parece bueno, y todas las corridas escriben en `build/`.

## Antes de la primera corrida con un modelo real

### P15. Si solo uno de los dos tokens es malo, también se pierde el bueno
- **Dónde:** `scripts/agent.py`, `_validate_usage`.
- **Caso:** con `Usage(900, None)` la corrida se detiene y deja un `error`, pero los 900 no quedan en ningún archivo ni
  en la suma.
- **Por qué no detiene hoy:** solo código de Python crea un `Usage`. Con un proveedor real, haría que el costo saliera
  más bajo de lo que fue.
