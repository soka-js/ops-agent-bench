# ADR 0017 (D17)

## Contexto
El banco `v2` está congelado y el calificador lo conoce ([ADR 0016](0016-congelar-y-calificar-v2.md)), pero la línea base y el
agente solo leen `v1`. Medido el 2026-12-28 en las 60 de ajuste:
- `lexical`, sin ajustar, acierta 14 de 60: lo mismo que decir siempre "no se puede". En `v1` acertaba 40 de 40.
- Con un lector perfecto, que recibe qué se pide y de qué empresas, la búsqueda de cuentas de `lexical` acierta 60 de 60. Lo único que le
  falta es entender la pregunta.
- Un lector de prueba, hecho por Claude con las 40 que A5 deja a la vista, acierta 38 de esas 40 y 15 de las otras 20. Claude ya había
  leído las 60, así que 15 de 20 puede ser más de lo que saca quien no las ha visto.

V8 permitía ajustar `lexical` con las 60. Medirla con las mismas preguntas con que se ajustó no dice cuánto entiende de otras.

## Decisión
- **A1. Elegir el banco.** La línea base y el agente reciben `--benchmark v1` o `v2`; sin la opción, `v1`, como el calificador (S6).
- **A2. Reglas de la casa (V10).** En `v2` el agente recibe `prompts/agent_v2.md` y después `prompts/house_rules.md`. `run.json` anota el banco
  y la huella de los dos archivos, y no se puede retomar una corrida si cambian. En `v1` no se dan: cada pregunta trae su definición.
- **A3. `lexical_v2` es otro programa,** `scripts/lexical_v2.py`. Cambia quien lee la pregunta; la búsqueda de cuentas y los cálculos son los de
  `scripts/baseline.py`. `lexical` queda como estaba, así que antes y después se pueden correr siempre, también en el examen.
- **A4. Las palabras van aparte,** en `config/lexical_v2.toml`. El programa no trae frases, y se ve qué se le enseñó. Usa las mismas cuatro
  herramientas del agente, también para encontrar una empresa por su nombre.
- **A5. 40 para ajustar y 20 para medir.** Cambia V8. Las 20 salen con la semilla: se ordenan las 60 por bloque, tipo, grupo de palabras y el
  SHA-256 de `<semilla>:v2:holdout:<id>`, y se toma una de cada tres. Son `v2-dev-` 003, 004, 005, 007, 015, 016, 018, 023, 024, 025, 027, 028,
  033, 036, 042, 043, 045, 056, 059 y 060: 7 `usual`, 6 `other_name` y 7 `described`, con los nueve tipos.
  - Se ajusta dos veces como máximo, igual que decía V8. Las 20 se miden **una sola vez, al final**. Después `lexical_v2` no cambia.
  - El agente se ajusta con las mismas 40.
  - Los dos ajustes se usaron el 2026-12-28. El segundo corrigió casi todo lo que encontró la revisión, pero dejó mal contestadas dos formas claras de
    pedir un cambio entre presentaciones (P37). No se corrigen: sería un tercer ajuste.
  - **Arreglar una caída no es un ajuste** si el cambio solo la convierte en "no se puede" y ninguna otra respuesta cambia. Se usó una vez, con los
    años escritos con cifras de otro alfabeto. Claude lo comprobó con 200.000 preguntas inventadas: 85 caídas antes, 0 después, y el resto igual.
- **A6. Quien ajusta no ve cómo se escribió el examen.** Trabaja en una carpeta donde no están las 20, ni las instrucciones y la tabla de nombres
  de quien escribió las preguntas, ni los programas que las comprueban. Tiene las 40, las reglas de la casa y lo que sepa de finanzas.
- **A7. Lo que no se entiende se contesta "no se puede".** Un dato dañado sí detiene la corrida.
- **A8. Sin meta de puntaje** (L4). Se publica antes y después, en las 40, en las 20 y por grupo de palabras. También cuántas de las que tienen
  respuesta: decir siempre "no se puede" acierta 14 de 60 sin entender nada.
- **A9. Copia privada.** El repo se sube a un repositorio privado de GitHub. Al cerrar cada tarea se suben `main` y la rama de trabajo, sin
  `--force`. Hacerlo público es otra decisión, para la publicación.

