# What the exam showed

The `v2` exam was taken once by each system on 31 December 2026 and graded together at the end ([plan and result, in Spanish](adr/0021-plan-del-examen.md)). This page explains the failures. Nothing in the agent, the rules or the grader changed because of it.

| | Agent | Tuned rules |
|---|---|---|
| Right out of 300 | 278 | 238 |
| Right only in this one | 60 | 20 |

Both got 218 right, and 2 beat them both.

## Everyday words are where the rules break

The same figure can be asked for in three ways. There are 100 questions of each.

| How the figure is named | Example | Agent | Rules |
|---|---|---|---|
| Usual name | total assets | 94 | 91 |
| Another accepted name | balance sheet total | 92 | 86 |
| Described | everything it owns | 92 | 61 |

Of the 62 questions the rules missed, they gave up on 47 and got 15 wrong. Giving up is what they were built to do when a question does not match their vocabulary.

## The 22 the agent missed

Claude read all 22 conversations and gave each one a cause, which is a judgement, not a measurement. The list is in [exam-v2-causes.json](exam-v2-causes.json).

| Cause | Questions | What happened |
|---|---|---|
| It went in circles and never answered | 12 | It ran out of room or steps and handed in nothing |
| It read a sub-total | 3 | It took a line inside revenue or operating cash flow instead of the total |
| It compared the wrong year | 3 | The same 2024 figure appears in two filings. Asked how much it changed between them, it subtracted 2024 from 2025 |
| It gave the number, not the company | 1 | Asked for the highest of five companies, it named the amount |
| It misread a large number | 1 | It read Petrobras's 1.2 trillion reais as 1.2 billion |
| It misread the question | 1 | It took "balance sheet total check" as a request to test whether the sheet balances |
| It made up an answer | 1 | The filing has no current ratio, so it built one from other figures |

### It does not know when to stop

Twelve of the 22 ended the same way: the agent ran out and handed in nothing. In eight, the model spent its 8,192 tokens in a single thought. In four, it used all 12 steps.

In ten of the twelve the right answer was "no answer". It usually wrote that early, and then wrote "but wait" until it ran out. Three cases look different from the inside. In `008` and `057` the model got stuck repeating the same sentence, 18 and 24 times. In `014` it had the right number, but could not settle which account the question meant.

This is also why the agent loses to the rules on questions with no answer, 59 against 70 out of 70. Eleven of those were missed: ten this way and one made up. All eleven ask for a current ratio that is not in the accounts the exam uses. In four of them (`057`, `148`, `166` and `289`) a Brazilian bank gives it only for the parent company. The [house rules](../prompts/house_rules.md) ask for the group's accounts, so "no answer" is right, but the agent saw the other figures and argued about using them. When the question asked for a year that is not in the data, the agent got 25 out of 25.

### It sometimes suspected a test

In some conversations the model wrote that the question might be a trap, or was testing something. A search for "trap", "trick", "test", "tests" and "testing" finds 26 of the 300, and 25 of those had no answer.

On the questions with no answer, it got 18 of 25 right when those words appear and 41 of 45 when they do not. That does not show that the suspicion does harm. The failed conversations are also far longer, so any word is more likely to appear in them.

### Two failures that look like the question's fault

"Highest 2025 cash flow from operations among…" does not say whether it wants the company or the amount. The agent's instructions cover that case, and the answer is the company, so this one is the agent's mistake. "Balance sheet total check" is odd English. It counts as a failure because the rules were fixed first.

## The format reminder earned its place

If an answer is not in the required format, the program says so once, without saying whether it is right. That happened in 10 questions, and all 10 ended up right. If they had all failed, the agent would still have led 268 to 238 (McNemar p = 0.0016).

## Twenty questions were too few

On the 20 questions kept aside, the rules got 19. On the exam they got 79.3%. A system that is right 79.3% of the time gets 19 or more out of 20 about 6% of the time, so it can be luck. The exam was also written in other sessions, so its wording may be less familiar. Either way, the lesson is the same: a small check says that something is not broken, not how good it is.

## What I would try next

None of this was tested, and each idea needs new questions to measure it.

1. Stop the model when it goes in circles: a smaller limit per thought, a check for repeated sentences, or a prompt to answer with what it has.
2. Return totals before their sub-accounts when the agent searches. That would help in one of the three cases. In the other two the search never returned the total.
3. Show amounts in full units instead of thousands, so that a scale cannot be misread.
4. Ask people to write the questions.
