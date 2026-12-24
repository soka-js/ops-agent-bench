# Tarea 04: cálculo en SQL y preparación del carril

Preparada por Claude desde el chat. SOKA aprobó las decisiones F1 a F6 el 2026-12-23 a las
19:28. La hace Claude Code directamente; **no se delega a Antigravity**.

## Qué está aprobado
1. El ADR 0008 (F1 a F6) y la aclaración del ADR 0007.
2. Instalar `duckdb==2.0.1` en el `.venv` del repo.
3. Escribir el cálculo en SQL **fuera del repo**, en `%LOCALAPPDATA%\ops-agent-bench\`.
4. Copiar al repo la plantilla del carril desde `claude-biblioteca`.
5. Un commit local.

No está aprobado: correr el carril, escribir el generador o el cálculo en Python, agregar un
remoto, hacer push, instalar otra cosa, ni cambiar algo de esta tarea para que un paso pase.
Si un paso no da lo esperado, **detente**, anótalo en el log y no lo arregles. La única
excepción está en el paso 3.

Usa el Python del repo: `.\.venv\Scripts\python.exe`.

## Paso 0. Revisar el punto de partida
- `git log --oneline -1` es `cc1e790` y `git status --short` solo muestra este archivo.
- El SHA-256 de cada archivo es el de la columna "antes":

| Archivo | Antes | Después |
|---|---|---|
| `docs/adr/0007-banco-de-pruebas.md` | `acfafedde3987298ce780063cf159b289484cb23fbc3bfcd1d2d1fe2beb9ef28` | `6d3ce9d54298eefb91dcf0cb8ba58f76ca452e39e2b9241b0b878e7bca7d1a29` |
| `docs/adr/0008-especificacion-del-banco.md` | no existe | `68ff466f9778e92f2f8a46d878fa17a6220b2bb71f3204f797cc2ce21842bd25` |
| `docs/adr/README.md` | `7cc1a26effd1ebb202c781c75887d1e8fcd55207a3cd4dde697d431ca676d64b` | `21f03bf1eba00b4e70d81d0ee3f661669a5d8c96957ced71e9a2fd58b8577a55` |
| `README.md` | `b18d48c621e2029742c5d927eb693a95a809ba6a4118367a759f8275e4624630` | `cf34d899168ae51d58c89657926ffacd7dad636d9f7b6b21f91c3ee929071bac` |
| `pyproject.toml` | `acccab8cd1f9629313d472cff5bcbd4fb253780f44d679b57516fbe473bec234` | `47df0d58eae02738c5fc6130046a2616877932b892144dfda9369d72bb03353b` |
| `CLAUDE.md` | `788d0ed7f7137764b19092c3455a42ebe1694166af2d10b7c47fc9fd9e12a16c` | `de7f69103ccfe21bd0dc8bf5b3b076876fe7245d354d801888bdebe43f0f06f6` |

## Paso 1. Documentos
Aplica el diff A, que no incluye `CLAUDE.md`. El SHA-256 de esos cinco archivos debe ser el de
la columna "después" (LF, UTF-8 sin BOM).

## Paso 2. DuckDB
```
python -m pip install duckdb==2.0.1
python -c "import duckdb; print(duckdb.__version__)"   # 2.0.1
python -m pip freeze
python -m pytest                                       # 21 passed
```

## Paso 3. El cálculo en SQL
Escribe `%LOCALAPPDATA%\ops-agent-bench\calc_sql.py`. Lee los tres ZIP congelados de
`data/raw/`, calcula con SQL de DuckDB lo que define el ADR 0008 y deja `companies.csv` y
`facts.csv` en esa misma carpeta.

- Parte solo del ADR 0008 y de los datos. No importes `scripts/data.py` ni copies su lector:
  un error compartido no se vería al comparar.
- Si algo del ADR se puede entender de dos maneras, **detente** y pregunta.
- Si extraes los ZIP, hazlo dentro de esa carpeta y bórralos al terminar. `data/raw/` no se
  toca.
- Un valor inesperado (otra escala, una fila de más para la misma métrica) detiene el cálculo.

Luego corre esta revisión por la entrada estándar, con la carpeta como argumento:
`python - "$LOCALAPPDATA/ops-agent-bench"`.

```python
import csv, hashlib, sys
from collections import Counter
from pathlib import Path
folder = Path(sys.argv[1])
want = {  # metrica: (sec, cvm), tabla del ADR 0008
    "total_assets": (4138, 440), "total_assets_prev": (3992, 439), "current_assets": (3047, 426),
    "current_liabilities": (3032, 426), "equity": (3812, 426), "cash": (3185, 427),
    "net_income": (3770, 422), "operating_cash_flow": (3926, 429), "revenue": (0, 422),
    "current_ratio": (3017, 423), "return_on_assets": (3746, 419), "equity_ratio": (3801, 423),
    "asset_growth": (3986, 431), "net_margin": (0, 412)}