## Alternativa
- **A3.** Cambiar `lexical`: ya no se podría volver a medir cómo era antes de ajustarla.
- **A4.** Expresiones dentro del programa, como en `v1`.
- **A5.** Ajustar y medir con las 60, como decía V8. O escribir 20 preguntas nuevas solo para medir: habría que comprobarlas como las demás.
- **A6.** Dar la tabla de otros nombres. Es la que usó quien escribió el examen: sería darle parte de las respuestas.
- **A7.** Contestar la cifra más probable. Subiría algunos aciertos y también las respuestas inventadas.
- **A9.** Seguir en un solo disco hasta publicar.

## Consecuencias
- Con 20 preguntas el margen es grande: 10 de 20 es entre 30 % y 70 % al 95 %. Sirve para ver si se cayó mucho, no para comparar versiones.
- `lexical_v2` puede quedar alta, y entonces al agente le costará más ganarle. Es la comparación justa que pide V8.
- Claude y Claude Code leyeron las 60 antes de esta decisión. Lo que le escriben a quien ajusta no cita ni describe ninguna de las 20.
- Quien ajusta es Gemini, que también escribió las preguntas, en otra conversación. Puede acertar mejor sus propias frases. Favorece a la
  línea base, no al agente. Se declara.
- El examen queda en GitHub, en un repositorio que solo ve SOKA.

## Resultado
Medido el 2026-12-28 con las 60 de ajuste de `v2`, una sola vez, en el commit `2ebfa60`. Los rangos son al 95 % (Wilson).

| | Preguntas | Aciertos | De las que tienen respuesta | `usual` | `other_name` | `described` |
|---|---|---|---|---|---|---|
| `lexical`, sin ajustar | 20 reservadas | 5 de 20, 11,2 a 46,9 % | 0 de 15, 0 a 20,4 % | 2 de 7 | 1 de 6 | 2 de 7 |
| **`lexical_v2`** | 20 reservadas | **19 de 20, 76,4 a 99,1 %** | 14 de 15, 70,2 a 98,8 % | 7 de 7 | 6 de 6 | 6 de 7 |
| `lexical_v2` sin glosario | 20 reservadas | 13 de 20, 43,3 a 81,9 % | 8 de 15, 30,1 a 75,2 % | 6 de 7 | 4 de 6 | 3 de 7 |
| `lexical`, sin ajustar | 40 de ajuste | 9 de 40, 12,3 a 37,5 % | 0 de 31, 0 a 11 % | 3 de 13 | 3 de 14 | 3 de 13 |
| **`lexical_v2`** | 40 de ajuste | 40 de 40, 91,2 a 100 % | 31 de 31, 89 a 100 % | 13 de 13 | 14 de 14 | 13 de 13 |
| `lexical_v2` sin glosario | 40 de ajuste | 20 de 40, 35,2 a 64,8 % | 11 de 31, 21,1 a 53,1 % | 7 de 13 | 7 de 14 | 6 de 13 |
| `lexical`, sin ajustar | las 60 | 14 de 60, 14,4 a 35,4 % | 0 de 46, 0 a 7,7 % | 5 de 20 | 4 de 20 | 5 de 20 |
| **`lexical_v2`** | las 60 | 59 de 60, 91,1 a 99,7 % | 45 de 46, 88,7 a 99,6 % | 20 de 20 | 20 de 20 | 19 de 20 |
| `lexical_v2` sin glosario | las 60 | 33 de 60, 42,5 a 66,9 % | 19 de 46, 28,3 a 55,7 % | 13 de 20 | 11 de 20 | 9 de 20 |

- Se usaron los dos ajustes que permite A5, y el arreglo de la caída. Después `lexical_v2` no cambia: `tests/test_lexical_v2_frozen.py` fija las huellas.
- En las 60 no hubo caídas. `lexical_v2` contestó algo equivocado una vez, en las 20; sin ajustar, `lexical` contesta siempre "no se puede".
- Acertó las 40 con que se ajustó, así que las 20 son las que dicen cuánto entiende. Son pocas: el rango va de 76,4 a 99,1 %.
- `scripts/lexical_v2.py`: `ec5590e6ea86cabd703792d4fdf216e922bc73d2d18ec26bb98bb16e20eaa3bf`
- `config/lexical_v2.toml`: `7e4c0151191ab2588b1bfe8fad91f0ea89eae43d766546b5ba7e5f7c6fdc0330`

## Estado
aprobada 2026-12-28, y A5 completada ese mismo día, antes de medir las 20. SOKA eligió A5 y A9 entre las opciones de la revisión de la tarea 25. El resto lo aprueba al pedir la tarea 26, antes de
ajustar.
