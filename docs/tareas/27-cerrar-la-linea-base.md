# Tarea 27: cerrar la línea base y medir las 20

Preparada por Claude desde el chat el 2026-12-28, después de comprobar la tarea 26. Tu parada estuvo bien: el programa se caía y ya no quedaban rondas.

**Qué aprueba SOKA al pedirte esta tarea:** ni tu A ni tu B, sino una cuarta opción:
1. **Se arregla solo la caída,** con un cambio de dos líneas que ya viene en el diff. Solo la convierte en "no se puede": en 200.000 preguntas inventadas
   ninguna otra respuesta cambió. No cuenta como ajuste, y el ADR 0017 lo dice.
2. **Las dos preguntas de cambio quedan mal contestadas.** Corregirlas sería un tercer ajuste y el límite de A5 se escribió antes. Van a
   `docs/pendientes.md` como P37.
3. **Medir las 20 una sola vez** y congelar `lexical_v2`, salga lo que salga.
4. **Simplificar cómo el calificador anota un examen:** primero crea la carpeta y después lo anota. Cierra P34 y quita las reglas de rutas de Windows.
5. `mutate.py` corta cada cambio a los 60 segundos y no a los 180, para que un ciclo sin fin no se coma la memoria del PC.

**Sigue aprobado desde la 26:** la copia en el repositorio privado `soka-js/ops-agent-bench`, con `main` y la rama de trabajo, sin `--force`.

**No aprueba:** hacer público el repositorio, unir `linea-base-v2` a `main`, correr un examen, cambiar `lexical_v2` más allá del diff, instalar programas, borrar
las copias de `build/`, ni elegir proveedor, modelo, presupuesto o llave.

**El reloj:** 3 horas para empezar un paso, contadas desde que empiezas esta tarea. No cuenta el tiempo parado por un límite de uso, porque se cerró la sesión o
porque el PC se quedó sin memoria: al volver, sigue donde ibas y anótalo. No empieces una ronda con Gemini si `-SoloCuota` muestra menos de 40 %.
Lo demás de los límites de la tarea 09 sigue igual, y las listas de archivos se pueden ampliar solo con archivos de `tests/`. SOKA no está: no esperes
revisión entre pasos.

**Un error real te detiene solo si N5 dice que detiene.** Los demás van a `docs/pendientes.md`, con su caso, y sigues. En la parte 4, además, no busques más formas
raras de escribir una ruta: ese camino fue el que complicó la 26.

**Siguen valiendo las dos reglas de la 26:** ninguna carpeta `exam/`, y nada que cite, describa o insinúe las 20 reservadas. Tampoco el log dice cuáles falló.

## 1. La copia en GitHub
1. Estás en `linea-base-v2`, en `3c2b62e`. `main` está en `8bfc5dc`. No hay remoto. `git status --short` solo muestra esta tarea.
2. Los pasos 3 a 6 de la parte 1 de la tarea 26, igual que están ahí: historial limpio, sin quedarse esperando una contraseña, privado, y `git push -u origin main`.
   Después, `git push -u origin linea-base-v2`.
3. Si no se puede, no lo intentes de otra forma: sigue con la parte 2 y arriba del log va qué falta. En ese caso, y solo en ese, cambia en `CLAUDE.md` la línea que
   dice que hay una copia: que diga que falta hacerla.

## 2. Cerrar `lexical_v2`
1. Comprueba los SHA-256 en `build/lexical_v2/`:

| Archivo | SHA-256 |
|---|---|
| `scripts/lexical_v2.py` | `17a5abb7addb04ba1a224376eb97b8409d4c1a9126dd9b8aa623681561732f2c` |
| `config/lexical_v2.toml` | `7e4c0151191ab2588b1bfe8fad91f0ea89eae43d766546b5ba7e5f7c6fdc0330` |
| `tests/test_lexical_v2.py` | `7affbfe502004916d56def01291398b1f88cbc12c5119052968769f9315307f7` |
| `tests/mutants_accepted.toml` | `814995408640964a7cf1978558b34bb8aa4df615b25c5b201403c829cf53da9c` |

