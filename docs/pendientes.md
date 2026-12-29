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

### P22. Si el proceso muere a media escritura, queda una carpeta `.specs_v2_tmp_*` junto a `--out`
- **Caso:** también queda si fallan la escritura y la limpieza, y entonces el `FAIL` no la nombra. Trae preguntas y
  respuestas del examen, y `.gitignore` solo cubre `build/`.
- **Por qué no detiene:** `--out` no se crea, así que nada parece bueno, y todas las corridas escriben en `build/`.

### P23. `check_questions_v2.py` busca el nombre como parte del texto, no como palabra entera
- **Caso:** con `VERICEL CORP`, la pregunta puede decir `Vericel Corporation` y no sale `name`. Igual con `RAIA S.A.` dentro
  de `ULTRARAIA S.A.`.
- **Por qué no detiene:** `reading` compara los nombres completos, y ahí sale `companies` si el lector copia lo que dice la
  pregunta. En las 60 de ajuste no pasó.

### P24. Otras formas de escribir lo mismo que las comprobaciones de texto no notan
- **`start`:** la puntuación queda pegada a la palabra: `now:`, `now -` y `now;` cuentan como inicios distintos.
- **`company_id` en `D`:** no nota un CNPJ sin puntos, un CIK con ceros a la izquierda ni `CNPJs`. En `D` el encargo no trae el
  número.
- **`month`:** `30Jun2025` se marca aunque está bien, y `May I have` cuenta como el mes de mayo. Hoy todos los cierres son
  el 31 de diciembre.
- **`iso_date` y `phrase`:** no notan `2025/12/31`, una raya en vez de guion, ni un espacio invisible dentro de la frase.
- **Por qué no detiene:** siguen la letra de la tarea 20 y ninguna cambia una respuesta.

### P25. Un carácter sustituto suelto (`\ud800`) en un id o un nombre da un error de Python en vez de `FAIL`
- **Dónde:** `scripts/build_briefs_v2.py` y `scripts/check_questions_v2.py`, al escribir.
- **Por qué no detiene:** el error se ve, no queda `--out` ni un temporal, y no muestra contenido.

### P26. Quien escribe y quien lee las preguntas reciben las reglas del repo, aunque trabajen en una carpeta aparte
- **Quien escribe:** Antigravity, también con `-Proyecto` en `build/redaccion_v2/`. Se deduce, la bitácora no lo dice: antes de
  abrir otra cosa que su tarea buscó `docs/adr/0007` y `0008`, los dos que `AGENTS.md` nombra como especificación. Los buscó
  dentro de su carpeta y no existían. No abrió nada fuera de ella.
- **Quien lee:** a un subagente de Claude Code le llega solo el `CLAUDE.md`, con el nombre del repo. Está en su registro.
- **Por qué no detiene:** ninguno de los dos archivos trae encargos, preguntas ni respuestas. Decidir antes de escribir las de
  examen si se acepta o se corren desde una carpeta que no los cargue.

### P28. Formas que `words`, `steps` y `filing` no distinguen
- **`words` deja pasar en `described`:** `R.O.A.`, `equities`, `shareholder's funds` y `net losses`.
- **`words` con dos cifras:** en `other_name`, una sola frase puede contar para las dos, como `net profit margin` para la utilidad y el
  margen. Ninguna pareja de cifras que usa el generador cae en esto.
- **`words` marca un nombre de la tabla:** `balance sheet total` junto a `equity to total assets`, porque ahí está el nombre habitual
  `total assets`. Con `equity-to-assets` pasa. Afecta a las parejas de activo total con razón de patrimonio o rentabilidad.
- **`steps` marca sin ser un paso** una frase que termina en un número de una cifra, como `June 5. Then` o `$5. Then`.
- **`filing` marca sin ser una presentación** `filing my story` y `R$ 10 k`, y deja pasar `10K` y `10-K405`.
- **Por qué no detiene:** siguen la letra de las tareas 21 y 23 y ninguna cambia una respuesta. Las que pasan se ven al leer las
  preguntas, y las que se marcan sin razón solo cuestan una reescritura.

### P29. Cambios en `filing` y `words` que ninguna prueba nota
- **Dónde:** `scripts/check_questions_v2.py`.
- **`filing`:** no revisarlo en `count`, en `two_step` y `trap`, en el bloque `R` o en las empresas de la CVM, y agregar un término a la
  lista. Tampoco se compara la lista con la regla 11 de `prompts/v2_writer.md`.
- **`words`:** mirar en `described` los otros nombres de cualquier métrica, y borrar el apóstrofo en vez de cambiarlo por un espacio.
- **Por qué no detiene:** el código de hoy hace lo correcto. Falta la prueba que lo cuide si alguien lo cambia.

