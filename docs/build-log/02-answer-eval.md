# 02. Answer-level evaluation

Started and built 2026-12-19. Status: built and tested offline; the live run waits on API
credentials (see open items).

## In plain words

This step measures whether the answers are right. Every test question is run through the
assistant and scored by code: does the answer contain the expected fee, does it cite the right part
of the guide, and does it decline the questions the guide does not cover? It also records cost and
speed, and compares the normal setup (8 relevant pieces) with simply sending the whole guide every
time, which is the simplest alternative the extra machinery has to beat. Building it found two
scoring bugs and three test answers that could never pass, before any money was spent. The live
run waits for API credentials.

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

| Commit | What |
|---|---|
| `57d5575` | This entry's plan, written before any code |
| `9d6a3f6` | Flowchart of one request in the README ("How one request flows") |
| `f0c138c` | Citations carry their section id; answers record API latency; `FullContextRetriever` |
| `f31c1bd` | `src/tariff_rag/answer_eval.py`, `scripts/eval_answers.py`, `make eval-answers`, 15 tests |
| (this commit) | README, DECISIONS 009, this entry |

Deviations from the plan: one addition. The report now lists answer keys that fail their own
check (see Results). The live run (step 6) could not happen: there are still no API credentials
on this machine.

## How

**The request-flow diagram** is in the README under "Answers, citations and fallback". It traces
one question: embed, vector search (top 8), "any chunks?", build the request, the Claude call
(with the error path back to the caller), then each check in the order the code runs them:
`stop_reason`, JSON shape, `covered`, cited ids, amounts. Every failing branch ends at the same
fallback node, which keeps the reason. The diagram could not be rendered locally to check it
(rendering it needs a tool download that was not approved), so it was written to GitHub's
Mermaid syntax and should be checked once on GitHub.

That check failed: GitHub showed "Unable to render rich display". The cause was the edge
`stop -- end_turn --> parse`. Mermaid reads unquoted edge text starting with `end` as its `end`
keyword (which closes a block), so the whole diagram failed to parse. Fixed by writing every edge
label in the quoted form `-->|"label"|`, as the architecture diagram already did, renaming short
node ids (`stop`, `any`, `ok`) to descriptive ones, and labelling the edge "finished normally"
instead of `end_turn`.

**The diagram, second version.** The owner wanted the flow from the source all the way to the
response, not just the question's path. The question-only diagram was replaced by "From the guide
to an answer" in the README's Architecture section, drawn in three stages that match when the code
actually runs each part:

1. once per edition: PDF, SHA-256 check, extraction by position, review by eye, transcript JSON;
2. at startup: chunking, embedding every chunk, the in-memory vector index (the retriever embeds
   the chunks when it is created);
3. per question: embed the question, take the top 8, call Claude, run the checks, respond with
   the cited answer or the fallback.

The Answers section now links to it instead of repeating it.

**Scoring** (`answer_eval.py`), pure functions:

- `normalise`: lowercase; "KES." / "KES" / "Ksh" / "Kshs" become "kes"; "1 ,750" and "1,750"
  become "1750"; "5500.00" becomes "5500"; spaces collapsed.
- `contains`: the normalised value appears in the normalised answer, not inside a longer number.
- `score`: per question, answer correct, citation correct (any cited chunk from the expected
  section) and fallback correct, with `None` where a metric does not apply.
- `summarise`: the rates, false fallbacks grouped by reason, tokens, cost and mean latency.

**The run** (`scripts/eval_answers.py`): for each configuration (vector top-8, full context) and
each set (poster, customer), answer every question and score it. Writes `reports/answer_eval.md`
(summary table, then a per-question table with the reason for each fallback and the answer shown)
and `reports/answer_eval.json` (every record, including what the model wrote when the answer was
replaced by the fallback). An API error stops the run with a message and writes no report, so a
half run is never reported as a whole one. Options: `--config`, `--set`, `--limit`, `--effort`,
`--top-k`, `--dry-run`.

**Tests** (`tests/test_answer_eval.py`, 15): matching across spellings and against wrong or longer
amounts; normalisation; each scoring case; the summary's rates, reasons and cost; that full
context sends all 55 chunks; and the report writer on fake results, because it only runs after
money has been spent and must not be the thing that fails.

**Commands:**

```bash
make check                          # 95 tests, no API calls
make eval-answers ARGS=--dry-run    # calls and tokens, no API calls
make eval-answers                   # the real run, needs credentials
```

## Why

- **Deterministic scoring** (DECISIONS 009): fees match or they do not, and a judge model would
  be a second thing to evaluate.
