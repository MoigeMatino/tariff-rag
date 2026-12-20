# 05. Docker and deployment

Started and built 2026-12-20. Status: built and tested in a container with Render's limits; the live
deploy waits on the owner's Render account and API key. Branch `m5-deploy`.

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

## What we did

| Commit | What |
|---|---|
| `c60f5bc` | This entry's plan |
| `2536e73` | Precomputed index: `src/tariff_rag/index.py`, `make index`, the app loads it at startup; 6 tests |
| `9455c8f` | `Dockerfile` (two stages, model and index built in, non-root) and `.dockerignore` |
| `63fdf87` | Rate limit counts clients by the last `X-Forwarded-For` entry behind a proxy; 3 tests |
| `b01b3e2` | `make smoke` (`scripts/smoke.py`) and `render.yaml` |
| `313134e` | CI job: build the image, run it at 512 MB, smoke-test it |
| `16ded41` | Runbook, DECISIONS 013, README, explainer, this entry |
| `b01abff` | `make smoke` waits for the service to start (CI caught it) |

Deviations from the plan:

- **Step 6 changed after a test.** The plan was uvicorn's `--proxy-headers`. Testing it in the
  container showed it trusts the first `X-Forwarded-For` entry, which a client writes, so the rate
  limit could be dodged. The app now reads the last entry itself and uvicorn's handling is off.
- **Two problems found and fixed in the container:** the downloaded model files were readable by
  root only, so the non-root user could not read one of them (fixed with `chmod` at build); and
  the pyproject description still named Co-op Bank.
- **The first CI run of the Docker job failed.** The smoke test ran the instant the container
  started and got "connection reset" while the app was still loading. Locally I had waited for
  `/health` with a shell loop before running it, so I never saw this. `make smoke` now waits for
  `/health` (up to 5 minutes, `--wait`), which also covers waking a sleeping Render service.
- **Not done: the live deploy and the steps after it** (smoke test against the real URL, the
  forwarded-address check). They need the owner's Render account and API key.

## Why

The main choices are in DECISIONS 013. In short:

- **Precompute rather than buy memory.** The chunk vectors are the same on every start; computing
  them once at build time costs nothing at runtime and removed half the memory.
- **Measure under the real limits.** Docker's `--memory 512m --cpus 0.1` gives the free plan's
  budget on a laptop, so the numbers below are what Render's free plan should see, before paying
  for or signing up to anything.
- **CI builds the deployable image.** Render deploys only after CI passes (`checksPass`), so a
  change that breaks the image, or makes it fail its smoke test at 512 MB, never reaches users.
- **The client address from the proxy's entry.** A rate limit a client can reset by writing a
  header is not a limit.

## How

```bash
make index                                   # vectors into data/index/ (gitignored)
docker build -t tariff-rag:local .           # about 4 minutes from cold, model download included
docker run -d --name t --memory 512m --memory-swap 512m --cpus 0.1 -p 18080:10000 tariff-rag:local
make smoke URL=http://localhost:18080        # health, page and its policy, a chunk, validation
docker stats --no-stream t                   # memory
```

Startup was broken down by timing each step inside the container (imports, transcript, model
load, index load, first queries) at 1, 0.5 and 0.1 CPU. The forwarded-address behaviour was tested
by running the container with a limit of 1 question a minute and sending requests with different
`X-Forwarded-For` values: a repeat from the same client must get 429, a different client must not,
and a forged first entry must not help.

## Results

`make check`: 133 passed (124 before, plus 9), lint clean.

**Memory and startup, before and after precomputing** (local, full CPU):

| | Memory | Startup |
|---|---|---|
| Embedding all chunks at startup | about 740 MB | about 25 s |
| Loading the precomputed index | 352 MB (355 MB after 5 questions) | 6.4 s |

**In the container, with Render's limits** (512 MB):

| | 0.1 CPU (free) | 0.5 CPU (Starter) | 1 CPU |
|---|---|---|---|
| Startup, total | 193.6 s | 30.5 s | 18.7 s |
| of which `import anthropic` | 96.5 s | 17.1 s | 11.0 s |
| of which loading the ONNX model | 51.5 s | 6.7 s | 3.5 s |
| Embedding one question | 5.5–7.0 s | 0.3 s | 0.1–0.2 s |
| Memory in use | 345 MB | | |

The Anthropic SDK (version 2.6.0) imports about 2,800 modules, mostly type definitions; it takes
6–9 seconds even on a laptop. Our code cannot shrink it.

**Image:** 934 MB. It holds the PDF libraries (only needed to build the transcript) as well as the
model; slimming it is a follow-up.

**Smoke test in the container** (0.1 CPU, 512 MB): all checks passed:

