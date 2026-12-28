# ADR 0015 (D15)

## Contexto
En `v1` las preguntas salen de plantillas. La línea base sin IA acierta 40 de 40 en ajuste y 0 de las 30 que
tienen respuesta cuando cambia la redacción ([ADR 0012](0012-linea-base.md)). Con ese banco un agente solo
puede empatar. SOKA eligió el 2026-12-25 un banco nuevo con otra redacción y con preguntas más difíciles.
Nadie ha corrido el examen de `v1`.

Medido el 2026-12-25 en los datos congelados, sobre empresas con cierre el 2025-12-31 y activo de 1.000.000 o más:
- 3.912 empresas de la SEC y 423 de la CVM. Ningún nombre se repite.
- 62 empresas de la CVM cambiaron en su informe de 2025 alguna cifra de 2024, en más de 0,1 %.
- 1.079 de la SEC y 14 de la CVM no reportan lo necesario para la razón corriente.
- Un generador de prueba sacó 120 preguntas difíciles, 24 por tipo, sin repetir empresas ni empates. Usa 252 de
  las 417 empresas disponibles de la CVM.

Medido el 2026-12-25 en la primera versión de las 60 preguntas de ajuste, que pasaron todas las comprobaciones:
- 52 dicen el nombre habitual de la cifra, como `total assets`. Las otras 8 son las del estilo que lo prohibía.
- `lexical`, sin ajustar, acierta 14 de 60: las 14 que no tienen respuesta y ninguna de las otras 46.
- Un programa de palabras clave, escrito después de ver las preguntas, entiende qué piden esas 52 y ninguna de las 8.
  Es un techo: recibe los nombres de las empresas y no calcula la respuesta.

Medido el mismo día en la segunda versión, ya con los tres grupos de V13:
- Aquel programa, sin tocarlo, entiende 19 de 20 con nombre habitual, 1 de 20 con otro nombre y 0 de 20 descritas. Con
  patrones escritos después de verlas entiende las 60: otra vez es un techo.
- 52 pasaron a la primera. Las 11 dudas del lector, en dos vueltas, salieron de dos causas: 5 preguntas por una fecha que la
  presentación de 2025 no trae, y 6 de otros nombres de la razón corriente.
- Al reescribir esas 5, Gemini agregó "2022 annual filing", que el encargo no pide. Ningún programa lo notó.
- Las descritas se parecen entre sí: las 12 que hablan del activo dicen "everything ... owned".

Medido el mismo día en la tercera versión, con V14 a V16: las 60 pasaron a la primera el texto y los dos lectores, y en un
control cada lector notó 12 de 12 preguntas dañadas y no marcó ninguna de 12 intactas. Los dos eran el mismo modelo y sus
lecturas de las 60 son idénticas.

## Decisión
- **V1. Dos bloques.** `R`, redacción: los mismos datos y respuestas de `v1`, con otras palabras; 200 de examen y
  40 de ajuste. `D`, difíciles: 100 de examen y 20 de ajuste. `v1` queda intacto, como control.
- **V2. Cinco tipos difíciles,** 20 de examen y 4 de ajuste de cada uno:
  1. **Dos pasos:** hallar la empresa con más activo, patrimonio, caja operativa, utilidad o crecimiento entre
     cinco, y calcular otra cosa de esa empresa.
  2. **Contar:** cuántas de cinco cumplen una condición, como tener pérdidas. La respuesta va de 1 a 4, repartida
     por igual.
  3. **Brasil y EE. UU.:** comparar dos empresas de cada país, solo con razones que se calculan igual en los dos:
     razón corriente y crecimiento del activo.
  4. **Cifra corregida,** solo CVM: cuánto cambió una cifra de 2024 entre el informe de 2024 y el de 2025.
  5. **Trampa:** dos pasos cuyo último dato no existe. La respuesta correcta es "no se puede". En la CVM solo sirven
     14 bancos, que no reportan utilidad ni patrimonio en nuestras cuentas: ahí el primer paso es el activo o su
     crecimiento.
- **V3. Identificadores.** `R` conserva el CNPJ o CIK, para que lo único que cambie sea la redacción. `D` nombra a las
  empresas solo por su nombre. Todo en inglés.
- **V4. Quién escribe.** Gemini, en una conversación nueva y sin ver el repo. Recibe el dato que se pide, nunca la
  respuesta, y un estilo distinto por pregunta. No puede usar las frases de las plantillas.
- **V5. Quién comprueba.** Un programa revisa que estén las empresas y las fechas, y que no haya frases de plantilla.
  Otro modelo, de otra familia, lee solo la pregunta y dice qué pide; tiene que coincidir con el original. Si no, se
  reescribe hasta tres veces. Las que queden las decide SOKA. **Ninguna se bota:** eso dejaría solo las que una IA
  entiende. Se publica cuántas se reescribieron.
- **V6. SOKA lee las 60 de ajuste** antes de congelar. Nadie que ajuste el agente o la línea base lee el examen.
- **V7. Respuestas exactas.** Como en `v1`: dos cálculos independientes, uno en Python y otro en SQL. Si difieren, se
  detiene. La selección es fija: sale del SHA-256 de la semilla, sin azar.
- **V8. Comparación justa.** `lexical` se puede ajustar con las 60 de ajuste, dos veces como máximo, igual que en `v1`.
  Se publica antes y después de ajustarla. Desde el [ADR 0017](0017-linea-base-y-agente-en-v2.md), se ajusta con 40 y se mide con las otras 20.
- **V9. Qué se afirma.** Antes del examen se fija una sola comparación principal: un modelo contra `lexical` ajustada,
  sobre las 300 de `v2`, con McNemar y p < 0,05. Lo demás, por bloque o por tipo, es descriptivo.

