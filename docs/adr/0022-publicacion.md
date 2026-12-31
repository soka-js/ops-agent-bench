# ADR 0022 (D22)

## Contexto
El examen de `v2` se corrió y se calificó ([ADR 0021](0021-plan-del-examen.md)). Falta la meta 5: README, resultados y demo, para el 24 de enero de 2027. Quien lo va a leer
contrata afuera y tiene poco tiempo.

## Decisión
- **W1. En inglés lo que lee quien llega:** el README, el análisis del examen y la demo. Los ADR y las tareas siguen en español (ADR 0005).
- **W2. Los números salen de `results/`.** `tests/test_readme.py` vuelve a calcular la tabla del README, el valor p, la gráfica y los conteos del análisis, y falla si no coinciden.
- **W3. Los fallos se cuentan todos.** `docs/exam-v2-causes.json` le pone una causa a cada uno de los 22 fallos del agente. Las causas las puso Claude leyendo las conversaciones: es un juicio, no una
  medición, y por eso la lista está a la vista.
- **W4. La demo es una página fija** que reproduce las 300 conversaciones del examen, con aciertos y fallos. No llama a ningún modelo ni cuesta nada. Va en otra tarea, cuando SOKA la vea.
- **W5. Licencias.** El código, MIT. Las cifras que salen de la CVM siguen con la suya, ODbL.
- **W6. Se dice cómo se hizo:** qué hicieron las IA y qué decidió SOKA.
- **W7. Antes de hacerlo público,** otra revisión del historial, los ZIP congelados en la primera versión publicada (ADR 0001) y el sí de SOKA. Publicar no se puede deshacer.

## Alternativa
- **W1.** Todo en inglés: habría que traducir 22 ADR y 32 tareas, y cambiaría lo que se decidió en su momento.
- **W2.** Escribir los números a mano y revisarlos. Un número viejo en el README no lo nota nadie.
- **W4.** Un video corto, o el agente corriendo en vivo. En vivo cuesta dinero o necesita el PC de SOKA prendido.

## Consecuencias
- El examen queda usado y a la vista. Medir una versión nueva necesita preguntas nuevas.
- El README dice "MIT" y "ODbL" según las fuentes. Nadie con formación legal lo revisó.

## Estado
aprobada 2026-12-31. SOKA eligió el README en inglés y la demo como página. El resto lo aprueba al pedir la tarea 32.
