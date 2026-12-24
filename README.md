# ops-agent-bench

An operations-automation engine built on AI agents, measured against its own
evaluation benchmark. First use case: analysing financial statements from Brazil
(CVM) and the United States (SEC), graded against exact, non-AI calculations.

**Status:** in progress. Data download and verification only; no results yet.

## Data

Requires Python 3.11+. `scripts/data.py` uses only the standard library; building the
benchmark also needs DuckDB (`pip install duckdb==2.0.1`).

```
python scripts/data.py plan                 # ask the servers, write nothing
python scripts/data.py download --confirm   # download, verify, freeze
python scripts/data.py verify               # re-check what is on disk
```

The SEC asks automated clients to identify themselves: set the `SEC_CONTACT`
environment variable to your email first.

| Source | Dataset |
|---|---|
| CVM (Brazil) | [DFP annual statements](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp), ODbL |
| SEC (USA) | [Financial Statement Data Sets](https://www.sec.gov/dera/data/financial-statement-data-sets) |

## Tests

```
pip install pytest
python -m pytest
```
