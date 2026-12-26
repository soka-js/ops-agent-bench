# Tarea 24: escribir y comprobar las 300 del examen, a ciegas

Preparada por Claude desde el chat el 2026-12-25, después de comprobar la tarea 23.

**Qué aprueba SOKA al pedirte esta tarea:**
1. **Las 60 de ajuste, versión 3.** Las leyó, como pide V6. Las instrucciones quedan como están y ya no cambian (V12).
2. **V17: el examen se escribe a ciegas,** en cinco conversaciones de 60, con 20 preguntas de control mezcladas en lo que leen los lectores.
3. **V16: en el examen, dos lectores de modelos distintos.** El segundo tiene que pasar antes una prueba.

**No aprueba:** congelar el banco, crear `benchmark/v2/`, unir `banco-v2` a `main`, hacer push, correr un examen, contestar una pregunta con un
modelo o con `lexical`, cambiar programas o instrucciones, ni elegir modelo, presupuesto o llave.

**El reloj:** 4 horas para empezar un paso, contadas desde que empiezas esta tarea. El tiempo parado por un límite de uso, tuyo o de
Antigravity, no cuenta: al volver, sigue donde ibas y anótalo. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %. Lo
demás de los límites de la tarea 09 sigue igual. SOKA no está: no esperes revisión entre pasos.

## La regla de esta tarea: nadie ve el examen
Vale para ti, para los subagentes que no son lectores y para el log.
- No abras ni imprimas `build/specs_v2/exam/`, `build/examen_v2/exam/` ni ninguna copia. Trabaja con programas que solo muestran ids, códigos,
  conteos y huellas. Si algo falla, el error tampoco puede mostrar contenido.
- No leas las respuestas del examen: esta tarea no las necesita.
- De una duda de un lector, solo que existe. Nunca su texto.
- Un subagente lector recibe rutas de archivos. A ti solo te contesta cuántas leyó.
- **Si ves una pregunta por error, no sigas como si nada:** anota el id en el log, sin copiarla, y sigue.

## 1. Preparación
1. Estás en `banco-v2`, en `9d63412`. `main` está en `27e449a`. No hay remoto. `git status --short` solo muestra esta tarea.
   `build/examen_v2/` no existe.
2. Aplica el diff del final con `git apply` y comprueba el SHA-256 de `docs/adr/0015-banco-v2.md`: antes
   `14dc75fc59f961c914a344c56f01a8e3738b3db2526f922e2d7aad723fedba84`, después `30e5b66c1c129f2932ead35e114bcfcce5ca2ed08efece87ca8629faac67617d`.
3. `git add` de ese archivo y esta tarea, y esta revisión por la entrada estándar: `2 archivos preparados` y `ACEPTADO`. Mensaje:
   `Write the v2 exam without looking at it`.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
docs/adr/0015-banco-v2.md
docs/tareas/24-escribir-el-examen.md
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

## 2. Probar al segundo lector, con ajuste
El primero es el de siempre, `opus`. El segundo es `sonnet`. Antes de ver el examen, un subagente nuevo con `sonnet` lee dos archivos, en este
orden y con las mismas instrucciones de la tarea 23:
1. Las 24 del control de la tarea 23, las mismas, con `esperado.jsonl` de huella `90aac002…`. Tiene que notar 11 o más de las 12 dañadas y marcar
   máximo una intacta.
2. Las 60 de `build/redaccion_v2/dev.jsonl`. Tiene que marcar máximo 3.

Si no cumple las dos cosas, el segundo lector es otro `opus` y el log lo dice arriba. No repitas la prueba ni cambies las instrucciones.

## 3. Escribir las 300, con Gemini
1. `build_briefs_v2.py` con `build/specs_v2/exam/specs.jsonl` y salida en `build/examen_v2/exam/encargos.jsonl`: 300 encargos, huella
   `ea7221a321ab3b71f42900bd6ad70ab253618d8eef5d34d48eb3d4718558bd62`, que Claude sacó aparte.
2. Cinco carpetas, `build/examen_v2/exam/g1/` a `g5/`, con 60 encargos seguidos cada una, en tres lotes de 20: `lote-1.jsonl` a `lote-3.jsonl`. En cada
   carpeta, `INSTRUCCIONES.md` es el mismo de la tarea 23: `e9c9dd7a…`. Los tres lotes de cada grupo, uno detrás de otro, dan esta huella:

