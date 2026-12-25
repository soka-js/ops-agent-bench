# Tarea 19: el banco `v2`, datos y respuestas exactas

Preparada por Claude desde el chat el 2026-12-25. SOKA aprobó el diseño del ADR 0015 ese día.

**Primero la tarea 18.** Si no tiene log en `logs/`, hazla completa ahora, con su log, y sigue con esta. SOKA también la
aprueba. Vas a ver los dos archivos de tarea sin commit: es normal, cada uno entra en el suyo. Si al terminarla `main` no
quedó igual a `agente`, detente aquí.

**Qué aprueba SOKA al pedirte esta tarea:**
1. **El ADR 0015**, con dos precisiones que salieron al escribir el generador de referencia: en los bancos de Brasil la
   trampa parte del activo o de su crecimiento, porque no reportan utilidad ni patrimonio en nuestras cuentas; y "dos
   pasos" también puede partir del crecimiento.
2. **La primera parte del banco:** qué se pregunta y cuál es la respuesta exacta. Sin redactar todavía las preguntas.

**No aprueba:** redactar las preguntas, congelar el banco, unir `banco-v2` a `main`, hacer push, correr un examen, ni elegir
modelo, presupuesto o llave.

Rigen los límites de la tarea 09, con 3 horas contadas desde el inicio de la 18 para empezar una etapa. No empieces la
ronda del paso 3 si `-SoloCuota` muestra menos de 45 % en Gemini. SOKA no está: no esperes revisión entre pasos. Las
listas de archivos se pueden ampliar solo con archivos de `tests/`, y se anota en el log.

**El examen nuevo no se mira.** De `exam/`, en cualquier carpeta de este banco, solo huellas, conteos e ids. Ni tú, ni los
subagentes, ni los logs muestran una línea de su contenido. Tú vas a ajustar después el agente.

## 1. Preparación
1. `main` y `agente` en el mismo commit, sin remoto, `git status` limpio salvo esta tarea. `git switch -c banco-v2 main`.
2. Aplica el diff del final con `git apply` y comprueba los SHA-256:

| Archivo | Antes | Después |
|---|---|---|
| `CLAUDE.md` | `59d83ab01897664c8a9f3c3a8a6a45bd2b0fade96ad5650d62d5fdb6817647fc` | `5433cda44d5b6d1a2e7ced15acffbd27d43ca0030a67df76ac1799618aa17a3a` |
| `docs/adr/0015-banco-v2.md` | nuevo | `e2cc6b176e57baec4eddbd0f8ea71ea726d080eaeeb7ba7ecb2336f29c5632ff` |
| `docs/adr/README.md` | `5cba351cdf3c9e398285653713f0fd296de688c1955f036fe7445f6d743339c8` | `c1ad340ccd536a96dc41b859229c2ad7b8dc28167e75ffe24a493ce9f1aa3070` |

3. `git add` de los tres y esta tarea, y esta revisión por la entrada estándar. Debe decir `4 archivos preparados` y
   `ACEPTADO`. Mensaje: `Design benchmark v2 (ADR 0015)`.

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
CLAUDE.md
docs/adr/0015-banco-v2.md
docs/adr/README.md
docs/tareas/19-banco-v2-datos.md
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

## 2. Tu cálculo en SQL, antes de delegar
Como en `v1`: lo escribes tú, fuera del repo, y anotas su SHA-256 en el log **antes** de correr el carril. No mires después el
código de Antigravity para corregirlo.
1. `restated_sql.py`: el mismo `restated.csv` del texto del paso 3, con DuckDB y desde los ZIP, sin importar otros scripts.
2. `check_v2_sql.py SPECS ANSWERS_DIR`: recibe `specs.jsonl` y, con SQL sobre `companies.csv`, `facts.csv` y tu
   `restated.csv`, calcula de nuevo cada respuesta de los dos bloques: estado, valor, empresa y motivo. La compara con
   `answers.jsonl`. Solo imprime conteos por tipo y los ids que no coinciden.

