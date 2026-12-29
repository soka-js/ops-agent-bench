# ADR 0018 (D18)

## Contexto
Medido el 2026-12-28: `lexical_v2` acierta 19 de las 20 preguntas reservadas ([ADR 0017](0017-linea-base-y-agente-en-v2.md)). Con esa línea base, ganar el
examen es difícil. Si acierta 95 % de las 300, en una simulación con errores independientes el agente gana 17 % de las veces si acierta 97 %, 44 % si
acierta 98 % y 80 % si acierta 99 %. Todavía no se ha corrido ningún agente ni ningún examen.

SOKA decidió el 2026-12-29 dejar el examen como estaba, no gastar dinero en modelos y dejar las preguntas escritas por personas para después de
publicar.

Lo gratis, revisado ese día:
- Groq permite 100 pedidos al día por modelo. Una pregunta necesita unos cinco: serían 15 días para las 300.
- Cerebras pide una tarjeta. El nivel gratis de Gemini usa lo que recibe para mejorar sus productos, y Gemini escribió las preguntas.
- El PC de SOKA ya tiene Magnitude, que corre modelos abiertos sin costo, sin llaves y sin internet.

## Decisión
- **K1. El examen no cambia (V9).** Un modelo contra `lexical_v2`, con las 300 de `v2`, McNemar y p < 0,05. Se publica lo que salga, también un empate o
  que gane el programa sin IA.
- **K2. Un modelo abierto en el PC de SOKA,** con Magnitude. El conector habla el formato de OpenAI, así que después sirve para otro servidor.
- **K3. Solo este equipo.** El conector se niega a cualquier dirección que no sea la del propio PC, no sigue redirecciones y no usa proxy. Nada del
  examen sale de aquí y no se puede gastar dinero por error.
- **K4. Qué se congela.** `run.json` guarda el SHA-256 del archivo de pesos, la versión del servidor y los ajustes: temperatura 0, semilla 2027 y
  8.192 tokens por respuesta. Si cambia algo, la corrida no se retoma.
- **K5. Solo los modelos que ya están instalados,** sin bajar otros. Son candidatos los que saben usar herramientas y cargan con 32.768 tokens de contexto o
  más. Si son más de tres, van tres: primero los que no son de Google ni de Anthropic, porque Gemini escribió las preguntas y la línea base y Claude revisó
  las preguntas; después, los de archivo más grande. Un modelo derivado de otro cuenta como de la familia de los dos. Si solo hay de esas familias, se
  usan y se declara.
- **K6. Cómo se elige.** Si hay un solo candidato, es ese. Si no, cada uno contesta una vez las 40 de ajuste, con `prompts/agent_v2.md` como está. Va el que más acierte y, si empatan, el más
  rápido. Ajustar las instrucciones sería otra decisión, con el límite de dos de A5.
- **K7. Qué es un fallo del modelo.** Si la conversación no cabe en su contexto, si llega a los 12 pasos o si su respuesta sale cortada, esa pregunta queda sin
  respuesta y cuenta como fallo. La corrida sigue. Si el servidor falla, la corrida se detiene y se retoma.
- **K8. Preguntas de personas, después de publicar.** Son un complemento, con su propia medición. No cambian este examen.

## Alternativa
- **K1.** Cambiar la meta a "no es peor por más de 5 puntos". Sería mover la regla después de ver un resultado.
- **K2.** Un modelo de pago. Acertaría más, y se puede medir después como dato descriptivo.
- **K2.** `llama.cpp` directo: más control, pero hay que instalarlo.
- **K5.** Bajar `gpt-oss-20b` y `Qwen3.6-35B-A3B`, 32,6 GB. SOKA prefirió usar los que ya tiene.
- **K6.** Ajustar las instrucciones a cada modelo antes de elegir.

## Consecuencias
- Un modelo que cabe en una tarjeta de 8 GB es más débil que los de pago. Lo más probable es que gane `lexical_v2`. Eso dice algo útil: en una tarea cerrada, un
  programa bien hecho le puede ganar a un agente. No dice que un modelo más grande también perdería.
- Temperatura 0 y semilla fija no aseguran la misma respuesta siempre: el servidor puede cambiar el orden de las cuentas.
- Cuando se publique, el examen queda usado y a la vista. Medir una versión ajustada después necesita preguntas nuevas.

## Resultado
Medido el 2026-12-29 con las 40 de ajuste, una corrida, en el commit `34374e8`, con Magnitude 0.3.34. Los dos modelos instalados son de Alibaba.

| Modelo | Aciertos | Mediana por pregunta | Las 300 a ese ritmo |
|---|---|---|---|
| **`Qwen4-35B-A3B`, IQ2_S** | **37 de 40**, 80,1 a 97,4 % (Wilson 95 %) | 77 segundos | 6,7 horas |
| `Qwen3.8-Flash-Next`, Q2_0 | 3 de 3; no terminó las primeras 5 | 283 segundos | 99 horas o más |

- **Por K6 va `Qwen4-35B-A3B`:** es el único que contestó las 40. El otro pesa 67,3 GB y este PC tiene 48 GB de memoria.
- Sus tres fallos son de forma: en dos agregó texto después del JSON y en uno dio la cifra en vez de la empresa.
- Con temperatura 0, la misma pregunta dos veces dio la misma respuesta en 3 de 4.

## Estado
aprobada 2026-12-29. SOKA decidió K1, K2, K8 y que no se bajen modelos (K5). El resto lo aprueba al pedir la tarea 28.
