# ADR 0008 (D8)

## Contexto
El [ADR 0007](0007-banco-de-pruebas.md) pide dos cálculos independientes de la respuesta
exacta. Solo sirven si ambos parten de la misma especificación, sin huecos. Las reglas de
abajo salen de medir los datos congelados el 2026-12-23. Entre otras cosas:

- En la CVM, 14 bancos o sus holdings usan otro plan de cuentas: el mismo código significa
  otra cosa.
- Una empresa de la CVM reporta sus flujos de un período de 9 meses y otra, de 1 mes.
- El activo total de 2024 difiere entre el ZIP de 2024 y el comparativo del ZIP de 2025 en
  34 de las 429 empresas que se pueden comparar.

## Decisión

### F1. Población y cuentas
**SEC** (`sec-fsds-2026q1`). Informes de `sub.txt` con `form` = `10-K`, `fy` = `2025` y `fp` =
`FY`, cuyo `adsh` no esté en `repeated_keys` del manifiesto y cuyo `cik` tenga un solo informe
que cumpla lo anterior. La empresa se identifica por `cik` y su fecha de cierre es `period`.

Un valor sale de la fila de `num.txt` con `uom` = `USD`, `segments` y `coreg` vacíos,
`version` que empieza por `us-gaap/`, `value` no vacío, `ddate` = fecha de cierre y `qtrs` de
la tabla.

**CVM** (`cvm-dfp-2025`). Empresas de `BPA_con`, sin las que estén en `repeated_keys` del
manifiesto (se comparan `CNPJ_CIA` y `DT_REFER`). La empresa se identifica por `CNPJ_CIA` y su
fecha de cierre es `DT_REFER`. Solo se usan los estados consolidados (`_con_`).

Un valor sale de la fila con el código **y** el nombre exactos de la tabla y `ORDEM_EXERC` =
`ÚLTIMO`. Si `ESCALA_MOEDA` es `MIL` se multiplica por 1.000. En las cuentas de DRE y DFC el
período debe ser de 12 meses: del mes de `DT_INI_EXERC` al de `DT_FIM_EXERC`, ambos incluidos.

| Métrica | SEC: etiqueta (`qtrs`) | CVM: archivo, código y nombre |
|---|---|---|
| `total_assets` | `Assets` (0) | BPA, 1, `Ativo Total` |
| `current_assets` | `AssetsCurrent` (0) | BPA, 1.01, `Ativo Circulante` |
| `current_liabilities` | `LiabilitiesCurrent` (0) | BPP, 2.01, `Passivo Circulante` |
| `equity` | `StockholdersEquity` (0) | BPP, 2.03, `Patrimônio Líquido Consolidado` |
| `cash` | `CashAndCashEquivalentsAtCarryingValue` (0) | BPA, 1.01.01, `Caixa e Equivalentes de Caixa` |
| `net_income` | `NetIncomeLoss` (4) | DRE, 3.11, `Lucro/Prejuízo Consolidado do Período` |
| `operating_cash_flow` | `NetCashProvidedByUsedInOperatingActivities` (4) | DFC_MI o DFC_MD, 6.01, `Caixa Líquido Atividades Operacionais` |
| `revenue` | no se usa | DRE, 3.01, `Receita de Venda de Bens e/ou Serviços` |

`total_assets_prev` es el activo total de un año antes **según el mismo informe**. En la SEC,
`ddate` es el último día del mes de cierre del año anterior. En la CVM, `ORDEM_EXERC` =
`PENÚLTIMO` y `DT_FIM_EXERC` cae 12 meses antes, en el mismo mes que `DT_REFER`.

### F2. Cálculos
| Métrica | Fórmula | Condición |
|---|---|---|
| `current_ratio` | `current_assets` / `current_liabilities` | divisor > 0 |
| `return_on_assets` | `net_income` / `total_assets` | divisor > 0 |
| `equity_ratio` | `equity` / `total_assets` | divisor > 0 |
| `asset_growth` | `total_assets` / `total_assets_prev` − 1 | divisor > 0 |
| `net_margin` (solo CVM) | `net_income` / `revenue` | divisor > 0 |

### F3. Selección de preguntas
- Cada empresa aparece en una sola pregunta, contando examen y ajuste.
- Se pregunta por fecha de cierre, no por "año fiscal".
- Las comparaciones usan 5 empresas de la misma fuente con el mismo cierre y sin empates
  cercanos.
