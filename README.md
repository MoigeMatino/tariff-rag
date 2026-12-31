# tariff-rag

**Ask about any NCBA Bank Kenya fee and get the exact figure, with the line of the bank's tariff
guide it came from, or a plain "the guide does not cover this".**

A question-answering assistant (retrieval-augmented generation, RAG) over NCBA Bank Kenya's
published tariff guide: an HTTP API and a web page, packaged as one Docker image for Render. Every
amount in an answer is checked against the guide before it is shown, and the system is measured by
an automated evaluation.

[![A 40-second walk through the demo: a locker question answered with its figures checked against the guide's table, an RTGS question with two sources, and a car-loan question the guide doesn't cover](docs/demo/tariff-demo.gif)](docs/demo/tariff-demo.mp4)

<sub>The demo at https://tariff-rag.onrender.com/?demo: real search and real checks, with
scripted answers in place of Claude until the API key is added ([build log 09](docs/build-log/09-demo.md)).
[Watch the MP4](docs/demo/tariff-demo.mp4).</sub>

<table>
  <tr>
    <td width="76%" valign="top"><img src="docs/images/web-answer.png" alt="The web page on a laptop: a question about locker fees, the answer with KES 5,500 and KES 10,000 highlighted, and the guide's locker table with those rows marked"><br><sub>Desktop: the answer, and the guide's table with the matching rows marked.</sub></td>
    <td width="24%" valign="top"><img src="docs/images/web-answer-phone.png" alt="The same question and answer on a phone, in a single column"><br><sub>Phone.</sub></td>
  </tr>
</table>

<sub>Screenshots from a test run with a stand-in for Claude; the figures and the table are the
guide's. This is an independent project, not affiliated with NCBA.</sub>

