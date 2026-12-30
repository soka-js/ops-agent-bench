# ADR 0019 (D19)

## Contexto
Medido el 2026-12-29 con las 40 de ajuste: `Qwen4-35B-A3B` acierta 37. Falla 3, y en 2 contestó bien, "no se puede", pero agregó una explicación después
del JSON. `prompts/agent_v2.md` ya dice que no se agrega nada, así que decirlo otra vez en las instrucciones promete poco.

`run.json` guarda la huella de un solo archivo de pesos, y Magnitude usa cuatro para ese modelo: los pesos, una tabla de n-gramas, la parte que lee imágenes y
la que acelera la escritura. Suman 36.840.065.664 bytes. K4 pide que quede fijo el modelo entero (P43). Además, dos cosas podrían parar un examen a la
mitad o contar mal un fallo (P41 y P42).

## Decisión
- **R1. Un aviso de formato, una sola vez.** Si la respuesta final no pasa la lectura del calificador (`parse_response`), el programa le manda al modelo
  `prompts/format_retry.md`. El aviso habla del formato y nada más: no dice si acertó ni menciona la pregunta. `parse_response` solo recibe el texto; no
  ve las respuestas correctas.
- **R2. Vale lo que conteste la segunda vez,** esté bien o mal escrito. Si pide una herramienta, no se corre y queda la primera. El aviso no gasta uno de los 12
  pasos. Una respuesta cortada o que no cabe en el contexto sigue siendo un fallo (K7) y no se vuelve a pedir.
- **R3. Solo en `v2`,** y ahí está siempre, sin una opción que se pueda olvidar en el examen. `run.json` guarda la huella del aviso, y si cambia no se
  retoma. En `v1` no hay aviso.
- **R4. Todos los archivos del modelo.** `--weights` recibe la lista completa, y `run.json` guarda nombre, tamaño y huella de cada uno. La suma se compara con
  la que dice Magnitude.
- **R5. Es el primero de los dos ajustes del agente** (A5). Se queda sin importar cuántas de las 40 suban: solo actúa sobre respuestas que ya eran un
  fallo, así que no puede dañar un acierto. Se decide antes de volver a medir.
- **R6. Lo que escriba el modelo no para la corrida.** Una herramienta sin nombre le devuelve un error, como cualquier otra que no existe. Y solo es "no cabe
  en el contexto" si el servidor lo dice con su código; lo demás es una falla del servidor y detiene la corrida.

## Alternativa
- **R1.** Cambiar las instrucciones, o dejarlo como está y contar esos fallos. SOKA eligió el aviso.
- **R1.** Sacar el JSON de en medio del texto. Sería aceptar lo que la regla prohíbe, y el modelo no se entera.
- **R2.** Avisar hasta que cumpla. Más llamadas, y ya no sería un solo ajuste.
- **R4.** Buscar las partes por el nombre (`-00001-of-00002`). Con Qwen4 falla: su segunda parte está en otra carpeta y se llama distinto.

## Consecuencias
- En la segunda respuesta el modelo puede cambiar de opinión. Es su respuesta, sin ninguna pista de si la primera estaba bien.
- `lexical_v2` no recibe aviso: siempre escribe el formato bien. Se declara en la publicación.
- Las corridas de la tarea 28 no se pueden retomar con este código. Ya están terminadas y quedan como el "antes".
- P44, la versión del servidor escrita a mano, y P45, un paso que no termina en 900 segundos, se deciden con el examen.

## Resultado
Medido el 2026-12-29 con las mismas 40 de ajuste, una corrida, en el commit `7555bb0`, con `Qwen4-35B-A3B` y Magnitude 0.3.34.

| | Antes (ADR 0018) | Después |
|---|---|---|
| Aciertos | 37 de 40, 80,1 a 97,4 % (Wilson 95 %) | **39 de 40**, 87,1 a 99,6 % |
| De las que tienen respuesta | 30 de 31 | 30 de 31 |
| Inventadas | 0 | 0 |
| Respuestas fuera de formato | 2 | 0 |

- **Avisos: 1, y quedó en formato,** con la misma respuesta de antes y sin la explicación que había agregado.
- **De los dos aciertos de más, uno es del aviso.** El otro salió en formato a la primera: con temperatura 0 el modelo no contesta siempre igual. 33 de las 40
  respuestas tienen el mismo texto que antes y en otras 5 solo cambia la evidencia.
- El fallo que queda es el mismo de antes, la cifra en vez de la empresa. Está en formato, así que no hay aviso.
- La evidencia bajó de 30 a 28 de 31. En una de esas el modelo miró otra cuenta y acertó porque la empresa era la misma.

## Estado
aprobada 2026-12-29. SOKA eligió el aviso (R1). El resto lo aprueba al pedir la tarea 29.
