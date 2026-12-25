# Tarea 13: el ciclo del agente, con un modelo simulado

Para Antigravity, por el carril. Preparada por Claude desde el chat el 2026-12-24.

**Quién manda en esta corrida:** esta tarea y la sección "Reglas de este proyecto" de `AGENTS.md`
mandan sobre `CLAUDE.md`. Ya tienes el sí para escribir lo que pide esta tarea. No crees archivos en
`logs/` ni los leas.

**No abras `benchmark/v1/exam/`**, ni para leer ni para probar. Es el examen. Usa `dev/`.

Usa siempre `.venv\Scripts\python.exe`; `python` a secas abre la tienda de Microsoft. Solo biblioteca
estándar, `duckdb` donde se indica y `pytest`. Si falta una decisión, no la tomes: termina con estado
`bloqueado` y la pregunta.

## Decisiones ya aprobadas
`docs/adr/0013-ciclo-del-agente.md` (M1 a M5) y `docs/adr/0011-datos-y-herramientas.md`. Python puro.
**Ningún proveedor real:** no hay llamadas de red ni llaves en esta tarea.

## Archivos
Crea solo `scripts/models.py`, `scripts/agent.py`, `prompts/agent_v1.md` y `tests/test_agent.py`. En
`.gitignore`, agrega la línea `runs/`. Puedes agregar grupos a `tests/mutants_accepted.toml`.

## 1. `scripts/models.py`
- `ToolCall(id, name, arguments)`, `Usage(input_tokens, output_tokens)` y
  `ModelReply(text, tool_calls, usage)`: `dataclass` inmutables.
- `Model`: un `Protocol` con `name` y `step(messages, tools) -> ModelReply`. `messages` son `dict` con
  `role` (`system`, `user`, `assistant` o `tool`), y su contenido no depende de ningún proveedor.
- `ScriptedModel`: devuelve en orden las respuestas que se le dieron; si se acaban, es un error.
- `NoAnswerModel`: contesta siempre el JSON de `no_answer`. En la línea de comandos es
  `--model no-answer`.
- `ModelError(message, retryable)`.

## 2. `prompts/agent_v1.md`
En inglés y corto. Dice: su papel, que use las herramientas y no la memoria, que conteste solo con el
JSON del ADR 0008 (con un ejemplo inventado de cada `status`), que `value` va en unidades completas, que
las proporciones van como decimal, y que si los datos no permiten contestar use `no_answer`. **No**
menciona escalas mal declaradas, bancos, consolidado contra individual, segmentos ni ninguna otra trampa
conocida, y no dice que es un examen.

## 3. `scripts/agent.py`
```
scripts/agent.py run --model no-answer --split dev --store build/store.duckdb --name NAME [--limit N] [--resume]
```
- Lee solo `questions.jsonl`. Con `--split exam` y sin `--confirm-exam` se niega. **No lo corras con el
  examen.**
- Por pregunta: mensajes nuevos, sin memoria de las anteriores. El modelo pide herramientas, se corren
  con `Toolbox` y se le devuelve el resultado, hasta que contesta con texto o llega a 12 pasos.
- Un `ToolError` se le devuelve al modelo como resultado con error. Cualquier otra excepción detiene la
  corrida.
- `ModelError` con `retryable` se reintenta hasta 3 veces con espera creciente; las esperas se pueden
  sustituir en las pruebas. Después, o si no es reintentable, la corrida se detiene.
- Al llegar a 12 pasos, la respuesta es un texto vacío y se registra `max_steps`. No se inventa nada.

### Registro
En `runs/NAME/`, que no puede existir salvo con `--resume`:
- `run.json`: `name`, `model`, `split`, `prompt_file`, `prompt_sha256`, `questions_sha256`,
  `store_sha256`, `code_commit`, `code_dirty`, `max_steps`, `started_utc`, `finished_utc`, `questions`,
  `answered`, `steps`, `tool_calls`, `tool_errors`, `input_tokens`, `output_tokens`.
- `events.jsonl`: una línea por hecho, escrita en el momento: `seq`, `utc`, `question_id`, `step`,
  `kind` (`model_reply`, `tool_call`, `tool_result`, `tool_error`, `retry`, `final`, `max_steps`),
  `content`, `ms` y, en `model_reply`, los tokens.
- `responses.jsonl`: `id` y `response`, una línea por pregunta terminada. Es lo que recibe `grade.py`.

Con `--resume`, comprueba que modelo, prompt, preguntas y almacén sean los mismos, salta las que ya
están en `responses.jsonl` y sigue. Una pregunta cortada a la mitad se repite completa.

## Criterios de éxito
1. `run --model no-answer --split dev` y luego `grade.py score` dan 10 de 40.
2. Una corrida cortada y retomada termina con las mismas `responses.jsonl` que una de seguido.
3. Con `events.jsonl` se puede reconstruir toda la conversación de una pregunta.

## Pruebas
Con `ScriptedModel` y herramientas simuladas: una pregunta con dos herramientas y respuesta; error de
herramienta que el modelo corrige; límite de pasos; reintento que funciona y que se agota; dos
herramientas en un mismo paso; `--resume` con cada diferencia; una respuesta que no es JSON se guarda tal
cual; y que el prompt no contiene las palabras `scale`, `bank`, `segment`, `consolidated` ni `MIL`.

## Calidad de las pruebas
Se mide como dice `docs/adr/0014-calidad-de-las-pruebas.md`. Antes de entregar, corre:

```
python scripts/mutate.py scripts/agent.py --tests tests/test_agent.py
python scripts/mutate.py scripts/models.py --tests tests/test_agent.py
```
Si tus pruebas leen algo fuera de `scripts/`, `tests/`, `config/` y `prompts/`, agrégalo con `--also`
(nunca el examen). Escribe las pruebas que falten hasta que diga `0 pending`. Un cambio que no altera
ningún resultado se agrega a `tests/mutants_accepted.toml`, en un grupo nuevo con su razón. Uno que rompe
una regla de esta tarea no se acepta nunca: se escribe la prueba. No cambies `scripts/mutate.py` ni los
grupos que ya existen. En el resumen, pon la línea de totales de cada corrida.

## Entrega
- Un commit en la rama actual, solo con los archivos de esta tarea.
- Sin push, sin cambiar de rama y sin tocar `main`. `git status --short` queda vacío.
- Todas las pruebas que ya existían siguen pasando.
- En el resumen, di qué no se corrió y cualquier parte ambigua, con la lectura que elegiste.
