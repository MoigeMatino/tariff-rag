---
title: "Your RAG system can't tell when it doesn't know. A similarity score won't fix that."
subtitle: "I tested a similarity cutoff on 30 questions about a bank's fee guide. To block 5 questions it couldn't answer, it would have blocked 16 of 25 it could."
tags: [rag, llm, ai, python]
status: draft
---

# Your RAG system can't tell when it doesn't know. A similarity score won't fix that.

I planned to make my assistant say "I don't know" with one line of code. If the best match from
the vector search scored below some cutoff, the app would skip the model and reply that the
document doesn't cover the question. Before shipping it, I measured it. To catch the 5 test
questions the document couldn't answer, the cutoff would also have turned away 16 of the 25 it
could.

If you build retrieval-augmented generation (RAG) and want it to refuse when the answer isn't in
your documents, this is for you.

## The setup

The assistant answers questions about one document: NCBA Bank Kenya's published tariff guide, a
one-page poster of fees and charges. A question goes to a vector search over 55 chunks of the
guide, the closest chunks go to Claude, and the answer comes back with a citation to the part of
the guide it came from.

Refusing matters more here than in most demos. A wrong bank fee with a confident citation is worse
than no answer, because the citation makes people trust it.

## The test

I scored 30 questions with the retriever: the bge-small-en-v1.5 embedding model, cosine similarity,
and the score of the single best chunk.

- 10 answerable questions in the guide's own wording.
- 15 answerable questions worded the way a customer asks. "Cash machine" instead of "ATM", "the
  bank's biggest box" instead of "extra large safe deposit locker".
- 5 questions the guide can't answer, chosen to sit close to what it covers: the fee for a personal
  loan, the interest rate on a fixed deposit, today's exchange rate, the cost of an M-Shwari loan,
  and a request to recommend one of two accounts.

The last group is the important one. People rarely ask a bank fee assistant about the weather.
They ask about the bank's other products, and those questions land in the same neighbourhood as the
ones you can answer.

## What the scores showed

![Each test question's best-match score. The 5 unanswerable questions fall inside the range of the 25 answerable ones.](images/threshold-scores.png)

Every score fell between 0.575 and 0.829. The unanswerable questions scored from 0.623 to 0.731,
which is inside the answerable range, not below it.

The clearest case is a pair about fixed deposits. "What happens if I break my fixed deposit before
it matures?" is answered in the guide (the interest is forfeited), and it got the lowest score of
all 30 questions: 0.575. The guide calls it a "term deposit" and the act a "liquidation", and the
question uses neither word. "What interest rate does NCBA pay on a fixed deposit?" isn't in the guide at
all, and it scored 0.731, higher than 16 of the questions the guide does answer.

So every cutoff fails one way or the other:

| Cutoff | Unanswerable questions caught | Answerable questions wrongly refused |
|---|---|---|
| Above 0.731, to catch all 5 | 5 of 5 | 16 of 25 |
| At 0.575, to keep all 25 | 0 of 5 | 0 of 25 |

Keyword search (BM25) did worse. A cutoff that caught all 5 would have refused 22 of the 25, and
one that kept all 25 caught only 1. I first ran the same test on an earlier version of the project
built on a different bank's guide, and no cutoff worked there either.

## Why a score can't do this job

Similarity measures topic. It doesn't measure whether the fact you need is present. The interest
rate question is about fixed deposits, the guide has lines about fixed deposits, and the embedding
puts them close together. Nothing in a single number says "the rate itself is missing".

Customer wording makes it worse. The lowest-scoring answerable questions were the ones phrased in
everyday words: "the bank's biggest box" scored 0.646 and "have the bank pay someone from my
account automatically every month" scored 0.652, because the guide says "extra large locker"
and "standing instructions". A cutoff refuses exactly the people who don't know the jargon, and they're
the people the assistant is for.

## What I did instead

I moved the decision to the step that can read the text, and then checked that step in code.

First, retrieve generously. The model gets the 8 closest chunks, not 3. On customer-worded
questions the right section was in the top 3 only two times in three, and 8 short chunks come to
about 1,600 input tokens.

Second, make "not covered" a field the model must fill, not a phrase to search for. Claude replies
through structured output with a fixed shape:

```json
{
  "covered": false,
  "answer": "The guide lists fixed deposit charges but not interest rates.",
  "citations": []
}
```

The instructions tell it to set `covered` to false when the excerpts don't contain the answer, and
not to fill gaps from general knowledge of the bank or of banking.

Third, don't trust the reply. Before anything is shown, plain code checks it (simplified from the
repo):

```python
cited = [by_id[cid] for cid in reply.citations]       # every id must be a chunk we sent
backed = numbers_in(question).union(*(numbers_in(c.text) for c in cited))
unbacked = [a for a in amounts_in(reply.answer) if a not in backed]
```

If a cited chunk wasn't sent, if nothing is cited, or if any amount in the answer doesn't appear in
a cited chunk or the question, the user sees "The tariff guide does not cover this." The reason is
logged for review. A wrong fee can't get through on the strength of a citation, because the fee
has to be in the cited text.

This costs a model call on every question, including the ones that end in a refusal. At about a
cent a question that's a fair price for not guessing.

## What this doesn't prove yet

Thirty questions is a small test. One question moves a rate by several points, so treat the
numbers as direction, not precision. The answer key is still a draft until I finish checking it
against the poster.

I've shown that the cutoff fails. I haven't yet shown how often Claude's `covered` decision is
right. The project has an answer-level evaluation that measures exactly that, refusals on the 5
unanswerable questions and false refusals on the 25 answerable ones, and I'll publish its numbers
when it has run.

A low floor still has a use. Empty questions or text from a different domain will score far below
everything else, and a floor can reject them before you pay for a model call. It just can't decide
what your documents answer.

## Try it on your own data

You can run this test in an afternoon. Take the answerable questions from your evaluation set,
write five questions your documents can't answer but that sit near their topic, and plot the
top-1 score for each. If the two groups overlap, a cutoff won't separate them, and the decision
belongs to the model plus checks you can run in code.

The code, the questions and the script that produced the chart are on GitHub:
[github.com/MoigeMatino/tariff-rag](https://github.com/MoigeMatino/tariff-rag). Run
`make eval-retrieval` for the full retrieval report, or `scripts/article_threshold_chart.py` for
this figure.
