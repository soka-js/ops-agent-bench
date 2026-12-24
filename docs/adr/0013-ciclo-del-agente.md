# ADR 0013 (D13)

## Contexto
La Meta 3 pide un agente con registro de cada ejecución. El modelo, su costo y las llaves los decide
SOKA. El resto se puede construir y probar sin llamar a ningún modelo.

## Decisión
- **M1. Ciclo propio y corto,** sin framework: el modelo pide herramientas, el programa las corre y
  se repite hasta una respuesta o un límite de 12 pasos.
- **M2. Interfaz de modelo.** El ciclo no sabe qué proveedor hay detrás. Por ahora solo existe un
  modelo simulado, para las pruebas.
- **M3. Registro completo.** Cada corrida guarda su configuración, cada mensaje, cada llamada, los
  tokens, el tiempo y el SHA-256 del prompt.
- **M4. El prompt es un archivo** versionado en `prompts/`. No menciona las trampas conocidas de los
  datos.
- **M5. Se puede retomar** una corrida cortada sin repetir lo respondido.

## Alternativa
- **M1.** Un framework de agentes.
- **M2.** Atarse a un proveedor desde el principio.
- **M4.** Contarle al agente las trampas. Queda como variante para medir cuánto ayuda.

## Consecuencias
- Cambiar de modelo es agregar una clase.
- Falta decidir: proveedor, modelo, presupuesto y dónde vive la llave.

## Estado
provisional: la decidió Claude el 2026-12-24, con permiso de SOKA para avanzar en su ausencia. Falta
su aprobación.
