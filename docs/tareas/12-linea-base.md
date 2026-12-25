# Tarea 12: la línea base sin IA

Para Antigravity, por el carril. Preparada por Claude desde el chat el 2026-12-24.

**Quién manda en esta corrida:** esta tarea y la sección "Reglas de este proyecto" de `AGENTS.md`
mandan sobre `CLAUDE.md`. Ya tienes el sí para escribir lo que pide esta tarea. No crees archivos en
`logs/` ni los leas.

**No abras `benchmark/v1/exam/`**, ni para leer ni para probar. Es el examen. Usa `dev/`.

Usa siempre `.venv\Scripts\python.exe`; `python` a secas abre la tienda de Microsoft. Solo biblioteca
estándar, `duckdb` donde se indica y `pytest`. Si falta una decisión, no la tomes: termina con estado
`bloqueado` y la pregunta.

## Decisiones ya aprobadas
`docs/adr/0012-linea-base.md` (L1 a L4) y `docs/adr/0011-datos-y-herramientas.md`. Usa
`scripts/tools.py` para consultar y `scripts/grade.py` para medir. Python puro.

## Archivos
Crea solo `scripts/baseline.py` y `tests/test_baseline.py`. Puedes agregar grupos a
`tests/mutants_accepted.toml`.

```
scripts/baseline.py --system floor --split dev --store build/store.duckdb --out build/baseline/floor-dev.jsonl
scripts/baseline.py --system lexical --split dev --store build/store.duckdb --out build/baseline/lexical-dev.jsonl
scripts/baseline.py --system lexical --no-glossary --split dev --store build/store.duckdb --out build/baseline/lexical-no-glossary-dev.jsonl
```
- Lee solo `benchmark/v1/<split>/questions.jsonl`. **No abre `answers.jsonl` ni `inputs/`.**
- Escribe el JSONL que recibe `grade.py`: `id` y `response`, con el JSON del ADR 0008 (F5) como texto.
- Con `--split exam` y sin `--confirm-exam` se niega. **No lo corras con el examen.**
- Dos corridas dan los mismos bytes. Si `--out` existe, se detiene.
- `--no-glossary` apaga el glosario y nada más: mismos pesos, mismo umbral. Con `floor`, se niega.

## `floor`
Siempre `no_answer`, sin consultar nada.

## `lexical`
Una búsqueda por palabras, como la haría un programador sin IA que no conoce el banco:

1. Saca de la pregunta los identificadores (`CIK ...`, `CNPJ ...`), las fechas y las palabras.
2. Separa la o las cantidades que se piden. Puede usar señales generales del inglés, como `divided by`
   o `highest`.
3. Para cada cantidad, elige entre las cuentas que reporta la empresa la que más se parece por
   palabras, con pesos por rareza. Para la CVM usa un glosario de **palabras sueltas** inglés-portugués
   de hasta 60 entradas.
4. Elige la fila por fecha y duración. Aplica la escala.
5. Calcula, compara o contesta. Si el parecido queda por debajo de un umbral, o falta la fila,
   contesta `no_answer`.

Llena `evidence` con las cuentas que usó.

### Prohibido
- Una tabla que diga qué etiqueta o código usar para una cantidad ("total current assets" →
  `AssetsCurrent`), en cualquier forma, también dentro del glosario.
- Expresiones que copien las plantillas completas de las preguntas, o casos especiales por id de
  pregunta o de empresa.
- Importar o copiar `calc.py`, `calc_sql.py` o `build_benchmark.py`.

## Ajuste
Puedes calificar con `grade.py` sobre `dev` todas las veces que quieras y ajustar pesos, glosario y
umbral. **No hay meta de puntaje.** Un resultado bajo es un resultado válido: no fuerces la solución.
Ajusta solo la versión con glosario; la otra se mide una vez, al final, con lo que haya quedado.
En el resumen, di cuántas veces ajustaste, el resultado final de `dev` por tipo y fuente **con y sin
glosario**, y qué clase de preguntas no puede resolver y por qué.

## Criterios de éxito
1. `floor` acierta exactamente 10 de 40 en `dev`.
2. `lexical`, con y sin glosario, no tiene ninguna respuesta con mal formato ni faltante.
3. Dos corridas de cada una dan los mismos bytes.

## Pruebas
Con herramientas simuladas y datos inventados: cada paso por separado, la escala, el umbral, el caso
sin fila, una comparación, un cociente, que `--no-glossary` no usa el glosario y que no se abre
`answers.jsonl`.

## Calidad de las pruebas
Se mide como dice `docs/adr/0014-calidad-de-las-pruebas.md`. Antes de entregar, corre:

```
python scripts/mutate.py scripts/baseline.py --tests tests/test_baseline.py
```
Si tus pruebas leen algo fuera de `scripts/`, `tests/`, `config/` y `prompts/`, agrégalo con `--also`
(nunca el examen). Escribe las pruebas que falten hasta que diga `0 pending`. Un cambio que no altera
ningún resultado, o que solo mueve un peso, el glosario o el umbral, se agrega a
`tests/mutants_accepted.toml`, en un grupo nuevo con su razón. Uno que rompe una regla de esta tarea no
se acepta nunca: se escribe la prueba. No cambies `scripts/mutate.py` ni los grupos que ya existen. En el
resumen, pon la línea de totales de cada corrida.

## Entrega
- Un commit en la rama actual, solo con los archivos de esta tarea.
- Sin push, sin cambiar de rama y sin tocar `main`. `git status --short` queda vacío.
- Todas las pruebas que ya existían siguen pasando.
- En el resumen, di qué no se corrió y cualquier parte ambigua, con la lectura que elegiste.
