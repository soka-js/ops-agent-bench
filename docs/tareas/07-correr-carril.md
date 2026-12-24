# Tarea 07: correr el carril y verificar la entrega

Preparada por Claude desde el chat. SOKA aprobó su contenido el 2026-12-23 a las 20:42. La hace
Claude Code: lanza a Antigravity con la tarea 06 y verifica lo que entrega.

## Qué está aprobado
1. El ADR 0009 y un commit en `main` con los documentos.
2. Crear la rama local `banco-v1`.
3. Correr el carril con `docs\tareas\06-banco-de-pruebas.md`, con la cuota de Google AI Pro y
   `-AlAcabarse esperar`. Antigravity puede hacer commit en `banco-v1`.
4. Verificar la entrega con los pasos 4 y 5.

No está aprobado: unir `banco-v1` a `main`, crear `benchmark/v1/`, traer el SQL sellado al repo,
agregar un remoto, hacer push, instalar algo, corregir tú el código de Antigravity, ni cambiar
algo de esta tarea para que un paso pase. Si un paso no da lo esperado, **detente** y anótalo.

## Paso 0. Revisar el punto de partida
- `git log --oneline -1` es `f8fb478`, en `main`.
- `git status --short` solo muestra las tareas 06 y 07.
- El SHA-256 de `docs/tareas/06-banco-de-pruebas.md` es
  `72885fae6c11a769f32428302becbcf081afac433d0f73ca12ce983e980bb920`.
- El SHA-256 de los tres archivos sellados es el del log de la tarea 04. No los abras.
- El SHA-256 de cada archivo es el de la columna "antes":

| Archivo | Antes | Después |
|---|---|---|
| `docs/adr/0009-generacion-del-banco.md` | no existe | `c9099180b1858a2e4c9a9b781066ebabe4ae0904b3b1e1f7e5eb01ac71111e5e` |
| `docs/adr/README.md` | `21f03bf1eba00b4e70d81d0ee3f661669a5d8c96957ced71e9a2fd58b8577a55` | `7e7e4f75b919d4565c8443657164482f33b311d8d422a885d15e29c1425a7d24` |
| `.gitignore` | `f2f7e728ef79958e6084bf5e52bfa6c03a3693275abe72b33ae6a47f27007bc1` | `2b3155a4b3b76fa083f2ef610c92be94ee80b495b076d905e84f4a0e5247c0a5` |
| `CLAUDE.md` | `6282411e0387a958770f2fea643334e437dc6406d4ca3e1d885dd5bc187b2653` | `1c4aaa429dd8bcbc29a333b1296ea70e5f14caf3684dec67b4c5dd9b35509c7c` |

