# ADR 0011 (D11)

## Contexto
La línea base y el agente necesitan consultar los datos congelados. Si cada uno los lee a su manera,
la comparación mezcla dos cosas: qué tan bien razona y qué tan bien lee archivos.

## Decisión
- **K1. Un almacén común.** `build/store.duckdb`, construido desde los ZIP congelados, todo como
  texto y sin corregir nada.
- **K2. Las mismas cuatro herramientas para todos:** buscar empresa, buscar cuentas, ver valores y
  calcular. Son funciones de Python, sin framework.
- **K3. Datos crudos.** Las herramientas devuelven la escala, la moneda, la fecha y el segmento tal
  como vienen. No multiplican por mil ni eligen la fila correcta: eso lo decide quien responde.
- **K4. Sin acceso al banco.** Ninguna herramienta lee `benchmark/` ni recibe rutas o SQL.
- **K5. Filas siguientes.** Las listas se cortan en 50. `get_values` acepta un argumento opcional,
  `offset`, para pedir las que siguen. No cambia qué filas hay ni su orden.
- **K6. El nombre de la fuente.** Las filas de la SEC en `get_values` traen `source_id`, como las de la
  CVM. El calificador lo pide en la evidencia y, sin él, ningún agente puede saberlo. El almacén lo toma de
  `config/sources.toml`; no se escribe a mano en `tools.py`.

## Alternativa
- **K1.** Leer los ZIP en cada pregunta.
- **K2.** Dar al agente SQL libre, o usar un framework de agentes.
- **K3.** Devolver los valores ya normalizados, lo que resolvería parte del examen.
- **K5.** Subir el límite, o dejarlo así y declararlo como limitación.
- **K6.** Decirle el nombre al agente en el prompt.

## Consecuencias
- El agente puede caer en las trampas reales de los datos, que es lo que se quiere medir.
- SQL libre queda como una variante para comparar más adelante.
- Sin K5, en 101 de 25.447 parejas empresa-cuenta de la SEC la fila correcta quedaría fuera del
  alcance de quien responde. Medido el 2026-12-24 sobre las siete etiquetas del ADR 0008.

## Estado
aprobada 2026-12-24. K6 se agregó ese mismo día, después de probar el ciclo del agente.
