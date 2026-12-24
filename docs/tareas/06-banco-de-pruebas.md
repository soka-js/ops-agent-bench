# Tarea 06: cálculo en Python, comparador y generador del banco de pruebas

Para Antigravity, por el carril. Preparada por Claude desde el chat; SOKA la aprobó el
2026-12-23 a las 20:42.

**Quién manda en esta corrida:** esta tarea y la sección "Reglas de este proyecto" de
`AGENTS.md` mandan sobre `CLAUDE.md`. Ya tienes el sí para escribir lo que pide esta tarea. No
crees archivos en `logs/` ni los leas.

## Decisiones ya aprobadas
- **ADR:** `docs/adr/0007-banco-de-pruebas.md`, `docs/adr/0008-especificacion-del-banco.md` y
  `docs/adr/0009-generacion-del-banco.md`. Léelos completos antes de escribir.
- **Lenguaje:** Python 3.11 o más, solo biblioteca estándar. DuckDB no se usa en esta tarea.
- **Estructura:** scripts en `scripts/`, pruebas en `tests/`, resultados temporales en `build/`.
- **Pruebas:** `pytest`, ya instalado. Usa siempre `.venv\Scripts\python.exe`; `python` a secas
  abre la tienda de Microsoft.
- **Lectura de los ZIP:** reutiliza `scripts/data.py` (`load_sources`, `load_manifest`,
  `read_rows`, `sha256`, `DataError`), sin modificarlo.

Si falta una decisión, no la tomes: termina con estado `bloqueado` y la pregunta.

## Independencia
Ya existe otro cálculo de lo mismo, hecho por otra persona, y se va a comparar con el tuyo. No
lo busques ni lo abras: está en `%LOCALAPPDATA%\ops-agent-bench` y `logs/` lo menciona. Si lo
abres, tu cálculo no sirve y se repite. Tu guía son los ADR y los datos.

## Archivos
Crea solo estos seis:

- `scripts/calc.py` y `tests/test_calc.py`
- `scripts/compare.py` y `tests/test_compare.py`
- `scripts/build_benchmark.py` y `tests/test_build_benchmark.py`

No modifiques ningún otro archivo del repo. No crees `benchmark/`.