heads = {"companies.csv": "source,company_id,name,closing_date,missing_current_ratio,missing_2022",
         "facts.csv": "source,company_id,metric,value"}
bad, data = [], {}
def check(what, got, expected):
    print("ok  " if got == expected else "MAL ", what, got, "" if got == expected else f"esperado {expected}")
    if got != expected:
        bad.append(what)
for name, head in heads.items():
    raw = (folder / name).read_bytes()
    rows = list(csv.reader(raw.decode("utf-8").splitlines()))
    data[name] = rows[1:]
    check(f"{name} encabezado", ",".join(rows[0]), head)
    check(f"{name} sin CR", raw.count(b"\r"), 0)
    check(f"{name} ordenado", rows[1:] == sorted(rows[1:]), True)
    check(f"{name} sin claves repetidas", len({tuple(r[:2] if name[0] == "c" else r[:3]) for r in rows[1:]}), len(rows) - 1)
    print("     sha256", name, hashlib.sha256(raw).hexdigest())
companies = data["companies.csv"]
for source, total, ratio, year in (("sec", 4180, 1121, 4136), ("cvm", 440, 14, 440)):
    mine = [r for r in companies if r[0] == source]
    check(f"{source} empresas", len(mine), total)
    check(f"{source} missing_current_ratio", sum(r[4] == "1" for r in mine), ratio)
    check(f"{source} missing_2022", sum(r[5] == "1" for r in mine), year)
got = Counter((r[2], r[0]) for r in data["facts.csv"])
check("metricas", sorted({m for m, _ in got}), sorted(want))
for metric, (sec, cvm) in want.items():
    check(metric, (got[metric, "sec"], got[metric, "cvm"]), (sec, cvm))
if bad:
    raise SystemExit(f"FAIL  {bad}")
print("ACEPTADO")
```

Debe terminar en `ACEPTADO`. Si no, **puedes corregir tu SQL** contra el ADR y repetir; anota
en el log cuántas veces lo hiciste y qué conteos fallaron. No cambies la revisión ni el ADR. Si
crees que el error está en el ADR, detente.

Cuando dé `ACEPTADO`, queda sellado: anota en el log el SHA-256 de `calc_sql.py`,
`companies.csv` y `facts.csv`, y no los vuelvas a tocar.

**No pongas en el log ni en el repo el SQL, ni fragmentos, ni valores de `facts.csv`.** El log
está en el repo y Antigravity podría leerlo. Sí van los conteos y los SHA-256.

## Paso 4. Preparar el carril
- Copia `C:\Users\USUARIO\claude-biblioteca\carril-agy\plantilla\AGENTS.md` a la raíz del repo,
  y su `.agents\skills` a `.agents\skills`. Déjalos en LF.
- Agrega al final de `AGENTS.md`, sin cambiar lo demás:

```markdown
## Reglas de este proyecto
- La especificación está en `docs/adr/0007-banco-de-pruebas.md` y
  `docs/adr/0008-especificacion-del-banco.md`. Son decisiones ya aprobadas: no se cambian.
- No abras `%LOCALAPPDATA%\ops-agent-bench` ni `logs/`. Ahí está, o se menciona, el otro
  cálculo, y los dos deben ser independientes.
