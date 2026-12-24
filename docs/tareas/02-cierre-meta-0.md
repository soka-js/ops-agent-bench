# Tarea 02: cerrar la Meta 0

Preparada por Claude desde el chat. SOKA aprobó su contenido el 2026-12-23 a las 19:06.
La hace Claude Code directamente; es pequeña y no se delega a Antigravity.

## Qué está aprobado
1. Cerrar la Meta 0 y marcar su casilla.
2. Agregar los porqués (Contexto y Consecuencias) a los ADR 0001 a 0005.
3. Corregir el comentario viejo de la SEC en `config/sources.toml`.
4. `git init` y el primer commit, solo en este PC, con un `.gitattributes` que fija LF.

No está aprobado: agregar un remoto, hacer push, crear un repo en GitHub, tocar `data/`, ni
cambiar algo de esta tarea para que un paso pase. Si un paso no da lo esperado, **detente**,
anótalo en el log y no lo arregles.

Usa el Python del repo: `.\.venv\Scripts\python.exe`.

## Paso 0. Revisar el punto de partida
- El SHA-256 de cada archivo es el de la columna "antes" (paso 1).
- No existen `.git`, `.gitattributes` ni `data/tmp/`.

## Paso 1. Aplicar los cambios
Aplica el diff del final de este archivo. Después, el SHA-256 debe ser el de la columna
"después" (finales de línea LF, UTF-8 sin BOM):

| Archivo | Antes | Después |
|---|---|---|
| `config/sources.toml` | `2137a9e8c6ecfc6f1d5cd7515a72053afecce1ec0d721c28bdc2cbf64781fbe2` | `8ca63694199af9016b0ccfc1390db2bd3c6b49de9ee276e81acb9099c44df2f4` |
| `docs/adr/0001-congelar-datos-por-sha256.md` | `7b0a2ce6c4e1b8357100d75cd384ab82256697f5106c17f863e5e4d90e92e7a1` | `e5197a15a53e98e2aaf9a8175f27d40c77cad4c041c142add1efaaf3389d8f1d` |
| `docs/adr/0002-fuentes-en-sources-toml.md` | `10264f8df50556177fb75016263dffcc472e63b993007bcafb13e37de1f65fc4` | `9d7a4554ca32665541ee5467fb3349c1dcbe6a83738a3d19c393169eb0d0f392` |
| `docs/adr/0003-alcance-inicial.md` | `04d3e7d90da9da89a55b291b39a437c72be943b50caef02ea87d9b3fa09a1394` | `d99b15f3997a4951cc678ff41e086037856528d4db10973cd94835f5bffa789d` |
| `docs/adr/0004-excluir-empresas-con-filas-repetidas.md` | `55da6c28a8cf535ff397d979722b1c266a2195ab90cfab9e29f3cb3dfdb4f559` | `4758a11751e3632fc054df853a7fee5c4d4d6f92149fad07de767e8c2f6701ec` |
| `docs/adr/0005-codigo-y-readme-en-ingles.md` | `e7a9a46ee5ded5c2ce85118a215ee231430860c5b6a8e9eddffd113066896cea` | `a478f61ff9b0795225a3894827473c5456cf8fd0d574f07b53ef45e4f84bf460` |
| `CLAUDE.md` | `b6ea318eddd491840a37b8fc281c38f99e34814c7a620dd76c745b4bc4909f1d` | `d13b2a3cc1d32b53573a3629e423cf5047e3d7ee1936d8267ab9b74499d56c8d` |
| `.gitattributes` | no existe | `74f066599d3fe2817756c3e532a869d370d4294c5c0a188487da2855f9b2378e` |

## Paso 2. Probar
```
python -m pytest                 # 20 passed
python scripts/data.py verify    # OK con las tres entradas del manifiesto
```

## Paso 3. Preparar el commit
```
git init -b main
git add -A
git status --short
```
Luego corre esta revisión desde la raíz del repo, por la entrada estándar y sin crear un
archivo. Comprueba que se preparan solo los 18 archivos esperados, sin CRLF, correos
privados ni llaves:

