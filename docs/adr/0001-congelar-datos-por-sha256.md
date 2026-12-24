# ADR 0001 (D1)

## Contexto
La CVM actualiza sus archivos cada semana con los documentos que las empresas vuelven a
presentar. Sin congelarlos, cambiarían las respuestas pre-registradas del banco de pruebas.

## Decisión
Congelar los datos por SHA-256 en `data/manifest.json`; los ZIP no van a git

## Alternativa
Usar siempre la última versión

## Consecuencias
- Si la fuente cambia después de congelada, `data.py` se detiene; no reemplaza el archivo.
- Quien clone el repo más adelante puede no conseguir el mismo ZIP en la fuente. Para que
  otros reproduzcan los resultados hay que publicar los ZIP en la Meta 5.

## Estado
aprobada 2026-12-23