- La semilla sale del SHA-256 de `data/manifest.json`.
- No entran en el examen las empresas usadas como ejemplo al diseñar: BIODESIX INC,
  EMPREENDIMENTOS PAGUE MENOS S.A., ORIGEM ENERGIA S.A. e INTER & CO, INC.

### F4. Sin respuesta posible
Solo para empresas con `total_assets`:

- **Falta la cuenta** (`missing_current_ratio`): se pregunta por la razón corriente. En la
  SEC, `AssetsCurrent` o `LiabilitiesCurrent` no aparece en ninguna fila de `num.txt` de ese
  informe, con cualquier fecha, moneda, versión o segmento. En la CVM, ninguna fila consolidada
  de la empresa en el ZIP de 2025 tiene el código y el nombre de `current_assets`, o ninguna
  los de `current_liabilities`.
- **Falta el año** (`missing_2022`): se pregunta por el activo total de 2022. En la SEC,
  ninguna fila de `num.txt` de ese informe tiene `Assets` con `ddate` de 2022. En la CVM,
  ninguna fila de la empresa en `BPA_con` y `BPA_ind` de los ZIP de 2024 y 2025 tiene
  `DT_FIM_EXERC` de 2022.
- Reparto del examen: 15 y 10 en la SEC, 10 y 15 en la CVM.

Una empresa sin valor y sin `missing_...` queda en zona gris y no se usa en esa pregunta.

### F5. Formato de respuesta del agente
```json
{"status": "answered", "value": "-23271000", "company": null,
 "evidence": [{"source": "sec-fsds-2026q1", "account": "NetCashProvidedByUsedInOperatingActivities", "period": "2025-12-31"}]}
```
`status` es `answered` o `no_answer`. `value` es texto, en unidades de moneda y no en miles. Un
JSON inválido cuenta como fallo. La evidencia se mide aparte y no suma al acierto.

### F6. Reparto del trabajo
1. Claude Code escribe el cálculo en SQL fuera del repo y anota su SHA-256.
2. Antigravity escribe el generador, el cálculo en Python, el comparador y las pruebas, sin
   ver el SQL.
3. Claude Code trae el SQL, compara los dos cálculos y revisa el código.

### Salida de cada cálculo
Dos CSV en UTF-8, separados por comas, con encabezado, finales LF y filas ordenadas como
texto:

- `companies.csv`: `source,company_id,name,closing_date,missing_current_ratio,missing_2022`.
  `source` es `sec` o `cvm`, la fecha es `AAAA-MM-DD` y las dos últimas columnas son 0 o 1.
- `facts.csv`: `source,company_id,metric,value`, una fila por métrica que existe. Los montos
  van exactos, sin ceros de relleno; los cálculos, con 10 decimales.

Los dos cálculos coinciden si `companies.csv` es idéntico, las métricas presentes son las
mismas, los montos son iguales y los cálculos difieren en 1e-9 o menos.

Conteos esperados, medidos desde el chat con dos implementaciones de prueba:

| | SEC | CVM |
|---|---|---|
| Empresas | 4.180 | 440 |
| `missing_current_ratio` | 1.121 | 14 |
| `missing_2022` | 4.136 | 440 |
| `total_assets` | 4.138 | 440 |
| `total_assets_prev` | 3.992 | 439 |
| `current_assets` | 3.047 | 426 |
| `current_liabilities` | 3.032 | 426 |
| `equity` | 3.812 | 426 |
| `cash` | 3.185 | 427 |
| `net_income` | 3.770 | 422 |
| `operating_cash_flow` | 3.926 | 429 |
| `revenue` | 0 | 422 |
| `current_ratio` | 3.017 | 423 |
| `return_on_assets` | 3.746 | 419 |
| `equity_ratio` | 3.801 | 423 |
| `asset_growth` | 3.986 | 431 |
| `net_margin` | 0 | 412 |

## Alternativa
- Preguntar por ingresos en la SEC eligiendo una etiqueta por empresa.
- En la CVM, usar solo el código de cuenta.
- Calcular el crecimiento con el ZIP de cada año.
- Comparar los dos cálculos solo en las preguntas elegidas, no en todas las empresas.

## Consecuencias
- Los dos cálculos se comparan en 49.417 valores, no solo en las 240 preguntas.
- En la SEC, `equity` y `net_income` son la parte de la matriz; en la CVM incluyen a los
  minoritarios. Las preguntas deben decirlo.
- El texto exacto de las plantillas y el reparto por cuenta se fijan en la tarea 06.

## Estado
aprobada 2026-12-23