2. Copia al repo los tres primeros, y agrega al final de `tests/mutants_accepted.toml` los 14 grupos del cuarto. No cambies nada en `build/lexical_v2/`.
3. Aplica los dos diffs del final con `git apply` y comprueba:

| Archivo | Después |
|---|---|
| `docs/adr/0017-linea-base-y-agente-en-v2.md` | `86b12315c592eb380a4b62b88e8e7eb1aabca4ff64a630286f4992ff785eecc3` |
| `docs/pendientes.md` | `7e853cad1c1ea528380187ca417bc7b68f89a90b3b3194a05ab41f67f269d275` |
| `scripts/mutate.py` | `34a7734b1b44835b456c045efb8e6e0ed6993cff8aa95a19a9f3e8cde56d8cb7` |
| `scripts/lexical_v2.py` | `ec5590e6ea86cabd703792d4fdf216e922bc73d2d18ec26bb98bb16e20eaa3bf` |
| `tests/test_lexical_v2.py` | `d17ce19083db83b68a2844d77a7e495644f777746b83279c8713d4f19e41e9bc` |

4. Este programa compara el de antes con el de ahora. Termina en `ACEPTADO`, con `python - 200000`; tarda un par de minutos:

```python
# Compara lexical_v2 antes y despues con preguntas y cifras inventadas. No abre benchmark/ ni el almacen.
import importlib.util,random,sys,time
from pathlib import Path
sys.path.insert(0,"scripts"); import baseline
def mod(p,n):
    s=importlib.util.spec_from_file_location(n,p); m=importlib.util.module_from_spec(s); sys.modules[n]=m; s.loader.exec_module(m); return m
old,new=mod("build/lexical_v2/scripts/lexical_v2.py","lo"),mod("scripts/lexical_v2.py","ln")
class Box:
    """Tres empresas inventadas; la cifra depende de la frase y la fecha, para notar cualquier cambio."""
    C=[("sec","111","ACME CORP"),("sec","222","BETA INC"),("cvm","11.111.111/0001-11","GAMA S.A.")]
    def call(self,name,a):
        if name=="find_company":
            q=a["query"].strip(); nq=baseline.tools.normalize_text(q)
            f=[{"source":s,"company_id":i,"name":n,"filings":[{"filing_id":"x","form":"10-K","fiscal_year":"2025","period":"2025-12-31","filed":"2026-02-01"}] if s=="sec" else [{"filing_id":"cvm-dfp-2025","form":"DFP","period":"2025-12-31"}]} for s,i,n in self.C if i==q or (nq and nq in n.casefold())]
            return {"companies":f,"total":len(f),"truncated":False}
        raise AssertionError(name)
def fake(box,comp,metric,date,gloss,year="2025"):
    if metric == "asset_growth": baseline._prev_year_month_end(date)
    if not date.isascii(): return None  # ninguna fila del almacen tiene esa fecha
    h=sum(map(ord,comp.company_id+metric+date+year)); return baseline.ValueResult(str(h%997-400),((comp.source,metric,date+year),))
for m in (old,new): m._evaluate_metric=fake
Box2=type("B",(Box,),{"call":lambda s,n,a:{"result":baseline.tools.calculate_expression(a["expression"])} if n=="calculate" else Box.call(s,n,a)})
v=old.load_vocabulary(Path("config/lexical_v2.toml")); r=random.Random(5)
co=["ACME CORP","ACME CORP (CIK 111)","BETA INC (CIK: 0222)","GAMA S.A.","GAMA S.A. (CNPJ 11.111.111/0001-11)","CNPJ 11111111000111","NADA LLC"]
me=["total assets","current ratio","asset growth","net income","equity","ROA","net margin","cash","operating cash flow","revenue","net worth"]
op=["What was the {m} of {a} {d}?","Which of {a}, {b} and {c} had the highest {m} {d}?","How many of {a}, {b} and {c} had negative {m} {d}?","Among {a}, {b} and {c}, find the highest {m} {d}, and then its {n}.","How much did the {m} of {a} change between the 2024 filing and the 2025 filing {d}?","{d}: {m}, {a}"]
da=["in 2025","at 31 December 2025","at December 31, 2024","for 2022","at 2025-12-31","31/12/2025","from 2024 to 2025","","on 31st December 2025","30.06.2025","as of 31 dec 2024","in 2025 and 2024","2025-13-40","31 February 2025"]
digits=["\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669","\uff10\uff11\uff12\uff13\uff14\uff15\uff16\uff17\uff18\uff19","\u0966\u0967\u0968\u0969\u096a\u096b\u096c\u096d\u096e\u096f","\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079","\u2460\u2461\u2462\u2463\u2464\u2465\u2466\u2467\u2468\u2469"]
odd=list("\u0131\u0130\u017f\u212a\u00df\ufb01\u200b\u00a0\u2028\u0301\u202e\U0001d7d0\U0001f600\u00bd\x00\x1c$%'\"\\{}[]()|*+?^.,;:-/_\u2014\n\t")
n=int(sys.argv[1]); crash={"antes":{}, "ahora":{}}; diff=plain=answered=0; t0=time.time()
def go(m,q):
    try: return m.answer(Box2(),q,v)
    except Exception as e: return type(e).__name__
for k in range(n):
    q=r.choice(op).format(m=r.choice(me),n=r.choice(me),a=r.choice(co),b=r.choice(co),c=r.choice(co),d=r.choice(da)); ascii_=k%2==0
    if not ascii_:
        ch=list(q)
        for _ in range(r.randint(1,4)):
            i=r.randrange(len(ch))
            if r.random()<.6:
                ds=[j for j,x in enumerate(ch) if x and x in "0123456789"]
                if ds: j=r.choice(ds); ch[j]=r.choice(digits)[int(ch[j])]; continue
            ch[i]=r.choice([ch[i]+r.choice(odd),r.choice(odd),"",ch[i]*2])
        q="".join(ch)
    a,b=go(old,q),go(new,q)
    if isinstance(a,str): crash["antes"][a]=crash["antes"].get(a,0)+1
    if isinstance(b,str): crash["ahora"][b]=crash["ahora"].get(b,0)+1
    odd_diff=globals().get("odd_diff",0)+(not ascii_ and isinstance(a,dict) and a!=b)
    if ascii_:
        plain+=1; diff+=a!=b; answered+=isinstance(b,dict) and b["status"]=="answered"
print(f"{n} textos en {time.time()-t0:.0f} s | caidas {crash} | sin caracteres raros: {plain}, contestadas {answered}, distintas {diff} | con caracteres raros y sin caida antes, distintas {odd_diff}")
if crash["ahora"] or diff or odd_diff or not crash["antes"]:
    raise SystemExit("FAIL")
print("ACEPTADO")
```

