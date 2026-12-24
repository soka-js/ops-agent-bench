# Tarea 05: terminar la preparación del carril

Preparada por Claude desde el chat el 2026-12-23. Termina los pasos 4 a 7 de la tarea 04, que
se detuvo con razón. SOKA aprueba su contenido al pedir "haz la tarea pendiente". La hace
Claude Code directamente; no se delega a Antigravity.

## Qué se aprueba
1. Las reglas que mandan sobre la plantilla del carril (paso 2), propuestas en el log de la 04.
2. `AGENTS.md` y `.agents/` quedan en el disco pero **fuera de git**. Son copias de una
   biblioteca general, no parte del proyecto. Así tampoco pasan por la revisión del commit.
3. Precisar en el ADR 0008 que "ninguna fila consolidada" se refiere al ZIP de 2025. Las 14
   empresas son las mismas.
4. Un commit local con lo que dejó la tarea 04 más esta.

No está aprobado: correr el carril, tocar `%LOCALAPPDATA%\ops-agent-bench`, escribir el
generador o el cálculo en Python, instalar algo, agregar un remoto, hacer push, ni cambiar
algo de esta tarea para que un paso pase. Si un paso no da lo esperado, **detente** y anótalo.

## Paso 0. Revisar el punto de partida
- `git log --oneline -1` es `cc1e790`.
- `git status --short` muestra lo que dejó la tarea 04 más este archivo, y nada más.
- El SHA-256 de los tres archivos sellados es el del log de la tarea 04. No los abras ni
  escribas esos SHA-256 fuera de `logs/`.
- El SHA-256 de cada archivo es el de la columna "antes":

| Archivo | Antes | Después |
|---|---|---|
| `docs/adr/0008-especificacion-del-banco.md` | `68ff466f9778e92f2f8a46d878fa17a6220b2bb71f3204f797cc2ce21842bd25` | `ca631fea78eb67b5c5b46dbedd69d8f7122c722f714bc4ca97593b41d7b1ae7e` |
| `.gitignore` | `644c942b8102d07367be8f066b9cc9b0d1526e5371e738e86395683179e612f0` | `f2f7e728ef79958e6084bf5e52bfa6c03a3693275abe72b33ae6a47f27007bc1` |
| `CLAUDE.md` | `788d0ed7f7137764b19092c3455a42ebe1694166af2d10b7c47fc9fd9e12a16c` | `6282411e0387a958770f2fea643334e437dc6406d4ca3e1d885dd5bc187b2653` |

## Paso 1. El carril y git
Lee `C:\Users\USUARIO\claude-biblioteca\carril-agy\carril-agy.ps1`, sin correrlo ni cambiarlo.
Si exige que `AGENTS.md` o `.agents/` estén en git, detente y muéstralo.

## Paso 2. Copiar la plantilla
- Copia `C:\Users\USUARIO\claude-biblioteca\carril-agy\plantilla\AGENTS.md` a la raíz del repo,
  y su `.agents\skills` a `.agents\skills`.
- Agrega al final de `AGENTS.md`, sin cambiar lo demás:

```markdown
## Reglas de este proyecto
- Esta sección manda sobre el resto de este archivo y sobre las skills de `.agents/skills/`.
- La tarea que recibes ya está aprobada: escribe sin pedir permiso solo lo que ella pide. Para
  lo demás, detente y pregunta.
- Si falta una decisión de arquitectura, no escribas un ADR: detente y pregunta.
- La especificación está en `docs/adr/0007-banco-de-pruebas.md` y
  `docs/adr/0008-especificacion-del-banco.md`. Son decisiones ya aprobadas: no se cambian.
- No abras `%LOCALAPPDATA%\ops-agent-bench` ni `logs/`. Ahí está, o se menciona, el otro
  cálculo, y los dos deben ser independientes.
- No modifiques `data/`, `docs/`, `CLAUDE.md`, `config/` ni `scripts/data.py`.
- Usa solo lo que está instalado; no descargues ni instales nada. DuckDB está instalado, pero
  tu cálculo va en Python puro.
- No hay medidor de cobertura, formateador ni linter. Di en tu entrega que no se corrieron.
- Los errores detienen la corrida. Nada de `except: pass` ni valores por defecto que
  escondan un fallo.
- Código, comentarios y mensajes en inglés.
```

## Paso 3. Documentos
Aplica el diff del final. El SHA-256 debe ser el de la columna "después" (LF, UTF-8 sin BOM).
Luego:
```
git check-ignore AGENTS.md .agents/skills    # muestra los dos
python -m pytest                             # 21 passed
python scripts/data.py verify                # OK
```