```python
import os, re, subprocess
git = lambda *a: subprocess.run(["git", *a], capture_output=True, check=True).stdout
want = set("""
.gitattributes .gitignore CLAUDE.md README.md pyproject.toml
config/sources.toml data/manifest.json scripts/data.py tests/test_data.py
docs/adr/0001-congelar-datos-por-sha256.md docs/adr/0002-fuentes-en-sources-toml.md
docs/adr/0003-alcance-inicial.md docs/adr/0004-excluir-empresas-con-filas-repetidas.md
docs/adr/0005-codigo-y-readme-en-ingles.md docs/adr/0006-lineas-malformadas-sec.md
docs/adr/README.md docs/tareas/01-lector-comillas-sec.md docs/tareas/02-cierre-meta-0.md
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

Debe terminar en `ACEPTADO`.

## Paso 4. Revisar la identidad de git
El correo del autor será público el día que se suba el repo. Revisa `git config user.name` y
`git config user.email`:
- Si el correo termina en `@users.noreply.github.com` y hay nombre, sigue al paso 5.
- Si no, **detente antes del commit** y pregúntale a SOKA. No cambies su configuración ni
  escribas su correo en el log; di solo que no es `noreply` o que falta. Cuando SOKA la
  configure y diga "termina la tarea 02", repite la revisión del paso 3 y sigue al paso 5.

## Paso 5. Commit
Mensaje:

```
Add verified download of CVM and SEC financial statements

Download, check and freeze the raw datasets by SHA-256 (CVM DFP 2024 and 2025,
SEC Financial Statement Data Sets 2026q1). Architecture decisions are in docs/adr.
```

Después comprueba y anota en el log:
```
git status --short      # vacío
git remote -v           # vacío
git log --stat --format="%h %s"
git ls-files --eol      # todo i/lf w/lf
```
El SHA-256 de los archivos del paso 1 debe seguir siendo el de la columna "después".

## Paso 6. Log
Crea `logs/AAAA-MM-DD-HHMM-02-cierre-meta-0.md` con la salida literal de cada paso y
detente. Si te detuviste en el paso 4, crea el log igual; lo que falte va en otro log.

## Diff
```diff
--- a/config/sources.toml
+++ b/config/sources.toml
@@ -57,8 +57,7 @@
 # Page:   https://www.sec.gov/dera/data/financial-statement-data-sets
 # Schema: https://www.sec.gov/files/financial-statement-data-sets.pdf
 # Access: https://www.sec.gov/os/accessing-edgar-data (User-Agent with contact, max 10 req/s)
-# NOT YET MEASURED on a real ZIP: keys and columns come from the PDF; the member
-# names sub/num/tag/pre.txt are assumed and get confirmed on the first download.
+# Keys and columns come from the PDF; checked against the 2026q1 ZIP on 2026-12-23.
 [sources.sec]
 encoding = "utf-8"
 delimiter = "\t"
--- a/docs/adr/0001-congelar-datos-por-sha256.md
+++ b/docs/adr/0001-congelar-datos-por-sha256.md
@@ -1,10 +1,19 @@
 # ADR 0001 (D1)
 
+## Contexto
+La CVM actualiza sus archivos cada semana con los documentos que las empresas vuelven a
+presentar. Sin congelarlos, cambiarían las respuestas pre-registradas del banco de pruebas.
+
 ## Decisión
 Congelar los datos por SHA-256 en `data/manifest.json`; los ZIP no van a git
 
 ## Alternativa
 Usar siempre la última versión
 
+## Consecuencias
+- Si la fuente cambia después de congelada, `data.py` se detiene; no reemplaza el archivo.
+- Quien clone el repo más adelante puede no conseguir el mismo ZIP en la fuente. Para que
+  otros reproduzcan los resultados hay que publicar los ZIP en la Meta 5.
+
 ## Estado
 aprobada 2026-12-23
--- a/docs/adr/0002-fuentes-en-sources-toml.md
+++ b/docs/adr/0002-fuentes-en-sources-toml.md
@@ -1,10 +1,18 @@
 # ADR 0002 (D2)
 
+## Contexto
+El motor debe ser general: agregar una fuente o un país no debería obligar a reescribirlo.
+
 ## Decisión
 Lo específico de cada fuente va en `config/sources.toml`
 
 ## Alternativa
 Un módulo por país
 
+## Consecuencias
+- Una fuente nueva con un formato conocido es un bloque más de configuración.
+- Un formato nuevo sí puede requerir código, como pasó con las comillas de la SEC
+  ([ADR 0006](0006-lineas-malformadas-sec.md)).
+
 ## Estado
 aprobada 2026-12-23
--- a/docs/adr/0003-alcance-inicial.md
+++ b/docs/adr/0003-alcance-inicial.md
@@ -1,10 +1,19 @@
 # ADR 0003 (D3)
 
+## Contexto
+Ambas fuentes cubren el año fiscal 2025 y el tamaño permite revisarlo todo. Medido en
+2026q1: 4.181 de los 4.262 informes 10-K son del año fiscal 2025.
+
 ## Decisión
 Alcance inicial: CVM 2024 y 2025 + SEC 2026q1
 
 ## Alternativa
 Más años y trimestres
 
