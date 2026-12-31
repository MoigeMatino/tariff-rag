# Decisions

One entry per decision: what we chose, what we rejected, and the evidence. Newest last.

## 001. Keep the retrieval index in memory for v1

Status: accepted

The corpus is one tariff poster, a few hundred rows at most, written once at ingestion and read on
every query. Brute-force cosine similarity over a few hundred vectors plus BM25 over the same rows
fits in memory and needs no infrastructure. The index sits behind a `Retriever` interface so a
database can replace it if the corpus grows.

Rejected: TidesDB, an embeddable key-value storage engine built on an LSM tree and optimised for
write-heavy workloads. Our workload is read-only and we need similarity and keyword search, which
it does not provide. Rejected for now: PostgreSQL with pgvector, which adds a service to run
without a measured need.

## 002. Pin one edition of the tariff guide by hash

Status: accepted

The bank republishes the guide and older editions stay online. Expected answers in the eval are
only valid for one edition. `data/source.json` records the file name, capture date and SHA-256 of
the edition we use, and `make verify-source` fails on any other file. The PDF is not committed to
the repo; it is downloaded from the bank's site.

## 003. Do not trust the PDF text layer as the source of truth

Status: accepted for the Co-op edition (finding). Superseded for NCBA by 007: the NCBA text layer
is healthy. The ingestion approach that follows from it is proposed in 004.

The guide is a single A2 poster exported from Adobe Illustrator. `make inspect` shows:

- 17% of glyphs are drawn more than once at the same position, so extractors read stacked copies.
- Between 10% and 49% of substantial lines repeat, depending on the extractor.
- The Treasury and foreign transfer section is visible on the poster but extracts as runs of
  punctuation in every extractor tested, so text search can never find it.
- Text that is not drawn on the poster is still in the file: a tiered Pesalink table up to
  "200,001-999,999" and a "10th February" date line from an earlier edition. The poster shows a
  different Pesalink table (0-1,000 free, above 1,000 Ksh.20).
- Words containing the "ti" ligature lose those letters ("Transactions" becomes "Transac?ons"),
  so even visible labels like "Pesalink Transactions" fail exact search.

Consequence: a pipeline that chunks extracted text would retrieve fees nobody can see on the
poster and miss sections everybody can see. The ground truth must come from what is rendered.

## 004. Ingest from a checked transcription of the rendered poster

Status: accepted. The principle (a checked transcript is the source of truth) still holds; for
NCBA the transcript is drafted by the extractor in 007 instead of typed by hand.

Follows from 003. The text layer cannot be the source of truth, so the poster is transcribed from
rendered crops into `data/transcript/tariff_guide.json`, one section per table with its region on
the page. Each section starts as `draft` and becomes `verified` only after the owner compares it
with the poster. The transcript records the SHA-256 of the edition it was made from, and loading
fails on a mismatch.

The text layer is still used as a cross-check: `make crosscheck` searches each table's region for
the amounts in that table. On the first transcript, every amount in the four readable tables was
found and none of the six Treasury amounts were, which matches 003.

Rejected: chunking text extracted with pdfplumber or PyMuPDF, for the reasons in 003. Rejected for
now: OCR of the rendered poster, which adds a dependency and its own errors, for a corpus small
enough to transcribe and check by hand.

Known limit: the transcript is written by the same assistant that drafts the eval answers, so the
owner's review of both is the independent check. Until then, no result counts.

## 005. Chunk by table, write rows as column-value pairs

Status: accepted

Fee tables lose their meaning when a value is separated from its header or band. Each chunk holds
rows from one table only, every row repeats its column names, and tables over 12 rows split into
balanced parts between items, never inside one (all seven agency withdrawal bands stay together).
Chunk ids are `<section>-<nn>` so they stay stable for citations and eval results.

## 006. Vector retrieval with bge-small through fastembed; no score threshold for fallback

Status: accepted. The numbers below are from the Co-op edition; NCBA results are in 007 and the
conclusions held.

Embeddings come from BAAI/bge-small-en-v1.5 (384 dimensions), run locally on CPU by `fastembed`
through ONNX Runtime. It needs no API key and no torch. Rejected: sentence-transformers (same
model, but torch adds over 1 GB to install and CI) and model2vec (smaller and faster, lower
quality).

Two findings from building it:

