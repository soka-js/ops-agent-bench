# ops-agent-bench

**An AI agent that answers questions about company filings, and the exam that shows whether it can be trusted with them.**

The agent reads annual financial statements from Brazil (CVM) and the United States (SEC) and answers questions written in plain English. Before building it, I built the exam: questions, exact answers worked out without AI, and the rule for winning. Then the agent and the best program I could get without AI took it once each.

## Result

![Right answers out of 300: agent 278, tuned rules 238, rules without the glossary 141, first version of the rules 70](docs/img/exam-v2.svg)

<!-- results -->
| 300 exam questions | AI agent | Tuned rules, no AI |
|---|---|---|
| **Right** | **278 (92.7%)** | 238 (79.3%) |
| 95% interval (Wilson) | 89.1% to 95.1% | 74.4% to 83.5% |
| Right on the 230 that have an answer | 219 | 168 |
| Right on the 70 that have none | 59 | 70 |
| Right when the figure is described in everyday words (100) | 92 | 61 |
| Only this one got it right | 60 | 20 |
<!-- /results -->

The agent wins: exact two-sided McNemar test, p = 0.0000086. The rule was p < 0.05, written down and pushed before the first answer.

It runs on an open model, [Qwen4-35B-A3B](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) squeezed to 2 bits, on a gaming PC with an 8 GB graphics card. The exam took seven hours and no API fees.

**Where it loses.** When a question has no answer in the data, the rules always say so. The agent missed 11 of those 70. In ten it kept doubting itself until it ran out of room and handed in nothing. In one it made an answer up. All 22 of its failures are in [the analysis](docs/exam-v2-analysis.md).

Check the headline yourself, with Python and nothing else installed:

```
python scripts/grade.py compare results/examen_v2/agente results/examen_v2/lexical_v2
```

## How it works

```mermaid
flowchart LR
  Q[Question] --> A[Agent]
  A <--> T["Four tools:<br/>find a company, search accounts,<br/>read values, calculate"]
  T <--> D[("Filings,<br/>frozen by SHA-256")]
  A --> R[Answer with its evidence]
  R --> G[Grader]
  E["Exact answers,<br/>worked out twice without AI"] --> G
```

- **The agent** is a short loop of its own, with no framework. It has 12 steps per question. Every thought, tool call, result, token count and time is logged.
- **The tools** only read. The agent cannot see the answers, and the calculator does the arithmetic.
- **The rules** (`lexical_v2`) use the same four tools and no AI. They match the question against a vocabulary tuned for this job.
- **The grader** is strict. A figure must match exactly, or within 0.0001 for a ratio. Extra text around the answer counts as a failure.

## Why the numbers can be trusted

- **The answers came first.** One program in Python and one in SQL worked out every answer separately and had to agree. Questions and answers were then frozen by SHA-256.
- **The plan came before the run.** [What would count as winning](docs/adr/0021-plan-del-examen.md) was on GitHub at 07:46 UTC on 31 December 2026. The agent gave its first reply at 08:06.
- **One attempt.** Nobody read the exam until it was graded, and no system took it twice.
- **Same preparation.** Both systems were tuned on the same 40 practice questions, twice at most, and then frozen. Twenty more were kept aside and used once.
- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in the code and checks that some test fails.

## What it does not show

- It is one model and one run. Even at temperature 0 the agent does not always give the same answer twice.
- Gemini wrote the questions and, in a separate conversation, the rules too. That should favour the rules.
- It covers thirteen figures from annual filings, for two fiscal years and two countries.
- The exam is now public, so it cannot measure a version tuned after seeing it. That needs new questions.

## Run it

Requires Python 3.11 or later.

```
pip install duckdb==2.0.1 pytest
python scripts/data.py download --confirm        # set SEC_CONTACT to your email first: the SEC asks for it
python scripts/store.py --out build/store.duckdb
python -m pytest
```

CVM republishes its files every week. A fresh download will not match the frozen SHA-256, and the script stops instead of using it.

The rules, on the 60 practice questions:

```
python scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/rules.jsonl
python scripts/grade.py score --benchmark v2 --split dev --responses build/rules.jsonl --out build/graded/rules --name rules
```

The agent, with any server on your own machine that speaks the OpenAI chat format:

```
python scripts/agent.py run --benchmark v2 --split dev --store build/store.duckdb --name my-run \
  --model local:MODEL_ID --base-url http://127.0.0.1:PORT/v1 --weights FILE [FILE ...] --server "NAME VERSION"
```

## What is where

| Folder | What it holds |
|---|---|
| `benchmark/` | The exams, `v1` and `v2`, with their answers and hashes |
| `results/` | What each system answered in the exam, and its grades |
| `scripts/` | Data, store, tools, agent, rules and grader |
| `prompts/` | What the agent was told in the exam (`agent_v2.md`, `house_rules.md`, `format_retry.md`), its first version, and the instructions for whoever wrote and checked the questions |
| `docs/adr/` | Every design decision, with the options that were rejected (in Spanish) |
| `docs/tareas/` | The work orders given to the coding agents (in Spanish) |

## How it was built

I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code and Gemini, through Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.

## Data and licences

- **Code:** [MIT](LICENSE).
- **CVM (Brazil):** [annual statements, DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp), under the Open Database License. The figures in `benchmark/` that come from it keep that licence.
- **SEC (United States):** [Financial Statement Data Sets](https://www.sec.gov/dera/data/financial-statement-data-sets).

This is a research project, not investment advice.
