# ADR 0016 (D16)

## Contexto
Las 360 preguntas de `v2` ya están escritas y comprobadas ([ADR 0015](0015-banco-v2.md)). Medido el 2026-12-28:
- En el examen, 298 de 300 pasaron a la primera y las otras 2 después de una reescritura. Nadie las leyó (V17).
- Los dos lectores, de modelos distintos, notaron 10 de 10 preguntas dañadas y no marcaron ninguna de 10 intactas.
- Las 300 solo existen en `build/`, que git ignora. Si se pierden, no se pueden volver a generar iguales.
- El calificador solo conoce los cuatro tipos de `v1`.

## Decisión
- **S1. Qué se congela.** `benchmark/v2/`, con cinco archivos por parte (`dev` y `exam`): `questions`, `answers`, `specs`,
  `briefs` y `history`, todos `.jsonl`. Más `inputs/`, con los mismos datos de `v1` y las cifras corregidas de la CVM, y
  `meta.json` con las huellas. Una prueba falla si cambia un byte, y vuelve a calcular especificaciones, respuestas y
  encargos desde `inputs/`. Las preguntas son lo único que no se puede volver a generar.
- **S2. Qué recibe quien contesta.** Solo `questions.jsonl` y las reglas de la casa. Lo demás es del calificador.
- **S3. Cuándo hay acierto en los tipos nuevos:**
  - Dos pasos: la cifra, con la misma tolerancia de un cálculo, ±0,0001.
  - Contar: el número exacto.
  - Brasil y EE. UU.: el identificador de la empresa, como en comparar.
  - Cifra corregida: la diferencia exacta, con su signo: la presentación nueva menos la vieja.
  - Trampa: "no se puede".
- **S4. Evidencia.** Se mide aparte, como en `v1` (J5). En los tipos nuevos pide todas las cuentas y fechas que hacen falta:
  las de los dos pasos, las de los dos países o las de las dos presentaciones.
- **S5. Informe.** Agrega el acierto por bloque y por grupo de palabras. El de `v1` queda igual, salvo la clave `benchmark` y la
  huella del calificador.
- **S6. Elegir el banco.** `--benchmark v1` o `v2`; sin la opción, `v1`. Comparar dos corridas de bancos distintos es un error.
  `results/exam_runs.jsonl` anota el banco.

## Alternativa
- **S1.** Congelar solo preguntas y respuestas: no se podría comprobar de dónde sale cada respuesta.
- **S2.** Dar también el encargo. Dice la cifra con su nombre habitual: dejaría de medir la redacción.
- **S3.** En dos pasos, dar medio punto por acertar la empresa. Una nota parcial no sirve para McNemar.
- **S4.** No medir la evidencia en los tipos nuevos.
- **S5.** Solo el total.
- **S6.** Un calificador aparte para `v2`: dos programas que pueden dejar de coincidir.

## Consecuencias
- El examen queda en git. Cuando se publique el repo, un modelo entrenado después puede haberlo visto. Se declara.
- Desde aquí `v2` no cambia. Corregir una pregunta sería un banco nuevo.
- Quien ajuste el agente o la línea base sigue sin abrir ninguna carpeta `exam/`.

## Estado
aprobada 2026-12-28