- One chunk was 529 tokens against the model's 512-token window, so its last rows would have been
  dropped without any error. Chunks are now capped at 1,500 characters (largest: 386 tokens), and
  `VectorRetriever` refuses to index any chunk over the model's limit.
- fastembed's `query_embed` does not add the query instruction the bge model card recommends. We
  add it ourselves. On the current eval it makes no difference (both variants: hit@1 0.90, MRR
  0.95).

Results (draft answer keys, 11 chunks), hit@1:

- Poster-worded questions (10): BM25 1.00, vector 0.90, random 0.19.
- Customer-worded questions (15), added because the first set could not test paraphrase: BM25
  0.47, vector 0.80 (0.73 without the query prefix), random 0.19.

Vector retrieval is the default, because users describe needs rather than quote product names.
BM25 stays as the baseline in every eval run. The query prefix stays on: it made no difference on
poster wording and helped on customer wording.

Fallback will not use a retrieval score threshold. For every retriever, the highest-scoring
fallback question scored above the lowest-scoring answerable one (vector 0.707 vs 0.578, BM25
8.156 vs 2.416). Whether the answer is present is decided after retrieval instead.

## 007. Switch to NCBA Bank Kenya; draft the transcript by line position, correct by hand

Status: accepted

The owner chose to replace Co-op Bank's guide with NCBA Bank Kenya's (edition NCBA TARIFF/05/26,
an A3 poster made in Adobe Illustrator on 2026-05-08). The Co-op source, transcript and eval sets
were replaced in one commit and remain in git history. Details: `docs/build-log/00-switch-to-ncba.md`.

Evidence from `make inspect`: no glyph is drawn twice, no line is garbled, and every probe is found
by every extractor. Unlike Co-op (003), the text layer is trustworthy in content. It is not usable
in order: plain extraction lists a block's labels, then its values.

Chosen: rebuild rows from line positions (`src/tariff_rag/extraction.py`), then correct the draft
by eye against the rendered poster. The draft (`extracted.json`) and the corrected transcript
(`tariff_guide.json`) are both committed, so every correction is visible and countable. Of 245
extracted rows, 242 survived review unchanged; 3 rows and one table header were corrected. The
rule set was adjusted twice while looking at this poster, so that rate is not a forecast for other
banks' guides.