- No modifiques `data/`, `docs/`, `CLAUDE.md`, `config/` ni `scripts/data.py`.
- No descargues ni instales nada. DuckDB está instalado, pero tu cálculo va en Python puro.
- Los errores detienen la corrida. Nada de `except: pass` ni valores por defecto que
  escondan un fallo.
- Código, comentarios y mensajes en inglés.
```

- Si la plantilla contradice alguna de estas reglas o las de `CLAUDE.md`, detente y muéstralo.
- No corras el carril.

## Paso 5. CLAUDE.md
Solo si los pasos 1 a 4 pasaron, aplica el diff B. El SHA-256 debe ser el de la columna
"después".

## Paso 6. Commit
```
git add -A
git status --short
```
Corre esta revisión por la entrada estándar. Debe terminar en `ACEPTADO`:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
AGENTS.md CLAUDE.md README.md pyproject.toml docs/adr/0007-banco-de-pruebas.md
docs/adr/0008-especificacion-del-banco.md docs/adr/README.md
docs/tareas/04-calculo-sql-y-carril.md
""".split())
staged = set(git("diff", "--cached", "--name-only", "-z").decode().split("\0")) - {""}
bad = []
extra = {n for n in staged - want if not n.startswith(".agents/skills/")}
if extra or want - staged or not any(n.startswith(".agents/skills/") for n in staged):
    bad.append(f"sobran {sorted(extra)}, faltan {sorted(want - staged)}, o no hay .agents/skills")
private = [v.lower() for v in (os.environ.get("SEC_CONTACT", "").strip(),
           subprocess.run(["git", "config", "user.email"], capture_output=True, text=True).stdout.strip()) if v]
allowed = {"example.com", "pytest.fixture", "pytest.mark", "users.noreply"}
for name in sorted(staged):
    text = git("show", f":{name}").decode("utf-8")
    if "\r" in text:
        bad.append(f"{name}: tiene CRLF")
    if any(p in text.lower() for p in private):
        bad.append(f"{name}: contiene un correo privado")
    if set(re.findall(r"@([A-Za-z0-9-]+\.[A-Za-z]+)", text)) - allowed:
        bad.append(f"{name}: contiene algo con forma de correo")
    if re.search(r"ghp_\w{10}|github_pat_\w{10}|\bsk-\w{10}|\bhf_\w{10}|AKIA\w{10}|PRIVATE[ ]KEY-", text):
        bad.append(f"{name}: contiene algo con forma de llave")
print(len(staged), "archivos preparados")
if bad:
    raise SystemExit("FAIL  " + "; ".join(bad))
print("ACEPTADO")
```

Si `git config user.email` es `noreply` de GitHub, haz el commit con este mensaje; si no,
detente:

```
Specify the benchmark (ADR 0008) and add DuckDB

Accounts, formulas, selection rules, unanswerable questions, answer format and
the output of the two independent calculations. Also add the agent rules.
```

Después comprueba y anota en el log:
```
git status --short      # vacío
git remote -v           # vacío
git log --stat --format="%h %s" -1
git ls-files --eol      # todo i/lf
```

## Paso 7. Log
Crea `logs/AAAA-MM-DD-HHMM-04-calculo-sql-y-carril.md` con la salida literal de cada paso, el
contenido final de `AGENTS.md` y la lista de archivos de `.agents/skills`, y detente.