- **V10. Reglas de la casa.** Una persona no define cada razón cuando pregunta. Las definiciones van en
  `prompts/house_rules.md` y no en la pregunta: qué informe se usa, qué utilidad y qué patrimonio, cómo se calcula cada
  razón y en qué unidad se responde. Dicen lo mismo que definía `v1`. Las reciben igual quien escribe, quien comprueba,
  el agente y la línea base.
- **V11. Ocho estilos,** repartidos por igual con la semilla: chat, correo, nota de voz, analista, orden,
  al revés, periodista y lista de tareas. Los encargos, las instrucciones y las comprobaciones quedan en el repo.
- **V12. Primero las de ajuste.** Se escriben y se comprueban las 60 de ajuste, SOKA las lee, y con lo aprendido se
  escriben las 300 de examen. Después de eso las instrucciones no cambian. V13 salió de la primera versión de las 60; por
  eso se escriben otra vez.
- **V13. Cómo se nombra la cifra.** Tres grupos iguales, 100 de examen y 20 de ajuste cada uno:
  1. `usual`: con su nombre habitual, como `current ratio`.
  2. `other_name`: con otro nombre aceptado, como `working capital ratio`.
  3. `described`: descrita en palabras de todos los días, sin términos contables.

  Se reparten con la semilla dentro de cada tipo, para que ningún grupo quede con más preguntas fáciles. La tabla de
  nombres habituales y la lista de términos están en `prompts/v2_writer.md`, y un programa revisa que se cumplan. El
  estilo "palabras de todos los días" se cambia por "nota de voz". Los resultados se publican también por grupo.
- **V14. Otros nombres, de una lista.** `other_name` usa un nombre de la tabla de `prompts/v2_writer.md`, y un programa revisa
  que esté. Solo entran nombres de uso común que signifiquen exactamente la misma cifra. "Return on total assets" queda
  fuera: AccountingTools e Investopedia lo calculan con la utilidad antes de intereses e impuestos. El lector recibe la
  misma tabla.
- **V15. La presentación no se nombra** si el encargo no lo hace. Un programa lo revisa. Al lector se le dice que no es una
  duda si la presentación de 2025 trae o no esa fecha: eso lo decide quien contesta.
- **V16. Dos lectores.** Cada pregunta la leen dos lectores que no se ven entre sí. Pasa si ninguno marca nada.
  En el examen son dos modelos distintos, ninguno de Google, si el segundo pasa antes el mismo control.
- **V17. El examen se escribe a ciegas.** Quien dirige solo ve ids, códigos y conteos, nunca una pregunta, una empresa ni el
  texto de una duda. Se escribe en cinco conversaciones de 60. Entre las preguntas que leen los lectores van 20 de ajuste, 10
  de ellas dañadas, para medir si leyeron con atención el examen mismo. Las copias que queden no se borran: se tratan como
  `exam/`, y nadie las abre.

## Alternativa
- **V1.** Una sola mezcla, sin separar qué falla por la redacción y qué por la dificultad.
- **V2.** Solo tres tipos, con más preguntas de cada uno.
- **V3.** Preguntas en portugués para las empresas de Brasil. Queda para después: cambiaría dos cosas a la vez.
- **V4.** Que las escriba SOKA a mano: 360 preguntas.
- **V5.** Botar las dudosas.
- **V10.** Poner cada definición dentro de la pregunta, como en `v1`: textos largos y parecidos entre sí.
- **V8.** No tocar `lexical`. Sería competir contra un rival preparado para otro examen.
- **V14.** Que quien escribe elija el sinónimo. En la segunda versión, 8 de 20 no salen en la lista.
- **V17.** Leer el examen antes de congelarlo. Encontraría errores que los programas no notan, pero quien lo lea ya no podría
  ajustar el agente ni la línea base.
- **V16.** Un solo lector, como en las dos primeras versiones: uno marcó una duda que otro dejó pasar.
- **V13.** Dejar las instrucciones como estaban. La línea base ajustada podría quedar tan alta que un agente casi no
  tendría cómo superarla.

## Consecuencias
- Margen de error al 95 %, en el peor caso: ±5,7 puntos en las 300, ±6,9 en `R` y ±9,8 en `D`. Por tipo difícil, con
  20 preguntas, no se afirma nada.
- Decir siempre "no se puede" acierta 25 % de `R` y 20 % de `D`.
- Quien escribe es una IA y quien contesta también. Puede favorecer al agente, sobre todo si es de la misma familia.
  Se declara, y V5 evita la parte más grave.
- V13 hace el banco más difícil para la línea base, y eso puede favorecer al agente. Por eso los grupos son iguales, el
  resultado se publica por grupo, y se decidió antes de correr cualquier agente. Por grupo, con 100 preguntas, el margen
  es ±9,8 puntos.
- Quien escribe es una sola IA y describe casi siempre igual. Una línea base ajustada con las 60 puede aprender esas frases y
  acertar muchas de las descritas del examen. Se declara y no se corrige: prohibir la frase más común solo la cambiaría
  por otra.
- Hay que ampliar los dos cálculos, el generador y el calificador. El calificador tiene que seguir dando lo mismo en
  `v1`.
- El costo de correr al agente no se ha medido. Se mide con las 60 de ajuste antes de gastar en el examen.

## Estado
aprobada 2026-12-25. V10 a V12 se agregaron ese mismo día, antes de escribir la primera pregunta. V13 se aprobó también
ese día, después de leer la primera versión de las 60 de ajuste y antes de correr un agente. V14 a V16
salieron de la segunda versión, también antes de correr un agente. V17 y los dos modelos de V16 se agregaron antes de
escribir el examen.
