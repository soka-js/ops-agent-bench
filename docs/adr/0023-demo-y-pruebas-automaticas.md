# ADR 0023 (D23)

## Contexto
SOKA vio la demo y le gustó. La tarea 32 trajo además la lectura de alguien que no conocía el proyecto. Aprobó sumarle una entrada guiada y poner pruebas automáticas en GitHub. Lo demás queda para después de publicar.

## Decisión
- **X1. La demo vive en `docs/demo/`:** una página y 31 archivos de datos. No llama a ningún modelo.
- **X2. Los datos salen del registro.** `scripts/export_demo.py` los arma y `tests/test_demo.py` los vuelve a armar y compara byte por byte. También comprueba los números del resultado que están escritos en la página. Las horas, el equipo y las preguntas de práctica
  se revisaron a mano. Si al registro o a los resultados les falta o les sobra una pregunta, un resultado o un tipo de evento, el programa se detiene.
- **X3. El registro completo del examen entra a git,** comprimido, en `results/examen_v2/agente/events.jsonl.gz`. Su contenido tiene que dar la huella de `events.sha256`, que se guardó al calificar.
- **X4. Entrada guiada:** tres preguntas a un clic. Una que solo acertó el agente (061), una en la que no supo parar (148) y una que leyó mal (164).
- **X5. Cuando los dos coinciden.** El agente y las reglas dieron la misma respuesta en 218 preguntas, y las 218 están bien. Se vio después del examen: se cuenta como una pista, no como un resultado.
- **X6. Pruebas automáticas** en cada subida, en Linux, con Python 3.11 y 3.14. Corren sin los datos de la CVM y la SEC, y solo pueden leer el repositorio.
- **X7. La página se publica con GitHub Pages** desde la carpeta `docs/` de `main`, cuando el repositorio sea público. Hasta ese día el enlace del README no abre.
- **X8. Correcciones del lector de la tarea 32.** El README dice también lo que favorece al agente, qué son las barras de 70 y 141, el aviso de formato, la memoria del PC y que la corrida se cortó una
  vez. Trae cuatro preguntas de ejemplo. El análisis ya no dice que la sospecha haga daño, ni que la pregunta 098 sea dudosa. La causa `kept_doubting` pasa a `went_in_circles`, porque en `008` y
  `057` el modelo repite la misma frase y en `014` no llegó a decidirse. Los conteos no cambian.
- **X9. Los tres ZIP congelados van en la primera versión publicada, `v1.0`** (ADR 0001). El README ya dice dónde ponerlos. Se suben en la tarea de publicación.

## Alternativa
- **X2.** Guardar solo los datos ya armados: nadie podría comprobar que son los del examen.
- **X3.** Dejar el registro en el PC de SOKA. Pesa menos de 1 MB comprimido y es la evidencia de todo lo demás.
- **X7.** Un flujo propio para publicar solo la demo: más configuración para el mismo resultado.

## Consecuencias
- El repositorio crece unos 6 MB.
- La página usa letras de Google Fonts. Sin ellas se ve con las del sistema.

## Estado
aprobada 2026-12-31. SOKA aprobó la entrada guiada y las pruebas automáticas en el chat. El resto, con X8 y X9, lo aprueba al pedir la tarea 33.
