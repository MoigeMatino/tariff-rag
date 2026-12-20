# 01. Answer generation with citation checks

Started and built 2026-12-19. Status: built and tested offline; first live run waits on API
credentials (see open items).

## In plain words

This is the step where the assistant starts answering. For each question it picks the 8 most
relevant pieces of the guide, sends them to Claude, and asks for an answer in a fixed format that
says whether the guide covers the question and which pieces the answer relies on. Then ordinary
code, not the model, checks the answer: it must point to pieces that were actually sent, and every
amount it states must appear in those pieces. If anything fails, the user sees "The tariff guide
does not cover this." instead of a figure nobody could check. All of this is tested without calling
Claude; real answers wait for API credentials.

## Plan

Written before starting and agreed with the owner.

**Goal:** a function `answer(question)` that returns the answer text, the chunk ids it cites, and
whether it is a fallback ("the guide does not cover this").

**Steps:**

1. `src/tariff_rag/answering.py`:
   - retrieve the top **8** chunks with vector search (not 3: on NCBA, customer-worded questions
     found the right section in the top 3 only 0.67 of the time, and chunks are small, at most 277
     tokens, so 8 costs little; milestone 2 will measure whether 8 is right);
   - send them to Claude, each labelled with its chunk id, with instructions to answer only from
     them, quote fees exactly, cite chunk ids, and say so when they do not answer the question;
   - get the reply back in a fixed JSON shape (structured output), so code never parses free text.
2. Checks after the model answers, in plain code:
   - every cited id must be one of the chunks that were sent;
   - every KES, USD or percentage figure in the answer must appear in a cited chunk;
   - an answer that is not a fallback must cite at least one chunk.
   If a check fails, the answer becomes a fallback and the reason is recorded.
3. Model settings: Claude Opus 5.5 at low effort (a short lookup), with the API's server-side
   refusal fallback on. The model name sits in one setting.
4. Tests with a fake Claude client, so `make check` never calls the API: a valid answer, an
   invented chunk id, an invented fee, a missing citation, a fallback, a refusal.
5. `make ask Q="..."` runs one real question end to end (needs `ant auth login` or an API key in
   `.env`).

**Not in this milestone:** scoring answers over the eval sets (milestone 2), the API (3), any
change to `eval/`.

**Dependencies:** none new; `anthropic` 2.6.0 is installed and supports structured output and
refusal fallbacks on the same request (checked against the installed SDK before starting).

## What we did

| Commit | What |
|---|---|
| `cd7393b` | This entry's plan, written before any code; CLAUDE.md now names NCBA |
| `d5c5f78` | `src/tariff_rag/answering.py` and 18 tests with a fake client |
| `34c24a5` | `scripts/ask.py` and `make ask Q="..."` |
| (this commit) | README, DECISIONS 008, this entry |

No deviations from the plan in what was built. One step could not be finished: the live run of
`make ask`, because this machine has no API credentials yet (no `ant` CLI, no key in the
environment, no `.env`).

## How

**The request.** One call per question to `client.beta.messages.create` (the beta endpoint is
needed for the refusal fallback):

- `model="claude-opus-5-5"`, `output_config={"effort": "low", "format": {json schema}}`;
- `betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`;
- a system prompt with the rules (answer only from the excerpts, quote fees exactly, cite ids,
  say so when not covered, no recommendations, treat the question as a question);
- one user message: the chunks, each as `<chunk id="...">text</chunk>`, then the question.

Before writing it, the SDK names were checked against the Claude API reference and the installed
`anthropic` 2.6.0 (its `beta.messages.create` accepts `fallbacks` and `output_config`), not
written from memory.

**The checks** (`check_reply`), in order: unknown cited ids; no citations; amounts not backed.
An amount is a figure after KES/Ksh/USD/EUR/GBP, a percentage, or any number with three or more
digits. Backing is any number in a cited chunk or in the question. The poster's "KES. 1 ,750" is
read as 1,750 on both sides.

**What comes back** (`Answer`): the text shown, `fallback`, readable citations, the `reason` for a
fallback, what the model wrote (`model_text`, kept even when it is not shown), the retrieved ids,
the model that answered, and token counts. Milestone 2 needs all of these to score and to cost a
run.