## 3. La ronda con Antigravity
Conversación nueva, `-AlAcabarse esperar`, `-MaxHorasEspera 1`, sin `-Escalar`. Texto literal:

```text
Etapa E1 del proyecto ops-agent-bench: los datos y las respuestas exactas del banco v2. Rama banco-v2.
Lee AGENTS.md, docs/adr/0015-banco-v2.md (V1, V2, V3 y V7), docs/adr/0008-especificacion-del-banco.md (F1) y
docs/adr/0014-calidad-de-las-pruebas.md. Esas decisiones ya están aprobadas. Si falta una, no la tomes: termina
con estado bloqueado y la pregunta.

REGLAS
- No abras benchmark/v1/exam/, logs/ ni %LOCALAPPDATA%\ops-agent-bench. No leas ni imprimas lo que tu programa
  escriba en exam/: es el examen nuevo. Para mirar, usa solo dev/.
- Sin push, sin tocar main, un solo commit y git status vacío al final.
- Usa .venv\Scripts\python.exe. Solo biblioteca estándar y pytest.
- Archivos permitidos: scripts/restated.py, scripts/build_specs_v2.py, tests/test_restated.py,
  tests/test_build_specs_v2.py y tests/mutants_accepted.toml. No cambies los scripts que ya existen; puedes
  importar funciones de data.py, calc.py y build_benchmark.py.

1. scripts/restated.py --out DIR
Escribe DIR/restated.csv desde los ZIP congelados cvm-dfp-2024 y cvm-dfp-2025 (comprueba su SHA-256 contra
data/manifest.json). Encabezado: company_id,metric,filed_2024,filed_2025. UTF-8, LF, filas ordenadas como texto.
- Empresas: las de cvm en benchmark/v1/inputs/companies.csv con closing_date 2025-12-31, sin las que estén en
  repeated_keys de cvm-dfp-2024 con la fecha 2024-12-31.
- Métricas: total_assets, current_assets, current_liabilities, equity, net_income y revenue, con el archivo, el
  código y el nombre exactos de la tabla F1 del ADR 0008, solo consolidado.
- filed_2024: del informe de 2024 (DT_REFER 2024-12-31), ORDEM_EXERC ÚLTIMO. filed_2025: del informe de 2025
  (DT_REFER 2025-12-31), ORDEM_EXERC PENÚLTIMO. En los dos, DT_FIM_EXERC es 2024-12-31 y, en la DRE, el período es de
  12 meses.
- Montos exactos en unidades (MIL se multiplica por 1.000), sin ceros de relleno, igual que en calc.py. Una fila por
  empresa y métrica que esté en los dos informes. Un valor repetido, una escala desconocida o un número inválido
  detiene el programa.

2. scripts/build_specs_v2.py --calc benchmark/v1/inputs --restated FILE --out DIR
Escribe DIR/exam y DIR/dev, cada una con specs.jsonl y answers.jsonl. Todavía no hay texto de preguntas. Si DIR
existe, se detiene. En pantalla, solo conteos: nunca una línea del contenido.
seed es build_benchmark.load_seed(data/manifest.json). H(x) es el SHA-256 en hexadecimal de x en UTF-8.

Bloque R: las 240 de v1. Se regeneran en memoria con build_benchmark.generate_drafts y assign_ids; no se lee
benchmark/v1/exam ni benchmark/v1/dev. Conservan tipo, fuente, métrica, fecha, empresas y su orden, estado, valor,
empresa y motivo. n es DraftItem.index y v1_id es su id en v1.

Bloque D: 20 de examen y 4 de ajuste por tipo.
- E: las empresas de filter_eligible con closing_date 2025-12-31.
- orden(fuente, uso): E de esa fuente, ordenada por H(f"{seed}:v2:{uso}:{fuente}:{company_id}").
- "Tiene m" quiere decir que el dato m existe y no es cero.
- Ninguna empresa se repite dentro de D, contando examen y ajuste.
- Ventaja suficiente: entre el primero y el segundo hay al menos 1 % del valor absoluto del primero, en montos, o
  0,001, en razones. Las métricas de monto y de razón son las de build_benchmark.
- "Grupos seguidos de k": las candidatas sin usar, en su orden, cortadas de k en k. Lo que sobra no se usa. Los grupos
  descartados siguen disponibles para la pregunta siguiente.
- Se generan en este orden: trap, restated, two_step, count, cross. En cada tipo, primero sec y después cvm; en cada
  fuente, primero exam y después dev; i cuenta desde 0 dentro de cada tipo, fuente y split.
- La lista de empresas de cada pregunta va ordenada por H(f"{seed}:v2:list:{type}:{split}:{source}:{i}:{company_id}").
- Si no alcanza para una pregunta, el programa se detiene.

  trap (sec 10+2, cvm 10+2). Primera métrica: en sec, [total_assets, net_income, operating_cash_flow][i % 3]; en cvm,
    [total_assets, total_assets, asset_growth][i % 3]. Se recorren las empresas T de orden(fuente, "trap_top") con
    missing_current_ratio 1 que tengan la primera métrica. Para cada T se miran los grupos seguidos de 4 de
    orden(fuente, "trap_peer"), entre las que tienen missing_current_ratio 0, la primera métrica y current_ratio. Sirve
    el primer grupo en el que T es la mayor de las cinco con ventaja suficiente. Se pregunta por current_ratio.
    status no_answer, reason missing_last_step.
  restated (source cvm, 20+4). metric es [total_assets, current_assets, current_liabilities, equity, net_income,
    revenue][i % 6]. Es la primera empresa de orden("cvm", "restated") con ese dato en restated.csv, filed_2024 distinto
    de cero y |filed_2025 - filed_2024| > 0,001 * |filed_2024|. value es filed_2025 - filed_2024, exacto y con su signo.
    date es 2024-12-31.
  two_step (sec 10+2, cvm 10+2). Parejas (primera, segunda):
    0 total_assets, current_ratio | 1 net_income, current_ratio | 2 operating_cash_flow, current_ratio
    3 equity, current_ratio | 4 total_assets, return_on_assets | 5 net_income, equity_ratio
    6 operating_cash_flow, return_on_assets | 7 asset_growth, current_ratio | 8 total_assets, equity_ratio
    9 net_income, asset_growth
    En exam se usa la pareja i; en dev, la pareja i * 5. El primer grupo seguido de 5 de orden(fuente, "two_step"), entre
    las que tienen los dos datos, con ventaja suficiente en la primera. value es la segunda métrica de la mayor, con el
    texto que trae facts.csv.
  count (sec 10+2, cvm 10+2). metric es [net_income, operating_cash_flow, asset_growth][i % 3]. La respuesta es
    t = 1 + (i + d) % 4, con d = 0 en sec y d = 2 en cvm. Candidatas: orden(fuente, "count") con ese dato y, en
    asset_growth, con valor absoluto de 0,001 o más. Son las t primeras con valor negativo y las 5 - t primeras con valor
    positivo. condition es "negative" y value es t como texto.
  cross (source both, 20+4). metric es [current_ratio, asset_growth][(i // 2) % 2]. Tiene que ganar una de sec si i es
    par y una de cvm si es impar. El grupo j junta el grupo seguido j de 2 de orden("sec", "cross") y el de
    orden("cvm", "cross"), entre las que tienen el dato. Sirve el primero con el ganador pedido y ventaja suficiente.
    company es el id de la mayor.
  En todas menos restated, date es 2025-12-31.

Ids: en cada split se juntan R y D, se ordenan por H(f"{seed}:v2:id:{split}:{block}:{type}:{source}:{n}"), con n = i en D,
y se numeran v2-exam-001 a 300 y v2-dev-001 a 060.

Formato: json.dumps(..., ensure_ascii=False), una por línea, LF, con estas claves y en este orden. Los dos ejemplos son
la primera línea de dev:
{"id": "v2-dev-001", "block": "D", "type": "cross", "source": "both", "metric": "asset_growth", "first_metric": null, "condition": null, "date": "2025-12-31", "companies": [{"source": "cvm", "company_id": "43.948.405/0001-69", "name": "LUPO S.A."}, {"source": "cvm", "company_id": "89.850.341/0001-60", "name": "GRENDENE S.A."}, {"source": "sec", "company_id": "1513363", "name": "FIDUS INVESTMENT CORP"}, {"source": "sec", "company_id": "1959604", "name": "JEFFERIES CREDIT PARTNERS BDC INC."}]}
{"id": "v2-dev-001", "status": "answered", "value": null, "company": "1959604", "block": "D", "source": "both", "type": "cross", "reason": null, "metric": "asset_growth", "date": "2025-12-31", "company_ids": ["43.948.405/0001-69", "89.850.341/0001-60", "1513363", "1959604"], "v1_id": null}
first_metric solo existe en trap y two_step. condition solo existe en count.

PRUEBAS
Con datos inventados y pequeños: cada regla de cada tipo, ventaja insuficiente, un grupo descartado que se reutiliza,
empates, falta de candidatas, orden de la lista, ids, y que la pantalla no muestre contenido. Primero la prueba que
falla y después el código. Corre todas las pruebas y estas dos, hasta que digan 0 pending:
  python scripts/mutate.py scripts/restated.py --tests tests/test_restated.py
  python scripts/mutate.py scripts/build_specs_v2.py --tests tests/test_build_specs_v2.py
Si tus pruebas leen algo fuera de scripts/, tests/ y config/, agrégalo con --also, nunca el examen. En
tests/mutants_accepted.toml solo puedes agregar grupos, con su razón. Al final corre los dos programas con los datos
reales en build/restated_py y build/specs_v2_py, y pon en el resumen los conteos y cualquier parte ambigua, con la
lectura que elegiste.
```

