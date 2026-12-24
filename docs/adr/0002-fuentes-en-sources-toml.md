# ADR 0002 (D2)

## Contexto
El motor debe ser general: agregar una fuente o un país no debería obligar a reescribirlo.

## Decisión
Lo específico de cada fuente va en `config/sources.toml`

## Alternativa
Un módulo por país

## Consecuencias
- Una fuente nueva con un formato conocido es un bloque más de configuración.
- Un formato nuevo sí puede requerir código, como pasó con las comillas de la SEC
  ([ADR 0006](0006-lineas-malformadas-sec.md)).

## Estado
aprobada 2026-12-23