## 1. `scripts/calc.py`
```
.venv\Scripts\python.exe scripts/calc.py --out build/calc_python
```
Escribe `companies.csv` y `facts.csv` como los define el ADR 0008 (F1, F2, F4 y "Salida de cada
cálculo").

- Antes de leer un ZIP, comprueba su SHA-256 contra `data/manifest.json`.
- Aritmética exacta con `decimal.Decimal`, nunca `float`. Los cocientes se redondean a 10
  decimales al escribirlos, con `ROUND_HALF_EVEN`.
- Si una empresa tiene dos valores para la misma métrica, el cálculo se detiene.
- Una `ESCALA_MOEDA` distinta de `MIL` y `UNIDADE` lo detiene.

## 2. `scripts/compare.py`
```
.venv\Scripts\python.exe scripts/compare.py CARPETA_A CARPETA_B
```
Aplica la regla de coincidencia del ADR 0008. Si coinciden, imprime `MATCH`, el número de
empresas y el de valores, y termina con código 0. Si no, imprime cuántas diferencias hay de
cada clase y hasta 20 ejemplos, y termina con código 1. Las clases son: empresas distintas,
métricas que solo están en A, métricas que solo están en B, montos distintos y cocientes que
difieren en más de 1e-9.

## 3. `scripts/build_benchmark.py`
```
.venv\Scripts\python.exe scripts/build_benchmark.py --calc build/calc_python --out build/benchmark
```
Lee `companies.csv`, `facts.csv` y `data/manifest.json`, y escribe el banco. Si la carpeta de
salida existe, se detiene. No usa `random`: todo el orden sale de SHA-256.

### Semilla y orden
- `seed` es el SHA-256, en hexadecimal, de los bytes de `data/manifest.json`. Si el archivo
  tiene algún `\r`, se detiene.
- El orden de las empresas de una fuente para un propósito es ascendente por el SHA-256
  hexadecimal del texto UTF-8 `{seed}:{purpose}:{source}:{company_id}`.

### Empresas que pueden salir
- Tienen `total_assets` de 1.000.000 o más.
- No están entre las usadas como ejemplo al diseñar:

| Fuente | `company_id` |
|---|---|
| `sec` | `1439725`, `945841` |
| `cvm` | `06.626.253/0001-51`, `32.021.201/0001-61`, `42.737.954/0001-21`, `32.681.371/0001-72`, `04.423.567/0001-21`, `92.702.067/0001-96` |

Un valor igual a cero cuenta como si la métrica no existiera. Cada empresa se usa en una sola
pregunta, sumando examen y ajuste.

### Selección
Primero `sec` completa y luego `cvm`. En cada fuente, los propósitos van en este orden, y en
cada propósito primero `exam` y luego `dev`:

| Propósito | Tipo | `exam` / `dev` | Qué empresa sirve |
|---|---|---|---|
| `missing_account` | `no_answer` | sec 15 / 3, cvm 10 / 2 | `missing_current_ratio` = 1 |
| `comparison` | `comparison` | 25 / 5 | cierre 2025-12-31 y tiene la métrica |
| `direct` | `direct` | 25 / 5 | tiene la métrica |
| `calculation` | `calculation` | 25 / 5 | tiene la métrica |
| `missing_year` | `no_answer` | sec 10 / 2, cvm 15 / 3 | `missing_2022` = 1 |

Salvo en `comparison`, cada pregunta toma la primera empresa sin usar que sirva, en el orden de
ese propósito.

La pregunta número `i` (desde 0, y vuelve a empezar en `dev`) usa la métrica `i` módulo el
largo de la lista:

- `direct`: `total_assets`, `total_assets_prev`, `current_assets`, `current_liabilities`,
  `equity`, `cash`, `net_income`, `operating_cash_flow` y, solo en `cvm`, `revenue`.
- `calculation`: `current_ratio`, `return_on_assets`, `equity_ratio`, `asset_growth` y, solo en
  `cvm`, `net_margin`.
- `comparison`: `total_assets`, `net_income`, `operating_cash_flow`, `return_on_assets`,
  `equity_ratio`.

En `comparison`, para cada pregunta se toman las empresas sin usar que sirven, en orden, de
cinco en cinco. Se queda el primer grupo donde el valor más alto supera al segundo por lo menos
en 1 % del valor absoluto del más alto, si es un monto, o en 0,001, si es un cociente. Los
grupos descartados no quedan usados. La respuesta es la empresa del valor más alto.

Si no alcanzan las empresas, el programa se detiene.

### Fechas
La fecha es `closing_date`, salvo en dos casos: `total_assets_prev` usa el último día del mismo
mes del año anterior, y `missing_year`, el último día de ese mes en 2022. `missing_year`
pregunta por `total_assets`; `missing_account`, por `current_ratio`.

### Textos
`{when}` es `for the fiscal year ended {date}` en `net_income`, `operating_cash_flow`, `revenue`,
`return_on_assets`, `asset_growth` y `net_margin`, y `at {date}` en las demás.

**Comienzo, para una empresa**
- `sec`: `According to the 10-K filing of {name} (CIK {company_id}), `
- `cvm`: `According to the consolidated 2025 annual statements (DFP) of {name} (CNPJ {company_id}), `

**Montos** (`direct` y `missing_year`), después del comienzo:
`what {verb} its {label} {when}? Give the exact amount in {USD|BRL}, in units, not thousands.`

**Cocientes** (`calculation` y `missing_account`), después del comienzo:
`what was its {label} {when}, defined as {definition}? Give a decimal rounded to 4 places.`

**Comparación**
- `sec`: `According to their 10-K filings, which of these five companies had the highest {label} {when}? {list}. Answer with the CIK.`
- `cvm`: `According to their consolidated 2025 annual statements (DFP), which of these five companies had the highest {label} {when}? {list}. Answer with the CNPJ.`

Si la métrica es un cociente, antes del `?` va `, defined as {definition}`. `{list}` son las cinco
empresas en el orden en que salieron, como `{name} (CIK {company_id})` o
`{name} (CNPJ {company_id})`, separadas por `; `.

| Métrica | `{verb}` | `{label}` |
|---|---|---|
| `total_assets`, `total_assets_prev` | were | `total assets` |
| `current_assets` | were | `total current assets` |
| `current_liabilities` | were | `total current liabilities` |
| `cash` | were | `cash and cash equivalents on the balance sheet` |
| `equity` | was | `{equity}` |
| `net_income` | was | `{net_income}` |
| `operating_cash_flow` | was | `net cash from operating activities` |
| `revenue` | was | `net revenue from sales of goods and services` |

| Texto | `sec` | `cvm` |
|---|---|---|
| `{equity}` | `stockholders' equity attributable to the parent (excluding non-controlling interests)` | `consolidated equity (including non-controlling interests)` |
| `{net_income}` | `net income attributable to the parent` | `consolidated net income (including non-controlling interests)` |

| Cociente | `{label}` | `{definition}` |
|---|---|---|
| `current_ratio` | `current ratio` | `total current assets divided by total current liabilities` |
| `return_on_assets` | `return on assets` | `{net_income} divided by total assets at year end` |
| `equity_ratio` | `equity ratio` | `{equity} divided by total assets` |
| `asset_growth` | `total asset growth` | `total assets at year end divided by total assets one year earlier, minus one, both as reported in that filing` |
| `net_margin` | `net margin` | `{net_income} divided by net revenue from sales of goods and services` |

### Identificadores
En cada combinación de grupo (`exam` o `dev`), fuente y tipo, las preguntas se numeran desde 0
en el orden en que se crearon. En `no_answer`, primero van las de `missing_account` y sigue la
cuenta con las de `missing_year`. Las preguntas de un grupo se ordenan por el SHA-256 hexadecimal
de `{seed}:id:{split}:{source}:{type}:{n}` y reciben `v1-exam-001` a `v1-exam-200` o `v1-dev-001` a
`v1-dev-040`.

### Archivos que escribe
En UTF-8 y con finales LF. Cada `.jsonl` lleva un objeto por línea, ordenado por `id`, escrito con
`json.dumps(obj, ensure_ascii=False)` y las claves en este orden:

- `exam/questions.jsonl` y `dev/questions.jsonl`: `id`, `question`. **Nada más:** es lo único que
  verá el agente.
- `exam/answers.jsonl` y `dev/answers.jsonl`: `id`, `status`, `value`, `company`, `source`, `type`,
  `reason`, `metric`, `date`, `company_ids`.
- `meta.json`: `json.dumps(obj, indent=2, ensure_ascii=False)` y un salto de línea final. Claves:
  `version` (`v1`), `seed`, `inputs` (SHA-256 de `companies.csv` y `facts.csv`, en ese orden) y
  `files` (SHA-256 de `exam/questions.jsonl`, `exam/answers.jsonl`, `dev/questions.jsonl` y
  `dev/answers.jsonl`, en ese orden).

| Campo | Valor |
|---|---|
| `status` | `answered` o `no_answer` |
| `value` | el texto tal como está en `facts.csv`, en `direct` y `calculation`; si no, `null` |
| `company` | el `company_id` ganador en `comparison`; si no, `null` |
| `reason` | `missing_account` o `missing_year` en `no_answer`; si no, `null` |
| `metric` | la métrica; en `missing_year`, `total_assets` |
| `company_ids` | lista de ids, en el orden del texto |

## Pruebas
Primero la prueba, luego el código. Con datos inventados y pequeños, sin leer `data/raw/`, como
mínimo:

- **calc:** escala `MIL` y `UNIDADE`; código correcto con nombre distinto; período de menos de 12
  meses; filas con `segments`, `coreg`, otra moneda, otro `qtrs` o `value` vacío; cierre en febrero
  de año bisiesto; divisor cero o negativo; las dos banderas `missing_...` y la zona gris; empresa
  en `repeated_keys`; dos valores para la misma métrica; ZIP con otro SHA-256.
- **compare:** iguales; cada clase de diferencia; cocientes dentro y fuera de 1e-9.
- **build_benchmark:** dos corridas dan los mismos bytes; ninguna empresa repetida; filtro de
  1.000.000 y de ceros; grupo de comparación descartado por empate sin gastar sus empresas; las
  fechas; un texto completo de cada tipo y fuente; `questions.jsonl` solo con `id` y `question`; la
  carpeta de salida ya existe; no alcanzan las empresas.

## Criterios de éxito
Fijados antes de empezar; no se cambian:

1. `.venv\Scripts\python.exe -m pytest` pasa completo, con las 21 pruebas que ya existían.
2. `calc.py` sobre los datos reales da exactamente los conteos de la tabla del ADR 0008.
3. `compare.py build/calc_python build/calc_python` da `MATCH` con 4.620 empresas y 49.417 valores.
4. `build_benchmark.py` sobre los datos reales da 200 preguntas de examen y 40 de ajuste, con el
   reparto de la tabla, y dos corridas en carpetas distintas dan los mismos bytes.
5. `git status --short` queda vacío después del commit y solo cambiaron los seis archivos.

Si un conteo del criterio 2 no sale, revisa tu lectura del ADR. Si crees que el error está en el
ADR, termina con estado `bloqueado` y explica cuál.

## Entrega
- Un commit en la rama actual, `banco-v1`, con los seis archivos y este mensaje:
  `Add the Python calculation, the comparator and the benchmark generator`.
- Sin push, sin cambiar de rama y sin tocar `main`.
- Deja `build/calc_python` y `build/benchmark` en el disco; están fuera de git.
- En el resumen, di qué no se corrió (cobertura, formateador, linter) y cualquier parte de esta
  tarea que te haya parecido ambigua, con la lectura que elegiste.