+## Consecuencias
+- Los resultados no dicen nada de otros años.
+- 2026q1 solo trae informes presentados entre enero y marzo de 2026.
+- Ampliar el alcance requiere otro ADR.
+
 ## Estado
 aprobada 2026-12-23
--- a/docs/adr/0004-excluir-empresas-con-filas-repetidas.md
+++ b/docs/adr/0004-excluir-empresas-con-filas-repetidas.md
@@ -1,10 +1,20 @@
 # ADR 0004 (D4)
 
+## Contexto
+Algunos informes repiten la misma cuenta. Sumarla la contaría doble, y a veces las
+repeticiones traen datos distintos: 43 claves en la CVM y 16 en la SEC. Elegir una sería
+adivinar.
+
 ## Decisión
 Excluir del banco de pruebas a las empresas con filas repetidas
 
 ## Alternativa
 Quitar las repeticiones
 
+## Consecuencias
+- Salen 5 de 709 informes de la CVM en 2024, 5 de 675 en 2025 y 1 de 6.169 en la SEC.
+- La lista se lee de `data/manifest.json`; no se escribe a mano.
+- Los datos crudos no se tocan.
+
 ## Estado
 aprobada 2026-12-23
--- a/docs/adr/0005-codigo-y-readme-en-ingles.md
+++ b/docs/adr/0005-codigo-y-readme-en-ingles.md
@@ -1,10 +1,17 @@
 # ADR 0005 (D5)
 
+## Contexto
+El repo debe poder leerlo alguien que no habla español.
+
 ## Decisión
 Código y README en inglés
 
 ## Alternativa
 Todo en español
 
+## Consecuencias
+- `CLAUDE.md`, `DIARIO.md`, los ADR y las tareas siguen en español.
+- El README resume los ADR en inglés en la Meta 5.
+
 ## Estado
 aprobada 2026-12-23
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -64,7 +64,9 @@
 
 ## Medido en los datos de la SEC (2026-12-23)
 Sobre el ZIP de 2026q1 con SHA-256 `d18c01c6…`:
-- 6.169 informes, 4.262 de ellos 10-K.
+- 6.169 informes, 4.262 de ellos 10-K; 4.181 de esos 10-K son del año fiscal 2025.
+- `Assets` = `LiabilitiesAndStockholdersEquity` en 4.117 de los 4.118 10-K que traen ambas
+  etiquetas en USD a la fecha del informe. En el otro difieren en USD 1.000.
 - Los archivos usan comillas alrededor de los textos que traen un tabulador o comillas
   (ADR 0006).
 - 1 informe tiene 17 claves repetidas en `num.txt`, 16 con `value` distinto:
@@ -76,8 +78,8 @@
 - No se sabe por qué `0001918712-26-000018` repite claves.
 
 ## Metas (publicación: 24 de enero de 2027)
-- [ ] **0. Repo + descarga y verificación de CVM y SEC.** Se cierra cuando
-      `download --confirm` y `verify` pasen con ambas fuentes.
+- [x] **0. Repo + descarga y verificación de CVM y SEC.** Se cierra cuando
+      `download --confirm` y `verify` pasen con ambas fuentes. Cerrada el 2026-12-23.
 - [ ] 1. Banco de pruebas pre-registrado (preguntas, respuestas exactas, criterio de acierto).
 - [ ] 2. Línea base sin IA.
 - [ ] 3. Agente con registro de cada ejecución.
@@ -85,11 +87,11 @@
 - [ ] 5. Publicación (README, resultados, demo).
 
 ## Estado (2026-12-23)
+- Meta 0 cerrada: Claude revisó el paquete desde el chat y SOKA lo confirmó.
 - CVM 2024 y 2025 y SEC 2026q1: descargados, congelados y con `verify` en OK.
 - Pruebas en Windows (Python 3.14.7): 20 de 20 en verde.
 
 ## Siguiente paso
-1. Claude revisa el paquete desde el chat y SOKA confirma. Solo entonces se marca la
-   casilla de la Meta 0.
-2. SOKA da los porqués de los ADR.
-3. `git init` y primer commit, con el sí de SOKA.
+Meta 1. Claude trae desde el chat las opciones del ADR del banco de pruebas (tipos de
+pregunta, cálculo de la respuesta exacta y criterio de acierto). No se implementa ni se
+delega nada hasta que SOKA apruebe ese ADR.
--- /dev/null
+++ b/.gitattributes
@@ -0,0 +1,2 @@
+* text=auto eol=lf
+*.zip binary
```
