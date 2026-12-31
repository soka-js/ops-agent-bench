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

## Estado
aprobada 2026-12-30. SOKA aprueba el examen al pedir la tarea 31.
