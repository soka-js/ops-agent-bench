# ADR 0004 (D4)

## Contexto
Algunos informes repiten la misma cuenta. Sumarla la contaría doble, y a veces las
repeticiones traen datos distintos: 43 claves en la CVM y 16 en la SEC. Elegir una sería
adivinar.

## Decisión
Excluir del banco de pruebas a las empresas con filas repetidas

## Alternativa
Quitar las repeticiones

## Consecuencias
- Salen 5 de 709 informes de la CVM en 2024, 5 de 675 en 2025 y 1 de 6.169 en la SEC.
- La lista se lee de `data/manifest.json`; no se escribe a mano.
- Los datos crudos no se tocan.

## Estado
aprobada 2026-12-23
