# ADR 0012 (D12)

## Contexto
La línea base dice cuánto se logra sin IA. Hay un problema de diseño: las preguntas salen de
plantillas, así que un programa escrito para esas plantillas se parecería al que generó las
respuestas, y no diría nada sobre automatizar una tarea nueva.

## Decisión
- **L1. Dos referencias.** `floor`, que siempre dice "no se puede", y `lexical`, una búsqueda por
  palabras.
- **L2. `lexical` es genérica.** Busca la cuenta cuyo nombre se parece más a las palabras de la
  pregunta, con un glosario de palabras sueltas inglés-portugués. No tiene una lista de qué etiqueta
  o código corresponde a cada pregunta. Se mide con y sin glosario, porque quien lo escribe ya conoce
  las preguntas de ajuste.
- **L3. Se dice en el README** que `lexical` quedó ajustada a la redacción de las plantillas, y cuánto
  acierta cuando cambia la redacción.
- **L4.** Se ajusta solo con las 40 de ajuste. No tiene meta de puntaje: se reporta lo que salga.

## Alternativa
- **L1.** Solo `lexical`.
- **L2.** Un programa a la medida, como techo. Se puede agregar después.

## Resultado en las 40 de ajuste
Medido el 2026-12-24. Decir siempre "no se puede" acierta 10.

| Sistema | Aciertos |
|---|---|
| `floor` | 10 de 40 |
| `lexical` | 40 de 40 |
| `lexical` sin glosario | 25 de 40 |

`lexical` no es tan genérica como pide L2. Encuentra la cuenta por parecido, pero lee la pregunta con
expresiones hechas a la medida de las plantillas: `defined as`, `divided by`, `highest`, `what was its`,
fechas `AAAA-MM-DD`. Claude reescribió las 40 con los mismos datos y otra redacción: acierta **0 de las 30**
que tienen respuesta. En otra prueba, con las paráfrasis del revisor, 2 de 19.

## Consecuencias
- En el banco `v1`, un agente solo puede empatar con `lexical`. Para medir si entender la pregunta sirve de
  algo hace falta otra redacción.
- Ganarle a `lexical` no prueba que el agente sea la mejor opción, solo que supera a una
  automatización genérica.

## Estado
aprobada 2026-12-24. L2 y L3 se corrigieron ese mismo día, antes de construir la línea base: L3 decía
que un programa a la medida "llegaría cerca de 100 %", y ese número nunca se midió. L3 cambió otra vez después
de ver el resultado.
