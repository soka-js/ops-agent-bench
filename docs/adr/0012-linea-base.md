# ADR 0012 (D12)

## Contexto
La línea base dice cuánto se logra sin IA. Hay un problema de diseño: las preguntas salen de
plantillas, así que un programa escrito para esas plantillas acertaría casi todo. Sería el mismo
programa que generó las respuestas, y no diría nada sobre automatizar una tarea nueva.

## Decisión
- **L1. Dos referencias.** `floor`, que siempre dice "no se puede", y `lexical`, una búsqueda por
  palabras.
- **L2. `lexical` es genérica.** Busca la cuenta cuyo nombre se parece más a las palabras de la
  pregunta, con un glosario de palabras sueltas inglés-portugués. No tiene una lista de qué etiqueta
  o código corresponde a cada pregunta.
- **L3. Se dice en el README** que un programa a la medida de las plantillas llegaría cerca de
  100 %. Lo que se compara es resolverlas **sin** codificar cada cuenta a mano.
- **L4.** Se ajusta solo con las 40 de ajuste. No tiene meta de puntaje: se reporta lo que salga.

## Alternativa
- **L1.** Solo `lexical`.
- **L2.** Un programa a la medida, como techo. Se puede agregar después.

## Consecuencias
- Ganarle a `lexical` no prueba que el agente sea la mejor opción, solo que supera a una
  automatización genérica.

## Estado
provisional: la decidió Claude el 2026-12-24, con permiso de SOKA para avanzar en su ausencia. Falta
su aprobación.
