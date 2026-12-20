# Runbook

How to run the deployed tariff-rag service: set it up, deploy, check, roll back, change the key
and limits, and what to do when something goes wrong. Why it is built this way is in
[build log 05](build-log/05-deploy.md) and DECISIONS 013.

## The service at a glance

| | |
|---|---|
| What runs | One Docker container: the API and the web page (`Dockerfile`) |
| Where | Render, web service `tariff-rag`, region Frankfurt, defined in `render.yaml` |
| Deploys | Automatically, when a commit lands on `main` and CI passes |
| Health check | `GET /health` (never calls Claude, costs nothing) |
| Secrets | `ANTHROPIC_API_KEY`, set in Render's dashboard only, never in git |
| Settings | `TARIFF_DAILY_BUDGET_USD` (2.00), `TARIFF_RATE_LIMIT_PER_MINUTE` (10), `TARIFF_BEHIND_PROXY` (1) |
| Logs | Render dashboard, the service's Logs tab: one JSON line per question |

What the container holds: the code, the web page, the transcript, the embedding model and the
precomputed chunk vectors. It does not hold the PDF, `.env`, the eval sets or the tests.

**Free-plan behaviour to expect** (measured with the same CPU and memory limits, build log 05):

- About 345 MB of the 512 MB memory in use.
- After 15 minutes without traffic the service sleeps. The next visitor waits for Render to wake
  it (about a minute) plus the app's startup (about 3 minutes at 0.1 CPU). Later questions don't
  wait.
- Each question spends about 6 seconds embedding on 0.1 CPU, before the Claude call.
- Render may restart a free service at any time. A restart resets the in-app daily spending
  count and the rate limit, which is why the Anthropic Console limit below is the real ceiling.

## First-time setup (owner)

Done once. Steps 1–2 are in the Anthropic Console, 3–6 in Render.

1. **Create an API key just for this deployment** in the Anthropic Console, named for example
   `tariff-rag-render`. A separate key can be revoked without affecting anything else.
2. **Set a spend limit** on the workspace that key belongs to (Console settings, limits). This is
   the hard ceiling: unlike the in-app cap, it survives restarts. A monthly limit of a few dollars
   is plenty for a demo.
3. Sign in to Render with GitHub and give it access to the `tariff-rag` repository.
4. **New → Blueprint**, choose the repository. Render reads `render.yaml` and shows the
   `tariff-rag` web service.
5. When asked for `ANTHROPIC_API_KEY`, paste the key from step 1. Render stores it as a secret.
6. Apply. The first build takes several minutes (it downloads the embedding model and embeds the
   chunks). The service is live once its health check passes; Render shows its URL, something
   like `https://tariff-rag-xxxx.onrender.com`.

