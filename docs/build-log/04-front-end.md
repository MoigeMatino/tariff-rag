# 04. Front end

Started 2026-12-19. Status: planned. Branch `m4-web`.

## Plan

Written before starting and approved by the owner.

**Goal:** a web page where anyone can ask a question about NCBA's tariff guide, read the answer,
and check each figure against the source text it came from.

**What the page shows** (one page at `/`, served by the API):

- The edition in the header, from `GET /health`, so readers know which guide answers come from.
- A question box with a counter for the 500-character limit, an Ask button that is disabled while
  a request runs, and three or four example questions that fill the box when clicked.
- The answer, with each citation as a small button (for example "Current accounts, p.1").
  Clicking one loads `GET /chunks/{id}` and shows the exact source text under the answer.
- Each fallback kind gets its own plain message and look, so "the guide does not cover this" does
  not read as an error: `not_covered` (the guide does not cover it), `declined` (the question was
  not answered) and `unverified` (the answer could not be checked against the guide, so it is not
  shown).
- Clear error states: 429 says how many seconds to wait (from `Retry-After`), 503 says the service
  is unavailable, 422 shows the validation message.
- A footer note: answers come from the published guide; confirm with NCBA before acting on them.

**How:**

- Plain HTML, CSS and JavaScript in `web/`, served by FastAPI's built-in `StaticFiles`. No build
  step, no Node, no new dependencies.
- Same origin as the API, so no CORS configuration.
- Model output and chunk text go into the page with `textContent`, never `innerHTML`, so nothing
  in an answer can inject markup or script.
- A Content-Security-Policy header limits the page to its own scripts and styles.
- Accessibility: a labelled input, everything usable from the keyboard, an `aria-live` answer area
  so screen readers announce it, and a layout that works on a phone.

**Tests:** pytest checks that `/` and the static files are served with the security headers, and
that `/ask`, `/chunks` and `/health` still work alongside them. No JavaScript unit tests: they
would need a Node toolchain. Instead a manual check with `make serve`: without credentials `/ask`
returns 503, which exercises the error path; the answer and citation display is checked once
against the tests' fake Claude client through an uncommitted scratch script. The owner does the
real check in a browser once credentials are set up.

**Not in scope:** highlighting the cited region on an image of the poster. The API returns the
region, but showing it needs the PDF or page images, and the PDF stays out of the repository.

**Docs:** this entry, DECISIONS 012, the README (front end section, diagrams, run instructions).