### P31. La tolerancia de un cálculo falla con un valor esperado de muchas cifras y muy pequeño
- **Dónde:** `scripts/grade.py`, `_expected_prec_and_exp`.
- **Caso:** con `1.11111111111111111111111111111E-25` esperado, la respuesta esperado + 0,0001 sale `wrong` y debería ser `correct`.
- **Por qué no detiene:** el valor esperado sale de los archivos congelados, no del modelo. Se probó el límite exacto en las 33.460
  razones de `v1` y `v2` y ninguna sale mal: tienen como máximo 17 cifras, y la
  primera cifra está en 10⁻⁵ o más arriba. El «minimum exponent -5» de `tests/mutants_accepted.toml` es ese exponente ajustado; el último
  decimal llega a 10⁻¹⁰.

### P32. Una lista donde va un texto da `TypeError` y no el mensaje de error
- **Dónde:** `scripts/grade.py`, `_load_specs` (`first_metric`) y `_load_summary_header` (`benchmark`).
- **Caso:** `compare` con `"benchmark": ["v2"]` en un `summary.json` se cae con `TypeError` en vez de `FAIL` con el archivo.
- **Por qué no detiene:** se detiene a la vista y no deja archivos. Las `specs` llevan huella, y `summary.json` lo escribe el programa.

### P33. Si a una empresa le falta `first_metric` en `facts.csv`, solo se nota con algunas respuestas
- **Dónde:** `scripts/grade.py`, `_two_step_correct_company`.
- **Caso:** en un `two_step` así, la respuesta correcta, la de signo cambiado y la de porcentaje se califican, y otra equivocada da el error.
- **Pruebas:** la que falta tiene que cubrir las cuatro. Además, `test_score_real_v2_dev_all_60_correct` arma la evidencia con la misma
  función que revisa, así que no la comprueba; eso lo hacen las de `TestV2Evidence`.
- **Por qué no detiene:** las notas que salen son correctas, y a ninguna de las 24 preguntas `two_step` de `v2` le falta ese dato.

### P40. Un `--out` dentro de `exam_runs.jsonl ` o `exam_runs.jsonl.` puede dejar una carpeta con el nombre del registro
- **Dónde:** `scripts/grade.py`, `score_run`. Windows quita el espacio o el punto del final al crear la carpeta de arriba, y esa carpeta queda.
- **Caso:** sin `results/` creada, `score --split exam --confirm-exam --out "results/exam_runs.jsonl /x"`, con un espacio antes de la barra, o con un
  punto. Sale con 1 y no anota nada, pero deja vacía la carpeta `results/exam_runs.jsonl`. Desde ahí todo examen sale con 1, `Permission denied`,
  hasta que se borra esa carpeta. Con `results/exam_runs.jsonl` ya creado se niega y no deja nada.
- **Por qué no detiene:** nadie escribiría esa ruta, no se pierde ni se anota nada de más, y el error dice qué ruta estorba.

### P35. Una respuesta del modelo con `tool_calls=None` se cae sin dejar el evento `error`
- **Dónde:** `scripts/agent.py`, `_call_model_with_retry`. Ya pasaba antes de la tarea 26.
- **Caso:** con `tool_calls=None` y `Usage(900, None)` da `TypeError` dentro del manejo del error, y los 900 no quedan en ningún archivo.
- **Por qué no detiene:** solo código de Python puede crear esa respuesta. Quien escriba el proveedor real tiene que dar siempre una tupla.

### P36. Dos `house_rules.md` raros que el agente no trata al pie de la letra
- **Caso:** si el archivo trae CRLF, el mensaje lleva LF. Si solo trae la marca BOM y un salto de línea, no se toma por vacío.
- **Por qué no detiene:** `.gitattributes` obliga a LF, el archivo de hoy no tiene CR ni BOM, y `run.json` guarda la huella de sus bytes.

## Línea base ajustada

### P37. Preguntas que `lexical_v2` contesta mal en vez de decir "no se puede"
Las encontró Claude Code con preguntas inventadas para hacerla fallar, antes de medir las 20 reservadas. Son 24 de esas, no una tasa de error.
- **Cambio entre presentaciones:** `By what amount was the 2024 total assets of X revised in the 2025 filing?` y pedir las dos cifras en una frase y la
  diferencia en la siguiente dan la cifra de 2024, no el cambio. Antes del segundo ajuste las contestaba bien. Y si se pide la cifra de la presentación
  vieja, a veces da la nueva.
- **Cifras que no son de las trece** y contienen el nombre de una: `other current assets`, `minority equity`, `revenue per employee`, `private equity`.
- **Fechas que no son un cierre de año:** `2025/06/30`, `early 2025`, `nine months into 2025`.
- **Comparaciones:** `neither the highest nor the lowest`, `anything but the highest`.
- **Por qué no detiene:** se usaron los dos ajustes que permite el ADR 0017 (A5), y corregirlas sería el tercero. La medición las cuenta como
  equivocadas. Si el examen trae preguntas así, favorece al agente: se declara.

