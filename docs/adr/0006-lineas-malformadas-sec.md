# ADR 0006 (D6)

## Contexto
La línea 2.451.014 de `num.txt` (SEC 2026q1) trae 11 campos y el encabezado 10. El texto
de la regla se escribió antes del diagnóstico; SOKA la aprobó cuando el primero ya se
había corrido. La prioridad de C sobre B se decidió después de ver el resultado.

## Decisión
- **A.** Si el campo extra cae en `footnote` y los 9 primeros son válidos: volver a unir
  el texto en `footnote` y reportarlo como `FINDING` con su conteo.
- **B.** Si cae en otra columna o los 9 primeros no son válidos: no adivinar; excluir ese
  informe (`adsh`) completo del banco de pruebas y registrarlo, como en D4.
- **C.** Si los campos vienen entre comillas: cambiar el lector para respetarlas.

C tiene prioridad sobre B: recupera el dato exacto sin adivinar. Si hay mezcla, cada línea
sigue su caso. El ZIP nunca se modifica.

## Estado
aprobada 2026-12-23