## 4. Comprobar
1. Alcance, bitácora (no abrió `benchmark/v1/exam/`, `logs/` ni mostró contenido de `exam/`), `pytest` completo y las dos
   corridas de `mutate.py`: `0 pending`.
2. Corre tú los dos programas en carpetas nuevas de `build/`, dos veces. Las dos corridas dan los mismos bytes.
3. `restated.csv` de Python y el de tu SQL: idénticos.
4. `check_v2_sql.py`: 0 diferencias en las 360.
5. Las huellas de la versión de referencia que Claude escribió aparte, con
   `python - build/<specs> build/<restated>/restated.csv` y esto por la entrada estándar:

```python
# Huellas de lo que debe salir. No muestra contenido.
import hashlib, sys
from pathlib import Path
want = dict(reversed(line.split()) for line in """
668811d87d25057c44219d125619737cb9de34db5a439b9722c2ec8160ffa896 dev/answers.jsonl
8c6bc21bf2751cc69afc4059c86c676ccf220188c48b9eb14937439eaffe9487 dev/specs.jsonl
0df88279e346c9a9630a73a7724cadd68e522fdee33972c6f1309c7604ef840d exam/answers.jsonl
325423a1f428287788fd74eee8d0a78718fc99541d73dc163719b877f42ae631 exam/specs.jsonl
dae96c6254c5b493f7038fa85bf93e3fc60f657011ebaf7fdc21e0d113b6d680 restated.csv
""".strip().splitlines())
specs, restated = Path(sys.argv[1]), Path(sys.argv[2])
bad = 0
for name, expected in want.items():
    path = restated if name == "restated.csv" else specs / name
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    bad += got != expected
    print("ok  " if got == expected else "DISTINTO", name, got)
print("ACEPTADO" if not bad else f"FAIL  {bad}")
raise SystemExit(bool(bad))
```

   Si alguna es distinta, no le pidas a Antigravity que la iguale. Mira en `dev/` cuál de las dos cumple el texto del paso 3.
   Si es un error de Antigravity, pídele la corrección. Si es de la referencia o el texto se puede leer de dos formas, anótalo
   y deja la etapa **por decidir**.
