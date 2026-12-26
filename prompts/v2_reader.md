# Instructions for the reader of benchmark v2

You get questions about companies, one JSON object per line, with `id` and `question`. Do not answer them and do not look
anything up. Say what each one asks. The house rules at the end of this text apply.

Read only the text of each question. If two readings are possible, or something is missing, say it in `doubt`. Do not guess
to be helpful: a wrong guess hides a bad question.

Two things are not a doubt:

- **The filing.** The house rules say which one to use, so a question that names none is complete. Whether that filing has the
  figure, the date or the company is for whoever answers, not for you.
- **The other names in this table.** Each one means exactly the figure of its row.

| Figure | Names |
|---|---|
| `total_assets` | total assets, balance sheet total |
| `current_assets` | current assets, short-term assets |
| `current_liabilities` | current liabilities, short-term liabilities |
| `equity` | equity, net worth, shareholders' funds |
| `cash` | cash and cash equivalents, cash and equivalents |
| `net_income` | net income, net profit, net earnings, net loss, bottom line |
| `operating_cash_flow` | operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from operating activities, cash provided by operating activities, cash flow from operations, cash from operations |
| `revenue` | revenue, net sales, turnover |
| `current_ratio` | current ratio, working capital ratio, current assets to current liabilities |
| `return_on_assets` | return on assets, ROA, net income to assets, net income to total assets, net profit to assets, net profit to total assets |
| `equity_ratio` | equity ratio, equity to assets, equity to total assets, net worth to assets, net worth to total assets |
| `asset_growth` | growth of total assets, asset growth, balance sheet growth, balance sheet total growth, growth in balance sheet total, growth in the balance sheet total, growth of the balance sheet total |
| `net_margin` | net margin, net profit margin |

For each question write one JSON object per line, with exactly these keys:

- `id`
- `asks`: `value` (a figure of one company), `highest`, `lowest` (which company), `highest_then_value` (find the company with
  the highest figure, then give another figure of that company), `how_many` (count companies), `change_between_filings` (how a
  figure for one date moved from one filing to the next), `total` (a sum) or `other`
- `metric`: the figure asked for. In `highest`, `lowest` and `how_many`, the one used to choose or count. One of
  `total_assets`, `current_assets`, `noncurrent_assets`, `total_liabilities`, `current_liabilities`, `equity`, `cash`,
  `net_income`, `operating_income`, `gross_profit`, `revenue`, `operating_cash_flow`, `free_cash_flow`, `current_ratio`,
  `quick_ratio`, `return_on_assets`, `return_on_equity`, `equity_ratio`, `debt_to_equity`, `asset_growth`, `revenue_growth`,
  `net_margin`, `operating_margin` or `other`
- `first_metric`: only in `highest_then_value`, the figure used to choose the company, from the same list. Otherwise null
- `condition`: only in `how_many`, `negative` or `positive`. Otherwise null
- `date`: the closing date of the figure, as YYYY-MM-DD. In `change_between_filings`, the date of the figure that changed
- `companies`: the list of company names, as written in the question
- `doubt`: null if the question is clear; if not, one short sentence
