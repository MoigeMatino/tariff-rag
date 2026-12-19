# 01. Answer generation with citation checks

Started 2026-12-19. Status: in progress.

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

_To be filled in as steps land._