6. Un subagente que no escribió el código lo revisa contra el texto del paso 3 y lo clasifica con N5.
7. Si algo falla, **una** ronda de corrección. Las pruebas que falten las puedes escribir tú.
8. Trae tus dos programas a `scripts/`, sin cambios desde el SHA-256 anotado. Si tuviste que corregirlos, dilo. Commit aparte.

La etapa se aprueba con todo eso en verde y nada que detenga.

## 5. Cierre
1. `python scripts/data.py verify`. `main` igual que al empezar, sin remoto, `benchmark/v1/` intacto y sin
   `results/exam_runs.jsonl`. No crees `benchmark/v2/`: se congela cuando estén las preguntas.
2. Deja la última salida en `build/specs_v2` y `build/restated_v2`, para la etapa siguiente.
3. Log `logs/AAAA-MM-DD-HHMM-19-banco-v2-datos.md`, con conteos, huellas, cuota antes y después y las partes ambiguas.
   Después, detente.

## Diff
```diff
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -117,5 +117,7 @@
   pasó de 99 % a 92,4 %.
 
 ## Siguiente paso
-Falta que SOKA decida si se hace un banco `v2` con preguntas redactadas de otra forma y, después, el
-proveedor, el modelo, el presupuesto y dónde vive la llave. El examen no se corre antes de eso.
+Banco `v2` ([ADR 0015](docs/adr/0015-banco-v2.md)), en la rama `banco-v2` y por partes: datos y respuestas
+exactas (tarea 19), redacción de las preguntas, lectura de SOKA, y congelar. Después, SOKA decide el proveedor,
+el modelo, el presupuesto y dónde vive la llave. Ningún examen se corre antes de eso. Nadie que ajuste el agente
+o la línea base lee el examen de `v1` ni el de `v2`.
--- /dev/null
+++ b/docs/adr/0015-banco-v2.md
@@ -0,0 +1,65 @@
+# ADR 0015 (D15)
+
+## Contexto
+En `v1` las preguntas salen de plantillas. La línea base sin IA acierta 40 de 40 en ajuste y 0 de las 30 que
+tienen respuesta cuando cambia la redacción ([ADR 0012](0012-linea-base.md)). Con ese banco un agente solo
+puede empatar. SOKA eligió el 2026-12-25 un banco nuevo con otra redacción y con preguntas más difíciles.
+Nadie ha corrido el examen de `v1`.
+
+Medido el 2026-12-25 en los datos congelados, sobre empresas con cierre el 2025-12-31 y activo de 1.000.000 o más:
+- 3.912 empresas de la SEC y 423 de la CVM. Ningún nombre se repite.
+- 62 empresas de la CVM cambiaron en su informe de 2025 alguna cifra de 2024, en más de 0,1 %.
+- 1.079 de la SEC y 14 de la CVM no reportan lo necesario para la razón corriente.
+- Un generador de prueba sacó 120 preguntas difíciles, 24 por tipo, sin repetir empresas ni empates. Usa 252 de
+  las 417 empresas disponibles de la CVM.
+
+## Decisión
+- **V1. Dos bloques.** `R`, redacción: los mismos datos y respuestas de `v1`, con otras palabras; 200 de examen y
+  40 de ajuste. `D`, difíciles: 100 de examen y 20 de ajuste. `v1` queda intacto, como control.
+- **V2. Cinco tipos difíciles,** 20 de examen y 4 de ajuste de cada uno:
+  1. **Dos pasos:** hallar la empresa con más activo, patrimonio, caja operativa, utilidad o crecimiento entre
+     cinco, y calcular otra cosa de esa empresa.
+  2. **Contar:** cuántas de cinco cumplen una condición, como tener pérdidas. La respuesta va de 1 a 4, repartida
+     por igual.
+  3. **Brasil y EE. UU.:** comparar dos empresas de cada país, solo con razones que se calculan igual en los dos:
+     razón corriente y crecimiento del activo.
+  4. **Cifra corregida,** solo CVM: cuánto cambió una cifra de 2024 entre el informe de 2024 y el de 2025.
+  5. **Trampa:** dos pasos cuyo último dato no existe. La respuesta correcta es "no se puede". En la CVM solo sirven
+     14 bancos, que no reportan utilidad ni patrimonio en nuestras cuentas: ahí el primer paso es el activo o su
+     crecimiento.
+- **V3. Identificadores.** `R` conserva el CNPJ o CIK, para que lo único que cambie sea la redacción. `D` nombra a las
+  empresas solo por su nombre. Todo en inglés.
+- **V4. Quién escribe.** Gemini, en una conversación nueva y sin ver el repo. Recibe el dato que se pide, nunca la
+  respuesta, y un estilo distinto por pregunta. No puede usar las frases de las plantillas.
+- **V5. Quién comprueba.** Un programa revisa que estén las empresas y las fechas, y que no haya frases de plantilla.
+  Otro modelo, de otra familia, lee solo la pregunta y dice qué pide; tiene que coincidir con el original. Si no, se
+  reescribe hasta tres veces. Las que queden las decide SOKA. **Ninguna se bota:** eso dejaría solo las que una IA
+  entiende. Se publica cuántas se reescribieron.
+- **V6. SOKA lee las 60 de ajuste** antes de congelar. Nadie que ajuste el agente o la línea base lee el examen.
+- **V7. Respuestas exactas.** Como en `v1`: dos cálculos independientes, uno en Python y otro en SQL. Si difieren, se
+  detiene. La selección es fija: sale del SHA-256 de la semilla, sin azar.
+- **V8. Comparación justa.** `lexical` se puede ajustar con las 60 de ajuste, dos veces como máximo, igual que en `v1`.
+  Se publica antes y después de ajustarla.
+- **V9. Qué se afirma.** Antes del examen se fija una sola comparación principal: un modelo contra `lexical` ajustada,
+  sobre las 300 de `v2`, con McNemar y p < 0,05. Lo demás, por bloque o por tipo, es descriptivo.
+
+## Alternativa
+- **V1.** Una sola mezcla, sin separar qué falla por la redacción y qué por la dificultad.
+- **V2.** Solo tres tipos, con más preguntas de cada uno.
+- **V3.** Preguntas en portugués para las empresas de Brasil. Queda para después: cambiaría dos cosas a la vez.
+- **V4.** Que las escriba SOKA a mano: 360 preguntas.
+- **V5.** Botar las dudosas.
+- **V8.** No tocar `lexical`. Sería competir contra un rival preparado para otro examen.
+
+## Consecuencias
+- Margen de error al 95 %, en el peor caso: ±5,7 puntos en las 300, ±6,9 en `R` y ±9,8 en `D`. Por tipo difícil, con
+  20 preguntas, no se afirma nada.
+- Decir siempre "no se puede" acierta 25 % de `R` y 20 % de `D`.
+- Quien escribe es una IA y quien contesta también. Puede favorecer al agente, sobre todo si es de la misma familia.
+  Se declara, y V5 evita la parte más grave.
+- Hay que ampliar los dos cálculos, el generador y el calificador. El calificador tiene que seguir dando lo mismo en
+  `v1`.
+- El costo de correr al agente no se ha medido. Se mide con las 60 de ajuste antes de gastar en el examen.
+
+## Estado
+aprobada 2026-12-25
--- a/docs/adr/README.md
+++ b/docs/adr/README.md
@@ -19,3 +19,4 @@
 | [D12](0012-linea-base.md) | Línea base sin IA: piso y búsqueda por palabras | aprobada 2026-12-24 |
 | [D13](0013-ciclo-del-agente.md) | Ciclo del agente: propio, sin proveedor, con registro completo | aprobada 2026-12-24 |
 | [D14](0014-calidad-de-las-pruebas.md) | Calidad de las pruebas: lista completa de cambios mecánicos en vez de ensayos de 12 | aprobada 2026-12-24 |
+| [D15](0015-banco-v2.md) | Banco `v2`: otra redacción y cinco tipos difíciles, con `v1` de control | aprobada 2026-12-25 |
```

FIN DE LA TAREA
