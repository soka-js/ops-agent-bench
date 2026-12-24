# Tarea 03: ADR del banco de pruebas y saltos de línea del manifiesto

Preparada por Claude desde el chat. SOKA aprobó su contenido el 2026-12-23 a las 19:14.
La hace Claude Code directamente; es pequeña y no se delega a Antigravity.

## Qué está aprobado
1. Que `data.py` guarde `data/manifest.json` siempre con LF, con su prueba.
2. Pasar a LF el `data/manifest.json` del disco. Su contenido no cambia.
3. El ADR 0007, con las decisiones E1 a E6.
4. Un segundo commit local.

No está aprobado: agregar un remoto, hacer push, instalar dependencias, descargar datos,
empezar a construir el banco de pruebas, ni cambiar algo de esta tarea para que un paso
pase. Si un paso no da lo esperado, **detente**, anótalo en el log y no lo arregles.

Usa el Python del repo: `.\.venv\Scripts\python.exe`.

## Paso 0. Revisar el punto de partida
- El SHA-256 de cada archivo es el de la columna "antes":

| Archivo | Antes | Después |
|---|---|---|
| `tests/test_data.py` | `b7b4d39c301fcd3ef389c438bbe3461a131e7406a5cb21176634bf3306904212` | `046589ee1998f65ac2d09a08c49ae4ae2d7300fa7b2f429cb54a683f5d91d33d` |
| `scripts/data.py` | `a531b0febb6f021e3f8df8206ee235212e566c4589cbc690a0ff1b5523abda56` | `8dfbbaafea1eaa6566d5f97a6413169d8b2893a88bec96f43b352380e432976e` |
| `docs/adr/0007-banco-de-pruebas.md` | no existe | `acfafedde3987298ce780063cf159b289484cb23fbc3bfcd1d2d1fe2beb9ef28` |
| `docs/adr/README.md` | `8bc0c37f4ac7f5cdcfde72e8e4013ba740c29778ff77ca2b16a11302e4d53768` | `7cc1a26effd1ebb202c781c75887d1e8fcd55207a3cd4dde697d431ca676d64b` |
| `CLAUDE.md` | `d13b2a3cc1d32b53573a3629e423cf5047e3d7ee1936d8267ab9b74499d56c8d` | `788d0ed7f7137764b19092c3455a42ebe1694166af2d10b7c47fc9fd9e12a16c` |

- `git status --short` solo muestra `?? docs/tareas/03-adr-banco-y-salto-de-linea.md`.

## Paso 1. La prueba primero
Aplica solo el diff A y corre `python -m pytest`. En Windows debe dar **1 failed, 20
passed**, y la que falla es `test_manifest_is_lf_on_every_system`. Si pasan las 21, la prueba
no detecta el error: detente.

## Paso 2. El arreglo y los documentos
Aplica el diff B. El SHA-256 de los cinco archivos debe ser el de la columna "después" (LF,
UTF-8 sin BOM). Corre `python -m pytest`: **21 passed**.

## Paso 3. El manifiesto del disco
Reemplaza CRLF por LF en `data/manifest.json`, por la entrada estándar y sin crear un archivo:

```python
import hashlib
from pathlib import Path
p = Path("data/manifest.json")
p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
got = hashlib.sha256(p.read_bytes()).hexdigest()
want = "664df6c0bac13a474bb92d28aeb652d94189f6c8d0148b7518652cc76f736122"
if got != want:
    raise SystemExit(f"FAIL  {got}")
print("ACEPTADO", got)
```

Es el SHA-256 de ese archivo en el commit `f1ef4bf`. Luego corre `python scripts/data.py
verify`: OK con las tres entradas.

