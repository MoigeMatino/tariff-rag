# 03. API endpoints

Started and built 2026-12-19. Status: done. Branch `m3-api`, merged through pull request #1 (the
first milestone to use one; DECISIONS 010).

## In plain words

This step puts the assistant behind a web address, so other programs (and next, a web page) can
use it. It offers three operations: ask a question, fetch the guide text behind a citation, and
report whether the service is healthy. It is protected for running in public: questions have a
length limit, each user can ask only so many per minute, and it stops calling Claude once the day's
estimated spend reaches a cap. When something goes wrong, users get a plain "try again later" while
the details go to a log, and account or phone numbers typed into questions are masked in that log.

## Plan

Written before starting and approved by the owner, together with adding `httpx` as a dev
dependency and switching to a branch and pull request per milestone.

**Goal:** serve the answering pipeline over HTTP, ready for the front end (milestone 4) and a
public deploy (milestone 5).

**Endpoints** (`src/tariff_rag/api.py`, FastAPI):

| Endpoint | Does |
|---|---|
| `POST /ask` | `{"question": "..."}` in; answer, fallback flag, citations (chunk id, section, label), a short fallback reason and a request id out. 422 for a blank question or one over 500 characters. The model's raw text and token counts go to the log, not the response. |
| `GET /chunks/{id}` | a chunk's text, section, page and poster region, so the front end can show the source behind a citation. 404 for an unknown id. |
| `GET /health` | source edition, chunk count, model. Never calls Claude, so health checks cost nothing. |

FastAPI's generated docs at `/docs` come with it.

**Behaviour:**

- The index and the Claude client are built once at startup (stage 2 of the README diagram).
- Claude errors map to clean responses with no internal detail: authentication or connection
  failure gives 503; Claude's rate limit gives 503 with `Retry-After`.
- One JSON log line per request: request id, latency, tokens, cost, fallback and reason. Runs of
  digits in the logged question are masked, so account or phone numbers are not logged.