5. `python -m pytest`: 1.371 pasan. `mutate.py` de `lexical_v2.py` con `--tests tests/test_lexical_v2.py`: 101 aceptados y 0 pendientes. La revisión de la parte 4 de la tarea 26,
   el paso 6: `ACEPTADO`.
6. Un subagente nuevo lee las 101 razones aceptadas contra el código y busca las que tapan un resultado distinto. No sabe nada de las 20. Lo que encuentre va a
   `docs/pendientes.md`: el programa no cambia. Si una razón es falsa, corrige la razón. Solo te detiene una caída o un dato mal leído del almacén.
7. Dos commits. El primero, con `docs/adr/0017-linea-base-y-agente-en-v2.md`, `docs/pendientes.md`, `scripts/mutate.py`, esta tarea y `CLAUDE.md` si lo cambiaste:
   `Close the tuning of the v2 baseline`. El segundo, con los cuatro de `lexical_v2`: `Add the adjusted lexical baseline for v2`. Antes de cada uno, la revisión
   de lo preparado de la tarea 26, con esa lista de archivos: `ACEPTADO`.

## 3. Medir una sola vez
La parte 5 de la tarea 26, completa y como está escrita, de los pasos 1 a 6. En "Resultado" agrega que se usaron los dos ajustes y el arreglo de la caída. Si
el programa se cae con las 60, no lo arregles: dilo arriba del log y sigue con la parte 4.

