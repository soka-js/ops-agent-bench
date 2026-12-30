# ADR 0020 (D20)

## Contexto
Medido el 2026-12-29 con las 40 de ajuste: con el aviso de formato, `Qwen4-35B-A3B` acierta 39 ([ADR 0019](0019-formato-y-huellas.md)). El fallo que queda salió igual
en las dos corridas. Le preguntan por el valor más alto entre cinco empresas, sin decir si quieren la empresa o la cifra. Encuentra la empresa correcta y entrega la cifra.
De las 40, 10 comparan empresas, y en las otras 9 entrega la empresa.

Falta decidir qué pasa si Magnitude se actualiza en medio de una corrida (P44) o si un paso no termina en 900 segundos (P45). En la última corrida, además, otro
programa pidió otro modelo y sacó a Qwen4 de la memoria. Era de SOKA, y dijo que no vuelve a pasar.

## Decisión
- **T1. El segundo y último ajuste del agente** (A5). Una frase en `prompts/agent_v2.md`: si piden el mayor, el menor o el primero entre varias empresas y no
  dicen si quieren la empresa o la cifra, la respuesta es la empresa.
- **T2. Cuándo se queda.** Se contestan otra vez las 40, una corrida. Si acierta 39 o más, se queda. Si acierta menos, se vuelve a las instrucciones de antes. La
  regla se fija antes de medir, y de las dos formas no hay más ajustes.
- **T3. El agente queda congelado.** `tests/test_agent_frozen.py` fija las huellas de sus tres textos, sus cuatro programas y el calificador. El modelo, con sus
  cuatro archivos, está en la tabla de abajo. Arreglar una caída no es un ajuste, con las condiciones de A5.
- **T4. Las 20 reservadas se miden una sola vez,** con el agente congelado y en una carpeta donde solo están ellas. Si la corrida se corta, se retoma. De ellas se
  publican conteos, no cuáles falló. Con 20 el margen es grande: no deciden nada, dicen si el agente se cae con preguntas que nadie usó para ajustar.
- **T5. La versión del servidor no se escribe a mano** (P44). El programa que corre le pregunta a Magnitude su versión y su contexto cada vez que empieza o retoma. Si cambió,
  `--resume` se niega. En ese caso no se mezcla: se detiene y decide SOKA.
- **T6. Un paso que agota los 900 segundos es una falla del equipo, no del modelo** (P45). La corrida se detiene y se retoma. Con Qwen4 solo en el equipo, la respuesta más larga
  permitida, 8.192 tokens, tarda unos 671 segundos a la velocidad más lenta que se midió en respuestas de 800 tokens o más, 12,2 por segundo.
- **T7. Nadie más usa Magnitude durante una corrida.** Se mira el registro de pedidos antes y después, y se publica si hubo pedidos de otros.

| Archivo de `Qwen4-35B-A3B` | Bytes | SHA-256 |
|---|---|---|
| `Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf` | 13.386.391.840 | `69d0b85a261668d35177ec19c25cbbc813554febd217c8245ae47c21ed9f03e3` |
| `Qwen4-35B-A3B-ngram-Q8_0.gguf` | 21.760.487.616 | `537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e` |
| `mmproj-Qwen4-35B-A3B-BF16.gguf` | 902.822.048 | `93d26db1c905ea7fe0635cd85ff7622c477b94dc5d6fbe3f9926a14ad123d69a` |
| `Qwen4-35B-A3B-DFlash2-BF16.gguf` | 790.364.160 | `3e70eb0111259b934391ebe70ce2dbb4a9c59426ced9c1a03dd022c5e6f4729f` |

## Alternativa
- **T1.** No usar el segundo ajuste, porque sale de una sola pregunta. Lo recomendó Claude Code. SOKA eligió usarlo: la frase es general y el ajuste ya estaba permitido.
- **T2.** Quedarse con la regla salga lo que salga. O repetir varias veces y promediar: cada corrida toma casi una hora y las 40 ya están muy vistas.
- **T6.** Contar ese paso como fallo del modelo. Un equipo ocupado bajaría la nota sin que el modelo tenga la culpa.

## Consecuencias
- Si el aviso y esta frase suben el puntaje de las 40, no dice cuánto suben en otras preguntas. Eso lo dicen las 20 y el examen.
- La frase le dice al agente una costumbre del banco: en una comparación, la respuesta es la empresa. `lexical_v2` la aprendió de las mismas 40. Se declara.
- P44 y P45 quedan cerrados.

## Resultado
Medido el 2026-12-29 en el commit `b479275`, con Magnitude 0.3.34. Una corrida de cada una.

| Las 40 de ajuste | Antes (ADR 0019) | Después |
|---|---|---|
| Aciertos | 39 de 40, 87,1 a 99,6 % (Wilson 95 %) | **40 de 40**, 91,2 a 100 % |
| De las que tienen respuesta | 30 de 31 | 31 de 31 |
| Inventadas | 0 | 0 |

**T2: se queda.** La que cambió es la que motivó la frase, y el modelo la cita al decidir. Ninguna empeoró. 33 de las 40 respuestas tienen el mismo texto que antes, y en otras
6 solo cambia la evidencia.

| Las 20 reservadas | Agente | `lexical_v2` |
|---|---|---|
| Aciertos | **20 de 20**, 83,9 a 100 % | 19 de 20, 76,4 a 99,1 % |

- Aciertan los dos en 19 y solo el agente en 1. Con 20 preguntas eso no dice cuál es mejor.
- El agente acertó las 15 que tienen respuesta y no inventó ninguna. Hubo 2 avisos de formato, y las 2 quedaron bien.
- Nadie más usó Magnitude y ninguna corrida se cortó. Las 300 tardarían unas 6,2 horas, al ritmo de estas 60.

## Estado
aprobada 2026-12-29. SOKA eligió T1 y que se midan las 20. El resto lo aprueba al pedir la tarea 30.
