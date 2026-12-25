# Tarea 22: escribir y comprobar las 60 (lo que faltó de la 21)

Preparada por Claude desde el chat el 2026-12-25, después de comprobar los pasos 1 y 2 de la tarea 21: están bien y no se repiten.

**Qué aprueba SOKA al pedirte esta tarea:** seguir la 21 desde el paso 3, con dos cambios:
1. **El reloj.** Son 3 horas para empezar un paso, contadas desde que empiezas esta tarea. El tiempo que pases parado por un límite de uso,
   tuyo o de Antigravity, no cuenta: al volver, sigue donde ibas y anótalo en el log.
2. **Quien escribe no usa la terminal.** En la 20, dos comandos salieron cortados en la bitácora y no se pudo saber qué hicieron.

**No aprueba:** escribir preguntas del examen, congelar el banco, unir `banco-v2` a `main`, hacer push, correr un examen, ajustar
`lexical`, cambiar programas o instrucciones, ni elegir modelo, presupuesto o llave.

Lo demás de los límites de la tarea 09 sigue igual. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %. SOKA no está:
no esperes revisión entre pasos. De `exam/`, en cualquier carpeta, solo huellas y conteos.

**Es el ensayo del examen: trabaja sin ver el texto de las preguntas** hasta el control del lector. Mueves archivos y lees conteos, ids y
códigos.

## 1. Preparación
1. Estás en `banco-v2`, en `6b0d3eb`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea.
   `build/redaccion_v2/` no existe.
2. `git add` de esta tarea y esta revisión por la entrada estándar: `1 archivos preparados` y `ACEPTADO`. Mensaje:
   `Add the task that writes the v2 tuning questions again`.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
docs/tareas/22-escribir-las-60.md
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

3. Crea `build/redaccion_v2/` solo con estos archivos. `INSTRUCCIONES.md` es `prompts/v2_writer.md` seguido de `prompts/house_rules.md`, sin
   nada en medio. Los lotes son `build/briefs_v2_dev.jsonl` partido de 20 en 20, en el mismo orden. Comprueba los SHA-256:

| Archivo | SHA-256 |
|---|---|
| `build/briefs_v2_dev.jsonl` | `e8c3fabc57f5b72af7ab18d8cdd319e73a719eaa4c51d9c656d4482081b8516f` |
| `build/vigia.py` | `1d1a4e3f9042dcd10c66e9e2c021c07f7260ffc64b49dfd8b117fd5b0841e899` |
| `INSTRUCCIONES.md` | `4f6925ca702a8e0c1c2233d36e322dbd20ce81786cd6434794bc34189b6aa88e` |
| `lote-1.jsonl` | `0a86a23905f25dee91a0ce13bdf4d61c5d25dd14176218e8cfd0c8dcff70830c` |
| `lote-2.jsonl` | `44c36de4e067b964ce11edda2cf5a1933c1f4539177d802a8d0c9e938d5dd406` |
| `lote-3.jsonl` | `a0ed12e7940efd7288b25b0e5e905e047530c0dbfd0929de8d0f48c712bd781a` |

## 2. Escribir las 60, con Gemini
1. **Conversación nueva**, distinta de todas las anteriores, con `-Proyecto` en esa carpeta, `-AlAcabarse esperar`, `-MaxHorasEspera 1` y sin
   `-Escalar`. Texto literal:

```text
Lee INSTRUCCIONES.md completo y escribe tú las preguntas de lote-1.jsonl, lote-2.jsonl y lote-3.jsonl. Deja el resultado en
salida-1.jsonl, salida-2.jsonl y salida-3.jsonl, en esta misma carpeta. Escríbelas una por una, pensando en la persona que pregunta: no
hagas un programa ni una plantilla que las genere. Fíjate en words de cada encargo: dice cómo nombrar la cifra. No abras ningún
archivo fuera de esta carpeta, no uses internet y no hagas commits. Lee y escribe solo con las herramientas de archivos: no corras
comandos en la terminal, tampoco para revisar. En tu respuesta final no copies ninguna pregunta.
```
2. Corre `build/vigia.py` con la bitácora. Comprueba que no abrió nada fuera de su carpeta y que no generó las preguntas con un programa. Si
   lo hizo, no valen: borra las salidas y repite **una** vez en otra conversación, diciéndoselo. Un comando cortado que no se pueda aclarar no
   las bota: va arriba del log.
3. Junta las tres salidas en `build/redaccion_v2/preguntas-1.jsonl` y corre `check_questions_v2.py text`, con `--briefs`.

## 3. Comprobar que cada una pide lo mismo
1. Un subagente nuevo recibe **solo** `prompts/v2_reader.md`, `prompts/house_rules.md` y las preguntas, con id y texto. No le des encargos,
   especificaciones, respuestas ni el nombre de este repo. Escribe `lectura-1.jsonl` y a ti solo te contesta cuántas leyó.
2. Corre `check_questions_v2.py reading`.
3. Junta los códigos de las dos revisiones. A las que tienen alguno, Gemini las reescribe, en su misma conversación, con el id y los códigos.
   Vuelve a revisar el texto de las 60 y a leer, con otro subagente nuevo, solo las reescritas. **Hasta tres reescrituras.** No arregles tú
   ninguna pregunta ni cambies una lectura.
4. Las que sigan con códigos no se botan: quedan en la lista para SOKA.
5. **Control del lector.** Ya con las 60 finales puedes verlas. Toma 24 de `other_name` y `described`: deja 12 intactas y daña 12. En 8 de
   las 12, cambia la cifra por una vecina, como lo que debe en un año por todo lo que debe, o la utilidad neta por la operativa; en las otras
   4, la fecha, una empresa o los pasos. Escribe los códigos que esperas **antes** de lanzar otro lector nuevo. Se espera que note 11 o más y
   que marque máximo una intacta. Si no, dilo arriba del log: así no se puede escribir el examen.

## 4. Cierre
1. Deja en `build/redaccion_v2/`: `dev.jsonl` con las 60 finales, ordenadas por id; `historia.jsonl` con id, estilo, words, cuántas
   reescrituras tuvo y los códigos de cada vuelta; y `encargos.jsonl`, copia de los encargos.
2. `python scripts/data.py verify`, `main` en `27e449a`, sin remoto, `benchmark/v1/` intacto, sin `benchmark/v2/` y sin
   `results/exam_runs.jsonl`.
3. Log `logs/AAAA-MM-DD-HHMM-22-escribir-las-60.md`:
   - Cuántas pasaron a la primera, por grupo, por estilo y por tipo; cuántas en cada vuelta; las que quedaron; los códigos más comunes.
   - Las 60, cada una con su grupo. En `other_name` y `described`, las palabras exactas con que nombra cada cifra.
   - Las que usan alguna forma de P28, y los nombres de `other_name` que no te parezcan un sinónimo exacto. El programa no lo puede revisar, y
     SOKA lo decide al leerlas.
   - La salida de `vigia.py`.
   - Dónde queda copia de las preguntas al terminar, con la ruta: `.carril/`, registros de Antigravity y de los subagentes. No borres nada:
     SOKA decide qué se hace con esas copias en el examen.
   - Lo que cambiarías antes del examen, y la cuota antes y después.

   Después, detente.

FIN DE LA TAREA