## 4. Anotar el examen después de crear su carpeta, con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E7 del proyecto ops-agent-bench: el calificador crea la carpeta de salida antes de anotar un examen. Rama linea-base-v2.
Lee AGENTS.md, docs/adr/0010-calificador.md, docs/adr/0014-calidad-de-las-pruebas.md y P34 en docs/pendientes.md. Esas decisiones ya están
aprobadas. Si falta una, no la tomes: termina con estado bloqueado y la pregunta.

REGLAS
- No abras ninguna carpeta exam/, ni en benchmark/v1/, ni en benchmark/v2/, ni en build/. Tampoco logs/, build/lexical_v2/ ni
  %LOCALAPPDATA%\ops-agent-bench. No corras nada con --split exam sobre los datos reales.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/grade.py, tests/test_grade.py y tests/mutants_accepted.toml.
- Lo que este texto no nombra sigue igual. Una prueba que ya existe solo se cambia si contradice este texto.

EL PROBLEMA
Hoy score anota el examen en results/exam_runs.jsonl y después crea la carpeta --out. Si la carpeta no se puede crear, el examen queda anotado y sin
resultados. Para evitarlo, grade.py reconoce muchas formas raras de escribir una ruta en Windows, y siempre queda otra. La solución es el
orden, no reconocer más formas.

QUÉ HACER
1. score, en las dos partes, hace esto en orden: revisa todo y califica; crea la carpeta --out, con sus padres, que no puede existir; con
   exam, anota en results/exam_runs.jsonl; escribe graded.jsonl y summary.json.
2. Si la carpeta no se puede crear, sale con 1 y su mensaje, y no anota nada. Si no se puede anotar, borra la carpeta que creó, sale con 1 y no
   queda ninguna línea nueva. Las carpetas de arriba que haya creado pueden quedar.
3. Se sigue negando, antes de leer nada, si --out es results, results/exam_runs.jsonl o algo dentro de exam_runs.jsonl, comparando las rutas después
   de resolve(). Nada más: quita _normalize_windows_prefix, _strip_win_component, _canonical_path, _local_hostnames, sus expresiones regulares y
   socket.
4. Con cualquier otra forma de escribir la ruta vale una sola regla: o sale con 1 y no hay línea nueva, o sale con 0, están los dos archivos y hay
   una línea nueva si es exam.

PRUEBAS
Primero la prueba que falla y después el código. Las pruebas de formas raras de Windows se cambian por la regla del punto 4: la misma lista, sin los flujos
de NTFS ni los prefijos de red. Agrega: un archivo donde debería ir una carpeta de arriba, una ruta demasiado larga, no poder crear la carpeta, no
poder anotar, y que después de cada error se puede calificar en otra carpeta. Todas pasan en Windows y en Linux: quita el caso
results/exam_runs.jsonl/../dos, que en Linux falla, y no agregues pruebas que se salten en uno de los dos.
Corre todas las pruebas y esta, hasta que diga 0 pending:
  python scripts/mutate.py scripts/grade.py --tests tests/test_grade.py --also benchmark/v1/dev benchmark/v1/inputs benchmark/v1/meta.json
    benchmark/v2/dev benchmark/v2/inputs benchmark/v2/meta.json --jobs 6
En tests/mutants_accepted.toml quita los grupos o ids de grade.py que ya no existan, y agrega los que hagan falta con su razón. No toques los de otros.
Pon en el resumen cualquier parte ambigua, con la lectura que elegiste.
```

Comprueba, y haz **una** ronda de corrección si hace falta:
1. Alcance y bitácora, `pytest` completo y `mutate.py`: `0 pending`.
2. Esta revisión: `ACEPTADO`. Si en Windows falla un caso raro, mira si rompe la regla del punto 4 con una ruta que alguien podría escribir de verdad. Si no, va a
   `docs/pendientes.md`.

```python
# Revision de la etapa E7: un examen nunca queda anotado sin sus dos archivos. El examen se inventa con preguntas de ajuste de v1.
import contextlib, hashlib, io, json, os, shutil, sys
from pathlib import Path
sys.path.insert(0, "scripts")
import grade
work, bad = Path("build/acc_e7").resolve(), []
def need(ok, what):
    if not ok:
        bad.append(what)
        print("MAL ", what)
