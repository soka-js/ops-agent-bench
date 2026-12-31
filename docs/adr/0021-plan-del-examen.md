# ADR 0021 (D21)

## Contexto
El agente quedó congelado ([ADR 0020](0020-congelar-el-agente.md)): acierta 40 de 40 en ajuste y 20 de 20 en las reservadas. `lexical_v2`, el programa sin IA, acierta 19 de
las mismas 20. Con tan pocas preguntas eso no dice cuál es mejor. Ningún examen se ha corrido y nadie ha leído el de `v2`.

Este plan se escribe y se sube a GitHub antes de la primera respuesta del examen.

## Decisión
- **C1. La comparación principal (V9, K1).** El agente contra `lexical_v2`, con las 300 del examen de `v2`. Gana quien acierte más si la prueba exacta de McNemar, a dos lados, da
  p < 0,05. Si no, se dice que no se pudo demostrar una diferencia, que no es lo mismo que decir que son iguales. Se publica lo que salga.
- **C2. Una corrida de cada sistema.** Si se corta, se retoma sin repetir lo contestado. Nunca se empieza de cero.
- **C3. Lo demás es descriptivo:** por tipo, bloque, país y redacción, evidencia, inventadas y tiempo. También `lexical_v2` sin glosario y `lexical` sin ajustar en `v2`, y
  `lexical` en el examen de `v1`, que tiene los mismos datos del bloque `R` con frases de plantilla. Dice cuánto cae un programa cuando cambian las palabras.
- **C4. Todo se califica junto y al final.** Mientras corre el agente nadie sabe cómo les fue a los otros.
- **C5. A ciegas hasta calificar.** Antes, solo ids, códigos y conteos. Después el examen queda usado, y se puede leer para explicar los fallos. Nada del agente, de la línea base
  ni del calificador cambia por lo que muestre.
- **C6. Qué detiene la corrida,** y entonces decide SOKA: que cambie la versión de Magnitude (T5), que la misma pregunta la corte tres veces, o que se caiga un programa. Si pasa, se publica.
- **C7. Qué queda en git:** `results/exam_runs.jsonl`, y de cada sistema sus respuestas, sus notas y su resumen, más el `run.json` del agente y la huella de su registro completo.
  El registro no va en git por su tamaño. Cómo mostrarlo se decide al publicar.

## Alternativa
- **C1.** Bajar la vara, por ejemplo a "no es peor por más de 5 puntos". Se descartó en K1.
- **C2.** Correr el agente tres veces y tomar la mayoría. No contesta siempre igual, pero serían unas 19 horas y otro sistema distinto del que se midió.
- **C3.** Correr también el agente en el examen de `v1`. Son 200 preguntas más, unas 4 horas, con otras instrucciones que nunca se han medido con este modelo.

## Consecuencias
- En la simulación del [ADR 0018](0018-modelo-local-y-examen.md), si `lexical_v2` acierta 95 %, el agente gana 44 % de las veces si acierta 98 % y 80 % si acierta 99 %. Un "no se pudo
  demostrar" es un resultado posible aunque el agente acierte más.
- Gemini escribió las preguntas y también `lexical_v2`, en otra conversación. Favorece a la línea base. Se declara.
- Dice cómo les va a estos dos sistemas en este banco. No dice cómo le iría a otro modelo ni con otros informes.

## Resultado
Medido el 2026-12-31 con las 300 del examen de `v2`, una corrida de cada sistema, en el commit `b07ed3d`, que estaba en GitHub antes de la primera respuesta. Los rangos son al
95 % (Wilson).

| | Aciertos | Acertó solo este |
|---|---|---|
| **Agente** | **278 de 300, 89,1 a 95,1 %** | 60 |
| `lexical_v2` | 238 de 300, 74,4 a 83,5 % | 20 |

Los dos acertaron 218 y ninguno 2. McNemar exacta, a dos lados: p = 0,0000086. **Por C1 gana el agente:** acierta más y p < 0,05.

Lo demás es descriptivo (C3):