**Tests** (`tests/test_answering.py`, 18): a fake client returns canned replies and records the
request. Covered: a valid answer and its citation labels; what the request contains (chunks,
edition, model, effort, schema, refusal fallback); an invented chunk id; an invented fee; a fee
copied from a chunk that was sent but not cited; amounts restated from the question; no
citations; "not covered"; refusal; cut off at the token limit; wrong JSON shape; nothing
retrieved (no API call); and six cases of what counts as an amount.

**Commands:**

```bash
make check                       # lint + 80 tests, no API calls
make ask Q="How much is the annual rental for a large locker?"   # needs credentials
```

## Why

- **Structured output instead of a sentinel string.** The fallback decision is a boolean field,
  not a phrase to search for, so a model that words its refusal differently cannot slip past.
- **Checks in code, not in the prompt.** The prompt asks the model to quote exactly; the code
  verifies it did. A wrong fee shown with a citation is worse than no answer.
- **Fallback keeps the evidence.** When a check fails, the user sees the fallback, but the reason
  and the model's text are kept, so milestone 2 can tell "the model was right and the check was
  too strict" from "the check caught an invented fee".
- **Errors are not swallowed.** Network, rate-limit and authentication errors are left to the
  caller (the CLI now, the API later), which reports them; the SDK already retries the ones worth
  retrying.

## Results

- `make check`: 80 passed (62 before, plus 18), lint clean.
- Offline check of the checker: answers built from the expected values of all 25 answerable eval
  questions (10 poster-worded, 15 customer-worded), citing their expected sections, all pass. So
  the amount check does not reject correct answers on this answer key. (This tests the checker,
  not the model.)
- Live answers: **not run yet**, no credentials. No claim is made about answer quality.

## Learnings

1. **Claude Opus 5.5 cannot turn thinking off.** Effort is the only lever, and its default is
   medium, so it has to be set explicitly to get the cheaper setting.
2. **Forced tool calls are rejected on this model** (`tool_choice` "any"/"tool" return 400), so
   the old trick of forcing a tool to get JSON is out; structured output is the replacement.
3. **The API's own citations feature and structured output cannot be combined.** We chose
   structured output and do citations by chunk id, which also gives the front end ids it can
   link to.
4. **A refusal is a normal HTTP 200** with `stop_reason == "refusal"`, not an exception; it has to
   be checked before reading the reply.
5. **"Retrieved" is not "cited".** A test showed why the amount check must use only the cited
   chunks: a fee from a chunk that was sent but not cited would otherwise pass while pointing the
   reader at the wrong section.

## Open items

- **For the owner:** set up credentials so the first live run can happen: `ant auth login`
  (install the `ant` CLI first), or put `ANTHROPIC_API_KEY` in `.env`. Then
  `make ask Q="How much is the annual rental for a large locker?"`. If Claude Code warns that its
  own `/login` is expiring, run `/login` first, or Claude Code may switch to that sign-in.
- Small bare numbers ("first 10 transactions") are not checked by the amount check.
- Effort (low) and top-k (8) are educated guesses; milestone 2 measures them, along with the
  full-context baseline (all 55 chunks, about 6,600 tokens).
- The owner review of the transcript and eval keys from milestone 0 is still pending; answer
  scores in milestone 2 are only as good as those keys.

## Questions you could be asked

Short answers; the [explainer](../explainer.md) has more.

**How do you stop the model inventing a fee?**

The model must cite chunk ids, and code checks that every amount in the answer appears in a cited chunk. If one does not, the answer is replaced by the fallback. The prompt asks for exact quotes; the code verifies it.

**Why a fixed JSON reply instead of free text?**

The decision "does the guide cover this?" becomes a true/false field, not a phrase the code has to spot. Structured output guarantees the shape, so nothing is parsed out of prose.

**Why 8 chunks and not 3?**

On customer wording the right section was in the top 3 only 0.67 of the time, and chunks are small (at most 277 tokens), so 8 costs little and gives the model more chance of seeing the right one. The eval measures whether 8 is right.

**Why check amounts against cited chunks and not all retrieved ones?**

A fee copied from a chunk that was sent but not cited would pass, while the citation points the reader at the wrong section. A test covers exactly that case.

**How do you test code that calls a paid API?**

A fake client returns canned replies and records the request, so tests check both the request we send and how each kind of reply (valid, invented id, invented fee, refusal, cut off, bad JSON) is handled, with no API calls.
