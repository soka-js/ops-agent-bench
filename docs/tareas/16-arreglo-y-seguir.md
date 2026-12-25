# Tarea 16: el arreglo, cerrar las herramientas y seguir

Preparada por Claude desde el chat el 2026-12-24, después de revisar el log de las 18:18.

**Qué aprueba SOKA al pedirte esta tarea:**
1. El arreglo de los dos errores que encontró el revisor. Son pocas líneas, así que esta vez las escribió
   Claude y las aplicas tú, sin gastar el carril. Es una excepción a N4 del ADR 0014, solo para esto.
2. La regla nueva N5 del ADR 0014: qué error detiene una etapa y cuál solo se anota.
3. Dar por aprobadas las herramientas si pasan el paso 2, hacer el commit y hacer las etapas C y D.

**No aprueba:** unir algo a `main`, hacer push, correr el examen, ni elegir modelo, presupuesto o llave.

Rigen los límites de la tarea 09, con el tiempo contado desde el inicio de esta: no empieces una etapa
nueva si pasaron 3 horas o si `-SoloCuota` muestra menos de 50 % en Gemini. SOKA no está: no te detengas a
esperar revisión entre etapas.

## 1. Preparación
1. Estás en `herramientas`, en `73d5cc0`, con los cambios de la tarea 15 sin commit. `main` está en `87a02c0`.
   No hay remoto. Comprueba la columna «Antes». Si algo no coincide, detente.
2. El parche está en `build/tarea-16.patch`, fuera de git. SHA-256:
   `9c234185c92aa578215a35341dfa87049de7a9d51d4662277878286d1ee10571`.
   Aplícalo con `git apply` y comprueba la columna «Después»:

| Archivo | Antes | Después |
|---|---|---|
| `CLAUDE.md` | `de43fde09005cff10fd0a3500817f6bd198c5c29e8d845834f3cac782c54aea0` | `58a0b92e813315a9c1e33dc8339dc9adf3141e2f375c819e287f471550a13682` |
| `docs/adr/0014-calidad-de-las-pruebas.md` | `9c5421a0f162aa563ffbdf1e0435fffc53641bff5e36557c05ad951e73b721b7` | `aebfa8c282cf0550a187c56b6cff1c3271cf8146e3676197964959000e555d5a` |
| `scripts/store.py` | `c674a3d2e01b831a1e565954bcbcc766e116cca353a8b1d67b84b143106df557` | `d46f4d8fb330f038b8bca7917159af449b2008e53ea35058f0d40d88f6c43511` |
| `scripts/tools.py` | `c1befeb4e8194f5a82557841ffeee9cb80d76f5af8b93a061dbf1cb399b3e438` | `f18695d96432dc4abf9dc47fcc6a54f35992b3700e25366d4b5ac5057e5fd023` |
| `tests/mutants_accepted.toml` | `51d82fb5ad5bd4371485a14577f848eaacd70303b293c72730454c87b9b9f1c9` | `b2da75bd3e9d3ffc02ecf7a72b4651b9c6da148f9fe8cd87f5f25243c7b6a4d5` |
| `tests/test_store_and_tools_rules.py` | `64bcf50de11701f5893c149f839bed37fb3cdac458e8d56260f4a88aede1dfa1` | `cead929f2ea70b865857acb319704996cb02d00a8a31fb0802216042bf3e6073` |
| `docs/adr/README.md` | `5cba351cdf3c9e398285653713f0fd296de688c1955f036fe7445f6d743339c8` | igual |
| `docs/tareas/12-linea-base.md` | `45cc580e5d4c0a2853436822edb1d5c86cb131924481c93239f0bd45cf97e723` | igual |
| `docs/tareas/13-ciclo-del-agente.md` | `b455ae40a211778f85cf77837497a01adafbd9f1d1ec286ac2a45becf4280aa1` | igual |
| `docs/tareas/15-cerrar-herramientas-y-seguir.md` | `bdacfe977242de6faa08f5b38206e1155e8d1f10c3415c3a3ddfebd15759ae88` | igual |
| `scripts/mutate.py` | `3b4476b0eb0e94282321b1df64b6675ffb76f27b7e1f7949c59a83c293141529` | igual |
| `tests/test_mutate.py` | `c2c645228b962a94a51a05f34f3b587a31198134a25b12a076f14ebd20b9d854` | igual |