## Diff A
```diff
--- a/docs/adr/0007-banco-de-pruebas.md
+++ b/docs/adr/0007-banco-de-pruebas.md
@@ -13,6 +13,9 @@
   patrimonio. En las otras 14, bancos o sus holdings, es "Provisões" (9) o "Passivos Financeiros ao
   Custo Amortizado" (5).
 
+Las cifras de la SEC cuentan valores consolidados (sin `segments` ni `coreg`), en USD y a la
+fecha de cierre. El [ADR 0008](0008-especificacion-del-banco.md) define cuándo un dato no está.
+
 ## Decisión
 - **E1. Tipos de pregunta.** Cuatro: dato directo, cálculo, comparación entre empresas de
   una misma fuente y sin respuesta posible. No se pregunta por ingresos en la SEC.
--- /dev/null
+++ b/docs/adr/0008-especificacion-del-banco.md
@@ -0,0 +1,143 @@
+# ADR 0008 (D8)
+
+## Contexto
+El [ADR 0007](0007-banco-de-pruebas.md) pide dos cálculos independientes de la respuesta
+exacta. Solo sirven si ambos parten de la misma especificación, sin huecos. Las reglas de
+abajo salen de medir los datos congelados el 2026-12-23. Entre otras cosas:
+
+- En la CVM, 14 bancos o sus holdings usan otro plan de cuentas: el mismo código significa
+  otra cosa.
+- Una empresa de la CVM reporta sus flujos de un período de 9 meses y otra, de 1 mes.
+- El activo total de 2024 difiere entre el ZIP de 2024 y el comparativo del ZIP de 2025 en
+  34 de las 429 empresas que se pueden comparar.
+
+## Decisión
+
+### F1. Población y cuentas
+**SEC** (`sec-fsds-2026q1`). Informes de `sub.txt` con `form` = `10-K`, `fy` = `2025` y `fp` =
+`FY`, cuyo `adsh` no esté en `repeated_keys` del manifiesto y cuyo `cik` tenga un solo informe
+que cumpla lo anterior. La empresa se identifica por `cik` y su fecha de cierre es `period`.
+
+Un valor sale de la fila de `num.txt` con `uom` = `USD`, `segments` y `coreg` vacíos,
+`version` que empieza por `us-gaap/`, `value` no vacío, `ddate` = fecha de cierre y `qtrs` de
+la tabla.
+
+**CVM** (`cvm-dfp-2025`). Empresas de `BPA_con`, sin las que estén en `repeated_keys` del
+manifiesto (se comparan `CNPJ_CIA` y `DT_REFER`). La empresa se identifica por `CNPJ_CIA` y su
+fecha de cierre es `DT_REFER`. Solo se usan los estados consolidados (`_con_`).
+
+Un valor sale de la fila con el código **y** el nombre exactos de la tabla y `ORDEM_EXERC` =
+`ÚLTIMO`. Si `ESCALA_MOEDA` es `MIL` se multiplica por 1.000. En las cuentas de DRE y DFC el
+período debe ser de 12 meses: del mes de `DT_INI_EXERC` al de `DT_FIM_EXERC`, ambos incluidos.
+
+| Métrica | SEC: etiqueta (`qtrs`) | CVM: archivo, código y nombre |
+|---|---|---|
+| `total_assets` | `Assets` (0) | BPA, 1, `Ativo Total` |
+| `current_assets` | `AssetsCurrent` (0) | BPA, 1.01, `Ativo Circulante` |
+| `current_liabilities` | `LiabilitiesCurrent` (0) | BPP, 2.01, `Passivo Circulante` |
+| `equity` | `StockholdersEquity` (0) | BPP, 2.03, `Patrimônio Líquido Consolidado` |
+| `cash` | `CashAndCashEquivalentsAtCarryingValue` (0) | BPA, 1.01.01, `Caixa e Equivalentes de Caixa` |
+| `net_income` | `NetIncomeLoss` (4) | DRE, 3.11, `Lucro/Prejuízo Consolidado do Período` |
+| `operating_cash_flow` | `NetCashProvidedByUsedInOperatingActivities` (4) | DFC_MI o DFC_MD, 6.01, `Caixa Líquido Atividades Operacionais` |
+| `revenue` | no se usa | DRE, 3.01, `Receita de Venda de Bens e/ou Serviços` |
+
+`total_assets_prev` es el activo total de un año antes **según el mismo informe**. En la SEC,
+`ddate` es el último día del mes de cierre del año anterior. En la CVM, `ORDEM_EXERC` =
+`PENÚLTIMO` y `DT_FIM_EXERC` cae 12 meses antes, en el mismo mes que `DT_REFER`.
+
+### F2. Cálculos
+| Métrica | Fórmula | Condición |
+|---|---|---|
+| `current_ratio` | `current_assets` / `current_liabilities` | divisor > 0 |
+| `return_on_assets` | `net_income` / `total_assets` | divisor > 0 |
+| `equity_ratio` | `equity` / `total_assets` | divisor > 0 |
+| `asset_growth` | `total_assets` / `total_assets_prev` − 1 | divisor > 0 |
+| `net_margin` (solo CVM) | `net_income` / `revenue` | divisor > 0 |
+
+### F3. Selección de preguntas
+- Cada empresa aparece en una sola pregunta, contando examen y ajuste.
+- Se pregunta por fecha de cierre, no por "año fiscal".
+- Las comparaciones usan 5 empresas de la misma fuente con el mismo cierre y sin empates
+  cercanos.
+- La semilla sale del SHA-256 de `data/manifest.json`.
+- No entran en el examen las empresas usadas como ejemplo al diseñar: BIODESIX INC,
+  EMPREENDIMENTOS PAGUE MENOS S.A., ORIGEM ENERGIA S.A. e INTER & CO, INC.
+
+### F4. Sin respuesta posible
+Solo para empresas con `total_assets`:
+
+- **Falta la cuenta** (`missing_current_ratio`): se pregunta por la razón corriente. En la
+  SEC, `AssetsCurrent` o `LiabilitiesCurrent` no aparece en ninguna fila de `num.txt` de ese
+  informe, con cualquier fecha, moneda, versión o segmento. En la CVM, ninguna fila consolidada
+  de la empresa tiene el código y el nombre de `current_assets`, o ninguna los de
+  `current_liabilities`.
+- **Falta el año** (`missing_2022`): se pregunta por el activo total de 2022. En la SEC,
+  ninguna fila de `num.txt` de ese informe tiene `Assets` con `ddate` de 2022. En la CVM,
+  ninguna fila de la empresa en `BPA_con` y `BPA_ind` de los ZIP de 2024 y 2025 tiene
+  `DT_FIM_EXERC` de 2022.
+- Reparto del examen: 15 y 10 en la SEC, 10 y 15 en la CVM.
+
+Una empresa sin valor y sin `missing_...` queda en zona gris y no se usa en esa pregunta.
+
+### F5. Formato de respuesta del agente
+```json
+{"status": "answered", "value": "-23271000", "company": null,
+ "evidence": [{"source": "sec-fsds-2026q1", "account": "NetCashProvidedByUsedInOperatingActivities", "period": "2025-12-31"}]}
+```
+`status` es `answered` o `no_answer`. `value` es texto, en unidades de moneda y no en miles. Un
+JSON inválido cuenta como fallo. La evidencia se mide aparte y no suma al acierto.
+
+### F6. Reparto del trabajo
+1. Claude Code escribe el cálculo en SQL fuera del repo y anota su SHA-256.
+2. Antigravity escribe el generador, el cálculo en Python, el comparador y las pruebas, sin
+   ver el SQL.
+3. Claude Code trae el SQL, compara los dos cálculos y revisa el código.
+
+### Salida de cada cálculo
+Dos CSV en UTF-8, separados por comas, con encabezado, finales LF y filas ordenadas como
+texto:
+
+- `companies.csv`: `source,company_id,name,closing_date,missing_current_ratio,missing_2022`.
+  `source` es `sec` o `cvm`, la fecha es `AAAA-MM-DD` y las dos últimas columnas son 0 o 1.
+- `facts.csv`: `source,company_id,metric,value`, una fila por métrica que existe. Los montos
+  van exactos, sin ceros de relleno; los cálculos, con 10 decimales.
+
+Los dos cálculos coinciden si `companies.csv` es idéntico, las métricas presentes son las
+mismas, los montos son iguales y los cálculos difieren en 1e-9 o menos.
+
+Conteos esperados, medidos desde el chat con dos implementaciones de prueba:
+
+| | SEC | CVM |
+|---|---|---|
+| Empresas | 4.180 | 440 |
+| `missing_current_ratio` | 1.121 | 14 |
+| `missing_2022` | 4.136 | 440 |
+| `total_assets` | 4.138 | 440 |
+| `total_assets_prev` | 3.992 | 439 |
+| `current_assets` | 3.047 | 426 |
+| `current_liabilities` | 3.032 | 426 |
+| `equity` | 3.812 | 426 |
+| `cash` | 3.185 | 427 |
+| `net_income` | 3.770 | 422 |
+| `operating_cash_flow` | 3.926 | 429 |
+| `revenue` | 0 | 422 |
+| `current_ratio` | 3.017 | 423 |
+| `return_on_assets` | 3.746 | 419 |
+| `equity_ratio` | 3.801 | 423 |
+| `asset_growth` | 3.986 | 431 |
+| `net_margin` | 0 | 412 |
+
+## Alternativa
+- Preguntar por ingresos en la SEC eligiendo una etiqueta por empresa.
+- En la CVM, usar solo el código de cuenta.
+- Calcular el crecimiento con el ZIP de cada año.
+- Comparar los dos cálculos solo en las preguntas elegidas, no en todas las empresas.
+
+## Consecuencias
+- Los dos cálculos se comparan en 49.417 valores, no solo en las 240 preguntas.
+- En la SEC, `equity` y `net_income` son la parte de la matriz; en la CVM incluyen a los
+  minoritarios. Las preguntas deben decirlo.
+- El texto exacto de las plantillas y el reparto por cuenta se fijan en la tarea 05.
+
+## Estado
+aprobada 2026-12-23
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -12,3 +12,4 @@
 | [D5](0005-codigo-y-readme-en-ingles.md) | Código y README en inglés | aprobada 2026-12-23 |
 | [D6](0006-lineas-malformadas-sec.md) | Regla A/B/C para las líneas malformadas de la SEC | aprobada 2026-12-23 |
 | [D7](0007-banco-de-pruebas.md) | Banco de pruebas: tipos de pregunta, tamaño, respuesta exacta, acierto y pre-registro | aprobada 2026-12-23 |
+| [D8](0008-especificacion-del-banco.md) | Especificación del banco: cuentas, cálculos, selección, sin respuesta, formato y reparto del trabajo | aprobada 2026-12-23 |
--- a/README.md
+++ b/README.md
@@ -8,7 +8,8 @@
 
 ## Data
 
-Requires Python 3.11+. The scripts use only the standard library.
+Requires Python 3.11+. `scripts/data.py` uses only the standard library; building the
+benchmark also needs DuckDB (`pip install duckdb==2.0.1`).
 
 ```
 python scripts/data.py plan                 # ask the servers, write nothing
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -2,7 +2,7 @@
 name = "ops-agent-bench"
 version = "0.0.1"
 requires-python = ">=3.11"
-dependencies = []
+dependencies = ["duckdb==2.0.1"]
 
 [project.optional-dependencies]
 dev = ["pytest"]
```

## Diff B
```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -91,9 +91,14 @@
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
 - Pruebas en Windows (Python 3.14.7): 21 de 21 en verde.
 - Repo git local en `main`, sin remoto.
-- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md).
+- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md) y
+  [ADR 0008](docs/adr/0008-especificacion-del-banco.md).
+- DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
+- Cálculo en SQL hecho y sellado fuera del repo; su SHA-256 está en el log de la tarea 04.
+  No se abre ni se comenta en el repo hasta que Antigravity entregue el suyo.
+- Carril de Antigravity preparado; todavía no se ha corrido en este proyecto.
 
 ## Siguiente paso
-Meta 1. Claude trae desde el chat la lista de cuentas, las plantillas de preguntas y el
-formato de respuesta. Cuando SOKA los apruebe, llega la tarea que construye el banco, con
-qué parte va por el carril de Antigravity.
+Meta 1. Tarea 05, para el carril de Antigravity: el generador de preguntas, el cálculo en
+Python, el comparador y sus pruebas. Llega en `docs/tareas/` cuando Claude revise la tarea 04
+y SOKA apruebe la 05.
```