def run(*args, root):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = grade.main([str(a) for a in args], root=root)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue() + err.getvalue()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
lines = lambda p: len(p.read_text(encoding="utf-8").splitlines()) if p.is_file() else 0
REFUSED = ["results", "results/.", "./results", "results/uno/..", "results/exam_runs.jsonl", "results/exam_runs.jsonl/uno", "results/uno/../exam_runs.jsonl"]
GOOD = ["results/uno", "results/a/b", "results/exam_runs", "results/exam_runs.jsonl2", "fuera", "sub/results"]
ODD = ["results.", "results ", "results...", "results. .", "results./uno", "results /uno", "results /exam_runs.jsonl", "results./exam_runs.jsonl", "results/exam_runs.jsonl.", "results/exam_runs.jsonl ",
       "results/exam_runs.jsonl /x", "results/exam_runs.jsonl./x", "results/con", "results/uno|dos", "results/" + "x" * 300, "archivo/uno", "results/EXAM_R~1.JSO"]
if work.exists():
    raise SystemExit("FAIL  build/acc_e7 ya existe")
work.mkdir(parents=True)
home, cases, passed = Path.cwd(), 0, 0
try:
    for number, out in enumerate(REFUSED + GOOD + ODD):
        for split in ("dev", "exam"):
            for ready in (False, True):
                root = work / f"{number}{split}{int(ready)}"
                (root / "benchmark/v1/inputs").mkdir(parents=True)
                facts = root / "benchmark/v1/inputs/facts.csv"
                facts.write_text("source,company_id,metric,value\n", encoding="utf-8", newline="\n")
                files = {}
                for part in ("dev", "exam"):
                    (root / f"benchmark/v1/{part}").mkdir()
                    answers = root / f"benchmark/v1/{part}/answers.jsonl"
                    rows = [json.loads(line) for line in Path("benchmark/v1/dev/answers.jsonl").read_text(encoding="utf-8").splitlines()]
                    row = next(r for r in rows if r["status"] == "no_answer")
                    answers.write_text(json.dumps({**row, "id": f"v1-{part}-001"}) + "\n", encoding="utf-8", newline="\n")
                    files[f"{part}/answers.jsonl"] = sha(answers)
                (root / "benchmark/v1/meta.json").write_text(json.dumps({"version": "v1", "inputs": {"facts.csv": sha(facts)}, "files": files}), encoding="utf-8")
                reply = json.dumps({"status": "no_answer", "value": None, "company": None, "evidence": []})
                (root / "r.jsonl").write_text(json.dumps({"id": f"v1-{split}-001", "response": reply}) + "\n", encoding="utf-8", newline="\n")
                (root / "archivo").write_text("no es una carpeta", encoding="utf-8")
                log = root / "results/exam_runs.jsonl"
                if ready:
                    log.parent.mkdir()
                    log.write_text("{}\n", encoding="utf-8")
                before = lines(log)
                target = f"{root}{os.sep}{out}"
                code, screen = run("score", "--split", split, "--confirm-exam", "--responses", root / "r.jsonl", "--out", target, "--name", "n", root=root)
                new, both = lines(log) - before, all(os.path.isfile(f"{target}{os.sep}{n}") for n in ("graded.jsonl", "summary.json"))
                what, cases = f"{split}, results {'creada' if ready else 'sin crear'}, --out {out[:40]!r}", cases + 1
                passed += code == 0
                need("Traceback" not in screen and code in (0, 1), f"{what}: sale con {code}")
                need((code == 0 and both and new == (split == "exam")) or (code == 1 and new == 0), f"{what}: sale {code}, lineas nuevas {new}, archivos {both}")
                if out in REFUSED:
                    need(code == 1 and (ready or not (root / "results").exists()), f"{what}: tenia que negarse sin crear nada")
                if out in GOOD:
                    need(code == 0, f"{what}: tenia que funcionar {screen[-160:]}")
                if code == 1 and split == "exam":
                    code, screen = run("score", "--split", split, "--confirm-exam", "--responses", root / "r.jsonl", "--out", root / "results/despues", "--name", "n", root=root)
                    need(code == 0 and lines(log) == before + 1, f"{what}: despues del error ya no se puede calificar {screen[-160:]}")