Then run the checks in [Verify a deploy](#verify-a-deploy).

## Deploy

Merge a pull request into `main`. That is the whole procedure:

1. CI runs on the merge commit: tests, then the Docker image is built, run at 512 MB and
   smoke-tested.
2. When CI passes, Render builds the image and starts it (`autoDeployTrigger: checksPass`).
3. Render sends traffic to the new version only after its `/health` passes; until then the old
   version keeps serving. A version that never becomes healthy is cancelled after 15 minutes and
   the old one keeps running.

To deploy without a code change (for example after changing a setting), use **Manual Deploy →
Deploy latest commit** in the service's dashboard.

## Verify a deploy

From a checkout:

```bash
make smoke URL=https://tariff-rag-xxxx.onrender.com           # free: health, page, a chunk, validation
make smoke URL=https://tariff-rag-xxxx.onrender.com ARGS=--ask  # also one real question, about $0.01
```

Every line should say PASS. The first request may take minutes if the service was asleep; the
script waits up to 3 minutes for `/health`. The `INFO  Claude key` line must say `set`; if it says
`not set`, the `ANTHROPIC_API_KEY` secret is missing in Render (see Rotate the API key).

Then open the URL in a browser and ask one question the guide covers and one it doesn't.

## Roll back

Fastest: in the service's dashboard, open the list of past deploys and redeploy the last good one
(Render's rollback). This restores the old code while `main` still has the bad change, so follow
with a fix:

1. `git revert <bad commit>` on a branch, open a pull request, merge it. CI and Render deploy the
   revert like any other change.
2. Note what happened in the build log.

Note: with automatic deploys on, the next merge to `main` deploys `main` again, bad change and
all, unless it was reverted.

## Rotate the API key

Do this if the key may have leaked, or routinely.

1. Create a new key in the Anthropic Console (same workspace, so the spend limit applies).
2. In Render: the service's **Environment** settings, replace `ANTHROPIC_API_KEY`, save. Render
   redeploys with the new value.
3. `make smoke URL=... ARGS=--ask`: the answer must not be a 503.
4. Delete the old key in the Console.

Never put the key in git, a pull request, an issue or a chat message.

## Change the limits

The daily budget and rate limit are in `render.yaml`. Change them there in a pull request, so the
change is reviewed and recorded; Render applies them on the next deploy. For an emergency (a
traffic spike), change them in the dashboard's **Environment** settings, which redeploys, then
copy the change into `render.yaml` so git stays the record.

| Setting | Meaning | Default |
|---|---|---|
| `TARIFF_DAILY_BUDGET_USD` | Estimated Claude spend per UTC day before `/ask` returns 503 | 2.00 |
| `TARIFF_RATE_LIMIT_PER_MINUTE` | Questions per client per minute before 429 | 10 |
| `TARIFF_BEHIND_PROXY` | Count clients by the address Render's proxy appends to `X-Forwarded-For` | 1 |

## Read the logs

Render dashboard, **Logs**. Each question is one JSON line, for example:

```json
{"event": "ask", "request_id": "3f9a1c2b7d10", "status": 200, "latency_ms": 4210,
 "question": "How much is the annual rental for a large locker?", "fallback": false, ...}
```

Useful fields: `status`, `fallback_kind`, `reason` (why an answer fell back), `cost_usd`,
`error` (on 503s). Long numbers in questions are already masked as `[number]`; client IP
addresses are not logged. The `X-Request-ID` header a user sees matches `request_id`.

## When something goes wrong

**Every question gets "Service unavailable" (503).** Look at the `error` field in the logs:

| `error` | Cause | Fix |
|---|---|---|
| `daily budget reached` | The in-app cap was reached | Wait for the UTC day to roll over, or raise `TARIFF_DAILY_BUDGET_USD` if the traffic is real |
| `AuthenticationError`, `PermissionDeniedError` | The key is wrong, revoked or out of credit | Check the key and the Console's billing and limits; rotate if needed |
| `claude rate limit` | Anthropic's rate limit for the account | Usually passes; check the Console's limits if it persists |
| `APIConnectionError`, `InternalServerError` | Network or Anthropic outage | Check Anthropic's status page; nothing to fix locally |
| `TypeError` with a traceback | No key at all | Set `ANTHROPIC_API_KEY` in Render |

**Users see "Too many questions" (429).** One client passed the per-minute limit. Expected under
abuse. If real users share one address (an office network), raise the limit.

**The page loads but answers are slow.** On the free plan, about 6 seconds of each question is
embedding on 0.1 CPU, and Claude takes a few seconds more. The Starter plan (0.5 CPU) cuts the
embedding to about 0.3 seconds.

**The first visit takes minutes.** The free service was asleep. Expected; see above. Upgrading to
Starter keeps it awake.

**A deploy fails.** Open the deploy's log in Render:

- Build failed: the same image builds in CI, so compare with the CI run for that commit.
- `StaleIndexError` at startup: the saved chunk vectors don't match the chunks. The image builds
  the index from the transcript it contains, so this points to a changed build step; rebuild
  without cache (**Manual Deploy → Clear build cache & deploy**).
- Health check never passes: the app did not start in time or crashed; the log shows why.

**Spend is higher than expected.** Check the Console's usage first: it is the real bill. The
in-app cap resets on every restart, so on the free plan it is not a guarantee. Lower the Console
limit, lower `TARIFF_DAILY_BUDGET_USD`, or rotate the key to stop all calls at once.

## Costs

| Item | Cost |
|---|---|
| Render free web service | $0 (750 instance hours a month per workspace; sleeping time does not count) |
| Render Starter (if upgraded) | $7 a month, always on, 0.5 CPU, 512 MB |
| Claude, per question | about $0.006 of input (about 1,600 tokens at $4 per million) plus output; output not yet measured |
| Hard ceiling | the spend limit set in the Anthropic Console |

## Checking that clients can't dodge the rate limit

The rate limit takes the client's address from the last entry of `X-Forwarded-For`, on the
reasoning that Render's proxy appends the address it saw. Render's docs don't describe the header,
so check it once after the first deploy (costs one Claude call, about $0.01):

1. Set `TARIFF_RATE_LIMIT_PER_MINUTE` to `1` in the dashboard and wait for the redeploy.
2. Run, within a minute:
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" https://.../ask -H 'content-type: application/json' \
     -d '{"question":"locker rental?"}'
   curl -s -o /dev/null -w "%{http_code}\n" https://.../ask -H 'content-type: application/json' \
     -H 'X-Forwarded-For: 9.9.9.9' -d '{"question":"locker rental?"}'
   ```
   The first should be 200, the second **429**: the made-up address was ignored. A second 200
   means Render passes the client's header through as the last entry; record it in the build log
   and rely on the spending caps.
3. Set the limit back to `10`.
