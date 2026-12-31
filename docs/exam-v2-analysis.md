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

I read all 22 conversations and gave each one a cause. The list is in [exam-v2-causes.json](exam-v2-causes.json).

| Cause | Questions | What happened |
|---|---|---|
| It kept doubting a finished answer | 12 | It ran out of room or steps and handed in nothing |
| It read a sub-total | 3 | It took a line inside revenue or operating cash flow instead of the total |
| It compared the wrong year | 3 | Asked how a 2024 figure was corrected, it subtracted 2024 from 2025 |
| It gave the number, not the company | 1 | Asked for the highest of five companies, it named the amount |
| It misread a large number | 1 | It read Petrobras's 1.2 trillion reais as 1.2 billion |
| It misread the question | 1 | It took "balance sheet total check" as a request to test whether the sheet balances |
| It made up an answer | 1 | The filing has no current ratio, so it built one from other figures |

### It does not know when to stop

Twelve of the 22 are the same failure. In eight, the model spent its 8,192 tokens in a single thought. In four, it used all 12 steps. Ten of the twelve had no answer in the data. It usually saw that early, wrote "no answer", and then wrote "but wait" until it ran out.

This is also why the agent loses to the rules on questions with no answer, 59 against 70 out of 70. Eleven of those were missed: ten this way and one made up.

### It sometimes suspected a test

In 24 of the 300 conversations the model wrote that the question might be a trap, or was testing something. I found them with a word search, so the count is approximate. Of those 24, 22 had no answer.

The suspicion did not help. On questions with no answer it got 14 of 22 right when it suspected a test, and 45 of 48 when it did not. That fits the failure above: the suspicion is one more reason to keep doubting.

### Two of the questions are open to argument

"Highest 2025 cash flow from operations among…" can fairly be read as asking for the amount. "Balance sheet total check" is odd English. Both count as failures, because the rules were fixed first.

## The format reminder earned its place

If an answer is not in the required format, the program says so once, without saying whether it is right. That happened in 10 questions, and all 10 ended up right. If they had all failed, the agent would still have led 268 to 238 (McNemar p = 0.0016).

## Twenty questions were too few

On the 20 questions kept aside, the rules got 19. On the exam they got 79.3%. A system that is right 79.3% of the time gets 19 or more out of 20 about 6% of the time, so it can be luck. The exam was also written in other sessions, so its wording may be less familiar. Either way, the lesson is the same: a small check says that something is not broken, not how good it is.

## What I would try next

None of this was tested, and each idea needs new questions to measure it.

1. Stop the model when it has already reached an answer: a smaller limit per thought, or a prompt to answer with what it has.
2. Return totals before their sub-accounts when the agent searches.
3. Show amounts in full units instead of thousands, so that a scale cannot be misread.
4. Ask people to write the questions.