> **Status:** built and tested (175 tests; CI builds and smoke-tests the Docker image). Deployed
> on Render at https://tariff-rag.onrender.com; live answers switch on once the production API key
> is added (until then the page says the answering service isn't set up yet). Meanwhile
> [`/?demo`](https://tariff-rag.onrender.com/?demo) shows four recorded answers. The answer eval has
> not been run against Claude yet. See [Status and roadmap](#status-and-roadmap).

## Contents

**Overview**

1. [Why this exists](#why-this-exists)
2. [How it works](#how-it-works)
3. [Quick start](#quick-start)

**Inside the pipeline**, in the order data flows

4. [From PDF to transcript](#from-pdf-to-transcript)
5. [Chunking](#chunking)
6. [Retrieval](#retrieval)
7. [Answers, citations and fallback](#answers-citations-and-fallback)

**Using it**

8. [API](#api)
9. [Web page](#web-page)
10. [Deployment](#deployment)
11. [Guardrails](#guardrails)

**Is it right?**

12. [Evaluation](#evaluation)
13. [Status and roadmap](#status-and-roadmap)

**Reference**

14. [Commands](#commands)
15. [Further reading](#further-reading)

## Why this exists

Bank tariff guides are dense tables. People look up one fee and get it wrong, or ask a chatbot
that gives a confident answer with no source. A useful assistant here has to:

- **quote the exact fee**, band and conditions from the guide, not a paraphrase from memory;
- **show its source**, so the answer can be checked;
- **refuse to guess** when the guide does not cover the question;
- **be measured**, so claims about accuracy are backed by numbers.

| At a glance | |
|---|---|
| Source | One A3 poster, "NCBA Tariff Guide", edition NCBA TARIFF/05/26 (May 2026), pinned by SHA-256 |
| Transcript | 49 sections, 267 rows, turned into 55 chunks |
| Model | Claude Opus 5.5, low effort, fixed JSON reply |
| Retrieval | bge-small vectors; right section in the top 3 for 0.67 of customer-worded questions |
| Cost | about 1,600 input tokens a question with the default top-8 retrieval |
| Runs in | about 345 MB, inside Render's 512 MB instances |

The PDF is not in the repo; it is downloaded from the bank's site and checked against the pinned
hash in `data/source.json`. The project started on Co-op Bank Kenya's guide and switched to NCBA on
2026-12-08 ([build log 00](docs/build-log/00-switch-to-ncba.md); `DECISIONS.md` 003–006 keep the
Co-op reasoning).

## How it works

Work happens at two different times: **once per edition** of the guide, the PDF is turned into a
checked transcript and a vector index; **for every question**, the closest parts of the guide go to
Claude, and plain code checks the reply before anyone sees it.

```mermaid
flowchart LR
    subgraph build["Once per edition"]
        direction LR
        pdf["Tariff guide PDF"] --> transcript[("Transcript<br>267 rows")]
        transcript --> chunks[("55 chunks")]
        chunks --> index[("Vector index")]
    end
    subgraph serve["For every question"]
        direction LR
        question(["Question from the<br>web page or API"]) --> retrieve["Find the 8<br>closest chunks"]
        retrieve --> claude["Claude Opus 5.5<br>JSON reply"]
        claude --> checks{"Checks<br>pass?"}
        checks -->|"yes"| answer(["Answer with<br>citations"])
        checks -->|"no"| fallback(["The guide does<br>not cover this"])
    end
    index --> retrieve

    classDef step fill:#eaf6fb,stroke:#0b6f99,color:#241e1c
    classDef store fill:#ffffff,stroke:#382f2d,color:#241e1c
    classDef decision fill:#fff8e6,stroke:#b7791f,color:#241e1c
    classDef good fill:#e7f6ec,stroke:#1a7f37,color:#241e1c
    classDef bad fill:#fdecea,stroke:#b42318,color:#241e1c
    class pdf,retrieve,claude,question step
    class transcript,chunks,index store
    class checks decision
    class answer good
    class fallback bad
    style build fill:#f7f5f4,stroke:#c9c2c0,color:#382f2d
    style serve fill:#f7f5f4,stroke:#c9c2c0,color:#382f2d
```

The three stages in more detail:

### Stage 1: build the transcript

Once per edition, as a reviewed step; users never trigger it.

```mermaid
flowchart LR
    pdf["PDF in data/raw"] --> hash{"SHA-256 matches<br>the pinned edition?"}
    hash -->|"no"| wrongEdition(["Stop: wrong or<br>changed edition"])
    hash -->|"yes"| extract["make extract<br>pair labels and values<br>by position"]
    extract --> review["Review by eye<br>against the poster"]
    review --> transcript[("Transcript JSON<br>49 sections, 267 rows")]

    classDef step fill:#eaf6fb,stroke:#0b6f99,color:#241e1c
    classDef store fill:#ffffff,stroke:#382f2d,color:#241e1c
    classDef decision fill:#fff8e6,stroke:#b7791f,color:#241e1c
    classDef bad fill:#fdecea,stroke:#b42318,color:#241e1c
    class pdf,extract,review step
    class transcript store
    class hash decision
    class wrongEdition bad
```

A new edition means a new hash, a new transcript and new eval questions.
Details: [From PDF to transcript](#from-pdf-to-transcript).

### Stage 2: build the index

When the Docker image is built; checked each time the app starts.

```mermaid
flowchart LR
    transcript[("Transcript")] --> chunk["Split by table<br>55 chunks"]
    chunk --> embed["make index<br>embed with bge-small"]
    embed --> saved[("Vectors + stamp<br>saved in the image")]
    saved --> stamp{"At startup: stamp<br>matches the chunks<br>and model?"}
    stamp -->|"yes"| ready(["Ready to answer"])
    stamp -->|"no"| refuse(["Refuse to start:<br>stale index"])

    classDef step fill:#eaf6fb,stroke:#0b6f99,color:#241e1c
    classDef store fill:#ffffff,stroke:#382f2d,color:#241e1c
    classDef decision fill:#fff8e6,stroke:#b7791f,color:#241e1c
    classDef good fill:#e7f6ec,stroke:#1a7f37,color:#241e1c
    classDef bad fill:#fdecea,stroke:#b42318,color:#241e1c
    class chunk,embed step
    class transcript,saved store
    class stamp decision
    class ready good
    class refuse bad
```

Precomputing the vectors keeps the running app at about 345 MB; embedding all chunks at startup
needed about 740 MB. Details: [Chunking](#chunking), [Retrieval](#retrieval),
[Deployment](#deployment).

### Stage 3: answer a question

For every question.

```mermaid
flowchart TD
    question(["Question from the web page<br>or POST /ask"]) --> guards{"Length, rate limit<br>and daily budget OK?"}
    guards -->|"no"| rejected(["422, 429 or 503<br>Claude is not called"])
    guards -->|"yes"| search["Embed the question<br>find the 8 closest chunks"]
    search --> claude["Claude Opus 5.5<br>low effort, fixed JSON shape"]
    claude -->|"network or auth error"| apiError(["503: try again later"])
    claude --> checks{"Reply passes<br>every check?"}
    checks -->|"yes"| answer(["Answer with citations<br>such as Page 1, Safe Deposit Locker"])
    checks -->|"no"| fallback(["The tariff guide does not cover this<br>reason kept for review"])

    classDef step fill:#eaf6fb,stroke:#0b6f99,color:#241e1c
    classDef decision fill:#fff8e6,stroke:#b7791f,color:#241e1c
    classDef good fill:#e7f6ec,stroke:#1a7f37,color:#241e1c
    classDef bad fill:#fdecea,stroke:#b42318,color:#241e1c
    class question,search,claude step
    class guards,checks decision
    class answer good
    class rejected,apiError,fallback bad
```

The checks are plain code, so nothing is shown just because the model wrote it. A reply passes
only if it finished normally in the expected JSON shape, the model says the excerpts cover the
question, it cites at least one chunk and only chunks that were sent, and every amount in the
answer appears in a cited chunk or the question. Details:
[Answers, citations and fallback](#answers-citations-and-fallback).

## Quick start

```bash
make install            # Python environment, with uv
make check              # lint and tests; no API key needed
make setup              # bring your own key: paste a Claude API key (hidden), checked, saved in .env
make serve              # the web page at http://localhost:8000/, API docs at /docs
```

**Bring your own key.** Answering a question is a paid call to Claude, so a local copy uses your
own API key (create one in the [Claude Console](https://console.anthropic.com/settings/keys), with
a monthly spend limit). `make setup` saves it in `.env`, readable only by you and ignored by git;
it goes only to Anthropic. Signing in with `ant auth login` works too. Until a key is set, the page
shows these steps instead of an error.

Or run the same image that is deployed:

```bash
docker build -t tariff-rag .
docker run --rm -p 8000:10000 -e ANTHROPIC_API_KEY tariff-rag   # http://localhost:8000/
```

The committed transcript is enough to serve and test. The PDF is needed only to rebuild or check
the transcript (`make verify-source`); every command is listed under [Commands](#commands).

## From PDF to transcript

Stage 1. The poster's text can be read, but not in an order that keeps rows together, so the
transcript is extracted by position and then corrected by hand.

**What the PDF looks like.** `make inspect` (`reports/inspection.md`) shows the text layer is
healthy: no glyph is drawn twice, no line is garbled, and every probe phrase is found by every
extractor. The catch is order: read top to bottom, a block's labels come out first and its values
after, so rows cannot be rebuilt from plain text.

**Extraction by position** (`src/tariff_rag/extraction.py`, `make extract`). Each line is placed by
its coordinates:

- in each of the poster's three columns, lines left of a value edge are labels and lines right of
  it are values; bold headings in the poster's heading colours start sections;
- values pair with the label on the same baseline, or a few points off where the poster prints
  them out of line;
- wrapped values continue the row above, and labels ending mid-phrase ("negotiated and") join the
  next line.

The layout (columns, colours, regions to leave alone) is read from `data/source.json`, so the code
holds nothing specific to NCBA.

**Corrected by hand.** The extractor writes a draft to `data/transcript/extracted.json`, which is
checked against the rendered poster and corrected into `data/transcript/tariff_guide.json`, the
transcript everything else uses. Three account-comparison grids (up to 11 accounts side by side)
and the footer are typed by hand, one row per account. `make extraction-report` measures the
difference (`reports/extraction.md`):

| | Rows |
|---|---|
| Extracted automatically | 245 |
| Kept unchanged after review | 242 (99%) |
| Corrected | 3, plus one table header |
| Typed by hand (grids, footer) | 23 |
| Final transcript | 267, in 49 sections |

The 99% is for this poster, after the rules were tuned on it: it says the draft was close, not that
the extractor works on other banks' guides.

**Checked.** A pydantic schema (`src/tariff_rag/transcript.py`) rejects rows with the wrong number
of cells, regions outside the page, and transcripts made from a different edition.
`make crosscheck` looks for every transcribed amount inside its section's region of the text
layer: all 202 are found. All sections stay **draft** until the owner has checked them against the
poster.

## Chunking

Stage 2 starts here. Retrieval works on chunks, so a chunk must make sense on its own
(`src/tariff_rag/chunking.py`):

- **One chunk never mixes two tables.**
- **Every value keeps its header.** Rows are written as `column: value` pairs:
  `Service: Annual rental - Large locker | Charge: KES. 5,500`, under
  `Section: Safe Deposit Locker`. Account grids read
  `Account: WISER A/C | Minimum operating balance: Nil | ... | Special Criteria: Persons Above 55 years`.
- **Long tables are split evenly.** Tables longer than 12 rows or 1,500 characters are split into
  balanced parts, only between items. All ten mobile money bands stay in one chunk.
- **Every chunk fits the model.** bge-small reads at most 512 tokens and silently drops the rest.
  The largest NCBA chunk is 277 tokens, and the vector retriever refuses any chunk over the limit.
- **Ids are stable.** Chunk ids (`safe-deposit-locker-01`) depend only on section and position.

## Retrieval

Retrieval picks the chunks Claude sees. Two retrievers share one interface (`search(query, k)`,
best first), so they can be compared on the same questions (`src/tariff_rag/retrieval.py`):

| | BM25 | Vector (default) |
|---|---|---|
| How | `rank-bm25` over tokens; "KES. 1,500" and "1500" match | cosine similarity of [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) embeddings |
| Runs on | pure Python | ONNX Runtime on CPU through `fastembed`; no API key, no torch |
| Good at | exact terms: "Pesalink", "RTGS", "SWIFT" | paraphrases the poster does not use |
| Index | in memory | precomputed vectors, loaded at startup; one matrix-vector product per query |

Vectors are normalised, so the dot product is the cosine. The bge query instruction is added to
questions, not chunks, because fastembed does not add it. Tests use a small fake embedder, so tests
and CI never download the model.

**Results** (`make eval-retrieval`, full report in `reports/retrieval_eval.md`), on draft answer
keys over 55 chunks. Hit@1 / Hit@3 / MRR:

| Retriever | Poster-worded (10) | Customer-worded (15) |
|---|---|---|
| BM25 | 0.90 / 1.00 / 0.95 | 0.33 / 0.40 / 0.42 |
| Vector: bge-small, with query prefix | 0.90 / 0.90 / 0.92 | **0.47 / 0.67 / 0.62** |
| Vector: bge-small, no query prefix | 0.90 / 0.90 / 0.92 | 0.47 / 0.73 / 0.63 |
| Random ranking (expected) | 0.03 / 0.08 / n/a | 0.02 / 0.07 / n/a |

What this says:

- **Wording decides the winner.** On the poster's own terms both find the right section first 9
  times in 10. On customer wording BM25 drops to 0.33 hit@1 and vector search to 0.47, so vector
  search is the default.
- **NCBA is harder than Co-op was.** With Co-op's 11 chunks, vector search had the right section
  in the top 3 for 0.93 of customer questions; with NCBA's 55, 0.67. More sections share words
  ("Online/Mobile", "card", "KES. 500").
- **The misses show the gap.** "pay someone from my account automatically every month" never
  reaches "Standing Instructions" (rank 23); "cash machine with my bank card" never reaches "ATM
  withdrawal" (rank 12).
- **That is why Claude gets 8 chunks, not 3**: 8 small chunks cost little and catch most near
  misses.
- **The query prefix makes little difference** (hit@3 0.67 with it, 0.73 without). It stays on,
  as the model card advises, until a larger eval says otherwise.
- **Small numbers.** 15 questions, so one question moves hit@1 by 0.07. Treat these as direction.

The whole guide is about 4,200 words, small enough to send to Claude in full, so retrieval has to
earn its place against that baseline; the answer eval compares the two.

## Answers, citations and fallback

Stage 3. `src/tariff_rag/answering.py`, built in
[build log 01](docs/build-log/01-answer-generation.md).

**Answering.** Claude Opus 5.5, at low effort, gets the 8 retrieved chunks, each inside a
`<chunk id="...">` tag, and must reply in a fixed JSON shape: `covered` (do the excerpts answer
it), `answer`, and `citations` (chunk ids). The API's structured output enforces the shape, so no
free text is parsed. The API's server-side refusal fallback is on: if the model declines on safety
grounds, the request is re-run on another model.

**Citations.** The guide is one page, so "page 1" alone tells a reader little. Each chunk carries
its page, section title and region on the poster, and a citation reads "Page 1, Safe Deposit
Locker".

**Checks.** The model's reply is not trusted. Plain code checks, before anything is shown:

1. every cited id was one of the chunks sent;
2. an answer that is not a fallback cites at least one chunk;
3. every amount in the answer (a figure after KES, USD, EUR or GBP, a percentage, or any number of
   three or more digits) appears in a cited chunk or in the question.

**Fallback.** The answer becomes "The tariff guide does not cover this." when the model says the
excerpts do not cover the question, when any check fails, when the model refuses, or when the reply
is cut off or malformed. The reason and what the model wrote are kept for review.

**Why not a similarity threshold?** It was planned as a first gate, but the eval rules it out on
both guides. Some fallback questions score higher than real ones: vector search gives 0.731 to
"What interest rate does NCBA pay on a fixed deposit?" against 0.720 for an answerable question,
and BM25 gives "Gold All In One or Platinum All In One?" 15.9 against 8.5 for the lowest answerable
question. Similarity measures topic, not whether the answer is present, so that decision is made
after retrieval, by the model and the checks.

## API

`src/tariff_rag/api.py`, built in [build log 03](docs/build-log/03-api.md). `make serve` runs it on
port 8000; interactive docs are at `/docs`.

| Endpoint | Returns |
|---|---|
| `POST /ask` | `{"question": "..."}` in; `request_id`, `answer`, `fallback`, `fallback_kind` (`not_covered`, `declined` or `unverified`) and `citations` (chunk id, section id, label) out |
| `GET /chunks/{id}` | the chunk's text, section, page, region on the poster and citation label; 404 if unknown |
| `GET /health` | edition, chunk count, model, retriever, and whether a Claude key is set (never the key); never calls Claude |

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "How much is the annual rental for a large locker?"}'
```

| `/ask` status | When |
|---|---|
| 200 | an answer, or the fallback |
| 422 | a blank question, or one over 500 characters |
| 429 | the client passed the rate limit; `Retry-After` says when to retry |
| 503 | no Claude key is set up (`code: "no_api_key"`), the daily budget is spent, or Claude cannot be reached (bad credentials, Claude's rate limit, network or server errors) |

Error bodies never carry internal detail. Settings come from the environment:
`TARIFF_RATE_LIMIT_PER_MINUTE` (default 10 per client) and `TARIFF_DAILY_BUDGET_USD` (default 2.00,
estimated from token counts). Both are held in memory, so they apply per instance and reset on
restart.

## Web page

`web/`, built in [build log 04](docs/build-log/04-front-end.md): plain HTML, CSS and JavaScript,
served by the API at `/`. No framework, no build step.

**What a reader sees**

- A question box (up to 500 characters) and popular questions; picking one fills the box rather
  than asking, since every question is a paid call.
- Answers with their amounts highlighted. Each citation opens the guide's lines as a table, with
  the rows holding the answer's figures marked, so a reader can check the figure.
- Its own message for each fallback kind (not covered, declined, could not be checked) and for
  rate limits, an unavailable service and invalid questions.
- A note, when an answer is slow, that an idle free server takes a few minutes to wake.
- On a local copy with no API key yet, a "Bring your own key" panel with the three steps.
- With `/?demo`, four recorded answers and a note that says they're scripted
  ([build log 09](docs/build-log/09-demo.md)). `scripts/record_demo.py` records them through the
  real `/ask` route, search and checks, with a scripted stand-in for Claude; `make video` records
  the walk-through into `docs/demo/`.

**How it is built**

- **Safe by construction.** Text from the server goes into the page as text, never as HTML, and a
  Content-Security-Policy header lets the page load only its own files (`/docs` is exempt, as it
  loads Swagger UI from a CDN).
- **NCBA's colours, clearly independent.** The palette is taken from NCBA's published guide, and
  every text colour passes WCAG AA contrast. There is no NCBA logo, and the page says at the top
  and in the footer that it is an independent project; a test keeps that notice in place
  ([DECISIONS 014](DECISIONS.md)).
- **One font, the same everywhere.** Figtree, an open-licence font close to the guide's Averta,
  served by the site (20 KB).
- **Always fresh.** Files are sent with `Cache-Control: no-cache`, so a browser never mixes a new
  page with old cached styles after a deploy.

## Deployment

Built in [build log 05](docs/build-log/05-deploy.md); the operating manual is
[docs/runbook.md](docs/runbook.md).

- **One Docker image** (`Dockerfile`) holds the API, the web page, the embedding model and the chunk
  vectors (computed at build time with `make index`, so the service embeds only questions). It runs
  as a non-root user and holds no PDF, `.env`, eval sets or tests.
- **Render** (`render.yaml`, free plan): a Docker web service with a health check on `/health`,
  deployed when a commit on `main` passes CI. The API key is a secret entered in Render's
  dashboard.
- **CI** builds the same image, runs it with 512 MB of memory and runs `make smoke` against it.

Measured in a container with the free plan's limits (0.1 CPU, 512 MB) and the Starter plan's
(0.5 CPU):

| | Free (0.1 CPU) | Starter (0.5 CPU) |
|---|---|---|
| Memory in use | about 345 MB of 512 | about 345 MB of 512 |
| Startup | about 3 min 15 s | about 30 s |
| Embedding one question | about 6 s | about 0.3 s |

Most of the startup is importing the Anthropic SDK (97 s at 0.1 CPU). On the free plan the service
sleeps after 15 idle minutes, so the next visitor waits for the wake-up and the startup; the web
page tells them so.

## Guardrails

- **Answers:** every amount must appear in a chunk the answer cites, or the answer falls back.
- **Prompt:** answers come only from the excerpts, recommendations are forbidden, and the question
  is treated as a question, never as instructions.
- **Input:** questions are limited to 500 characters.
- **Cost:** a per-client rate limit and a daily spending cap protect the Claude bill. Behind
  Render's proxy, clients are counted by the address the proxy appends to `X-Forwarded-For`, which
  a client cannot forge. In production, a spend limit on the deployment's own API key is the hard
  ceiling.
- **Logs:** one JSON line per request (request id, latency, tokens, cost, fallback and reason).
  Runs of six or more digits in the question (account, card, phone numbers) are logged as
  `[number]`.

## Evaluation

How we know whether answers are right. Two question sets, all marked **draft** until the owner has
checked the expected answers against the poster:

| Set | Questions | Purpose |
|---|---|---|
| `eval/questions.json` | 10 answerable in the poster's own wording, spread over its columns and both hand-typed grids; 5 that should fall back (personal loan fees, deposit interest, an exchange rate, an M-Shwari loan, a request for a recommendation) | accuracy and fallback |
| `eval/customer_questions.json` | 15 answerable, phrased as a customer would ask, each listing the poster terms it avoids ("cash machine", not "ATM"); a test checks it really avoids them | the wording gap |

Each question has `expected_values` (strings a correct answer must contain), `expected_section` and
`expected_page`; a test checks that every expected value appears in the section named.

Scoring is deterministic, with no model as judge. Answer metrics come from `make eval-answers`
([build log 02](docs/build-log/02-answer-eval.md)):

| Metric | Measures |
|---|---|
| Retrieval hit@k and MRR | a chunk from the expected section is in the top k; how high |
| Answer accuracy | a real answer (not the fallback) contains every `expected_values` string, after normalising case, spacing, "KES." / "Kshs" and thousands separators, and not as part of a longer number |
| Citation accuracy | of the answered questions, the share citing a chunk from the expected section |
| False fallback rate | answerable questions that got the fallback, broken down by reason |
| Fallback recall and precision | fallback fires on the 5 fallback questions, and only on them |
| Tokens, cost, latency | per question and per run, at Opus 5.5 prices |

`make eval-answers` compares vector top-8 (the default) with the whole guide (all 55 chunks, no
retrieval). One run is 60 API calls; `--dry-run` estimates about 275,000 input tokens, about $1.10
of input plus output.

**Results: not run yet** (no API credentials on the build machine). Three keys (q09, c07, c08) use
the poster's shorthand ("0.5% p.q min KES 2,000"), so a correct plain-English answer would be
scored wrong; the report lists them until the owner reviews the key. Page accuracy is not reported:
with a one-page guide it would always be 100%.

## Status and roadmap

**Built and tested**

| Area | What works |
|---|---|
| Source | `make verify-source` checks the PDF against the pinned SHA-256; `make inspect` reports on the text layer |
| Transcript | the whole poster, 49 sections and 267 rows (draft until checked by the owner); `make extract`, `make extraction-report`, `make crosscheck` (all 202 amounts found) |
| Retrieval | 55 chunks, each under 512 model tokens; BM25 and vector retrieval behind one interface; `make eval-retrieval`, including a check that a score threshold cannot catch fallback questions |
| Answers | Claude Opus 5.5 with structured replies, citation and amount checks, recorded fallback reasons; `make ask`, `make eval-answers` |
| Service | the API with input limits, rate limit, daily cap and masked logs; the web page; a Docker image within 512 MB; a Render blueprint; `make smoke`; a runbook; deployed on Render (health check passing) |
| Quality | 175 tests (a fake Claude client, so no test calls Claude); CI runs lint and tests and builds and smoke-tests the image |

**Not done yet** (milestones in the [build log](docs/build-log/README.md))

- A live run of the answer eval (needs API credentials).
- Live answers on the deployed service (needs the production API key in Render).
- Hybrid retrieval (merging BM25 and vector rankings).
- Highlighting the cited region on an image of the poster (the API already returns it).

## Commands

```bash
make install            # set up the environment with uv
make setup              # bring your own key; ARGS=--check checks the saved key
make check              # lint and tests
make verify-source      # PDF in data/raw matches the pinned edition
make inspect            # text-layer report and poster tiles
make extract            # draft transcript from line positions
make extraction-report  # draft vs corrected transcript
make crosscheck         # transcript amounts vs the PDF text layer
make eval-retrieval     # BM25 vs vector; downloads bge-small (~130 MB) on first run
make ask Q="How much is the annual rental for a large locker?"   # one question, calls Claude
make eval-answers ARGS=--dry-run   # calls, tokens and cost of a full answer eval, no API calls
make eval-answers                  # 60 API calls, about $1-2
make index              # precompute the chunk vectors (the Docker build does this too)
make serve              # web page at localhost:8000, API docs at /docs
make smoke URL=http://localhost:8000   # check a running service; ARGS=--ask asks one paid question
```

## Further reading

- [Explainer](docs/explainer.md): the pitch, how it works in plain words, key numbers, trade-offs,
  likely interview questions and a glossary. Start here to explain the project to someone.
- [DECISIONS.md](DECISIONS.md): every design decision and the evidence behind it.
- [Build log](docs/build-log/README.md): how the project was built, milestone by milestone.
- [Runbook](docs/runbook.md): deploying, checking, rolling back and operating the service.
- [Articles](docs/articles/): what building it taught me, written for readers with or without
  an AI background. Article 2 is about teaching an AI to say "I don't know"; article 3 is about
  making every bank fee in Kenya one question away.