El cambio de código es este:
```diff
--- old/scripts/store.py
+++ new/scripts/store.py
@@ -6,6 +6,7 @@
 from __future__ import annotations
 
 import argparse
+import csv
 import errno
 import shutil
 import sys
@@ -114,7 +115,10 @@
         raise StoreError(f"{member}: invalid {encoding} header: {exc}") from exc
     if not first_line:
         raise StoreError(f"{member}: file is empty")
-    header, _ = data.split_line(first_line.rstrip("\r\n"), source)
+    try:
+        header, _ = data.split_line(first_line.rstrip("\r\n"), source)
+    except csv.Error as exc:
+        raise StoreError(f"{member}: invalid header, broken quotes: {exc}") from exc
     if not header or any(col == "" for col in header):
         raise StoreError(f"{member}: invalid header {header!r}")
     if len(set(header)) != len(header):
--- old/scripts/tools.py
+++ new/scripts/tools.py
@@ -206,7 +206,7 @@
     missing = sorted(expected - provided)
     if missing:
         raise ToolError(f"missing required argument(s): {', '.join(missing)}")
-    extra = sorted(provided - expected)
+    extra = sorted(str(name) for name in provided - expected)
     if extra:
         raise ToolError(f"unexpected argument(s): {', '.join(extra)}")
 
```
Además agrega 5 casos de prueba y corrige los motivos inexactos que señaló el revisor en
`tests/mutants_accepted.toml`: de 130 cambios aceptados quedan 127, porque los otros tres ya se notan.

3. `python -m pytest`: **398 pasan**.

## 2. Cerrar las herramientas (etapa B)
1. Una corrida de cada una. Deben decir `0 pending`:

```
python scripts/mutate.py scripts/tools.py --tests tests/test_tools.py tests/test_store_and_tools_rules.py --jobs 12
python scripts/mutate.py scripts/store.py --tests tests/test_store.py tests/test_store_and_tools_rules.py --jobs 12
```
   Si aparece un pendiente, haz lo mismo que en la tarea 15: la prueba si rompe una regla, o el motivo si no.
   Comprueba solo ese cambio; no repitas la corrida completa.
2. Un subagente que no escribió nada de esto revisa **solo** el cambio de código y los motivos nuevos o
   corregidos del `.toml`. El resto ya lo revisó en la tarea 15.
3. Repite la revisión de la etapa B de la tarea 09: `ACEPTADO`.
4. La etapa B queda aprobada, salvo que haya un error de los que detienen según N5. Los demás van a
   `docs/pendientes.md`.

## 3. Commit
`git add` de los archivos de la tabla y esta tarea, y esta revisión por la entrada estándar. Debe decir
`13 archivos preparados` y `ACEPTADO`. Si creaste `docs/pendientes.md`, va en un commit aparte, después:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md
docs/adr/0014-calidad-de-las-pruebas.md
docs/adr/README.md
docs/tareas/12-linea-base.md
docs/tareas/13-ciclo-del-agente.md
docs/tareas/15-cerrar-herramientas-y-seguir.md
docs/tareas/16-arreglo-y-seguir.md
scripts/mutate.py
scripts/store.py
scripts/tools.py
tests/mutants_accepted.toml
tests/test_mutate.py
tests/test_store_and_tools_rules.py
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

Mensaje: `Replace the 12-error trials with a full mutation list and close the tools`. Si
`git config user.email` no es `noreply` de GitHub, detente. Después borra `build/tarea-15.patch` y
`build/tarea-16.patch`.

## 4. Etapas C y D
Como dicen la tarea 09 en "Qué hacer en cada etapa", la tarea 14 en su paso 5 y la tarea 15 en su paso 4, con
este cambio en cuándo se aprueba:
- El revisor clasifica cada error real con N5: detiene, o se anota.
- **Una ronda** de corrección con Antigravity, con los dos tipos juntos.
- Después de esa ronda, la etapa se aprueba si no queda ninguno de los que detienen, `mutate.py` dice
  `0 pending` y pasa todo lo demás. Lo que quede por anotar va a `docs/pendientes.md`, en un commit aparte.
- Los commits de esa ronda y los tuyos cuentan en la revisión de archivos: además de los que permite cada
  tarea, se aceptan `tests/mutants_accepted.toml` y `docs/pendientes.md`.
- Si C no se aprueba, D sigue de todas formas, desde `herramientas`.

## 5. Cierre
Igual que el cierre de la tarea 09, con `main` en `87a02c0` y el log
`logs/AAAA-MM-DD-HHMM-16-arreglo-y-seguir.md`. Incluye la cuota antes y después, los tres resultados de `dev`
(`floor`, `lexical` y `lexical` sin glosario) y las preguntas de Antigravity. Después, detente.

FIN DE LA TAREA
