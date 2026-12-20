# 05. Docker and deployment

Started 2026-12-20. Status: in progress. Branch `m5-deploy`.

## In plain words

This step puts the assistant on the internet. It is packaged into a container (a sealed bundle of
the program and everything it needs), and Render, a hosting service, runs that container at a
public web address and redeploys it whenever a change is merged. Before that could work, the
program had to be slimmed down: it needed about 740 MB of memory, and Render's small servers have
512 MB. The fix was to do the heavy preparation once, when the container is built, instead of every
time the program starts. The step also adds a runbook, the operating manual for the live service:
how to deploy, check, roll back, change the API key and handle problems.

## Plan

Written before starting and approved by the owner (2026-12-20), with the Render free plan as the
target for now.

**Found before planning:** the app used about 740 MB and took about 25 seconds to start, measured
locally with `make serve`. Render's free and cheapest paid instances have 512 MB. Where the memory
goes (`/proc/self/status`, one process each):

| What is loaded | Memory | Time |
|---|---|---|
| App without the embedding model (BM25) | 104 MB | 5.5 s |
| Embedding model loaded, one question embedded | 338 MB | 7.6 s |
| Embedding model loaded, all 55 chunks embedded at startup | 715 MB | 24 s |

Embedding the 55 chunks at every startup costs about 380 MB and 17 seconds, for the same result
every time.

**Render facts the plan relies on** (Render docs, read 2026-12-20): the free instance has 0.1 CPU
and 512 MB, sleeps after 15 minutes without traffic and takes about a minute to wake, and may be
restarted at any time; Starter is $7 a month with 512 MB; the app must listen on `PORT` (default
10000) on `0.0.0.0`; a deploy only receives traffic once its health check passes. The docs do not
say how the client's IP address is forwarded.

**Steps:**

1. **Precomputed index.** `make index` embeds the chunks once and writes the vectors with a stamp
   (model name, a hash of the chunks). At startup the app loads them and refuses to start if the
   stamp does not match the current chunks, so it can never serve a stale index. Without an index
   file (local development) it embeds at startup as before. Tests for both.
2. **Dockerfile.** Python 3.12 slim, `uv sync --frozen --no-dev`, the embedding model and the
   index built into the image, a non-root user, `PORT` from the environment. A `.dockerignore`
   keeps `.env`, the PDF, `.venv` and `.git` out of the image.
3. **Local check:** the container capped at 512 MB; startup time, memory under load and image size
   recorded; a smoke test against it.
4. **CI:** a job that builds the image and checks `/health`, so a broken Dockerfile cannot merge.
5. **Render:** a `render.yaml` blueprint (Docker, free plan, `/health` health check, deploy when CI
   passes on `main`, limits as environment variables, the API key as a secret set in the
   dashboard, never in git).
6. **Client IPs:** uvicorn's proxy headers, so the rate limit counts real users rather than
   Render's proxy; document what can and cannot be trusted.
7. **Spending, three layers:** the per-client rate limit; the in-app daily cap, which lives in
   memory and resets when the free instance restarts; and the hard ceiling, a separate Anthropic
   API key for this deployment with a spend limit set in the Anthropic Console.
8. **Smoke test:** `make smoke URL=...` checks `/health`, the page and `/chunks`; `--ask` also
   asks one real question (about a cent).
9. **`docs/runbook.md`:** deploy, verify, roll back, rotate the key, change limits, read logs,
   budget reached, service down.
10. **Docs:** this entry, DECISIONS 013, README deployment section and live URL, the explainer.

**The owner's part:** a Render account, connecting the repository through the blueprint, creating
the deployment API key and pasting it into Render, and setting the Console spend limit. The deploy
itself waits on the key.

**Dependencies:** none new.