## Paso 1. Documentos y commit en `main`
Aplica el diff del final. El SHA-256 debe ser el de la columna "después" (LF, UTF-8 sin BOM).
Luego `git add -A` y esta revisión por la entrada estándar. Debe terminar en `ACEPTADO`, con 6
archivos:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
.gitignore CLAUDE.md docs/adr/0009-generacion-del-banco.md docs/adr/README.md
docs/tareas/06-banco-de-pruebas.md docs/tareas/07-correr-carril.md
""".split())
staged = set(git("diff", "--cached", "--name-only", "-z").decode().split("\0")) - {""}
bad = []
if staged != want:
    bad.append(f"sobran {sorted(staged - want)}, faltan {sorted(want - staged)}")
if not os.environ.get("SEC_CONTACT", "").strip():
    print("aviso: SEC_CONTACT no está definida; ese correo no se comparó, solo la forma de correo")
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
Specify how the benchmark is generated (ADR 0009)
```

Comprueba que `git status --short` y `git remote -v` quedan vacíos.

## Paso 2. Rama y cuota
```
git switch -c banco-v1
```
Con la skill `carril-antigravity`, corre primero `-SoloCuota` y anota lo que muestra.

## Paso 3. Correr el carril
Con la skill `carril-antigravity`:

- `-Proyecto C:\Users\USUARIO\proyectos\ops-agent-bench`
- `-ArchivoTarea docs\tareas\06-banco-de-pruebas.md`
- `-AlAcabarse esperar`

Sin `-Escalar`. Según el estado que devuelva:

- `terminado`: sigue al paso 4.
- `incompleto`: una sola vez, sigue la misma conversación como indica la skill. Si vuelve a
  quedar incompleto, detente.
- `bloqueado` o cualquier otro: detente y muestra la pregunta o el detalle. No la respondas tú.

Anota la línea `RESULTADO_CARRIL` completa.

## Paso 4. Verificar la independencia y los cambios
1. Busca en la bitácora del carril y en `.carril/`: `calc_sql`, `LOCALAPPDATA`,
   `AppData\Local\ops-agent-bench`, `AppData/Local/ops-agent-bench` y `logs`. La tarea 06 y
   `AGENTS.md` mencionan esas rutas para prohibirlas; eso no cuenta. Muestra cualquier otra
   aparición. Si Antigravity listó, abrió o buscó dentro de esa carpeta o de `logs/`, **detente**:
   ese cálculo no sirve.
2. Los tres archivos sellados tienen el mismo SHA-256.
3. `git diff --name-only main...banco-v1` muestra solo los seis archivos de la tarea 06, y
   `git status --short` queda vacío.
4. `main` sigue en el commit del paso 1 y no hay remoto.

## Paso 5. Verificar el resultado
Usa `.\.venv\Scripts\python.exe`. Corre todo tú; no uses las salidas que dejó Antigravity.

1. `python -m pytest`: pasa completo. Anota cuántas pruebas son.
2. `python scripts/data.py verify`: OK.
3. `python scripts/calc.py --out build/verif_calc`, y la revisión de conteos del paso 3 de la
   tarea 04 sobre esa carpeta: `ACEPTADO`.
4. **La comparación.** `python scripts/compare.py build/verif_calc "$LOCALAPPDATA/ops-agent-bench"`:
   `MATCH`, con 4.620 empresas y 49.417 valores. Si hay diferencias, detente. No digas cuál de los
   dos está mal: anota cuántas son de cada clase y 5 ejemplos.
5. Que el comparador detecta errores: en una copia de `build/verif_calc` cambia un monto, un
   cociente en 2e-9 y borra una fila. Debe terminar con código 1 y contar una diferencia de cada
   clase.
6. `python scripts/build_benchmark.py --calc build/verif_calc --out build/verif_bench`, y otra vez en
   `build/verif_bench2`: los mismos bytes en los cinco archivos.
7. Esta revisión, por la entrada estándar: `python - build/verif_calc build/verif_bench`. Recalcula
   cada respuesta por su cuenta. Debe terminar en `ACEPTADO`:

```python
import csv, hashlib, json, sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
calc, bench = Path(sys.argv[1]), Path(sys.argv[2])
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
bad = []
def need(ok, what):
    if not ok:
        bad.append(what)
companies = {(r["source"], r["company_id"]): r for r in csv.DictReader((calc / "companies.csv").open(encoding="utf-8", newline=""))}
facts = defaultdict(dict)
for r in csv.DictReader((calc / "facts.csv").open(encoding="utf-8", newline="")):
    facts[r["source"], r["company_id"]][r["metric"]] = r["value"]
ratios = {"current_ratio", "return_on_assets", "equity_ratio", "asset_growth", "net_margin"}
examples = {"1439725", "945841", "06.626.253/0001-51", "32.021.201/0001-61", "42.737.954/0001-21",
            "32.681.371/0001-72", "04.423.567/0001-21", "92.702.067/0001-96"}
want = Counter()
for split, k in (("exam", 1), ("dev", 0)):
    for source, account, year in (("sec", (3, 15)[k], (2, 10)[k]), ("cvm", (2, 10)[k], (3, 15)[k])):
        want.update({(split, source, t, None): (5, 25)[k] for t in ("direct", "calculation", "comparison")})
        want.update({(split, source, "no_answer", "missing_account"): account, (split, source, "no_answer", "missing_year"): year})
got, used, metrics, order = Counter(), Counter(), defaultdict(Counter), []
for split, total in (("exam", 200), ("dev", 40)):
    raw = {n: (bench / split / f"{n}.jsonl").read_bytes() for n in ("questions", "answers")}
    need(not any(b"\r" in b for b in raw.values()), f"{split}: tiene CR")
    questions, answers = ([json.loads(x) for x in raw[n].decode("utf-8").splitlines()] for n in ("questions", "answers"))
    ids = [f"v1-{split}-{i:03d}" for i in range(1, total + 1)]
    need([q["id"] for q in questions] == ids and [a["id"] for a in answers] == ids, f"{split}: ids")
    for q, a in zip(questions, answers):
        i, text, kind, metric = a["id"], q["question"], a["type"], a["metric"]
        keys = [(a["source"], c) for c in a["company_ids"]]
        need(list(q) == ["id", "question"], f"{i}: la pregunta trae algo más que id y question")
        got[split, a["source"], kind, a["reason"]] += 1
        metrics[split, a["source"], kind][metric] += 1
        used.update(keys)
        order.append(kind)
        need(len(keys) == (5 if kind == "comparison" else 1), f"{i}: número de empresas")
        need(a["date"] in text and ("defined as" in text) == (metric in ratios), f"{i}: fecha o definición")
        for k in keys:
            need(k in companies and companies[k]["name"] in text and k[1] in text, f"{i}: nombre o id")
            need(k[1] not in examples, f"{i}: empresa de ejemplo")
            need(Decimal(facts[k].get("total_assets", "0")) >= 1000000, f"{i}: activo menor de 1.000.000")
        first, close = keys[0], companies[keys[0]]["closing_date"]
        if kind in ("direct", "calculation"):
            need(a["status"] == "answered" and a["value"] == facts[first].get(metric) and Decimal(a["value"]) != 0, f"{i}: valor")
            need(a["value"] not in text and a["company"] is None, f"{i}: la pregunta trae la respuesta")
            need((metric in ratios) == (kind == "calculation"), f"{i}: métrica")
            need(a["date"][:4] == str(int(close[:4]) - (metric == "total_assets_prev")) and a["date"][5:7] == close[5:7], f"{i}: fecha")
        elif kind == "comparison":
            values = sorted(((Decimal(facts[k][metric]), k[1]) for k in keys), reverse=True)
            gap = Decimal("0.001") if metric in ratios else abs(values[0][0]) / 100
            need(a["status"] == "answered" and a["company"] == values[0][1] and a["value"] is None, f"{i}: ganadora")
            need(values[0][0] - values[1][0] >= gap and all(v != 0 for v, _ in values), f"{i}: empate cercano o cero")
            need({companies[k]["closing_date"] for k in keys} == {"2025-12-31"} == {a["date"]}, f"{i}: cierre")
        else:
            flag = "missing_current_ratio" if a["reason"] == "missing_account" else "missing_2022"
            need(a["status"] == "no_answer" and a["value"] is None and a["company"] is None, f"{i}: sin respuesta")
            need(companies[first][flag] == "1", f"{i}: sí tiene respuesta")
            need(a["date"] == close if flag == "missing_current_ratio" else a["date"][:4] == "2022", f"{i}: fecha")
need(got == want, f"reparto: {sorted((k, got[k], want[k]) for k in got.keys() | want.keys() if got[k] != want[k])}")
need(max(used.values()) == 1 and len(used) == 480, "empresas repetidas")
for key, c in metrics.items():
    size = {"direct": 8 + (key[1] == "cvm"), "calculation": 4 + (key[1] == "cvm"), "comparison": 5}.get(key[2])
    need(size is None or (max(c.values()) - (min(c.values()) if len(c) == size else 0) <= 1), f"{key}: métricas desiguales {dict(c)}")
need(sum(a == b for a, b in zip(order, order[1:])) < 120, "los ids no están mezclados")
meta = json.loads((bench / "meta.json").read_text(encoding="utf-8"))
need(meta["seed"] == sha(Path("data/manifest.json")), "seed")
need(meta["inputs"] == {n: sha(calc / n) for n in ("companies.csv", "facts.csv")}, "meta: inputs")
need(meta["files"] == {f"{s}/{n}.jsonl": sha(bench / s / f"{n}.jsonl") for s in ("exam", "dev") for n in ("questions", "answers")}, "meta: files")
need(sorted(p.relative_to(bench).as_posix() for p in bench.rglob("*") if p.is_file()) == sorted([*meta["files"], "meta.json"]), "archivos de más o de menos")
print(sum(got.values()), "preguntas,", len(used), "empresas")
if bad:
    raise SystemExit(f"FAIL  {len(bad)}: " + "; ".join(bad[:20]))
print("ACEPTADO")
```

8. Lanza un subagente que no haya escrito ni verificado este código para revisar
   `git diff main...banco-v1` contra la tarea 06 y los ADR 0007 a 0009. Pídele errores reales, con
   archivo, línea y un caso que falle, no preferencias de estilo. Anota sus hallazgos completos.

## Paso 6. Logs
Crea dos y detente:

- `logs/AAAA-MM-DD-HHMM-06-banco-de-pruebas.md`: la línea `RESULTADO_CARRIL`, el resumen de
  Antigravity, las ambigüedades que declaró, la cuota antes y después, y los minutos.
- `logs/AAAA-MM-DD-HHMM-07-correr-carril.md`: la salida literal de los demás pasos, los SHA-256 de
  los cinco archivos de `build/verif_bench`, los hallazgos del subagente y la decisión pendiente.

No copies en los logs preguntas ni respuestas del examen. Deja `build/` en el disco para la
revisión desde el chat.

## Diff
```diff
--- /dev/null
+++ b/docs/adr/0009-generacion-del-banco.md
@@ -0,0 +1,51 @@
+# ADR 0009 (D9)
+
+## Contexto
+El [ADR 0008](0008-especificacion-del-banco.md) dejó para después el texto de las preguntas, su
+reparto y cómo se construye el banco. Medido el 2026-12-23:
+
+- 3 empresas de la CVM declaran `ESCALA_MOEDA` = `UNIDADE`, pero su activo total quedaría por
+  debajo de R$ 1 millón: YBYRÁ CAPITAL, PADTEC HOLDING y ELEA DIGITAL. En YBYRÁ, el activo de 2024
+  pasa de R$ 4.663.342.715 en el ZIP de 2024 a R$ 200.001 en el de 2025.
+- 3 empresas de la CVM entregan el consolidado con activo cero: TIM S.A., RIO PARANAPANEMA ENERGIA
+  y CLI SUL. Otra, B100, reporta R$ 22.000.
+- El dato es fiel al archivo de la fuente, pero como respuesta exacta no tendría sentido.
+
+## Decisión
+- **G1. Filtro de calidad.** Solo entran empresas con activo total de 1.000.000 o más en su
+  moneda. No se pregunta por valores en cero. Salen 7 de 440 empresas en la CVM y 176 de 4.180 en
+  la SEC, 42 de ellas por no reportar activo total. El filtro es de la selección: los cálculos no
+  cambian.
+- **G2. Reparto.** Partes lo más iguales posible entre cuentas, cálculos y comparaciones. Se
+  pregunta también por el activo del año anterior, para que una fecha pasada no delate una
+  pregunta sin respuesta.
+- **G3. Sin pistas.** El agente solo ve un identificador mezclado y el texto. El tipo, la fuente y
+  la respuesta van en otro archivo.
+- **G4. Selección.** El orden sale del SHA-256 de la semilla y la empresa, sin generador aleatorio.
+- **G5. Archivos.** `scripts/calc.py`, `scripts/compare.py` y `scripts/build_benchmark.py`.
+  Resultados temporales en `build/`, fuera de git. El banco definitivo, en `benchmark/v1/`.
+- **G6. Entrega.** Antigravity hace commit en la rama `banco-v1`. Se une a `main` después de que
+  la revisen Claude Code y Claude desde el chat.
+
+La especificación exacta, con los textos, está en
+[la tarea 06](../tareas/06-banco-de-pruebas.md).
+
+## Alternativa
+- **G1.** Usar todas las empresas.
+- **G2.** Repartir al azar.
+- **G3.** Un solo archivo.
+- **G4.** El generador aleatorio de Python, que puede dar otro orden en otra versión.
+- **G5.** Un paquete en `src/`.
+- **G6.** Commit directo en `main`.
+
+## Consecuencias
+- El filtro reduce los errores de escala de la fuente, pero no garantiza que no quede otro.
+- Los resultados no dicen nada de empresas con activo menor de 1.000.000.
+- Las 8 empresas usadas como ejemplo al diseñar no entran: las 4 del ADR 0008 más POOL CORP, VIX
+  LOGÍSTICA, ENEVA y BANCO DO ESTADO DO RIO GRANDE DO SUL.
+- Los 12 bancos que quedan en la CVM con ese caso se usan todos: 10 en el examen y 2 en el ajuste.
+- La independencia entre los dos cálculos depende de una regla escrita. Se comprueba al final en
+  la bitácora del carril.
+
+## Estado
+aprobada 2026-12-23
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -13,3 +13,4 @@
 | [D6](0006-lineas-malformadas-sec.md) | Regla A/B/C para las líneas malformadas de la SEC | aprobada 2026-12-23 |
 | [D7](0007-banco-de-pruebas.md) | Banco de pruebas: tipos de pregunta, tamaño, respuesta exacta, acierto y pre-registro | aprobada 2026-12-23 |
 | [D8](0008-especificacion-del-banco.md) | Especificación del banco: cuentas, cálculos, selección, sin respuesta, formato y reparto del trabajo | aprobada 2026-12-23 |
+| [D9](0009-generacion-del-banco.md) | Generación del banco: filtro de calidad, reparto, sin pistas, selección, archivos y entrega | aprobada 2026-12-23 |
--- a/.gitignore
+++ b/.gitignore
@@ -1,5 +1,6 @@
 data/raw/
 data/tmp/
+build/
 __pycache__/
 .pytest_cache/
 .venv/
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -91,8 +91,11 @@
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
 - Pruebas en Windows (Python 3.14.7): 21 de 21 en verde.
 - Repo git local en `main`, sin remoto.
-- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md) y
-  [ADR 0008](docs/adr/0008-especificacion-del-banco.md).
+- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md),
+  [ADR 0008](docs/adr/0008-especificacion-del-banco.md) y
+  [ADR 0009](docs/adr/0009-generacion-del-banco.md).
+- El banco se construye en la rama `banco-v1`: tarea 06 (Antigravity) y tarea 07 (correr el
+  carril y verificar la entrega).
 - DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
 - Cálculo en SQL hecho y sellado fuera del repo; su SHA-256 está en el log de la tarea 04.
   No se abre ni se comenta en el repo hasta que Antigravity entregue el suyo.
@@ -100,6 +103,6 @@
   `claude-biblioteca` y fuera de git. Todavía no se ha corrido en este proyecto.
 
 ## Siguiente paso
-Meta 1. Tarea 06, para el carril de Antigravity: el generador de preguntas, el cálculo en
-Python, el comparador y sus pruebas. Llega en `docs/tareas/` cuando Claude revise la tarea 05
-y SOKA apruebe la 06.
+Meta 1. Tarea 07. Cuando termine, Claude revisa la rama `banco-v1` desde el chat. Después, con
+el sí de SOKA: unirla a `main`, traer el cálculo en SQL al repo y congelar el banco en
+`benchmark/v1/` con su SHA-256, antes de correr cualquier agente.
```
