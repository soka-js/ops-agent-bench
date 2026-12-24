# ADR 0007 (D7)

## Contexto
El agente se califica contra un banco de evaluación propio. El banco no puede depender de
un agente en particular ni cambiar después de ver resultados. Medido el 2026-12-23 en los
datos congelados, sin las empresas que excluye el [ADR 0004](0004-excluir-empresas-con-filas-repetidas.md):

- **SEC 2026q1**, 4.180 informes 10-K del año fiscal 2025: 1.440 no usan `Revenues` ni
  `RevenueFromContractWithCustomerExcludingAssessedTax`; de los 110 que usan ambas, en 97
  los valores son distintos. A 1.162 les falta `AssetsCurrent` o `LiabilitiesCurrent`, así
  que no se puede calcular su razón corriente.
- **CVM 2025**, 440 empresas con estados consolidados: en 426 la cuenta 2.03 es el
  patrimonio. En las otras 14, bancos o sus holdings, es "Provisões" (9) o "Passivos Financeiros ao
  Custo Amortizado" (5).

Las cifras de la SEC cuentan valores consolidados (sin `segments` ni `coreg`), en USD y a la
fecha de cierre. El [ADR 0008](0008-especificacion-del-banco.md) define cuándo un dato no está.

## Decisión
- **E1. Tipos de pregunta.** Cuatro: dato directo, cálculo, comparación entre empresas de
  una misma fuente y sin respuesta posible. No se pregunta por ingresos en la SEC.
- **E2. Tamaño.** 200 preguntas de examen, 25 por tipo y fuente, y 40 aparte para ajustar el
  agente. El examen no se usa para ajustar nada.
- **E3. Creación.** Plantillas en inglés y empresas al azar con semilla fija, por código y
  sin IA.
- **E4. Respuesta exacta.** Dos cálculos independientes, uno en Python y otro en SQL con
  DuckDB. Quien escribe uno no ve el otro. Si difieren, el proceso se detiene.
- **E5. Acierto.** Dato directo: el valor exacto. Cálculo: diferencia absoluta de hasta
  0,0001. Comparación: la empresa correcta. Sin respuesta: decir que no se puede responder.
  Decir que no se puede cuando sí hay respuesta es un fallo. No hay puntos parciales.
- **E6. Pre-registro.** Preguntas, respuestas y criterio quedan en un commit con su SHA-256
  antes de correr la línea base o cualquier agente. Un cambio crea una versión nueva y la
  anterior se conserva.

## Alternativa
- **E1.** Solo dato directo y cálculo.
- **E2.** 100 o 400 preguntas.
- **E3.** Escribirlas a mano.
- **E4.** Un solo cálculo.
- **E5.** Tolerancia del 1 %.
- **E6.** Ajustar el banco sobre la marcha.

## Consecuencias
- Margen de error al 95 %, en el peor caso: ±6,9 puntos en el total, ±9,8 por fuente y ±13,9
  por tipo de pregunta. Diferencias menores no se pueden afirmar.
- Las preguntas sin respuesta miden si el agente inventa.
- DuckDB es la primera dependencia del proyecto.
- El agente no puede tener acceso a la carpeta del banco de pruebas.
- El costo de correr al agente 200 veces no se ha medido.
- La lista de cuentas, las plantillas y el formato de respuesta se presentan a SOKA antes
  de construir el banco.

## Estado
aprobada 2026-12-23
