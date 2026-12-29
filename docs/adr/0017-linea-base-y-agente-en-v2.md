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
Pendiente. Lo llena la tarea 26, con la huella de los dos archivos de `lexical_v2`.

## Estado
aprobada 2026-12-28, y A5 completada ese mismo día, antes de medir las 20. SOKA eligió A5 y A9 entre las opciones de la revisión de la tarea 25. El resto lo aprueba al pedir la tarea 26, antes de
ajustar.