| | Agente | `lexical_v2` | `lexical_v2` sin glosario | `lexical` | `lexical` en el examen de `v1` |
|---|---|---|---|---|---|
| Aciertos | 278 de 300, 89,1 a 95,1 % | 238 de 300, 74,4 a 83,5 % | 141 de 300, 41,4 a 52,6 % | 70 de 300, 18,9 a 28,4 % | 193 de 200, 93 a 98,3 % |
| De las que tienen respuesta | 219 de 230 | 168 de 230 | 71 de 230 | 0 de 230 | 143 de 150 |
| De las que no tienen respuesta | 59 de 70 | 70 de 70 | 70 de 70 | 70 de 70 | 50 de 50 |
| Equivocadas | 9 | 15 | 3 | 0 | 0 |
| Se rindió | 0 | 47 | 156 | 230 | 7 |
| Inventadas | 1 | 0 | 0 | 0 | 0 |
| Fuera de formato | 12 | 0 | 0 | 0 | 0 |
| Evidencia completa | 214 de 228 | 165 de 183 | 70 de 74 | 0 de 0 | 143 de 143 |
| Tipo `direct` | 47 de 50 | 42 de 50 | 21 de 50 | 0 de 50 | 43 de 50 |
| Tipo `calculation` | 50 de 50 | 35 de 50 | 19 de 50 | 0 de 50 | 50 de 50 |
| Tipo `comparison` | 48 de 50 | 39 de 50 | 20 de 50 | 0 de 50 | 50 de 50 |
| Tipo `no_answer` | 46 de 50 | 50 de 50 | 50 de 50 | 50 de 50 | 50 de 50 |
| Tipo `two_step` | 20 de 20 | 10 de 20 | 5 de 20 | 0 de 20 | — |
| Tipo `count` | 19 de 20 | 12 de 20 | 6 de 20 | 0 de 20 | — |
| Tipo `cross` | 20 de 20 | 17 de 20 | 0 de 20 | 0 de 20 | — |
| Tipo `restated` | 15 de 20 | 13 de 20 | 0 de 20 | 0 de 20 | — |
| Tipo `trap` | 13 de 20 | 20 de 20 | 20 de 20 | 20 de 20 | — |
| Bloque `R` | 191 de 200 | 166 de 200 | 110 de 200 | 50 de 200 | — |
| Bloque `D` | 87 de 100 | 72 de 100 | 31 de 100 | 20 de 100 | — |
| EE. UU. | 124 de 130 | 106 de 130 | 106 de 130 | 35 de 130 | 97 de 100 |
| Brasil | 134 de 150 | 115 de 150 | 35 de 150 | 35 de 150 | 96 de 100 |
| Los dos países | 20 de 20 | 17 de 20 | 0 de 20 | 0 de 20 | — |
| Redacción `usual` | 94 de 100 | 91 de 100 | 52 de 100 | 23 de 100 | — |
| Redacción `other_name` | 92 de 100 | 86 de 100 | 50 de 100 | 24 de 100 | — |
| Redacción `described` | 92 de 100 | 61 de 100 | 39 de 100 | 23 de 100 | — |

- **El agente pierde en las que no tienen respuesta:** 59 de 70, contra 70 de 70 de `lexical_v2`. Un programa que siempre se rinde acierta esas 70: es lo que hace `lexical` en `v2`.
- **Las 12 fuera de formato del agente son respuestas vacías.** En 8 llegó al tope de 8.192 tokens en un paso y en 4 gastó los 12 pasos. Diez de las 12 no tenían respuesta. Los 10
  avisos de formato que hubo terminaron en acierto.
- **La diferencia con `lexical_v2` está sobre todo en `described`:** 92 contra 61. En `usual` es 94 contra 91.
- **Cuando cambian las palabras:** con los mismos datos, `lexical` pasa de 193 de 200 en `v1` a 50 de 200 en el bloque `R`, y esas 50 son las que no tienen respuesta. `lexical_v2`
  acierta 166 de esas 200 y el agente 191.
- **`lexical_v2` acertó 79,3 %,** y la simulación del ADR 0018 suponía 95 %. En las 20 reservadas había acertado 19.
- **La corrida se cortó una vez,** por un error del servidor de Magnitude en `v2-exam-014`, y se retomó sin repetir lo contestado (C2). No se cumplió ninguna condición de C6. Esa
  pregunta quedó vacía: en el segundo intento gastó sus 12 pasos.
- El agente tardó 6,97 horas de modelo, 84 segundos por pregunta en promedio. Es una sola corrida, y con temperatura 0 no contesta siempre igual.

## Estado
aprobada 2026-12-30. SOKA aprueba el examen al pedir la tarea 31.