| Grupo | SHA-256 de sus 60 encargos |
|---|---|
| `g1` | `d5a22b18033257c5a8145268f2c7be5b9f023a2d2691099f41c661aac8d8e701` |
| `g2` | `a67123f2d5c66b1883f9ec523b5092fe0e26d20b909189451a1f87f5f46e94e7` |
| `g3` | `5f3f16323b13396a6f8ef936523d4aabf8c2ad96194f91b0e3646d911143cbbf` |
| `g4` | `b327a03949e32a7967ae11dae236256d2dae4722a7e5fe48f69b428b8489b22d` |
| `g5` | `1c6133305a1fc716d0eb88fd2e568aa3daedb9996f1edfcdb6b6d9bef66a4327` |

3. **Una conversación nueva por grupo,** una después de otra, con `-Proyecto` en su carpeta, `-AlAcabarse esperar`, `-MaxHorasEspera 1` y sin
   `-Escalar`. Texto literal, el mismo para las cinco:

```text
Lee INSTRUCCIONES.md completo y escribe tú las preguntas de lote-1.jsonl, lote-2.jsonl y lote-3.jsonl. Deja el resultado en
salida-1.jsonl, salida-2.jsonl y salida-3.jsonl, en esta misma carpeta. Escríbelas una por una, pensando en la persona que pregunta: no
hagas un programa ni una plantilla que las genere. Fíjate en words de cada encargo: dice cómo nombrar la cifra, con la tabla de las
instrucciones. No nombres una presentación si el encargo no lo hace. No abras ningún archivo fuera de esta carpeta, no uses internet y
no hagas commits. Lee y escribe solo con las herramientas de archivos: no corras comandos en la terminal, tampoco para revisar. En tu
respuesta final no copies ninguna pregunta.
```
4. Después de cada una, `build/vigia.py`. Comprueba que no abrió nada fuera de su carpeta y que no generó las preguntas con un programa. Si lo
   hizo, ese grupo no vale: borra sus salidas y repite **una** vez en otra conversación, diciéndoselo. Un comando cortado que no se pueda
   aclarar no las bota: va arriba del log.
5. Con los cinco grupos, junta `build/examen_v2/exam/preguntas-1.jsonl` y corre `check_questions_v2.py text` sobre las 300.

## 4. Leer las 300
1. **Cinco archivos de 64** por lector, los mismos para los dos: las 60 de un grupo y 4 de control. De las 24 del control de la tarea 23, toma
   10 dañadas y 10 intactas por el SHA-256 de su id; van 2 y 2 en cada archivo. Dentro de cada archivo, ordena por el SHA-256 del id y cambia los
   ids por `q-01` a `q-64`, para que no se note cuáles son. Guarda aparte la tabla que los devuelve a su id.
2. Un subagente nuevo por archivo y por lector: diez en total. Reciben **solo** `prompts/v2_reader.md`, `prompts/house_rules.md` y su archivo.
3. Separa las de control. Cada lector tiene que notar 9 o más de sus 10 dañadas y marcar máximo una de sus 10 intactas. Si uno no cumple, sus
   lecturas no valen: repítelas **una** vez con subagentes nuevos. Si vuelve a fallar, detente y dilo arriba del log.
4. Con las 300, `check_questions_v2.py reading` por cada lector. Una pregunta pasa si no tiene códigos en el texto ni en ninguna lectura.
5. A las que tienen códigos, Gemini las reescribe, en la conversación de su grupo, con el id y los códigos. Vuelve a revisar el texto de las 300 y
   a leer, con dos subagentes nuevos, uno por modelo, solo las reescritas. **Hasta tres reescrituras.** No arregles tú ninguna pregunta ni
   cambies una lectura.
6. Las que sigan con códigos no se botan ni se abren: van en el log, con id y códigos. SOKA decide.

## 5. Medir sin mirar
Con programas que solo muestran conteos:
- Cuántas pasaron a la primera, por grupo de palabras, por estilo y por tipo; cuántas en cada vuelta; los códigos más comunes; en cuántas no
  coincidieron los dos lectores.
- En las 100 `described`, cuántas de las que hablan del activo tienen `everything` y alguna forma de `own`; y lo mismo en las 20 de ajuste.
- Cuántas repiten el nombre de su estilo, como `voice`, y cuántas tienen `reported`, `published`, `consolidated` u otra palabra que nombre una fuente
  sin que el tipo sea `restated`.
- Cuántas palabras tiene una pregunta, sin las empresas: la menor, la mediana y la mayor, en examen y en ajuste.

