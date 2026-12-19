# 02. Answer-level evaluation

Started 2026-12-19. Status: in progress.

## Plan

Written before starting. The owner approved starting milestone 2 and asked for a diagram of how a
request flows through the system.

**Goal:** measure the answers, not just retrieval. Run every question in both eval sets through
`Answerer` and score the result with plain code, no model as judge.

**Metrics** (all deterministic, scored per question set):

| Metric | A question counts when |
|---|---|
| Answer accuracy | an answerable question gets a non-fallback answer containing every `expected_values` string, after normalising case, spacing and "KES." / "KES" / "Kshs" |
| Citation accuracy | an answered question cites at least one chunk from its `expected_section` |
| Fallback recall | a fallback question gets the fallback |
| Fallback precision | of the questions that got the fallback, the share that should have |
| False fallback rate | an answerable question gets the fallback; broken down by reason (model said not covered, check failed, refusal) |

Plus per question: latency, input and output tokens, and cost at Opus 5.5 prices ($4 / $20 per
million tokens).

**Configurations compared:**

1. **Default:** vector search, top 8 chunks, low effort (what milestone 1 built).
2. **Full context:** all 55 chunks sent every time (about 6,600 tokens), no retrieval. Milestone 0
   noted that retrieval has to beat this baseline to earn its place.

Effort and top-k can be changed from the command line, so other settings can be tried later
without code changes.

**Steps:**

1. A Mermaid flowchart of one request, from question to answer or fallback, in the README.
2. `src/tariff_rag/answer_eval.py`: normalisation and scoring as pure functions, unit-tested.
   Citations gain a `section_id`, so citation accuracy does not depend on chunk-id spelling.
3. A "full context" retriever that returns every chunk in poster order.
4. `scripts/eval_answers.py` and `make eval-answers`: runs the sets, writes
   `reports/answer_eval.md` (summary and per-question table) and `reports/answer_eval.json` (every
   record, including the model's text and the fallback reason, for review).
5. Tests with the fake client, so `make check` still never calls the API.
6. Run it live once credentials exist; record the numbers verbatim here and in the README.

**Cost of one full run:** 25 answerable + 5 fallback questions, two configurations, so 60 calls.
Estimated under $2 in total, mostly the full-context input. The report prints the actual cost.

**Rules kept:** `eval/` files are not edited; the report states that the keys are drafts until the
owner checks them; a failing score is reported, not tuned away against the test set.

**Not in this milestone:** prompt or effort tuning against these results (that would need a
held-out split), hybrid retrieval, the API.

## What we did

_To be filled in as steps land._
