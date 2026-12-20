---
title: "How do you teach an AI to say \"I don't know\"? Not the way I first tried."
subtitle: "I built an assistant that answers questions about a bank's fees. My shortcut for spotting questions it couldn't answer would have turned away most of the good ones."
tags: [ai, rag, llm, python]
status: draft
---

# How do you teach an AI to say "I don't know"? Not the way I first tried.

I've been building an assistant that answers questions about bank fees. You ask "How much does it
cost to rent a safe deposit locker?" and it tells you the fee, with the exact line of the bank's
published fee guide it came from.

The hard part isn't answering. It's knowing when not to. If you ask about something the guide
doesn't cover, the assistant has to say so, instead of making up a fee that sounds right. A wrong
bank fee with a confident source attached is worse than no answer at all, because the source makes
you believe it.

I had a neat plan for this. It didn't survive contact with the data, and what I learned changed how
I build these systems.

## How the assistant finds answers

The guide I used is NCBA Bank Kenya's tariff guide: one large page of fees and charges. I cut it
into 55 small pieces, roughly one table each.

When you ask a question, the assistant doesn't read the whole guide. It first looks for the pieces
that are most similar to your question and hands only those to the AI model (Claude), which writes
the answer. This pattern is called retrieval-augmented generation, or RAG: find the relevant text
first, then answer from it.

Finding "similar" pieces works like a very fast librarian. Every question and every piece of the
guide gets turned into a list of numbers that captures its meaning, and the librarian measures
how close they are. The result is a similarity score: higher means closer.

## The shortcut I wanted

My plan: if even the closest piece of the guide isn't very close to the question, the answer
probably isn't there. So pick a cutoff score, and below it, skip the AI and reply "the guide
doesn't cover this". One line of code, and no money spent on questions we can't answer.

Before trusting it, I tested it.

## The test

I wrote 30 questions:

- 25 the guide can answer. Some use the guide's own words, and some are phrased the way a real
  customer would ask: "cash machine" instead of "ATM", or "the bank's biggest box" instead of
  "extra large safe deposit locker".
- 5 the guide can't answer, but which sound like they belong: the fee for a personal loan, the
  interest rate on a fixed deposit, today's exchange rate, the cost of an M-Shwari loan, and
  "which of these two accounts should I open?"

That second group matters. People rarely ask a bank fee assistant about the weather. They ask about
the bank's other products, and those questions sound a lot like the ones the guide does answer.

Then I recorded the score of the closest match for every question.

## What happened

![Each question's best-match score. The 5 questions the guide can't answer sit in the middle of the 25 it can.](images/threshold-scores.png)

I was hoping for two neat groups: high scores for the questions the guide answers, low scores for
the ones it doesn't. Instead, the questions the guide can't answer landed right in the middle of
the others.

My favourite example is a pair of questions about fixed deposits:

- "What happens if I break my fixed deposit before it matures?" The guide answers this (you lose
  the interest). Yet it got the lowest score of all 30 questions. The guide calls it "term deposit
  liquidation", and the question uses none of those words.
- "What interest rate does NCBA pay on a fixed deposit?" The guide doesn't list interest rates at
  all. Yet this question scored higher than 16 of the 25 questions it can answer.

So wherever I put the cutoff, it went wrong:

| Where I set the cutoff | Questions the guide can't answer, caught | Good questions wrongly turned away |
|---|---|---|
| High enough to catch all 5 | 5 of 5 | 16 of 25 |
| Low enough to keep all 25 | 0 of 5 | none |

To block five questions, I'd have refused most of the good ones. I tried a second, keyword-based
search too, and it did even worse.

## Why it happens

The score measures what a question is about, not whether the answer is actually there. A question
about fixed deposit interest is about fixed deposits, the guide has lines about fixed deposits, so
the score is high. Nothing in that one number can say "but the rate itself is missing".

Back to the librarian. They can find the shelf that best matches your question. But how well the
shelf matches tells you nothing about whether the book on it has your answer.

There's a second problem, and it's the one that bothered me most. The good questions with the
lowest scores were the ones written in everyday language. "The bank's biggest box" scored low
because the guide says "extra large locker". A cutoff would turn away exactly the people who don't
know the bank's jargon, and they're the people an assistant like this is for.

## What I did instead

I stopped asking the score to make the decision, and gave it to the part of the system that can
actually read.

1. **Fetch more context.** The assistant hands the AI the 8 closest pieces of the guide, not 3, so
   the right one is usually among them even when the question is worded differently.
2. **Make the AI say yes or no.** Every reply must include a yes/no field: does the text cover this
   question? If not, the AI says so instead of answering.
3. **Check its work.** Before you see an answer, ordinary code checks that every amount in it
   appears in the lines it cites. If anything doesn't match, you get "The tariff guide does not
   cover this" instead.

This does cost something: the AI is consulted even for questions that end in "I don't know". At
about a cent per question, I think not guessing is worth it.

## What I haven't proven yet

Thirty questions is a small test, so treat the numbers as a strong hint rather than a law. And I've
shown that the shortcut fails. I haven't yet measured how often the AI's own yes/no is right. The
project has a test for that too, and I'll share the results when it has run.

## For the builders

If you build RAG systems, here's the short version and a test you can run.

The retriever is bge-small-en-v1.5 with cosine similarity over 55 chunks. Top-1 scores ranged from
0.575 to 0.829; the 5 unanswerable questions scored 0.623 to 0.731, inside the answerable range. A
cutoff above 0.731 rejects all 5 and 16 of 25 answerable questions; BM25 was worse (22 of 25). The
reply uses structured output with a required `covered` boolean, and the amount check looks like
this (simplified from the repo):

```python
cited = [by_id[cid] for cid in reply.citations]  # every id must be a chunk we sent
backed = numbers_in(question).union(*(numbers_in(c.text) for c in cited))
unbacked = [a for a in amounts_in(reply.answer) if a not in backed]
```

A very low floor can still reject empty or off-topic input before you pay for a model call. It just
can't decide what your documents answer.

To test your own system: take your answerable test questions, write five your documents can't
answer but that sit close to their topic, and plot the top-1 score of each. If the two groups
overlap, a cutoff won't separate them.

Everything is on GitHub, including the questions and the script that drew the chart:
[github.com/MoigeMatino/tariff-rag](https://github.com/MoigeMatino/tariff-rag).
