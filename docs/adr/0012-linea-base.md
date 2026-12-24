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
- **L3. Se dice en el README** que las preguntas salen de plantillas y que no se midió un programa
  hecho a su medida. Lo que se compara es resolverlas **sin** codificar cada cuenta a mano.
- **L4.** Se ajusta solo con las 40 de ajuste. No tiene meta de puntaje: se reporta lo que salga.

## Alternativa
- **L1.** Solo `lexical`.
- **L2.** Un programa a la medida, como techo. Se puede agregar después.

## Consecuencias
- Ganarle a `lexical` no prueba que el agente sea la mejor opción, solo que supera a una
  automatización genérica.

## Estado
aprobada 2026-12-24. L2 y L3 se corrigieron ese mismo día, antes de construir la línea base: L3 decía
que un programa a la medida "llegaría cerca de 100 %", y ese número nunca se midió.