```
PASS  health: 200 in 0.0s {"status":"ok","edition":"NCBA TARIFF/05/26","chunks":55,"model":"claude-opus-5-5","retriever":"vector: BAAI/bge-small-en-v1.5"}
PASS  page: 200 in 0.2s, 3015 bytes
PASS  page policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
PASS  chunk: 200 in 0.1s
PASS  blank question rejected: 422 in 0.2s, no Claude call
```

Inside the container: user `app` (uid 10001), no `.env`, no PDF. The container's log shows the
per-question JSON line with the number masked:

```
{"event": "ask", "request_id": "bdd3d5b61295", "status": 503, "latency_ms": 54, "question": "locker fee for account [number]?", "error": "TypeError"}
```

(503 with `TypeError`: no API key in the container, as the runbook's table describes.)

**CI** (pull request #4): `check` passed; `docker` (build, run at 512 MB, smoke test) failed on
its first run (below) and passed after the fix, in 49 seconds with the build cache.

**Forwarded addresses** (limit 1 a minute; 503 means "passed the limit, then no API key"):

| Request | uvicorn `--proxy-headers` | App reads the last entry |
|---|---|---|
| `1.1.1.1` | 503 | 503 |
| `1.1.1.1` again | 429 | 429 |
| `9.9.9.9, 1.1.1.1` (forged first entry) | **503: limit dodged** | 429 |
| `2.2.2.2` (another client) | 503 | 503 |

## Learnings

1. **Measure memory before choosing a host plan.** The app had never been measured; at 740 MB it
   would have crashed on deploy with a vague out-of-memory restart loop. Breaking it down step by
   step pointed straight at the fix.
2. **Work that gives the same result every time belongs in the build.** The chunk vectors only
   change when the transcript or model does, and the stamp makes that dependency explicit.
3. **Docker can imitate the host's limits.** `--memory` and `--cpus` showed the free plan's
   3-minute startup on a laptop, before any account existed.
4. **Library imports can dominate a cold start.** Half of the startup at 0.1 CPU is importing one
   SDK. Startup on small machines is worth profiling, not guessing.
5. **The common proxy setting was the unsafe one here.** Trusting every proxy hop, which is easy
   to copy from examples, let a client choose its own address. Testing the attack took one minute.
6. **A check that passes only with a manual step is not a check.** The smoke test relied on me
   waiting for startup by hand; CI, which doesn't, failed it straight away.
7. **Run as the user production runs as.** The root-only model files would have gone unnoticed
   in a container running as root.

## Open items

- **Decided (owner, 2026-12-20): the free plan.** The first visitor after 15 idle minutes waits
  about 4 minutes and each question spends about 6 seconds embedding; the web page now explains
  the wait when an answer is slow. Moving to Starter ($7 a month) later is one line in
  `render.yaml`.
- **Owner:** the first-time setup in the [runbook](../runbook.md): a dedicated API key with a spend
  limit, a Render account, the blueprint, the key as a Render secret.
- **After the first deploy:** `make smoke URL=... ARGS=--ask`, the forwarded-address check in the
  runbook, and the live URL into the README. I can run these once the URL exists.
- **Follow-ups:** drop the PDF libraries from the image; if the answer eval shows the whole guide
  is as accurate as retrieval, drop the embedding model too (about 100 MB, much faster start).
- Still open from earlier milestones: the live answer eval, the owner's review of the transcript
  and answer keys, and a real answer in the web page.

## Questions you could be asked

Short answers; the [explainer](../explainer.md) has more.

**Why Docker?**

The image is the exact thing that runs: the same Python, libraries, model and data on a laptop,
in CI and on Render. CI builds and tests the same image Render deploys.

**The app didn't fit in 512 MB. What did you do?**

Measured each step. Embedding all 55 chunks at startup cost about 380 MB and 17 seconds, for the
same vectors every time. I moved that to image build time and saved the vectors with a stamp; the
app now uses about 345 MB.

**What stops the app serving out-of-date vectors?**

The stamp: the model name and a hash of every chunk. At startup the app compares it with the
chunks it is about to serve and refuses to start on a mismatch, instead of quietly retrieving the
wrong chunks.

**Why does the free plan start so slowly, and what would you do about it?**

A tenth of a CPU, and importing the Anthropic SDK alone takes about 97 seconds there. Options:
the $7 plan (30 seconds, and it never sleeps), or a lighter image. It's a cost decision, one line
in `render.yaml`.

**How did you secure the rate limit behind a proxy?**

The usual uvicorn setting trusts the first `X-Forwarded-For` entry, and a test showed a client can
forge it to reset its limit. The app uses the last entry, the one Render's proxy adds. Tests check
that a forged entry is ignored.

**How do you control cost in production?**

Three layers: 10 questions a minute per client, an in-app daily cap, and a spend limit on the
deployment's own API key. Only the last survives restarts, so it is the real ceiling.

**How do you roll back a bad deploy?**

A version that never passes its health check never gets traffic. For one that does, redeploy the
previous version from Render's deploy history, then revert the commit through a pull request so
`main` matches.
