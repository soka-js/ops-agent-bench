# ADR 0009 (D9)

## Contexto
El [ADR 0008](0008-especificacion-del-banco.md) dejó para después el texto de las preguntas, su
reparto y cómo se construye el banco. Medido el 2026-12-23:

- 3 empresas de la CVM declaran `ESCALA_MOEDA` = `UNIDADE`, pero su activo total quedaría por
  debajo de R$ 1 millón: YBYRÁ CAPITAL, PADTEC HOLDING y ELEA DIGITAL. En YBYRÁ, el activo de 2024
  pasa de R$ 4.663.342.715 en el ZIP de 2024 a R$ 200.001 en el de 2025.
- 3 empresas de la CVM entregan el consolidado con activo cero: TIM S.A., RIO PARANAPANEMA ENERGIA
  y CLI SUL. Otra, B100, reporta R$ 22.000.
- El dato es fiel al archivo de la fuente, pero como respuesta exacta no tendría sentido.

## Decisión
- **G1. Filtro de calidad.** Solo entran empresas con activo total de 1.000.000 o más en su
  moneda. No se pregunta por valores en cero. Salen 7 de 440 empresas en la CVM y 176 de 4.180 en
  la SEC, 42 de ellas por no reportar activo total. El filtro es de la selección: los cálculos no
  cambian.
- **G2. Reparto.** Partes lo más iguales posible entre cuentas, cálculos y comparaciones. Se
  pregunta también por el activo del año anterior, para que una fecha pasada no delate una
  pregunta sin respuesta.
- **G3. Sin pistas.** El agente solo ve un identificador mezclado y el texto. El tipo, la fuente y
  la respuesta van en otro archivo.
- **G4. Selección.** El orden sale del SHA-256 de la semilla y la empresa, sin generador aleatorio.
- **G5. Archivos.** `scripts/calc.py`, `scripts/compare.py` y `scripts/build_benchmark.py`.
  Resultados temporales en `build/`, fuera de git. El banco definitivo, en `benchmark/v1/`.
- **G6. Entrega.** Antigravity hace commit en la rama `banco-v1`. Se une a `main` después de que
  la revisen Claude Code y Claude desde el chat.

La especificación exacta, con los textos, está en
[la tarea 06](../tareas/06-banco-de-pruebas.md).

## Alternativa
- **G1.** Usar todas las empresas.
- **G2.** Repartir al azar.
- **G3.** Un solo archivo.
- **G4.** El generador aleatorio de Python, que puede dar otro orden en otra versión.
- **G5.** Un paquete en `src/`.
- **G6.** Commit directo en `main`.

## Consecuencias
- El filtro reduce los errores de escala de la fuente, pero no garantiza que no quede otro.
- Los resultados no dicen nada de empresas con activo menor de 1.000.000.
- Las 8 empresas usadas como ejemplo al diseñar no entran: las 4 del ADR 0008 más POOL CORP, VIX
  LOGÍSTICA, ENEVA y BANCO DO ESTADO DO RIO GRANDE DO SUL.
- Los 12 bancos que quedan en la CVM con ese caso se usan todos: 10 en el examen y 2 en el ajuste.
- La independencia entre los dos cálculos depende de una regla escrita. Se comprueba al final en
  la bitácora del carril.

## Estado
aprobada 2026-12-23
