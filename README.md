# ops-agent-bench

[![tests](https://github.com/soka-js/ops-agent-bench/actions/workflows/tests.yml/badge.svg)](https://github.com/soka-js/ops-agent-bench/actions/workflows/tests.yml)

**An AI agent that answers questions about company filings, and the exam that shows whether it can be trusted with them.**

The agent reads annual financial statements from Brazil (CVM) and the United States (SEC) and answers questions written in plain English. I built the exam too: questions and exact answers worked out without AI, frozen before the agent was tuned for it, and a rule for winning, fixed before the run. Then the agent and a tuned program with no AI took it once each.

**[Replay all 300 questions](https://soka-js.github.io/ops-agent-bench/demo/)** and see every step the agent took, mistakes included.

<!-- examples -->
| Some of the questions | Right answer | Agent | Rules |
|---|---|---|---|
| What was 2025 net income for VITTIA S.A. (CNPJ 45.365.558/0001-09)? | R$66,151,000 | right | right |
| Among GRAHAM HOLDINGS CO, GREEN DOT CORP, KFORCE INC, AMICUS THERAPEUTICS, INC., and ONFOLIO HOLDINGS, INC at year-end 2025, take the one with the highest total assets and give its current ratio. | 1.7508 | right | gave up |
| Look up the 2025 total value of everything AXIA ENERGIA NORTE S.A. (CNPJ 00.357.038/0001-16) owns that is expected to turn into cash or be used up within twelve months. | R$11,787,730,000 | right | wrong |
| Hi, quick voice note — can you pull the working capital ratio for BCO BTG PACTUAL S.A. (CNPJ 30.306.294/0001-45) at the end of 2025? | No answer: the bank's group accounts do not have it | never answered | right |
<!-- /examples -->

## Result

![Right answers out of 300: agent 278, tuned rules 238, rules without the glossary 141, first version of the rules 70](docs/img/exam-v2.svg)

The 70 is what you get by always saying "no answer". The first version of the rules did exactly that: it only understood the wording of the first exam. The glossary matches English words with Portuguese account names.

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

The agent wins. Only it got 60 questions right, and only the rules got 20: exact two-sided McNemar test, p = 0.0000086. The rule was p < 0.05, written down and pushed before the first answer.

It runs on an open model, [Qwen4-35B-A3B](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) squeezed to 2 bits, on a gaming PC with an 8 GB graphics card and 48 GB of memory. The exam took seven hours and no API fees.

**Where it loses.** When a question has no answer in the data, the rules always say so. The agent missed 11 of those 70. All 11 asked for a current ratio that is not in the accounts the exam uses. In four of them, a Brazilian bank gives it only for the parent company, not for the group. In ten the agent went in circles until it ran out of room or steps, and handed in nothing. In one it made an answer up. All 22 of its failures are in [the analysis](docs/exam-v2-analysis.md).

**Where the two agree.** The agent and the rules gave the same answer to 218 questions, and all 218 were right. A team could let those through and send the other 82 to a person. This was noticed after the exam, so it needs new questions to confirm it.

Check the headline yourself, with Python and nothing else installed. It prints p with four decimals:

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
- **One reminder.** If the agent's answer is not in the required format, the program says so once, without saying whether it is right. That happened in 10 questions. Without them the agent would still lead, 268 to 238.

## Why the numbers can be trusted

- **The answers came first.** One program in Python and one in SQL worked out every answer separately and had to agree. Questions and answers were then frozen by SHA-256.
- **The plan came before the run.** [What would count as winning](docs/adr/0021-plan-del-examen.md) was on GitHub at 07:46 UTC on 31 December 2026, in commit `b07ed3d`. The agent gave its first reply at 08:06.
- **One attempt.** Two AI readers checked each question before the exam was frozen. After that nobody opened it until it was graded, and each system took it once. A server error stopped the agent on question 014. It started that question again and failed it.
- **Same preparation.** Both systems were tuned on the same 40 practice questions, twice at most, and then frozen. Twenty more were kept aside and used once.
- **Tests that notice.** Over 1,500 tests. A script changes one thing at a time in 13 of the 21 programs, among them the agent, the tools, the rules and the grader, and checks that some test fails. The changes it makes that no test notices are [listed with a reason](tests/mutants_accepted.toml). The two programs that work out the answers are not among the 13: they check each other.

## What it does not show

- It is one model and one run. Even at temperature 0 the agent does not always give the same answer twice.
- Gemini wrote the questions and, in a separate conversation, the rules too. That should favour the rules.
- Other choices may favour the agent. An AI wrote the questions and an AI answers them. Claude took part in the design of both the exam and the agent. The two readers that checked the exam questions were Claude models too, in separate conversations. The conversations that designed and tuned the agent did not see those questions until they were graded. A third of them describe the figure in everyday words, which is harder for rules. The agent is told two habits of the exam: asked which of several companies is highest, answer with the company; asked for a company and then for one of its figures, answer with the figure. The rules were tuned for two rounds and then left with [known gaps](docs/pendientes.md).
- It covers thirteen figures from annual filings, for two fiscal years and two countries.
- The exam is now public, so it cannot measure a version tuned after seeing it. That needs new questions.

## Run it

Requires Python 3.11 or later.

```
pip install duckdb==2.0.1 pytest
python -m pytest
```

The tests need no data. For everything else, get the three frozen files from [the first release](https://github.com/soka-js/ops-agent-bench/releases/tag/v1.0). The two `dfp_cia_aberta` files go in `data/raw/cvm/`, and `2026q1` goes in `data/raw/sec/`.

```
python scripts/data.py verify
python scripts/store.py --out build/store.duckdb
```

CVM republishes its files every week, so a fresh download may not match the frozen SHA-256. If it does not, the scripts stop instead of using it.

The rules, on the 60 practice questions (the 40 and the 20). Expect 59 right:

```
python scripts/lexical_v2.py --split dev --store build/store.duckdb --out build/rules.jsonl
python scripts/grade.py score --benchmark v2 --split dev --responses build/rules.jsonl --out build/graded/rules --name rules
```

The agent, with any server on your own machine that speaks the OpenAI chat format:

```
python scripts/agent.py run --benchmark v2 --split dev --store build/store.duckdb --name my-run --model local:MODEL_ID --base-url http://127.0.0.1:PORT/v1 --weights FILE [FILE ...] --server "NAME VERSION"
```

Its answers and its log go to `runs/my-run/`. To grade them, give its `responses.jsonl` to the same `score` command.

## What is where

| Folder | What it holds |
|---|---|
| `benchmark/` | The exams, with their answers and hashes. `v1` came from templates, too easy for rules: the first ones get 193 of its 200 right. `v2`, the one reported here, uses natural wording |
| `results/` | What each system answered in the exam, its grades, and the agent's full log |
| `scripts/` | Data, store, tools, agent, rules and grader |
| `prompts/` | What the agent was told in the exam (`agent_v2.md`, `house_rules.md`, `format_retry.md`), its first version, and the instructions for whoever wrote and checked the questions |
| `docs/demo/` | The replay page, made from the log by `scripts/export_demo.py` |
| `docs/adr/` | Every design decision, with the options that were rejected (in Spanish) |
| `docs/tareas/` | The work orders given to the coding agents (in Spanish) |

## How it was built

I ran this project the way I would run a team of agents. Claude proposed designs as options and checked the work, and I chose. Claude Code, on my PC, and Gemini, through Google's Antigravity, wrote the code. A stage closed only when its tests passed and its output had been reviewed. One of those rules changed on the way: the first way of checking the tests fell short of its minimum on the tools, and [another one replaced it](docs/adr/0014-calidad-de-las-pruebas.md). Known gaps are listed in [docs/pendientes.md](docs/pendientes.md), and the decisions and work orders are in the repository too.

## Data and licences

- **Code:** [MIT](LICENSE).
- **CVM (Brazil):** [annual statements, DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp), under the Open Database License. The figures in `benchmark/` that come from it keep that licence.
- **SEC (United States):** [Financial Statement Data Sets](https://www.sec.gov/dera/data/financial-statement-data-sets).

This is a research project, not investment advice.
