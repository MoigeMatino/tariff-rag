# 03. API endpoints

Started 2026-12-19. Status: in progress. Branch `m3-api`, merged through a pull request (the
first milestone to use one; DECISIONS 010).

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

_To be filled in as steps land._