- **Full-context baseline in every run**: the whole guide is about 6,600 tokens, so retrieval
  must show it is better (or cheaper at equal quality) than sending everything.
- **Fallback reasons in the report**: a low score caused by an over-strict check needs a different
  fix from one caused by the model not finding the fee; the reason tells them apart.
- **No tuning in this milestone**: with 30 questions and no held-out split, changing the prompt
  or settings to raise these scores would overfit the test set.

## Results

- `make check`: 95 passed (80 before, plus 15), lint clean.
- `make eval-answers ARGS=--dry-run`: `60 API calls, about 275,333 input tokens (about $1.10 of
  input at $4 per million), plus output.`
- **A bug caught before any money was spent:** the first matcher used plain substring search, so
  "KES. 5,500" was found inside "KES. 55,000". The fix requires the match not to run into more
  digits.
- **Three answer keys fail their own check:** the key's `expected_answer` does not contain its
  own `expected_values` after normalisation:

  | id | expected_answer | expected_values |
  |---|---|---|
  | q09 | 0.5% per quarter, minimum KES 2,000. | 0.5% p.q min KES 2,000 |
  | c07 | 5%, minimum 100. | 5% min 100 |
  | c08 | 6%, minimum KES. 200. | 6% min KES. 200 |

  A correct answer in plain English would be scored wrong on these three. `eval/` was not edited
  (CLAUDE.md); the report lists them for the owner.
- Answer scores: **not run yet**, no credentials. No claim is made about answer quality.

## Learnings

1. **Test the scorer before trusting a score.** Both scorer bugs (substring
   matches, ".00" decimals) showed up only because the tests included wrong and odd answers, not
   just right ones.
2. **Check the answer key against itself.** Running each key's own `expected_answer` through the
   matcher is free and found three entries that would have looked like model errors.
3. **Write the expensive path's last step first in a test.** The report writer runs only after 60
   paid calls; testing it on fake results means a formatting bug cannot waste a run.
4. **In Mermaid, quote every edge label.** Unquoted text starting with `end` breaks the whole
   diagram, and GitHub only says "Unable to render rich display", not where.
5. **A dry run is cheap insurance.** It counts calls and tokens from the real retrieval, so the
   cost is known before anything is spent.

## Open items

- **For the owner:** set up credentials (`ant auth login`, or `ANTHROPIC_API_KEY` in `.env`), then
  run `make eval-answers`. The results will be copied verbatim into this entry and the README.
- ~~**For the owner:** decide on q09, c07, c08.~~ **Done 2026-12-21 (owner).** The owner checked
  the three keys against the guide (the fees were right) and split the shorthand values so the
  wording of an answer no longer matters: q09 `["0.5%", "KES 2,000"]`, c07 `["5%", "100"]`, c08
  `["6%", "KES. 200"]`, each now `"status": "reviewed"`. The owner made the edit in `eval/`;
  Claude did not. A new test, `test_every_answer_key_passes_its_own_check`, fails if any key's own
  `expected_answer` stops matching its `expected_values`. The report-writer test now uses its own
  example of a broken key instead of the real q09. Known limit: c07's `"100"` has no currency
  because the guide gives none, so an answer mentioning 100 for another reason would also match.
- Confirm the end-to-end diagram ("From the guide to an answer") renders on GitHub.
- The milestone 0 review of the transcript and eval keys is still pending.

## Questions you could be asked

Short answers; the [explainer](../explainer.md) has more.

**How do you score answers without a model as judge?**

Each question lists the values a correct answer must contain. Both sides are normalised ("KES.", "Kshs" and "KES" become one form; "1 ,750", "1,750" and "1750.00" become 1750) and matched, never inside a longer number. Fees match or they don't.

**What is the full-context baseline and why include it?**

Sending the whole guide (about 7,600 tokens per request) instead of retrieving 8 chunks (about 1,600). It is the simplest possible design; retrieval has to be more accurate, or as accurate and cheaper, to earn its place.

**What did you find before spending anything?**

A matcher bug ("KES 5,500" matched inside "KES 55,000"), a decimals bug, and three answer-key entries whose own expected answer fails their check. The key was not edited; the report flags them for the owner.

**Why not tune the prompt until the scores are good?**

With 30 questions and no held-out set, tuning to these scores would fit the test set and the numbers would stop meaning anything. Tuning needs a separate set to confirm on.

**What would a false fallback tell you?**

Depends on its recorded reason: "model said not covered" usually means retrieval missed the section; "amounts not found" means the model stated a figure the check could not back, either an invented fee or a check that is too strict. The report keeps the model's text to tell which.