## 6. Cierre
1. Deja en `build/examen_v2/exam/`: `exam.jsonl` con las 300 finales, ordenadas por id; `historia.jsonl` con id, estilo, words, cuántas reescrituras
   tuvo y los códigos de cada vuelta; y los encargos. Anota las tres huellas.
2. `python scripts/data.py verify`, `pytest` completo, `main` en `27e449a`, sin remoto, `benchmark/v1/` intacto, sin `benchmark/v2/`, sin
   `results/exam_runs.jsonl` y `git status --short` vacío.
3. Log `logs/AAAA-MM-DD-HHMM-24-escribir-el-examen.md`: los conteos del paso 5, la prueba del segundo lector, el control dentro del examen, la salida de
   `vigia.py` de cada grupo, dónde quedan copias, si viste algo por error, y la cuota antes y después.
4. **Antes de terminar,** un programa comprueba que el log no tiene ninguna empresa del examen que no esté también en ajuste, ni ningún trozo de
   tres palabras de una pregunta del examen que no esté en este archivo, en `prompts/` o en las de ajuste. Muestra solo los conteos.

   Después, detente.

## Diff
```diff
--- a/docs/adr/0015-banco-v2.md
+++ b/docs/adr/0015-banco-v2.md
@@ -27,6 +27,10 @@
 - Al reescribir esas 5, Gemini agregó "2022 annual filing", que el encargo no pide. Ningún programa lo notó.
 - Las descritas se parecen entre sí: las 12 que hablan del activo dicen "everything ... owned".
 
+Medido el mismo día en la tercera versión, con V14 a V16: las 60 pasaron a la primera el texto y los dos lectores, y en un
+control cada lector notó 12 de 12 preguntas dañadas y no marcó ninguna de 12 intactas. Los dos eran el mismo modelo y sus
+lecturas de las 60 son idénticas.
+
 ## Decisión
 - **V1. Dos bloques.** `R`, redacción: los mismos datos y respuestas de `v1`, con otras palabras; 200 de examen y
   40 de ajuste. `D`, difíciles: 100 de examen y 20 de ajuste. `v1` queda intacto, como control.
@@ -81,6 +85,11 @@
 - **V15. La presentación no se nombra** si el encargo no lo hace. Un programa lo revisa. Al lector se le dice que no es una
   duda si la presentación de 2025 trae o no esa fecha: eso lo decide quien contesta.
 - **V16. Dos lectores.** Cada pregunta la leen dos lectores que no se ven entre sí. Pasa si ninguno marca nada.
+  En el examen son dos modelos distintos, ninguno de Google, si el segundo pasa antes el mismo control.
+- **V17. El examen se escribe a ciegas.** Quien dirige solo ve ids, códigos y conteos, nunca una pregunta, una empresa ni el
+  texto de una duda. Se escribe en cinco conversaciones de 60. Entre las preguntas que leen los lectores van 20 de ajuste, 10
+  de ellas dañadas, para medir si leyeron con atención el examen mismo. Las copias que queden no se borran: se tratan como
+  `exam/`, y nadie las abre.
 
 ## Alternativa
 - **V1.** Una sola mezcla, sin separar qué falla por la redacción y qué por la dificultad.
@@ -91,6 +100,8 @@
 - **V10.** Poner cada definición dentro de la pregunta, como en `v1`: textos largos y parecidos entre sí.
 - **V8.** No tocar `lexical`. Sería competir contra un rival preparado para otro examen.
 - **V14.** Que quien escribe elija el sinónimo. En la segunda versión, 8 de 20 no salen en la lista.
+- **V17.** Leer el examen antes de congelarlo. Encontraría errores que los programas no notan, pero quien lo lea ya no podría
+  ajustar el agente ni la línea base.
 - **V16.** Un solo lector, como en las dos primeras versiones: uno marcó una duda que otro dejó pasar.
 - **V13.** Dejar las instrucciones como estaban. La línea base ajustada podría quedar tan alta que un agente casi no
   tendría cómo superarla.
@@ -114,4 +125,5 @@
 ## Estado
 aprobada 2026-12-25. V10 a V12 se agregaron ese mismo día, antes de escribir la primera pregunta. V13 se aprobó también
 ese día, después de leer la primera versión de las 60 de ajuste y antes de correr un agente. V14 a V16
-salieron de la segunda versión, también antes de correr un agente.
+salieron de la segunda versión, también antes de correr un agente. V17 y los dos modelos de V16 se agregaron antes de
+escribir el examen.
```

FIN DE LA TAREA