### P38. Trece cambios aceptados de `lexical_v2` que sí dan otro resultado
- **Dónde:** `tests/mutants_accepted.toml`. Un subagente leyó las 101 razones y Claude Code repitió los casos. Las 13 decían que el resultado era el
  mismo. La razón ya dice qué cambia, pero ninguna prueba lo nota.
- **Casos:** `…highest total assets in 2025;net income for it?`, sin espacio después del punto y coma; un `~` entre dos empresas o después de la
  última; dos frases con `highest`; una fecha con barras escrita con cifras de otro alfabeto; `python -m scripts.lexical_v2`; y un `--out` con letras que
  no caben en la consola.
- **Por qué no detiene:** el programa de hoy contesta bien, menos en uno: `A, B ~ and Zeta?` ignora a la empresa que no conoce, como en P37.

### P39. Dos límites de `lexical_v2` que el almacén de hoy no alcanza
- **Más de 50 empresas con el mismo trozo de nombre:** `find_company` da 50. Si la que se pide queda fuera y otra se llama como un trozo de su
  nombre, contesta con la otra. En el almacén hay 6.472 nombres, uno solo pasa de 50, y la empresa pedida siempre sale.
- **Una razón de 1e24 o más** se cae al redondear, con `InvalidOperation`. La mayor posible entre dos cifras de un mismo informe es 3,4e16.
- **Por qué no detiene:** ningún dato de hoy lo provoca. Hay que volver a medirlo si cambia el almacén.

## Conector del modelo local

### P41. Dos cosas que un modelo puede escribir y que todavía paran la corrida
- **Una herramienta sin nombre:** `"name": ""` o `null` da `ModelError: tool_call missing function name`. Con temperatura 0, lo más probable es que al
  retomar vuelva a parar en la misma pregunta.
- **Argumentos como objeto, no como texto, con más de 9.500 niveles:** `_stringify_invalid_args` se cae con `RecursionError`, y sale una traza.
- **Por qué no detiene:** la corrida se para y se ve, no da una respuesta falsa. Magnitude 0.3.34 manda los argumentos como texto, y así el mismo
  anidamiento queda en `invalid_arguments`. En las 472 llamadas de Qwen4 y las 46 de Qwen3.8 de la tarea 28 no salió ningún nombre vacío.

### P42. Un fallo del servidor que se parezca a "no cabe en el contexto"
- **Caso:** un 400 con `requested context size exceeds available VRAM` se tomaría por contexto lleno, y esa pregunta quedaría sin respuesta en vez de
  parar la corrida. El mensaje es inventado; el de Magnitude trae `context_length_exceeded`.
- **Por qué no detiene:** no se ha visto. En una corrida se nota: el evento `context_full` guarda el texto del servidor. Hay que leerlos todos antes de
  dar por buena una corrida del examen.

### P43. `run.json` guarda la huella de un solo archivo de pesos
- **Dónde:** `--weights`. Los dos modelos de este PC se reparten en varios archivos, y uno de ellos solo acelera la escritura. K4 (ADR 0018) habla de "el
  archivo de pesos".
- **Caso:** si cambia otro de sus archivos y no el que se pasó, la corrida se retoma como si nada.
- **Por qué no detiene:** nadie actualiza los modelos en medio de una corrida, y las huellas de todos los archivos están en el log de la tarea 28.
  Conviene decidirlo antes del examen.

### P44. La versión del servidor se escribe a mano
- **Dónde:** `--server`. Nada la compara con la versión que de verdad está corriendo.
- **Caso:** Magnitude 0.3.58 ya está bajada en este PC y se instala al reiniciar el programa. Si eso pasa en medio de una corrida, `run.json` sigue
  diciendo 0.3.34 y se retoma, contra K4.
- **Por qué no detiene:** en la tarea 28 se miró la versión antes y después de cada corrida, y fue 0.3.34 siempre. En el examen hay que hacer lo mismo o
  arreglarlo antes.

### P45. Un paso que no termina en 900 segundos
- **Caso:** Qwen3.8, `v2-dev-008`, paso 5. Agotó el tiempo tres veces y a la cuarta el servidor se quedó sin memoria. K7 no dice si eso es un fallo del
  modelo o del servidor. Hoy cuenta como del servidor: gasta hasta una hora, para la corrida y, con temperatura 0, al retomar puede repetirse.
- **Por qué no detiene:** con Qwen4 el paso más largo de las 40 duró 104 segundos y no hubo ningún reintento.
