# Tarea 10: el calificador

Para Antigravity, por el carril. Preparada por Claude desde el chat el 2026-12-24.

**Quién manda en esta corrida:** esta tarea y la sección "Reglas de este proyecto" de `AGENTS.md`
mandan sobre `CLAUDE.md`. Ya tienes el sí para escribir lo que pide esta tarea. No crees archivos en
`logs/` ni los leas.

**No abras `benchmark/v1/exam/`**, ni para leer ni para probar. Es el examen. Usa `dev/`.

Usa siempre `.venv\Scripts\python.exe`; `python` a secas abre la tienda de Microsoft. Solo biblioteca
estándar, `duckdb` donde se indica y `pytest`. Si falta una decisión, no la tomes: termina con estado
`bloqueado` y la pregunta.

## Decisiones ya aprobadas
`docs/adr/0010-calificador.md` (J1 a J7), `docs/adr/0008-especificacion-del-banco.md` (F1, F2 y F5) y
E5 en `docs/adr/0007-banco-de-pruebas.md`. Python puro, `Decimal` para todos los valores.

## Archivos
Crea solo `scripts/grade.py` y `tests/test_grade.py`.

## Calificar
```
scripts/grade.py score --split dev --responses FILE --out DIR --name NAME [--confirm-exam]
```
- `FILE` es JSONL. Cada línea tiene exactamente `id` y `response`, un texto con lo que contestó el
  sistema, tal cual. Un `id` repetido, desconocido o de otro grupo detiene el programa (código 1).
- Antes de calificar, comprueba el SHA-256 del `answers.jsonl` contra `benchmark/v1/meta.json`.
- Si `DIR` existe, se detiene.
- Con `--split exam` y sin `--confirm-exam` se niega (código 1) y no escribe nada. Con ella, primero
  agrega una línea a `results/exam_runs.jsonl` (crea la carpeta si falta): `utc`, `name`,
  `responses_sha256`, `answers_sha256`, `grader_sha256` (el de `grade.py`), `hits`, `total`. Nunca
  reescribe las líneas anteriores.

### Formato válido
El texto completo es un objeto JSON con exactamente `status`, `value`, `company` y `evidence`, sin
claves repetidas. Espacios al comienzo o al final se aceptan; cualquier otro texto, no.
- `status`: `answered` o `no_answer`.
- `value`: `null` o un **texto** que cumple `-?\d+(\.\d+)?` completo. Un número JSON no es válido.
- `company`: `null` o un texto no vacío.
- `evidence`: lista, quizá vacía, de objetos con exactamente `source`, `account` y `period`, textos.
- Con `no_answer`, `value` y `company` son `null`. Con `answered`, exactamente uno de los dos no lo es.

### Resultado de cada pregunta
`outcome` es uno de estos, y `detail` es `null` salvo en `wrong`:

| `outcome` | Cuándo |
|---|---|
| `missing` | no hay respuesta para esa pregunta |
| `bad_format` | no cumple el formato |
| `invented` | contestó y la respuesta correcta es `no_answer` |
| `gave_up` | dijo `no_answer` y sí había respuesta |
| `correct` | `direct`: igual como `Decimal`. `calculation`: diferencia absoluta de 0,0001 o menos. `comparison`: `company` idéntico. `no_answer`: dijo `no_answer` |
| `wrong` | lo demás |

`detail` de `wrong`, el primero que cumpla. "Igual" usa la misma regla de acierto del tipo:
1. `wrong_field`: dio `company` donde iba `value`, o al revés.
2. En `comparison`: `other_company` si es una de las cinco; si no, `unknown_company`.
3. `sign`: el valor con el signo cambiado es igual.
4. `scale`, solo en `direct`: el valor por 1.000, por 1.000.000, entre 1.000 o entre 1.000.000 es igual.
5. `percent`, solo en `calculation`: el valor dividido entre 100 es igual.
6. `other_metric`: es igual a otra métrica de esa empresa en `benchmark/v1/inputs/facts.csv`. Un monto
   solo se compara con montos y un cociente solo con cocientes.
7. `other`.

### Evidencia
`evidence_ok` es `true` o `false` si la respuesta es válida, contestó y la correcta es `answered`; si
no, `null`. Es `true` si entre lo citado están **todas** las cuentas necesarias, con su `source`
(`sec-fsds-2026q1` o `cvm-dfp-2025`), su `account` y su `period`. Citar de más no la daña.
- `account` es la etiqueta en la SEC y el código en la CVM, según la tabla F1 del ADR 0008.
- `period` es el campo `date` de la respuesta correcta.
- Un cociente necesita sus dos cuentas. `asset_growth` necesita el activo total en `date` y en el
  último día del mismo mes del año anterior.
- En `comparison`, las cuentas de la métrica; no hace falta la empresa.

### Lo que escribe
- `DIR/graded.jsonl`: `id`, `outcome`, `detail`, `evidence_ok`, en el orden de `answers.jsonl`. No
  incluye la respuesta correcta.
- `DIR/summary.json`: `name`, `split`, `hits`, `total`, `accuracy`, `ci95` (Wilson, z =
  1,959963984540054, `[bajo, alto]` entre 0 y 1), `outcomes` (los seis, también en cero), `details`,
  `by_type`, `by_source` y `by_type_and_source` (cada uno con `hits`, `total`, `accuracy` y `ci95`),
  `invented_rate` (sobre las `no_answer`), `gave_up_rate` (sobre las `answered`), `evidence`
  (`ok` y `total`), `responses_sha256`, `answers_sha256` y `grader_sha256`.
- En la terminal, un resumen legible. Nunca imprime respuestas correctas.

## Comparar
```
scripts/grade.py compare DIR_A DIR_B
```
Lee los dos `graded.jsonl` y sus `summary.json`. Si no son del mismo grupo o no tienen los mismos ids,
se detiene. Cuenta las que acertó solo A y solo B, y calcula la p de McNemar exacta de dos colas:
`min(1, 2 * P(X >= max(solo_a, solo_b)))` con `X ~ Binomial(solo_a + solo_b, 0.5)`, con enteros y
`math.comb`. Sin diferencias, p = 1. Imprime los aciertos de cada uno, `solo_a`, `solo_b`, p y una
frase: `<nombre> is better (p < 0.05)` o `No difference can be claimed`.

## Pruebas
Con un banco inventado y pequeño en una carpeta temporal (el programa recibe la raíz en
`main(argv, root=...)`). Cubre cada fila de las tablas, los límites (0,0001 exacto y un poco más), cada
`detail` y su orden de prioridad, la evidencia de un cociente y de `asset_growth`, el registro del
examen (dos corridas, dos líneas), Wilson contra 160 de 200 (0,739 y 0,850) y McNemar contra 15 a 5
(0,0414) y 14 a 6 (0,1153).

## Calidad de las pruebas
La vez anterior, 9 de 10 errores puestos a propósito pasaron sin que las pruebas los notaran. Esta vez
se va a repetir ese ensayo sobre tu código. Antes de entregar, hazlo tú: copia el código a
`build/mut/`, rompe al menos 12 reglas distintas de esta tarea, una por una, y comprueba que alguna
prueba falle con cada una. Agrega las pruebas que falten, borra `build/mut/` y pon la lista de los
cambios en tu resumen.

## Entrega
- Un commit en la rama actual, solo con los archivos de esta tarea.
- Sin push, sin cambiar de rama y sin tocar `main`. `git status --short` queda vacío.
- Todas las pruebas que ya existían siguen pasando.
- En el resumen, di qué no se corrió y cualquier parte ambigua, con la lectura que elegiste.
