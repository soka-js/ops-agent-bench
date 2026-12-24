# Tarea 11: el almacén de datos y las herramientas

Para Antigravity, por el carril. Preparada por Claude desde el chat el 2026-12-24.

**Quién manda en esta corrida:** esta tarea y la sección "Reglas de este proyecto" de `AGENTS.md`
mandan sobre `CLAUDE.md`. Ya tienes el sí para escribir lo que pide esta tarea. No crees archivos en
`logs/` ni los leas.

**No abras `benchmark/v1/exam/`**, ni para leer ni para probar. Es el examen. Usa `dev/`.

Usa siempre `.venv\Scripts\python.exe`; `python` a secas abre la tienda de Microsoft. Solo biblioteca
estándar, `duckdb` donde se indica y `pytest`. Si falta una decisión, no la tomes: termina con estado
`bloqueado` y la pregunta.

## Decisiones ya aprobadas
`docs/adr/0011-datos-y-herramientas.md` (K1 a K4). Aquí **sí** se usa DuckDB.

## Archivos
Crea solo `scripts/store.py`, `scripts/tools.py`, `tests/test_store.py` y `tests/test_tools.py`.

## 1. `scripts/store.py`
```
scripts/store.py --out build/store.duckdb
```
Construye el almacén desde los ZIP congelados. Puedes reutilizar `scripts/data.py`, sin modificarlo.
- Comprueba el SHA-256 de cada ZIP contra `data/manifest.json` antes de leerlo.
- **Todas las columnas quedan como texto, sin cambios.** Vacío se guarda como texto vacío.
- Respeta la codificación, el separador y las comillas de `config/sources.toml`. En la CVM las comillas
  son texto normal.
- Tablas:
  - `sec_sub`, `sec_num` y `sec_tag`: las columnas de `sub.txt`, `num.txt` y `tag.txt`.
  - `cvm_line`: las filas de BPA, BPP, DRE, DFC_MD y DFC_MI, `con` e `ind`, de los ZIP de 2024 y 2025,
    con sus columnas y además `source_id` (`cvm-dfp-2024` o `cvm-dfp-2025`), `statement` y `scope`.
    `DT_INI_EXERC` queda vacía en BPA y BPP.
- El número de filas debe ser el del manifiesto, tabla por tabla; si no, se detiene. `cvm_line` tiene
  1.224.803.
- Escribe en un archivo temporal dentro de `build/` y lo mueve al final. Si `--out` existe, se detiene.
  Lo extraído se borra siempre.

## 2. `scripts/tools.py`
```python
box = Toolbox("build/store.duckdb")      # abre en solo lectura
box.call("find_company", {"query": "1439725"})
TOOLS                                    # lista de {"name", "description", "input_schema"}
```
`call` devuelve un `dict` que se puede pasar a JSON. Un nombre desconocido o un argumento que falta,
sobra o tiene otro tipo produce `ToolError` con un mensaje claro en inglés. Nunca hay SQL armado con
texto del usuario: siempre parámetros.

Toda lista lleva `total` y `truncated`. Como máximo 50 elementos; si hay más, `truncated` es `true`.
Nunca se recorta en silencio. El orden es siempre el mismo.

| Herramienta | Argumentos | Qué devuelve |
|---|---|---|
| `find_company` | `query` | `companies`: `source` (`sec` o `cvm`), `company_id` (CIK o CNPJ), `name` y `filings`. Busca por id exacto o por parte del nombre, sin distinguir mayúsculas ni tildes |
| `search_accounts` | `source`, `company_id`, `text` | `accounts` que esa empresa reporta y cuyo nombre o etiqueta contiene **todas** las palabras de `text`, sin distinguir mayúsculas ni tildes. `text` vacío las lista todas |
| `get_values` | `source`, `company_id`, `account` | `values`: todas las filas de esa cuenta |
| `calculate` | `expression` | `result`, un texto |

- `filings` en la SEC: `filing_id` (`adsh`), `form`, `fiscal_year`, `period`, `filed`. En la CVM:
  `filing_id` (`source_id`), `form` = `DFP`, `period` (`DT_REFER`).
- `accounts` en la SEC: `account` (la etiqueta, por ejemplo `AssetsCurrent`), `label` (`tlabel` de
  `sec_tag`) y `version`. La búsqueda mira la etiqueta separada en palabras y `label`. En la CVM:
  `account` (el código), `label` (`DS_CONTA`), `statement` y `scope`.
- `values` en la SEC: `filing_id`, `version`, `period` (`ddate`), `quarters` (`qtrs`), `unit` (`uom`),
  `segments`, `coreg`, `value`. En la CVM: `source_id`, `statement`, `scope`, `label`, `filing_period`
  (`DT_REFER`), `order` (`ORDEM_EXERC`), `period_start`, `period_end`, `scale` (`ESCALA_MOEDA`),
  `currency`, `value`.
- Las fechas de la SEC se devuelven como `AAAA-MM-DD`. Es el único cambio permitido: **no** se
  multiplica por la escala, ni se filtra por segmento, moneda, alcance u orden, ni se avisa de
  repeticiones o rarezas.
- `calculate` acepta números, `+ - * /`, signo y paréntesis. Usa `Decimal` con 50 dígitos y devuelve
  hasta 12 decimales, sin ceros sobrantes. Se analiza con `ast`, sin `eval`. División por cero, nombres,
  potencias y textos de más de 500 caracteres producen `ToolError`.
- Las descripciones de `TOOLS` explican qué hace cada herramienta y qué significa cada campo. No dan
  consejos ni advierten sobre problemas de los datos.

## Pruebas
Con ZIP inventados y pequeños. Cubre: filas de más o de menos contra el manifiesto; SHA-256 distinto;
comillas en la SEC y en la CVM; tildes; más de 50 resultados; una empresa con varios informes; `con` e
`ind`; un texto con comillas o `%` en la búsqueda; y que ninguna herramienta escribe en el almacén.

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