Rejected: typing the whole poster by hand (004's approach). At about 270 rows it is slow and
error-prone, and it would not move the project toward letting a bank upload its own guide, a
future feature the owner wants. Rejected: plain text extraction, which loses the pairing of labels
and values. Rejected for now: asking a vision model to read the poster, which adds cost and a
second source of errors when the text layer is already correct.

Hand-transcribed: the three account-comparison grids and the footer, which the extractor leaves
alone (regions listed in `data/source.json`). Grids are stored one row per account rather than one
row per feature, so each row reads as a complete account ("Account: WISER A/C | ... | Special
Criteria: Persons Above 55 years") and an account's features stay in one chunk.

Retrieval on NCBA (draft keys, 55 chunks), hit@1 / hit@3: poster-worded BM25 0.90 / 1.00, vector
0.90 / 0.90; customer-worded BM25 0.33 / 0.40, vector 0.47 / 0.67. Vector stays the default (006).
A score threshold still cannot detect fallback questions (vector: fallback up to 0.731, answerable
down to 0.720). Customer-worded retrieval is much weaker than on Co-op's 11 chunks, which makes
hybrid search and the full-context baseline worth testing in later milestones.

## 008. Answer with Claude Opus 5.5 in a fixed JSON shape; check citations and amounts in code

Date: 2026-12-19. Build log: [01](docs/build-log/01-answer-generation.md).

Chosen: the top 8 vector-retrieved chunks go to Claude Opus 5.5 at low effort, which replies
through structured output in a fixed shape (`covered`, `answer`, `citations`). Plain code then
checks the reply: cited ids must be among the chunks sent, a non-fallback answer must cite at least
one, and every amount in the answer must appear in a cited chunk or in the question. Any failure,
a "not covered" reply, a refusal, or a cut-off or malformed reply becomes the fallback answer, with
the reason kept. The API's server-side refusal fallback (`fallbacks: "default"`) is on.

Why 8 chunks, not 3: on NCBA, customer-worded questions had the right section in the top 3 only
0.67 of the time (vector). Chunks are at most 277 tokens, so 8 cost little. Milestone 2 measures
whether 8 is right, against the full-context baseline.

Why low effort: each question is a lookup over a few excerpts, not a reasoning task. Opus 5.5
cannot turn thinking off; effort is the only control, and its default (medium) is more than this
needs. Milestone 2 measures whether low holds up.

Why check amounts in code: a wrong fee is the costly failure for this assistant, and a model's
own claim that it quoted the source is not evidence. The check is deliberately generous about
what counts as backing (any number in a cited chunk or the question) and strict about what
counts as an amount (a figure after a currency, a percentage, or any number of three or more
digits). Small bare numbers ("first 10 transactions") are not checked, a known gap. Answers built
from all 25 answerable eval keys pass the check (no false fallbacks on correct answers).

Rejected: the API's built-in citations on document blocks, which cannot be combined with
structured output, and would give character spans rather than chunk ids the front end can link.
Rejected: a free-text reply with a fallback sentinel string, which needs parsing and fails
silently when the model varies the wording.

## 009. Score answers with plain code, not a model as judge; compare against the full guide

Date: 2026-12-19. Build log: [02](docs/build-log/02-answer-eval.md).

Chosen: answers are scored by string matching against `expected_values` after normalising case,
spacing, the shilling's spellings ("KES.", "KES", "Ksh", "Kshs"), thousands separators and zero
decimals. A value must not be part of a longer number, so "KES 5,500" does not match inside
"KES 55,000" (a unit test caught this in the first version). Citations are scored by section, not
chunk id. Fallback questions are scored on whether the fallback fired.

Why not a model as judge: the answers here are fees, which either match or do not. A judge adds
cost, its own errors and a second thing to evaluate. The price is strictness: an answer that says
"two thousand shillings" fails. That is acceptable for an assistant whose job is to quote the guide.

The key has three entries (q09, c07, c08) whose `expected_values` keep the poster's shorthand
("0.5% p.q min KES 2,000"), so a correct plain-English answer fails them. The matcher was not
loosened to fit, since that would be tuning the scorer to the key; the report lists them for the
owner, who may split those values.

The full-guide configuration (all 55 chunks, no retrieval) runs beside vector top-8 in every
eval, so retrieval is always judged against the simplest alternative.

## 010. One branch and pull request per milestone; the owner merges

Date: 2026-12-19. Build log: [03](docs/build-log/03-api.md).

Until milestone 2, every commit was pushed straight to `main`: `main` had no branch protection,
and CLAUDE.md said to push to `origin main`. CI ran after changes had landed, not before.

Chosen, from milestone 3: one branch per milestone, small commits on it, one pull request into
`main` whose description summarises the build-log entry. CI runs on the pull request (the
workflow already triggers on `pull_request`), and the owner reviews and merges. Claude does not
merge or push to `main`.

Why: CI gates a change before it lands rather than after; each milestone becomes one reviewable
unit on GitHub; and the history shows a review step, which matters for a portfolio project.
Branch protection on `main` (require a pull request and passing CI) is a repository setting for
the owner to turn on.

## 011. API: plain errors, coarse fallback kinds, in-memory abuse limits, masked logs

Date: 2026-12-19. Build log: [03](docs/build-log/03-api.md).

Chosen: FastAPI with three endpoints (`POST /ask`, `GET /chunks/{id}`, `GET /health`). The index
and Claude client are built once at startup.

- **Errors.** Every failure to get an answer from Claude (credentials, Claude's rate limit,
  server or network errors, and anything unexpected) is a 503 with one fixed message. The cause
  goes to the log. The caller cannot fix any of them, and error text from deeper layers can leak
  details about the setup.
- **Fallback kinds, not reasons.** The response says `not_covered`, `declined` or `unverified`;
  the detailed reason ("amounts not found in the cited chunks: 9999") and the model's text stay
  in the log. The front end needs to choose a message, not to show the checker's internals.
- **Abuse limits in memory.** A per-client sliding-window limit on `/ask` and a daily spending cap
  estimated from token counts. Enough for one instance, which is the plan for deployment;
  several instances would need a shared store (Redis), not worth adding now. The cap is checked
  before a call and charged after, so it can be passed by at most one request's cost.
- **Logs.** One JSON line per request. Questions are logged, because reviewing real questions is
  how the eval grows, but runs of six or more digits are masked first. Client IP addresses are
  not logged.

Rejected for now: authentication for callers (the guide is public, and the limits bound the
cost); async endpoints (the Claude SDK client in use is synchronous and FastAPI runs sync
endpoints in a thread pool, which is enough at this scale).

## 012. Front end: plain files served by the API, text-only rendering, a strict page policy

Date: 2026-12-19. Build log: [04](docs/build-log/04-front-end.md).

Chosen: one page of plain HTML, CSS and JavaScript in `web/`, served by the API itself with
FastAPI's `StaticFiles`, mounted after the API routes so they match first.

- **No framework, no build step.** The page has one form, one result area and a list of sources.
  A framework would add a Node toolchain, a build to run before every deploy, and dependencies to
  keep patched, for no visible gain at this size.
- **Same origin as the API.** One server, one deploy, and no CORS configuration to get wrong.
- **Server text is inserted as text.** Answers come from a model and chunk text from a document;
  both go in with `textContent`. A test fails if `app.js` uses `innerHTML` or similar, so a later
  change cannot quietly open an injection path.
- **A strict Content-Security-Policy** on every response: the page runs only its own script and
  styles and connects only to its own server. FastAPI's `/docs` is exempt, because Swagger UI
  loads from a CDN; the alternative, serving Swagger's files locally, is not worth it for a
  developer page.
- **Examples fill the box instead of asking.** Each question is a paid Claude call; a click on an
  example should not spend money until the reader presses Ask.
- **Neutral look and an independence note.** The page names NCBA as the source of the guide but
  does not use its colours or logo, and says it is not affiliated with the bank, so nobody takes
  it for an official NCBA service.

Rejected for now: showing the cited region on an image of the poster. The API returns the region
already, but drawing it needs the PDF or rendered page images in the deployed service, and the
PDF is kept out of the repository. JavaScript unit tests were also left out: they need a Node
toolchain, and the script's logic is thin. It was checked instead by driving headless Chrome
through every state (build log 04).

## 013. Deploy one container to Render; precompute the index; count clients by the proxy's address

Date: 2026-12-20. Build log: [05](docs/build-log/05-deploy.md). Operating manual:
[runbook](docs/runbook.md).

Chosen: one Docker image holding the API, the web page, the embedding model and precomputed chunk
vectors, deployed to a Render web service described in `render.yaml`. Render deploys a commit on
`main` once CI (tests, and the same image built and smoke-tested at 512 MB) passes.

- **Precompute the chunk vectors when the image is built.** Embedding the 55 chunks at startup
  took 380 MB of extra memory and about 17 seconds, and gave the same vectors every time. With
  them built into the image, the app uses about 345 MB and fits Render's 512 MB instances. The
  saved vectors carry a stamp (model name, hash of the chunks) and the app refuses to start on a
  mismatch, because a stale index would quietly send Claude the wrong chunks.
- **The model and index inside the image**, so a deploy or a wake-up downloads nothing and
  depends on no outside service but Claude.
- **Client address from the last `X-Forwarded-For` entry**, in the app, not uvicorn's
  `--proxy-headers`. Measured: uvicorn trusting all proxies takes the first entry, which the client
  writes, so a client could pick a fresh rate-limit allowance per request. The last entry is the
  one Render's proxy adds. Render's docs don't describe the header; the runbook has a one-call
  check to confirm it after the first deploy.
- **Three spending layers.** The per-client rate limit; the in-app daily cap; and a spend limit on
  a dedicated Anthropic key, which is the only one that survives restarts (the free plan restarts
  whenever it sleeps).
- **Free plan first.** Measured at the free plan's 0.1 CPU: about 3 minutes 15 seconds to start
  (the Anthropic SDK import alone takes 97 seconds there) and about 6 seconds of embedding per
  question. At Starter's 0.5 CPU: about 30 seconds and 0.3 seconds. The free plan costs nothing but
  makes the first visitor after 15 idle minutes wait several minutes; Starter ($7 a month) stays
  awake. The plan is one line in `render.yaml`. The owner chose the free plan (2026-12-20); the
  web page tells a waiting visitor that the service may be waking up.

Rejected: a separate static host for the page (two deploys, and CORS); building the index at
startup in the deployed service (does not fit in 512 MB); a hosted vector database (55 vectors fit
in 84 KB); uvicorn's proxy headers (spoofable, measured). Not done yet: dropping the PDF
libraries from the image (they are needed only to build the transcript and make up part of its
934 MB).

## 014. The web page uses the colours of NCBA's tariff guide, with independence stated up front

Date: 2026-12-20. Build log: [04, revision](docs/build-log/04-front-end.md#revision-a-modern-look-in-ncbas-colours).
Supersedes the "neutral look" point of 012.

The owner asked for a modern, polished page in NCBA's branding colours. Decision 012 had chosen
neutral colours so nobody would take the page for an official NCBA service. The owner's choice is
kept, with safeguards that address the same risk:

- **Colours from the source itself.** The palette is measured from the tariff guide PDF (fills
  and text colours by area): sky blue `#39b3e2`, charcoal `#382f2d`, warm grey `#625856`. A deeper
  blue `#0b6f99` was added for links, because the brand blue is too light for text on white. Every
  text colour passes WCAG AA contrast (white on the brand blue does not, 2.4:1, so buttons use
  charcoal text on it, 5.4:1).
- **No logo, no wordmark.** The page uses its own mark and name ("Tariff guide assistant"); NCBA's
  name appears only to say whose guide is used and that the project is independent.
- **Independence stated at the top**, in the header, as well as in the footer. A test fails if the
  notice moves below the main content or if the page title names NCBA.

- **Typography: Figtree, served by the site.** The guide is set in Averta, a paid typeface.
  Figtree is an open (SIL OFL) geometric sans close to it, self-hosted as one 20 KB variable file
  (weights 300–900, Latin), so every device shows the same font and the page still loads nothing
  from another site. Small capitals are kept for the eyebrow, brand and table headers only.

Rejected: using NCBA's logo or fonts (they are the bank's marks, and would make the page look
official); keeping the neutral look (the owner's call, and the safeguards above cover the risk).

## 015. Bring your own key for local copies; the hosted demo keeps the owner's key

Date: 2026-12-20. Build log: [06](docs/build-log/06-bring-your-own-key.md).

Someone who clones the project needs their own Claude API key. Before this, they had to know to copy
`.env.example` and paste a key in, and without one the page said only "service unavailable".

- **Local copies: bring your own key.** `make setup` asks for the key with hidden input, checks it
  with a free call (listing models), and saves it in `.env` with permissions 600. The key stays on
  the user's computer and goes only to Anthropic, so storing it there is safe: it is their machine
  and their file, ignored by git. The app reports `claude_key: true/false` in `/health` (presence
  only, never the value); without a key, `/ask` returns 503 `no_api_key` before spending anything,
  and the page shows a "Bring your own key" panel with the three steps.
- **The hosted demo keeps the owner's key**, under the rate limit and daily budget (011, 013).
  Readers of a post or a CV link won't have API keys, and asking for one ends the demo for most of
  them.
- **Later option, not built: a hosted "bring your own key" mode in which the key never touches the
  server.** The server would return the retrieved chunks and prompt; the visitor's browser would
  call Anthropic directly with their key (held in memory for the tab, or remembered on their device
  only if they choose); the browser would send the reply, without the key, back for the checks. It
  needs Anthropic's address added to the page's `connect-src`, and leans even harder on the rule
  that nothing from outside is inserted as HTML, since a script on the page could read the key.

Rejected: sending visitors' keys to our server with each request (it works, but asks a stranger to
trust us with a secret; the browser-direct design avoids the need); a key field on the hosted page
by default (friction for the people the demo is for).

## 016. A demo with scripted answers, labelled as scripted, until the API key is added

Date: 2026-12-31. Build log: [09](docs/build-log/09-demo.md).

The hosted page can't answer until the production API key is added, so a visitor (or a recruiter
following the portfolio link) saw nothing working.

- **`/?demo` replays four recorded answers.** `scripts/record_demo.py` sends each question through
  the app's own `/ask` route: the real vector search picks the excerpts and the real checks read
  the reply. Only Claude's reply is scripted, written from the guide's text. A scripted reply that
  cited an excerpt it wasn't sent, or quoted a figure not in what it cites, would become the
  fallback, and the recorder stops if that happens.
- **The page says so.** A note above the question box: the search and the checks are real; the
  answers were scripted. Other questions get "the demo has four answers", not a fake answer.
- **A test keeps it honest over time:** every recorded excerpt must still match the guide word for
  word, and every amount in an answer must appear in what it cites.

Rejected: presenting scripted answers as Claude's (dishonest, and the project's point is
answers you can trust); waiting for billing before showing anything; generating answers with a
template from the table (it would show a different system from the one that runs live).