## Paso 4. Commit
```
git add -A
git status --short
```
Corre esta revisión por la entrada estándar. Debe terminar en `ACEPTADO`, con 9 archivos:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
.gitignore CLAUDE.md README.md pyproject.toml docs/adr/0007-banco-de-pruebas.md
docs/adr/0008-especificacion-del-banco.md docs/adr/README.md
docs/tareas/04-calculo-sql-y-carril.md docs/tareas/05-terminar-preparacion.md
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
Specify the benchmark (ADR 0008) and add DuckDB

Accounts, formulas, selection rules, unanswerable questions, answer format and
the output of the two independent calculations.
```

Después comprueba y anota en el log:
```
git status --short      # vacío
git remote -v           # vacío
git log --stat --format="%h %s" -1
git ls-files --eol      # todo i/lf
```

## Paso 5. Log
Crea `logs/AAAA-MM-DD-HHMM-05-terminar-preparacion.md` con la salida literal de cada paso y la
lista de archivos de `.agents/skills`. Anota también, sin copiar el script, lo que Claude
necesita para escribir la tarea del carril: los parámetros de `carril-agy.ps1`, dónde espera
la tarea, qué secciones debe tener y cómo entrega el resultado. Detente.

## Diff
```diff
--- a/docs/adr/0008-especificacion-del-banco.md
+++ b/docs/adr/0008-especificacion-del-banco.md
@@ -69,8 +69,8 @@
 - **Falta la cuenta** (`missing_current_ratio`): se pregunta por la razón corriente. En la
   SEC, `AssetsCurrent` o `LiabilitiesCurrent` no aparece en ninguna fila de `num.txt` de ese
   informe, con cualquier fecha, moneda, versión o segmento. En la CVM, ninguna fila consolidada
-  de la empresa tiene el código y el nombre de `current_assets`, o ninguna los de
-  `current_liabilities`.
+  de la empresa en el ZIP de 2025 tiene el código y el nombre de `current_assets`, o ninguna
+  los de `current_liabilities`.
 - **Falta el año** (`missing_2022`): se pregunta por el activo total de 2022. En la SEC,
   ninguna fila de `num.txt` de ese informe tiene `Assets` con `ddate` de 2022. En la CVM,
   ninguna fila de la empresa en `BPA_con` y `BPA_ind` de los ZIP de 2024 y 2025 tiene
@@ -137,7 +137,7 @@
 - Los dos cálculos se comparan en 49.417 valores, no solo en las 240 preguntas.
 - En la SEC, `equity` y `net_income` son la parte de la matriz; en la CVM incluyen a los
   minoritarios. Las preguntas deben decirlo.
-- El texto exacto de las plantillas y el reparto por cuenta se fijan en la tarea 05.
+- El texto exacto de las plantillas y el reparto por cuenta se fijan en la tarea 06.
 
 ## Estado
 aprobada 2026-12-23
--- a/.gitignore
+++ b/.gitignore
@@ -5,3 +5,5 @@
 .venv/
 .env
 logs/
+AGENTS.md
+.agents/
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -91,9 +91,15 @@
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
 - Pruebas en Windows (Python 3.14.7): 21 de 21 en verde.
 - Repo git local en `main`, sin remoto.
-- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md).
+- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md) y
+  [ADR 0008](docs/adr/0008-especificacion-del-banco.md).
+- DuckDB 2.0.1 instalado en `.venv`: primera dependencia del proyecto.
+- Cálculo en SQL hecho y sellado fuera del repo; su SHA-256 está en el log de la tarea 04.
+  No se abre ni se comenta en el repo hasta que Antigravity entregue el suyo.
+- Carril de Antigravity preparado en el disco: `AGENTS.md` y `.agents/`, copiados de
+  `claude-biblioteca` y fuera de git. Todavía no se ha corrido en este proyecto.
 
 ## Siguiente paso
-Meta 1. Claude trae desde el chat la lista de cuentas, las plantillas de preguntas y el
-formato de respuesta. Cuando SOKA los apruebe, llega la tarea que construye el banco, con
-qué parte va por el carril de Antigravity.
+Meta 1. Tarea 06, para el carril de Antigravity: el generador de preguntas, el cálculo en
+Python, el comparador y sus pruebas. Llega en `docs/tareas/` cuando Claude revise la tarea 05
+y SOKA apruebe la 06.
```
