# ADR 0010 (D10)

## Contexto
El criterio de acierto (E5) también se pre-registra: el programa que lo aplica debe existir antes de
correr la línea base o cualquier agente. Un sistema que siempre diga "no se puede" acertaría 50 de
200, un 25 %, así que el total solo no basta.

## Decisión
- **J1. Formato.** Estricto: la respuesta es solo el JSON del ADR 0008. Lo demás es fallo y se
  cuenta aparte.
- **J2. Faltantes.** Una pregunta sin responder es fallo. Siempre se divide entre todas las
  preguntas. Un id repetido o desconocido detiene el programa.
- **J3. Informe.** Total, por tipo y por fuente, con intervalo de Wilson al 95 %. Aparte, cuántas
  veces inventó una respuesta y cuántas se rindió teniéndola.
- **J4. Diagnóstico.** Cada error se clasifica. No cambia la nota.
- **J5. Evidencia.** Se mide aparte: si citó la fuente, la cuenta y la fecha correctas.
- **J6. Comparar dos sistemas.** Prueba exacta de McNemar sobre las mismas preguntas. Solo se afirma
  que uno es mejor con p < 0,05.
- **J7. Cuidar el examen.** Se ajusta solo con las 40 de ajuste. Calificar el examen pide
  confirmación y cada corrida queda en `results/exam_runs.jsonl`.

## Alternativa
- **J1.** Buscar el JSON dentro del texto.
- **J2.** Calificar solo lo respondido.
- **J3.** Solo el total.
- **J4.** Solo acierto o fallo.
- **J5.** No medir la evidencia.
- **J6.** Comparar porcentajes a ojo.
- **J7.** Correr el examen cuando sea.

## Consecuencias
- Si dos sistemas difieren en 20 preguntas, hace falta ganar 15 a 5 (p = 0,041); 14 a 6 no alcanza
  (p = 0,115).
- Correr el examen varias veces ajustando entre una y otra invalida el resultado.

## Estado
aprobada 2026-12-24
