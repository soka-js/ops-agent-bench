# Tarea 15: cerrar las herramientas y seguir con la línea base y el agente

Preparada por Claude desde el chat el 2026-12-24, después de revisar el log de las 14:28.

**Qué aprueba SOKA al pedirte esta tarea:** el [ADR 0014](../adr/0014-calidad-de-las-pruebas.md), que
reemplaza los ensayos de 12 errores por una lista completa; las pruebas nuevas; dar por aprobadas las
herramientas si pasan el paso 2; y hacer las etapas C y D.
**No aprueba:** unir algo a `main`, hacer push, correr el examen, ni elegir modelo, presupuesto o llave.

Rigen los límites de la tarea 09, con el tiempo contado desde el inicio de esta: no empieces una etapa
nueva si pasaron 3 horas o si `-SoloCuota` muestra menos de 50 % en Gemini. No te detengas a esperar
revisión entre etapas.

## 1. Preparación
1. Estás en `herramientas`, en `73d5cc0`. `main` está en `87a02c0`. No hay remoto. `git status --short`
   solo muestra esta tarea. Si algo no coincide, detente.
2. El parche está en `build/tarea-15.patch`, fuera de git. SHA-256:
   `b82313305d82af653ba7937b36af9da85e13c8aa4fbbf6503edcbbcc44748796`.
   Aplícalo con `git apply` y comprueba los archivos:

| Archivo | Antes | Después |
|---|---|---|
| `CLAUDE.md` | `4284aa1e86169a55c722d44160d43099e7282fe1b0b816c7bbbbd4df3c9c3e39` | `de43fde09005cff10fd0a3500817f6bd198c5c29e8d845834f3cac782c54aea0` |
| `docs/adr/README.md` | `49bff0234df95ccd8947a00555dfaaed8fb31cb75344b4356e71d0edfddc2fdf` | `5cba351cdf3c9e398285653713f0fd296de688c1955f036fe7445f6d743339c8` |
| `docs/tareas/12-linea-base.md` | `529514d6d07f128dbecaf59ba96a6af1fad461aaa430c0c63e953f4271549432` | `45cc580e5d4c0a2853436822edb1d5c86cb131924481c93239f0bd45cf97e723` |
| `docs/tareas/13-ciclo-del-agente.md` | `04de52a0995ca03dc9f231084f11cdfab8afec188553f9c539b902085013852b` | `b455ae40a211778f85cf77837497a01adafbd9f1d1ec286ac2a45becf4280aa1` |
| `docs/adr/0014-calidad-de-las-pruebas.md` | nuevo | `9c5421a0f162aa563ffbdf1e0435fffc53641bff5e36557c05ad951e73b721b7` |
| `scripts/mutate.py` | nuevo | `3b4476b0eb0e94282321b1df64b6675ffb76f27b7e1f7949c59a83c293141529` |
| `tests/mutants_accepted.toml` | nuevo | `61718447ad7a6ded7f4275e894bd3dbaa9e0e15b3106a68390e69785f49a622b` |
| `tests/test_mutate.py` | nuevo | `c2c645228b962a94a51a05f34f3b587a31198134a25b12a076f14ebd20b9d854` |
| `tests/test_store_and_tools_rules.py` | nuevo | `a177734f5924541e09420595b1829e8f0e3831044ec7a53f40e8ff8564a1fdf8` |

3. `scripts/store.py`, `scripts/tools.py` y las pruebas que ya existían no cambian.
4. `python -m pytest`: **385 pasan**.

## 2. Cerrar las herramientas (etapa B)
```
python scripts/mutate.py scripts/tools.py --tests tests/test_tools.py tests/test_store_and_tools_rules.py
python scripts/mutate.py scripts/store.py --tests tests/test_store.py tests/test_store_and_tools_rules.py
```
En la copia de Claude, en Linux, terminaron así:

```text
scripts/tools.py: 560 changes, 488 noticed, 72 accepted with a reason, 0 pending
scripts/store.py: 323 changes, 259 noticed, 64 accepted with a reason, 0 pending
```

1. Las dos deben decir `0 pending`. En Windows puede cambiar cuántos se notan. Si aparece alguno
   pendiente, revísalo: si rompe una regla de la tarea 11 o del ADR 0011, escribe la prueba; si no, agrégalo
   a `tests/mutants_accepted.toml` con su razón. Anótalo en el log.
2. Un subagente que no escribió nada de esto revisa **cada** cambio aceptado, con `build/mutate-tools.json`,
   `build/mutate-store.json` y los motivos del `.toml`. Busca uno que rompa una regla escrita. Si encuentra
   uno, con un caso que lo muestre, quítalo de la lista y escribe la prueba.
3. Repite la revisión de la etapa B de la tarea 09: `ACEPTADO`.
4. Con eso, la etapa B queda aprobada. Si `store.py` o `tools.py` tuvieran un error real, no lo corrijas:
   anótalo y detente.

## 3. Commit
`git add` de esos archivos y esta tarea, y esta revisión por la entrada estándar. Debe decir
`10 archivos preparados` y `ACEPTADO`:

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
scripts/mutate.py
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

Mensaje: `Replace the 12-error trials with a full mutation list and close the tools`. Si `git config
user.email` no es `noreply` de GitHub, detente. Borra `build/tarea-15.patch`.

## 4. Etapas C y D
Como dice la tarea 09 en "Qué hacer en cada etapa", con lo que cambió la tarea 14 (paso 5: de dónde sale cada
rama, `--no-glossary` y la revisión de C) y esto:
- **Ya no hay ensayo de 12 errores.** En su lugar, corre tú `scripts/mutate.py` con los comandos que trae la
  tarea de cada etapa. El mismo subagente revisor comprueba los grupos que agregó Antigravity.
- `tests/mutants_accepted.toml` entra en los archivos permitidos de C y de D. Solo se le pueden agregar
  grupos.
- **La etapa se aprueba** si todo lo demás de la tarea 09 pasa, no hay errores reales y queda `0 pending`
  sin aceptar nada que rompa una regla.
- Los errores del código se le piden a Antigravity, en una sola ronda. Las pruebas que sigan faltando después
  las escribes tú, en un commit aparte.
- Si C no se aprueba, D sigue de todas formas, desde `herramientas`.

## 5. Cierre
Igual que el cierre de la tarea 09, con `main` en `87a02c0` y el log
`logs/AAAA-MM-DD-HHMM-15-cerrar-herramientas-y-seguir.md`. Incluye la cuota antes y después, cuánto tardó
cada corrida de `mutate.py` y las preguntas de Antigravity. Después, detente.

FIN DE LA TAREA