finally:
    shutil.rmtree(work, ignore_errors=True)
print(f"{cases} casos, {passed} terminaron bien")
text = Path("scripts/grade.py").read_text(encoding="utf-8")
need(not any(w in text for w in ("socket", "UNC", "hostname", "_WIN_")), "grade.py ya no arregla rutas de Windows por su cuenta")
if bad:
    raise SystemExit(f"FAIL  {len(bad)}")
print("ACEPTADO")
```

3. La revisión de la tarea 26, parte 3, paso 2, con `python - 8bfc5dc`: `ACEPTADO`.
4. Quita P34 de `docs/pendientes.md`, en otro commit. No hace falta un subagente que revise.

## 5. Cierre
1. `python scripts/data.py verify`, `pytest` completo, `main` en `8bfc5dc`, `benchmark/v1/` y `benchmark/v2/` con sus huellas, sin `results/exam_runs.jsonl` y
   `git status --short` vacío.
2. Si la copia de GitHub quedó lista: el programa del historial, el de privado, y `git push origin linea-base-v2`. Compara el commit con `git ls-remote origin`.
3. Log `logs/AAAA-MM-DD-HHMM-27-cerrar-la-linea-base.md`, con lo de siempre, la cuota antes y después, y las partes ambiguas con la lectura elegida.
   Arriba, la tabla de la parte 3 y si la copia de GitHub quedó hecha. Si no, qué falta.

   Después, detente.

## Diff de las decisiones y de `mutate.py`
```diff
diff --git a/docs/adr/0017-linea-base-y-agente-en-v2.md b/docs/adr/0017-linea-base-y-agente-en-v2.md
index ba7ef78..e4a3644 100644
--- a/docs/adr/0017-linea-base-y-agente-en-v2.md
+++ b/docs/adr/0017-linea-base-y-agente-en-v2.md
@@ -24,6 +24,10 @@ V8 permitía ajustar `lexical` con las 60. Medirla con las mismas preguntas con
   033, 036, 042, 043, 045, 056, 059 y 060: 7 `usual`, 6 `other_name` y 7 `described`, con los nueve tipos.
   - Se ajusta dos veces como máximo, igual que decía V8. Las 20 se miden **una sola vez, al final**. Después `lexical_v2` no cambia.
   - El agente se ajusta con las mismas 40.
+  - Los dos ajustes se usaron el 2026-12-28. El segundo corrigió casi todo lo que encontró la revisión, pero dejó mal contestadas dos formas claras de
+    pedir un cambio entre presentaciones (P37). No se corrigen: sería un tercer ajuste.
+  - **Arreglar una caída no es un ajuste** si el cambio solo la convierte en "no se puede" y ninguna otra respuesta cambia. Se usó una vez, con los
+    años escritos con cifras de otro alfabeto. Claude lo comprobó con 200.000 preguntas inventadas: 85 caídas antes, 0 después, y el resto igual.
 - **A6. Quien ajusta no ve cómo se escribió el examen.** Trabaja en una carpeta donde no están las 20, ni las instrucciones y la tabla de nombres
   de quien escribió las preguntas, ni los programas que las comprueban. Tiene las 40, las reglas de la casa y lo que sepa de finanzas.
 - **A7. Lo que no se entiende se contesta "no se puede".** Un dato dañado sí detiene la corrida.
@@ -52,5 +56,5 @@ V8 permitía ajustar `lexical` con las 60. Medirla con las mismas preguntas con
 Pendiente. Lo llena la tarea 26, con la huella de los dos archivos de `lexical_v2`.
 
 ## Estado
-aprobada 2026-12-28. SOKA eligió A5 y A9 entre las opciones de la revisión de la tarea 25. El resto lo aprueba al pedir la tarea 26, antes de
+aprobada 2026-12-28, y A5 completada ese mismo día, antes de medir las 20. SOKA eligió A5 y A9 entre las opciones de la revisión de la tarea 25. El resto lo aprueba al pedir la tarea 26, antes de
 ajustar.