## Paso 4. Commit
```
git add -A
git status --short
```
Corre esta revisión por la entrada estándar. Debe terminar en `ACEPTADO`, con 6 archivos:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md docs/adr/0007-banco-de-pruebas.md docs/adr/README.md
docs/tareas/03-adr-banco-y-salto-de-linea.md scripts/data.py tests/test_data.py
""".split())
staged = set(git("diff", "--cached", "--name-only", "-z").decode().split("\0")) - {""}
bad = []
if staged != want:
    bad.append(f"sobran {sorted(staged - want)}, faltan {sorted(want - staged)}")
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

Si `git config user.email` ya no es `noreply` de GitHub, detente. Si lo es, haz el commit con
este mensaje:

```
Add benchmark design (ADR 0007) and write the manifest with LF

On Windows, data.py saved data/manifest.json with CRLF line endings.
```

Después comprueba y anota en el log:
```
git status --short      # vacío
git remote -v           # vacío
git log --stat --format="%h %s" -1
git ls-files --eol      # todo i/lf w/lf, también data/manifest.json
```

## Paso 5. Log
Crea `logs/AAAA-MM-DD-HHMM-03-adr-banco-y-salto-de-linea.md` con la salida literal de cada
paso y detente.

## Diff A
```diff
--- a/tests/test_data.py
+++ b/tests/test_data.py
@@ -71,6 +71,12 @@
     assert run(root, "verify") == 0
 
 
+def test_manifest_is_lf_on_every_system(repo):
+    root, _, _ = repo
+    assert run(root, "download", "--confirm") == 0
+    assert b"\r" not in (root / "data" / "manifest.json").read_bytes()
+
+
 def test_download_without_confirm_writes_nothing(repo, capsys):
     root, _, _ = repo
     assert run(root, "download") == 1
```

## Diff B
```diff
--- a/scripts/data.py
+++ b/scripts/data.py
@@ -63,7 +63,9 @@
 
 def save_manifest(root, manifest):
     tmp = root / "data" / "tmp" / "manifest.json"
-    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
+    # newline: without it, Python writes CRLF on Windows.
+    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
+                   encoding="utf-8", newline="\n")
     os.replace(tmp, root / "data" / "manifest.json")
 
 
--- /dev/null
+++ b/docs/adr/0007-banco-de-pruebas.md
@@ -0,0 +1,51 @@
+# ADR 0007 (D7)
+
+## Contexto
+El agente se califica contra un banco de evaluación propio. El banco no puede depender de
+un agente en particular ni cambiar después de ver resultados. Medido el 2026-12-23 en los
+datos congelados, sin las empresas que excluye el [ADR 0004](0004-excluir-empresas-con-filas-repetidas.md):
+
+- **SEC 2026q1**, 4.180 informes 10-K del año fiscal 2025: 1.440 no usan `Revenues` ni
+  `RevenueFromContractWithCustomerExcludingAssessedTax`; de los 110 que usan ambas, en 97
+  los valores son distintos. A 1.162 les falta `AssetsCurrent` o `LiabilitiesCurrent`, así
+  que no se puede calcular su razón corriente.
+- **CVM 2025**, 440 empresas con estados consolidados: en 426 la cuenta 2.03 es el
+  patrimonio. En las otras 14, bancos o sus holdings, es "Provisões" (9) o "Passivos Financeiros ao
+  Custo Amortizado" (5).
+
+## Decisión
+- **E1. Tipos de pregunta.** Cuatro: dato directo, cálculo, comparación entre empresas de
+  una misma fuente y sin respuesta posible. No se pregunta por ingresos en la SEC.
+- **E2. Tamaño.** 200 preguntas de examen, 25 por tipo y fuente, y 40 aparte para ajustar el
+  agente. El examen no se usa para ajustar nada.
+- **E3. Creación.** Plantillas en inglés y empresas al azar con semilla fija, por código y
+  sin IA.
+- **E4. Respuesta exacta.** Dos cálculos independientes, uno en Python y otro en SQL con
+  DuckDB. Quien escribe uno no ve el otro. Si difieren, el proceso se detiene.
+- **E5. Acierto.** Dato directo: el valor exacto. Cálculo: diferencia absoluta de hasta
+  0,0001. Comparación: la empresa correcta. Sin respuesta: decir que no se puede responder.
+  Decir que no se puede cuando sí hay respuesta es un fallo. No hay puntos parciales.
+- **E6. Pre-registro.** Preguntas, respuestas y criterio quedan en un commit con su SHA-256
+  antes de correr la línea base o cualquier agente. Un cambio crea una versión nueva y la
+  anterior se conserva.
+
+## Alternativa
+- **E1.** Solo dato directo y cálculo.
+- **E2.** 100 o 400 preguntas.
+- **E3.** Escribirlas a mano.
+- **E4.** Un solo cálculo.
+- **E5.** Tolerancia del 1 %.
+- **E6.** Ajustar el banco sobre la marcha.
+
+## Consecuencias
+- Margen de error al 95 %, en el peor caso: ±6,9 puntos en el total, ±9,8 por fuente y ±13,9
+  por tipo de pregunta. Diferencias menores no se pueden afirmar.
+- Las preguntas sin respuesta miden si el agente inventa.
+- DuckDB es la primera dependencia del proyecto.
+- El agente no puede tener acceso a la carpeta del banco de pruebas.
+- El costo de correr al agente 200 veces no se ha medido.
+- La lista de cuentas, las plantillas y el formato de respuesta se presentan a SOKA antes
+  de construir el banco.
+
+## Estado
+aprobada 2026-12-23
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -11,3 +11,4 @@
 | [D4](0004-excluir-empresas-con-filas-repetidas.md) | Excluir del banco de pruebas a las empresas con filas repetidas | aprobada 2026-12-23 |
 | [D5](0005-codigo-y-readme-en-ingles.md) | Código y README en inglés | aprobada 2026-12-23 |
 | [D6](0006-lineas-malformadas-sec.md) | Regla A/B/C para las líneas malformadas de la SEC | aprobada 2026-12-23 |
+| [D7](0007-banco-de-pruebas.md) | Banco de pruebas: tipos de pregunta, tamaño, respuesta exacta, acierto y pre-registro | aprobada 2026-12-23 |
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -89,9 +89,11 @@
 ## Estado (2026-12-23)
 - Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
-- Pruebas en Windows (Python 3.14.7): 20 de 20 en verde.
+- Pruebas en Windows (Python 3.14.7): 21 de 21 en verde.
+- Repo git local en `main`, sin remoto.
+- Diseño del banco de pruebas aprobado: [ADR 0007](docs/adr/0007-banco-de-pruebas.md).
 
 ## Siguiente paso
-Meta 1. Claude trae desde el chat las opciones del ADR del banco de pruebas (tipos de
-pregunta, cálculo de la respuesta exacta y criterio de acierto). No se implementa ni se
-delega nada hasta que SOKA apruebe ese ADR.
+Meta 1. Claude trae desde el chat la lista de cuentas, las plantillas de preguntas y el
+formato de respuesta. Cuando SOKA los apruebe, llega la tarea que construye el banco, con
+qué parte va por el carril de Antigravity.
```
