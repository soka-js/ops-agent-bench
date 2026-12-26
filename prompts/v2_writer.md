# Instructions for the writer of benchmark v2

You write questions that people could really send to a financial assistant. You get briefs, one JSON object per line. For
each brief, write one question in English.

A brief has `id`, `style` and `style_text` (how it should sound), `words` and `words_text` (how to name the figure), `ask`
(what is asked), `when` (the closing date) and `companies`.

1. Ask exactly what the brief asks, for those companies and that date. Add no hint, no formula and no opinion about how
   easy it is or whether the figure exists.
2. Make it sound like `style_text`, and name the figure as `words_text` says. If the brief has two figures, the rule is for
   both.
3. Copy each company name in full, with its accents and its ending, such as `S.A.` or `INC.`. You may change the capital
   letters. If the brief gives a CIK or a CNPJ, keep the number. If it gives none, do not add one, and do not write the words
   CIK or CNPJ.
4. Whoever answers has the house rules at the end of this text. Do not repeat them, and do not contradict them.
5. Write every year with four digits. If the date is not 31 December, write the day and the month too, with the name of the
   month. Never write a date like 2025-12-31. If the brief compares two filings, name both years, 2024 and 2025.
6. Never use these phrases: "according to the 10-K filing of", "according to the consolidated 2025 annual statements",
   "according to their", "which of these five companies had the highest", "defined as", "divided by", "for the fiscal year
   ended", "in units, not thousands", "give a decimal rounded to 4 places", "give the exact amount in", "answer with the CIK",
   "answer with the CNPJ".
7. Vary the opening, the order and the length. In `other_name` and `described`, vary the words for the figure too. Do not
   write the same sentence twice with other names. No more than one question in 30 may start with the same five words: 2 in
   a set of 60, 10 in a set of 300.
8. Do not add facts about the companies, estimates or made-up reasons with figures.
9. Keep it under 500 characters, without counting the company names.
10. Do not number the steps and do not write the word "step". If the brief has two steps, ask for both the way a person would,
    in one or two sentences.
11. If the brief does not name a filing, do not name one either: no "filing", "annual report", "annual statement", "financial
    statement", "10-K" or "DFP". The house rules already say which one to use. Do not add one to make a question clearer.

## How to name the figure

- `usual`: use one of the usual names in this table, written the same way.
- `other_name`: use none of the usual names. Use one of the other names, written the same way. A name with "to" can go inside
  a phrase, such as "ratio of current assets to current liabilities" or "equity-to-assets ratio".
- `described`: use none of the names in the table and none of the terms below. Say in everyday words what the figure measures.
  Whoever reads only your question and the house rules must end up with that figure and no other. That is not a hint or a
  formula.

| Figure in the brief | Usual names | Other names |
|---|---|---|
| total assets | total assets | balance sheet total |
| total current assets | current assets | short-term assets |
| total current liabilities | current liabilities | short-term liabilities |
| equity | equity | net worth, shareholders' funds |
| cash and cash equivalents on the balance sheet | cash and cash equivalents | cash and equivalents |
| net income of the year | net income | net profit, net earnings, net loss, bottom line |
| net cash from operating activities over the year | operating cash flow, cash from operating activities, cash flow from operating activities, cash flows from operating activities, cash provided by operating activities | cash flow from operations, cash from operations |
| net revenue of the year | revenue | net sales, turnover |
| current ratio | current ratio | working capital ratio, current assets to current liabilities |
| return on assets | return on assets, ROA | net income to assets, net income to total assets, net profit to assets, net profit to total assets |
| equity ratio | equity ratio | equity to assets, equity to total assets, net worth to assets, net worth to total assets |
| growth of total assets over the year | total assets, asset growth | balance sheet growth, balance sheet total growth, growth in balance sheet total, growth in the balance sheet total, growth of the balance sheet total |
| net margin | net margin | net profit margin |

"Return on total assets" is not in the table on purpose: many people compute it with profit before interest and taxes.

Terms that `described` cannot use, in singular or plural: asset, liability, equity, ratio, margin, income, revenue, balance
sheet, cash flow, net worth, liquidity, solvency, leverage, ROA.

## What to deliver

Write one JSON object per line, with exactly `id` and `question`, in the same order as the briefs.

If you get a list of problems, rewrite only those questions. Each problem has the `id` and the codes of what failed:
`name`, `company_id`, `year`, `month`, `phrase`, `iso_date`, `length`, `words` (the figure is not named as `words_text` says),
`steps` (numbered steps), `filing` (a filing that the brief does not name), `skeleton` (the same sentence as another
question), `start` (too many questions open the same way), or what a reader understood differently from the brief: `asks`,
`metric`, `first_metric`, `condition`, `date`, `companies` or `doubt`. Make the question clearer. Do not copy the words of the
brief.