diff --git a/docs/pendientes.md b/docs/pendientes.md
index c889184..30c94d1 100644
--- a/docs/pendientes.md
+++ b/docs/pendientes.md
@@ -154,3 +154,16 @@ Errores reales que no detienen una etapa (ADR 0014, N5). Cada uno trae el caso q
 ### P36. Dos `house_rules.md` raros que el agente no trata al pie de la letra
 - **Caso:** si el archivo trae CRLF, el mensaje lleva LF. Si solo trae la marca BOM y un salto de línea, no se toma por vacío.
 - **Por qué no detiene:** `.gitattributes` obliga a LF, el archivo de hoy no tiene CR ni BOM, y `run.json` guarda la huella de sus bytes.
+
+## Línea base ajustada
+
+### P37. Preguntas que `lexical_v2` contesta mal en vez de decir "no se puede"
+Las encontró Claude Code con preguntas inventadas para hacerla fallar, antes de medir las 20 reservadas. Son 24 de esas, no una tasa de error.
+- **Cambio entre presentaciones:** `By what amount was the 2024 total assets of X revised in the 2025 filing?` y pedir las dos cifras en una frase y la
+  diferencia en la siguiente dan la cifra de 2024, no el cambio. Antes del segundo ajuste las contestaba bien. Y si se pide la cifra de la presentación
+  vieja, a veces da la nueva.
+- **Cifras que no son de las trece** y contienen el nombre de una: `other current assets`, `minority equity`, `revenue per employee`, `private equity`.
+- **Fechas que no son un cierre de año:** `2025/06/30`, `early 2025`, `nine months into 2025`.
+- **Comparaciones:** `neither the highest nor the lowest`, `anything but the highest`.
+- **Por qué no detiene:** se usaron los dos ajustes que permite el ADR 0017 (A5), y corregirlas sería el tercero. La medición las cuenta como
+  equivocadas. Si el examen trae preguntas así, favorece al agente: se declara.
diff --git a/scripts/mutate.py b/scripts/mutate.py
index 3843bc4..0195996 100644
--- a/scripts/mutate.py
+++ b/scripts/mutate.py
@@ -26,7 +26,7 @@ from pathlib import Path
 ROOT = Path(__file__).resolve().parents[1]
 ACCEPTED = "tests/mutants_accepted.toml"
 COPIED = ("scripts", "tests", "config", "prompts", "pyproject.toml")
-TIMEOUT_SECONDS = 180
+TIMEOUT_SECONDS = 60  # a change can leave a loop that never ends and keeps taking memory
 
 COMPARE = {
     ast.Eq: "!=", ast.NotEq: "==", ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">",
```

## Diff de `lexical_v2`
```diff
--- a/scripts/lexical_v2.py
+++ b/scripts/lexical_v2.py
@@ -613,6 +613,8 @@
         return None
 
     years = [m.group(0) for m in _YEAR_RE.finditer(rem)]
+    if any(not year.isascii() for year in years):
+        return None
     return full_dates, years
 
 
--- a/tests/test_lexical_v2.py
+++ b/tests/test_lexical_v2.py
@@ -1503,6 +1503,19 @@
         assert res["status"] == "answered"
         assert res["value"] == "0.2500"
 
+    @pytest.mark.parametrize(
+        "period",
+        ["in 20\u0662\u0665", "from 2024 to 20\u0662\u0665", "from 20\u0662\u0664 to 2025"],
+    )
+    def test_a_year_with_digits_of_another_alphabet_is_no_answer(
+        self,
+        synthetic_toolbox: FakeToolbox,
+        synthetic_vocab: lexical_v2.Vocabulary,
+        period: str,
+    ) -> None:
+        q = f"What was the asset growth of ALPHA WIDGETS INC. (CIK 1001) {period}?"
+        assert lexical_v2.answer(synthetic_toolbox, q, synthetic_vocab) == baseline.answer_floor()
+
     def test_tie_in_highest_returns_no_answer(
         self,
         synthetic_vocab: lexical_v2.Vocabulary,
```
