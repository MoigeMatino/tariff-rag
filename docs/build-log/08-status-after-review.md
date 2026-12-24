# 08: Status brought up to date after an outside review

Date: 2026-12-24.

## In plain words

An outside review of Agatha's personal site noticed that this README and the site disagreed: the
README said 167 tests and "not live yet"; the site said 169 tests and deployed. The site was right.
The README now says what's true: built and tested, deployed on Render, and waiting only for the
production API key before it answers questions.

## Plan

Check the facts against the running system, not against either document, then make the README and
the explainer agree with them.

## What was done, why and how

- **Checked:** `uv run pytest --collect-only` collects 169 tests; `/health` on Render returns
  `status: ok` with `claude_key: false`; `POST /ask` returns 503 with "The answering service isn't
  set up yet. Please try again later." That message is the intended behaviour without a key.
- **README:** the status note, the Service and Quality rows of "Status and roadmap", and the
  "Not done yet" list. **Explainer:** the test count.
- No code, eval sets or source hashes changed.

## What was learned

Status written in more than one place drifts. The site's project card had been updated as the
deployment moved on; this README hadn't. When the key goes in and the answer eval runs, update the
README, the explainer and the site card together.

## Questions you could be asked

- **Is it live?** The service is deployed and healthy. It won't answer questions until the API key
  is added; it says so plainly instead of failing silently.
- **How many tests, and do they call Claude?** 169, run offline in about two seconds with a fake
  Claude client.