- Abuse limits, built now so milestone 5 only sets values: a per-IP request limit (429 with
  `Retry-After`) and a daily spending cap (503 once the day's estimated Claude cost reaches it).
  Both are in memory, which is enough for one instance; values come from environment variables.
- `make serve` runs it locally with uvicorn.

**Tests** through FastAPI's TestClient with the fake Claude client and a keyword retriever, so
`make check` still calls no API and downloads no model: each endpoint, validation, error mapping,
log masking, the rate limit and the spending cap.

**Dependencies:** `httpx` added to the dev group (TestClient needs it; it was installed only as
another package's dependency). Nothing else.

**Not in this milestone:** the front end, Docker, deployment, authentication for callers.

## What we did

All on branch `m3-api`:

| Commit | What |
|---|---|
| `a591e5c` | This plan; CLAUDE.md and DECISIONS 010 switch to a branch and pull request per milestone |
| `7c4a4b3` | `httpx` added to the dev dependencies |
| `9404efb` | Fallbacks get a kind (`not_covered`, `declined`, `unverified`); the cost estimate moves into `answering.py` so the API can use it |
| `94e58ea` | `src/tariff_rag/api.py`, `make serve`, 21 API tests |
| (this commit) | README (API section, both diagrams), DECISIONS 011, this entry |

Deviations from the plan: two small additions. Fallbacks gained a `fallback_kind`, so the
response can say why without exposing the checker's reasons; and `/ask` now catches unexpected
errors as well as Claude's, after running the real server showed why (see Results).

## How

**Structure.** `create_app(answerer, chunks, edition, settings, ...)` builds the app from parts
it is given; `create_default_app()` builds the real parts (vector retriever, Claude client,
settings from the environment) and is what uvicorn runs:
`uvicorn --factory tariff_rag.api:create_default_app`. Tests call `create_app` with a fake
Claude client and BM25, so they need neither credentials nor the embedding model.

**`POST /ask`, in order:**

1. Validate: the question is trimmed and must be 1 to 500 characters (pydantic; 422 otherwise).
2. Rate limit: at most N requests per client IP in any 60 seconds (429 with `Retry-After`).
3. Spending cap: if today's estimated spend has reached the budget, 503 without calling Claude.
4. Answer with the milestone 1 pipeline. Claude's rate limit gives 503 with `Retry-After: 30`;
   any other error gives 503. The message is fixed; the cause goes to the log.
5. Add the call's estimated cost to today's spend, log one JSON line, return the answer.

**Logging.** One line per `/ask`: request id, status, latency, the question with digit runs of six
or more replaced by `[number]`, and for answered requests the fallback, kind and reason, model,
tokens, cost, retrieved chunk ids, and the model's text when it was replaced by the fallback.

**Tests** (`tests/test_api.py`, 21): health without a Claude call; an answer with citations and a
request id header; a fallback with its kind and no internal detail; blank and over-long questions
rejected before any call; chunk lookup and 404; five error types mapped to 503 (with
`Retry-After` only for Claude's rate limit); the rate limit stopping and recovering (with a fake
clock); health and chunks not rate-limited; the spending cap stopping calls and resetting the next
day (with a fake date); settings from environment variables; the JSON log line with masking; and
four masking cases.

**Commands:**

```bash
make check     # 116 tests, no Claude calls
make serve     # http://localhost:8000, docs at /docs
```

## Why

See DECISIONS 011. In short: the caller gets plain errors and coarse fallback kinds, the log gets
the detail; the abuse limits exist before any public deploy, as agreed; and the app is built from
parts so that tests run without credentials or model downloads.

## Results

- `make check`: 116 passed (95 before, plus 21), lint clean.
- **Real server, no credentials** (`make serve`, then curl):
  - `GET /health` returned `{"status":"ok","edition":"NCBA TARIFF/05/26","chunks":55,"model":"claude-opus-5-5","retriever":"vector: BAAI/bge-small-en-v1.5"}`.
  - `GET /chunks/safe-deposit-locker-01` returned the locker chunk with its region on the poster.
  - `GET /docs` returned 200.
  - `POST /ask` first returned a bare **500 Internal Server Error**. With no credentials, the SDK
    raises a `TypeError` ("Could not resolve authentication method") when the request is made, not
    one of its API errors, so the error mapping missed it. After the fix it returns the 503 body,
    and the log line reads `{"event": "ask", ..., "status": 503, "question": "Locker fee for
    account [number]?", "error": "TypeError"}`.
  - A blank question returned 422.
- Answers from Claude through the API: not tried yet, no credentials.

## Learnings

1. **Run the real thing, even without credentials.** The fake client could only raise the errors
   the tests chose. The real server, started with no key, raised one nobody predicted.
2. **"Not configured" is not an API error.** The SDK fails before any HTTP request when it has no
   credentials, with a `TypeError`. A public endpoint needs a last-resort handler that answers in
   the same shape as the expected errors.
3. **Build the app from parts.** Passing the answerer, chunks and limits into `create_app` made
   every behaviour testable with fakes, including a fake clock and a fake date for the limits.
4. **Limits belong in the API, values in the environment.** Milestone 5 only has to choose
   numbers, not write code under deadline.

## Open items

- **For the owner:** review and merge the pull request; consider turning on branch protection for
  `main` (require a pull request and passing CI).
- **For the owner, still:** API credentials, so `make ask`, `make eval-answers` and a real
  `/ask` can run; and the eval-key review (q09, c07, c08, and the milestone 0 review).
- Behind a hosting proxy, the client IP comes from `X-Forwarded-For`; uvicorn needs
  `--proxy-headers` and the proxy's address trusted, or every user shares one rate limit.
  Milestone 5.
- The limits are per instance and reset on restart; fine for one instance.

## Questions you could be asked

Short answers; the [explainer](../explainer.md) has more.

**What does the API expose, and why only that?**

Ask a question, fetch a chunk's text, and a health check. The front end needs exactly these; the model's raw text and token counts stay in the log, not the response.

**How do you protect the Claude bill?**

A 500-character limit per question, 10 questions a minute per client, and a daily spending cap estimated from token counts. In production, a spend limit on the Anthropic account is the hard ceiling, because the in-app cap resets on restart.

**Why return 503 for every Claude failure?**

The caller can't fix a bad key, Claude's rate limit or a network error, and detailed error text can leak details of the setup. The cause goes to the log with a request id.

**What bug did the tests miss, and how was it found?**

With no credentials, the SDK raises a TypeError rather than an API error, so the first version returned a bare 500. Running the real server found it; it now returns the 503, and a test covers it.

**Why are the limits in memory instead of Redis?**

One instance is the plan, and in-memory is enough for one. Several instances would each keep their own counts, so the limits would need a shared store then.
