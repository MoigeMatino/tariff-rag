# tariff-rag

Status: in progress. Source pinning, extraction, table-aware chunking, BM25 and vector retrieval,
a retrieval eval, answer generation with checked citations and fallback, an answer-level eval,
an HTTP API, a web page and a Docker image with a Render blueprint are built; the answer eval has
not been run against Claude yet, and the service is not live yet. See [Status](#status) and the [build log](docs/build-log/README.md).

A question-answering assistant over NCBA Bank Kenya's published tariff guide. The goal: answer
questions like "how much is an over-the-counter withdrawal of Kshs 50,000?" with the fee, a
citation to the part of the guide it came from, and a clear "the guide does not cover this" when it
does not. The end state is a deployed service: an API with a small web front end.

<table>
  <tr>
    <td width="72%"><img src="docs/images/web-answer.png" alt="The web page on a laptop: a question about locker fees, the answer with KES 5,500 and KES 10,000 highlighted, and the guide's locker table with those rows marked"></td>
    <td width="28%"><img src="docs/images/web-answer-phone.png" alt="The same answer on a phone, in a single column"></td>
  </tr>
</table>

<sub>Screenshots from a test run with a stand-in for Claude; the figures and the table are the guide's.
The page is an independent project, not affiliated with NCBA.</sub>

## Problem

Bank tariff guides are dense tables. People look up one fee and get it wrong, or ask a chatbot
that gives a confident answer with no source. A useful assistant here has to:

- quote the exact fee, band and conditions from the guide, not a paraphrase from memory;
- show where in the guide the answer came from, so it can be checked;
- refuse to guess when the guide does not cover the question;
- be measured, so claims about accuracy are backed by numbers.

The source is a single A3 poster, "NCBA Tariff Guide" (edition NCBA TARIFF/05/26, May 2026),
pinned by SHA-256 in `data/source.json`. The PDF is not in the repo; it is downloaded from the
bank's site.

The project started on Co-op Bank Kenya's guide and switched to NCBA on 2026-12-08. The Co-op work is in git history and in `DECISIONS.md` 003–006; the switch is described
in [build log 00](docs/build-log/00-switch-to-ncba.md).

## Architecture

```mermaid
flowchart LR
    pdf["Tariff guide PDF"] -->|"SHA-256 check"| inspect["make inspect"]
    pdf -->|"line positions"| extractor["make extract"]
    extractor --> draft["Draft transcript"]
    draft -->|"corrected by eye against the rendered poster"| transcript["Transcript JSON"]
    pdf -.->|"text layer, cross-check"| crosscheck["make crosscheck"]
    transcript --> crosscheck
    transcript --> chunker["Chunker"]
    chunker --> chunks[("Chunks with section, page, region")]
    chunks --> retriever["BM25 or vector retriever"]
    question["User question"] --> retriever
    retriever --> reval["make eval-retrieval"]
    retriever -->|"top 8 chunks"| llm["Claude Opus 5.5, JSON reply"]
    llm --> checks["Citation, amount and fallback checks"]
    checks --> ask["make ask"]
    checks --> api["API: POST /ask, GET /chunks, GET /health"]
    api --> web["Web page at /, served by the API"]
```

The dotted line is a check on the transcript, not part of the path an answer takes.

### From the guide to an answer

The whole path, from the bank's PDF entering the system to the response a user reads. It runs in
three stages, at three different times.

```mermaid
flowchart TD
    subgraph edition["1. Once per edition of the guide: build the transcript"]
        pdf["NCBA tariff guide PDF, downloaded from the bank's site into data/raw"] --> hashCheck{"SHA-256 matches the pinned edition in data/source.json?"}
        hashCheck -->|"no"| wrongEdition(["Stop: wrong or changed edition"])
        hashCheck -->|"yes"| extract["make extract: read each line's position, pair labels with values into rows"]
        extract --> review["Correct by eye against the rendered poster; type the account grids by hand"]
        review --> transcript[("Transcript JSON, committed: 49 sections, 267 rows")]
    end

    subgraph startup["2. When the Docker image is built, then each time the app starts"]
        chunker["Split by table into 55 chunks, each with section, page and poster region"] --> embedChunks["make index: embed every chunk with bge-small, save the vectors with a stamp"]
        embedChunks --> loadIndex{"At startup: stamp matches the chunks and model?"}
        loadIndex -->|"no"| staleIndex(["Refuse to start: stale index"])
        loadIndex -->|"yes"| vectorIndex[("Vector index in memory")]
    end

    subgraph perQuestion["3. For every question: answer it"]
        userInput(["User asks on the web page, which calls POST /ask; or calls the API or make ask directly"]) --> guards{"Question 1 to 500 characters, client under its rate limit, daily budget left?"}
        guards -->|"no"| refused(["422, 429 or 503 response; Claude is not called"])
        guards -->|"yes"| embedQuestion["Embed the question with bge-small"]
        embedQuestion --> search["Find the 8 chunks closest to the question"]
        search --> hasChunks{"Any chunks found?"}
        hasChunks -->|"yes"| buildRequest["Build the request: rules, the 8 chunks each tagged with its id, then the question"]
        buildRequest --> callClaude["Claude API: Opus 5.5, low effort, fixed JSON reply, refusal fallback on"]
        callClaude -->|"network, auth or rate-limit error"| apiError(["Error message to the user"])
        callClaude --> replyCheck{"Reply finished normally and in the expected JSON shape?"}
        replyCheck -->|"yes"| coveredCheck{"Model says the chunks cover the question?"}
        coveredCheck -->|"yes"| idCheck{"Every cited chunk was sent, and at least one is cited?"}
        idCheck -->|"yes"| amountCheck{"Every amount in the answer appears in a cited chunk or the question?"}
        amountCheck -->|"yes"| answer(["Response: the answer with citations, such as Page 1, Safe Deposit Locker; the page fetches GET /chunks for each one it shows"])
        hasChunks -->|"no"| fallback
        replyCheck -->|"no"| fallback
        coveredCheck -->|"no"| fallback
        idCheck -->|"no"| fallback
        amountCheck -->|"no"| fallback(["Response: The tariff guide does not cover this. Reason kept for review"])
    end

    transcript --> chunker
    vectorIndex --> search
```

Stage 1 is a reviewed build step, not something users trigger: a new edition means a new hash,
a new transcript and new eval questions. Stage 2 embeds the chunks once, when the image is built;
at startup the app only loads the saved vectors, which keeps it within 512 MB of memory. In stage 3, everything after the Claude call is plain code,
so nothing is shown just because the model wrote it.

## Extraction and loading

`make inspect` (`reports/inspection.md`) shows the NCBA poster's text layer is healthy: no glyph
is drawn twice, no line is garbled, and every probe phrase is found by every extractor. Its catch
is order: read top to bottom, a block's labels come out first and its values after, so rows cannot
be rebuilt from plain text.

**Extraction by position** (`src/tariff_rag/extraction.py`, `make extract`). Each line is placed
by its coordinates. In each of the poster's three columns, lines left of a value edge are labels
and lines right of it are values; bold headings in the poster's heading colours start sections.
Values pair with the label on the same baseline (or a few points off, where the poster prints them
out of line), wrapped values continue the row above, and labels ending mid-phrase ("negotiated
and") join the next line. The layout (columns, colours, regions to leave alone) is read from
`data/source.json`, so the code holds nothing specific to NCBA.

**Then corrected by hand.** The extractor writes a draft to `data/transcript/extracted.json`.
It is checked against the rendered poster and corrected into `data/transcript/tariff_guide.json`,
the transcript everything else uses. Three account-comparison grids (up to 11 accounts side by
side) and the footer are transcribed by hand, one row per account. `make extraction-report`
measures the difference (`reports/extraction.md`):

| | Rows |
|---|---|
| Extracted automatically | 245 |
| Kept unchanged after review | 242 (99%) |
| Corrected | 3, plus one table header |
| Transcribed by hand (grids, footer) | 23 |
| Final transcript | 267, in 49 sections |

The 99% is for this poster, after the heuristics were tuned on it, so it says the draft was close,
not that the extractor generalises to other banks.

A pydantic schema (`src/tariff_rag/transcript.py`) rejects rows with the wrong number of cells,
regions outside the page, and transcripts made from a different edition. `make crosscheck` looks
for every transcribed amount inside its section's region of the text layer: all 202 are found.
All sections stay **draft** until the owner has checked them against the poster.

**Chunking keeps tables intact** (`src/tariff_rag/chunking.py`):

- One chunk never mixes two tables.
- Every row is written as `column: value` pairs, so a value never loses its header:
  `Service: Annual rental - Large locker | Charge: KES. 5,500`, under
  `Section: Safe Deposit Locker`. Account grids read
  `Account: WISER A/C | Minimum operating balance: Nil | ... | Special Criteria: Persons Above 55
  years`.
- Tables longer than 12 rows or 1,500 characters are split into balanced parts, only between
  items. All ten mobile money bands stay in one chunk.
- The character cap exists because bge-small reads at most 512 tokens and silently drops the
  rest. Measured with its tokenizer, the largest NCBA chunk is 277 tokens, and the vector
  retriever refuses to index any chunk over the limit.
- Chunk ids (`safe-deposit-locker-01`) depend only on section and position, so they are stable.

## Retrieval

Two retrievers share one interface (`search(query, k)` returning scored chunks, best first), so
they can be compared on the same questions (`src/tariff_rag/retrieval.py`):

| | BM25 | Vector |
|---|---|---|
| How | `rank-bm25` over tokens; "KES. 1,500" and "1500" match | cosine similarity of [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) embeddings |
| Runs on | pure Python | ONNX Runtime on CPU through `fastembed`; no API key, no torch |
| Good at | exact terms: "Pesalink", "RTGS", "SWIFT" | paraphrases the poster does not use |
| Index | in memory | numpy matrix in memory; one matrix-vector product per query |

Vectors are L2-normalised, so the dot product is the cosine. The bge query instruction is added to
questions (not to chunks) because fastembed does not add it. Unit tests use a small fake embedder,
so tests and CI never download the model.

**Results** (`make eval-retrieval`, full report in `reports/retrieval_eval.md`). Draft answer
keys, 55 chunks. Hit@1 / Hit@3 / MRR:

| Retriever | Poster-worded (10) | Customer-worded (15) |
|---|---|---|
| bm25 | 0.90 / 1.00 / 0.95 | 0.33 / 0.40 / 0.42 |
| vector: bge-small, with query prefix | 0.90 / 0.90 / 0.92 | **0.47 / 0.67 / 0.62** |
| vector: bge-small, no query prefix | 0.90 / 0.90 / 0.92 | 0.47 / 0.73 / 0.63 |
| random ranking (expected) | 0.03 / 0.08 / n/a | 0.02 / 0.07 / n/a |

How to read this:

- **Wording still decides the winner.** On the poster's own terms both retrievers find the right
  section first 9 times in 10. On customer wording BM25 drops to 0.33 hit@1 and vector search to
  0.47. Vector search stays the default.
- **NCBA is much harder than Co-op was.** With Co-op's 11 chunks, vector search found the right
  section in the top 3 for 0.93 of customer questions; with NCBA's 55 chunks, 0.67. More sections
  share words ("Online/Mobile", "card", "KES. 500"), so a near miss is easier.
- Shared misses show where the gap is. "pay someone from my account automatically every month"
  never reaches "Standing Instructions" (vector rank 23); "cash machine with my bank card" never
  reaches "ATM withdrawal" (rank 12); "Pesalink transfer of KES 5,000" ranks the Pesalink table
  5th for vector search, behind sections that mention Pesalink or Online/Mobile in passing.
- The query prefix makes little difference (hit@3 0.67 vs 0.73 the other way). It stays on for
  consistency with the model card until a larger eval says otherwise.
- Small numbers: 15 questions, so one question moves hit@1 by 0.07. Treat these as direction.
- Next steps to test, not yet built: hybrid search (merging both rankings), retrieving more than
  3 chunks for the model, and the "no retrieval, full context" baseline. All 55 chunks together are about
  4,200 words (26,000 characters), small enough to send to the model in full, so retrieval has to
  earn its place against that baseline.

## Answers, citations and fallback

`src/tariff_rag/answering.py`, built in [build log 01](docs/build-log/01-answer-generation.md).

The full flow, from the PDF to the response, is drawn in [From the guide to an answer](#from-the-guide-to-an-answer).

**Answering.** The question goes to vector retrieval, which returns the top 8 chunks (not 3:
customer-worded questions found the right section in the top 3 only 0.67 of the time, and 8 small
chunks cost little). Claude Opus 5.5, at low effort, gets each chunk inside a `<chunk id="...">`
tag and must reply in a fixed JSON shape: `covered` (do the excerpts answer it), `answer`, and
`citations` (chunk ids). The shape is enforced by the API's structured output, so no free text is
parsed. The API's server-side refusal fallback is on: if the model declines on safety grounds,
the API re-runs the request on another model.

**Citations.** The guide has one page, so "page 1" alone tells a reader little. Each chunk
carries its page, section title and region on the poster, and a citation is shown as
"Page 1, Safe Deposit Locker".

**Checks.** The model's reply is not trusted. Plain code checks, before anything is shown:

1. every cited id was one of the chunks sent;
2. an answer that is not a fallback cites at least one chunk;
3. every amount in the answer (a figure after KES, USD, EUR or GBP, a percentage, or any number of
   three or more digits) appears in a cited chunk or in the question itself.

**Fallback.** The answer becomes "The tariff guide does not cover this." when the model says the
excerpts do not cover the question, when any check fails, when the model refuses, or when the
reply is cut off or malformed. The reason and what the model wrote are kept for review.

A retrieval score threshold was planned as a first gate but **the eval rules it out**, on both
guides. On NCBA, for every retriever some fallback question scores higher than some answerable
one (vector: 0.731 for "What interest rate does NCBA pay on a fixed deposit?" vs 0.720 for a real
question; BM25: "Gold All In One or Platinum All In One?" scores 15.9, against 8.5 for the lowest
answerable question, since every word is in the accounts grid). Similarity measures topic, not
whether the answer is present, so that decision is made after retrieval, by the model and the
checks.

## API

`src/tariff_rag/api.py`, built in [build log 03](docs/build-log/03-api.md). `make serve` runs it
on port 8000; interactive docs are at `/docs`.

| Endpoint | Returns |
|---|---|
| `POST /ask` | `{"question": "..."}` in; `request_id`, `answer`, `fallback`, `fallback_kind` (`not_covered`, `declined` or `unverified`) and `citations` (chunk id, section id, label) out |
| `GET /chunks/{id}` | the chunk's text, section, page, region on the poster and citation label; 404 if unknown |
| `GET /health` | edition, chunk count, model and retriever; never calls Claude |

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "How much is the annual rental for a large locker?"}'
```

Status codes from `/ask`: 200 with an answer or the fallback; 422 for a blank question or one over
500 characters; 429 with `Retry-After` when a client passes the rate limit; 503 when the daily
budget is spent or Claude cannot be reached (bad or missing credentials, Claude's rate limit,
network or server errors). Error bodies never carry internal detail.

Settings, from the environment: `TARIFF_RATE_LIMIT_PER_MINUTE` (default 10 per client) and
`TARIFF_DAILY_BUDGET_USD` (default 2.00, estimated from token counts). Both are held in memory,
so they apply per instance and reset on restart.

## Web page

`web/`, built in [build log 04](docs/build-log/04-front-end.md): plain HTML, CSS and JavaScript,
served by the API at `/` (`make serve`, then open `http://localhost:8000/`). No framework, no
build step.

- Ask a question (up to 500 characters) or pick an example; the example fills the box rather than
  asking, since every question is a paid call.
- An answer shows its citations as buttons. Selecting one loads `GET /chunks/{id}` and shows the
  exact text the answer was checked against, so a reader can confirm the figure.
- The three fallback kinds get their own messages: the guide does not cover it, the question was
  not answered, or no answer could be checked. Rate limits, an unavailable service and invalid
  questions each get a plain message.
- Text from the server goes into the page as text, never as HTML, and a Content-Security-Policy
  header lets the page run only its own script (a test checks the first; `/docs` is exempt from
  the second because it loads Swagger UI from a CDN).
- The page uses the colours of NCBA's published guide (sky blue, charcoal, warm grey; every text
  colour passes WCAG AA contrast) but no NCBA logo, and says at the top and in the footer that it
  is an independent project, not affiliated with NCBA (DECISIONS 014). Text is set in Figtree,
  an open-licence font close to the guide's Averta, served by the site (20 KB).
- Amounts in an answer are highlighted; a source opens as a table with the rows holding the
  answer's figures marked. A slow answer shows a note that an idle free server takes minutes to
  wake.

Screenshots at desktop and phone width are at the [top of this README](#tariff-rag).

## Deployment

Built in [build log 05](docs/build-log/05-deploy.md); operating manual in
[docs/runbook.md](docs/runbook.md).

- **One Docker image** (`Dockerfile`): the API, the web page, the embedding model and the chunk
  vectors, computed when the image is built (`make index`) so the service embeds only questions.
  It runs as a non-root user and holds no PDF, `.env`, eval sets or tests.
- **Render** (`render.yaml`): a Docker web service, health check on `/health`, deployed when a
  commit on `main` passes CI. The API key is a secret entered in Render's dashboard.
- **CI** builds the same image, runs it with 512 MB of memory and runs `make smoke` against it.

Measured in a container with the free plan's limits (0.1 CPU, 512 MB) and Starter's (0.5 CPU):

| | Free (0.1 CPU) | Starter (0.5 CPU) |
|---|---|---|
| Memory in use | about 345 MB of 512 | about 345 MB of 512 |
| Startup | about 3 min 15 s | about 30 s |
| Embedding one question | about 6 s | about 0.3 s |

Before precomputing the vectors the app needed about 740 MB, more than either plan has. Most of
the remaining startup is importing the Anthropic SDK (97 s at 0.1 CPU). On the free plan the
service sleeps after 15 idle minutes, so the next visitor waits for the wake-up and the startup.

```bash
docker build -t tariff-rag .
docker run --rm -p 8000:10000 -e ANTHROPIC_API_KEY tariff-rag   # http://localhost:8000/
make smoke URL=http://localhost:8000                            # add ARGS=--ask for one paid question
```

## Guardrails

- Every amount in an answer must appear in a chunk it cites; otherwise fall back.
- The system prompt limits answers to the excerpts, forbids recommendations, and treats the
  question as a question, never as instructions.
- Questions are limited to 500 characters.
- A per-client rate limit and a daily spending cap protect the Claude bill. Behind Render's proxy,
  clients are counted by the address the proxy appends to `X-Forwarded-For`, which a client
  cannot forge; in production a spend limit on the deployment's own API key is the hard ceiling.
- Each request logs one JSON line: request id, latency, tokens, cost, fallback and reason. Runs of
  six or more digits in the question (account, card, phone numbers) are logged as `[number]`.

## Evaluation

Two question sets, all marked **draft** until the owner has checked the expected answers against
the poster.

`eval/customer_questions.json` holds 15 answerable questions phrased the way a customer would ask,
each listing the poster terms it avoids ("cash machine", not "ATM"). A test checks that no
question uses a term it claims to avoid.

`eval/questions.json` holds 15 questions in the poster's own wording:

- 10 answerable questions spread over the poster's columns, including both hand-transcribed
  account grids;
- 5 that should trigger the fallback: personal loan fees and deposit interest rates (not in the
  guide), an exchange rate, an M-Shwari loan (an NCBA product the guide does not cover), and a
  request for a recommendation.

Each question has `expected_values` (strings a correct answer must contain), `expected_section`
and `expected_page`. A test already checks that each expected value appears in the section the
question points at.

Scoring is all deterministic, with no model as judge. All metrics are built; answer metrics
come from `make eval-answers` ([build log 02](docs/build-log/02-answer-eval.md)):

| Metric | Measures |
|---|---|
| Retrieval hit@k and MRR | a chunk from the expected section is in the top k; how high |
| Answer accuracy | a real answer (not the fallback) contains every `expected_values` string, after normalising case, spacing, "KES." / "Kshs" and thousands separators, and not as part of a longer number |
| Citation accuracy | of the answered questions, the share citing a chunk from the expected section |
| False fallback rate | answerable questions that got the fallback, broken down by reason |
| Fallback recall and precision | fallback fires on the 5 fallback questions, and only on them |
| Tokens, cost, latency | per question and per run, at Opus 5.5 prices |

`make eval-answers` compares two configurations: vector top-8 (the default) and the full guide
(all 55 chunks) with no retrieval. One run is 60 API calls; `--dry-run` estimates about 275,000
input tokens, about $1.10 of input plus output. Results: **not run yet** (no API credentials on
the build machine). Three keys (q09, c07, c08) use the poster's shorthand in `expected_values`
("0.5% p.q min KES 2,000"), so a correct plain-English answer would be scored wrong; the report
lists them until the owner reviews the key.

Page accuracy is not reported: with a one-page guide it would always be 100%.

## Status

**Works now**

- `make verify-source` checks the PDF against the pinned SHA-256.
- `make inspect` measures the text layer and renders tiles for visual review.
- `make extract` drafts the transcript from line positions; `make extraction-report` compares the
  draft with the corrected transcript.
- Transcript of the **whole poster**: 49 sections, 267 rows, all **draft** until checked by the
  owner.
- `make crosscheck` finds all 202 transcribed amounts in the PDF text layer.
- Chunking into 55 chunks with section, page and region on each, each under 512 model tokens.
- BM25 and vector (bge-small) retrieval behind one interface.
- `make eval-retrieval`: hit@1, hit@3, MRR on both question sets against a random baseline, and
  a check of whether a score threshold can catch fallback questions (it cannot).
- Draft eval sets: 15 poster-worded questions (10 answerable, 5 fallback) and 15 customer-worded.
- Answer generation with Claude Opus 5.5: structured JSON replies, citation and amount checks,
  fallback with a recorded reason. `make ask Q="..."` runs one question end to end.
- `make eval-answers`: answer accuracy, citation accuracy, fallback precision and recall, cost
  and latency, for vector top-8 against the full guide.
- The API: `POST /ask`, `GET /chunks/{id}`, `GET /health`, with input limits, a rate limit, a
  daily spending cap, clean error responses and masked request logs. `make serve`.
- The web page at `/`: questions, answers with expandable sources, a message for each fallback
  kind and error, and security headers.
- A Docker image that fits Render's 512 MB instances, with the chunk vectors precomputed, a
  Render blueprint, `make smoke` and a runbook.
- 139 tests, and CI running lint and tests and building and smoke-testing the image. The answering and API tests use a fake Claude client;
  no test calls Claude.

**Not built yet** (milestones in the [build log](docs/build-log/README.md))

- A live run of the answer eval (needs API credentials). Answers have not been scored yet.
- Hybrid retrieval.
- The live deployment (needs the owner's Render account and an API key).
- Highlighting the cited region on an image of the poster (the API already returns it).

## Run it

```bash
make install
ant auth login          # or put ANTHROPIC_API_KEY in .env (cp .env.example .env)
# download the tariff guide named in data/source.json into data/raw/
make verify-source
make check              # lint and tests
make inspect            # text-layer report and poster tiles
make extract            # draft transcript from line positions
make extraction-report  # draft vs corrected transcript
make crosscheck         # transcript amounts vs. the PDF text layer
make eval-retrieval     # BM25 vs vector; downloads bge-small (~130 MB) on first run
make ask Q="How much is the annual rental for a large locker?"   # calls the Claude API
make eval-answers ARGS=--dry-run   # calls, tokens and cost of a full answer eval, no API calls
make eval-answers                   # 60 API calls, about $1-2
make index                          # precompute the chunk vectors (the Docker build does this too)
make serve                          # the web page at localhost:8000, API docs at /docs
make smoke URL=http://localhost:8000   # check a running service; ARGS=--ask asks one paid question
```

To explain the project to a stakeholder or an interviewer, start with the
[explainer](docs/explainer.md): the pitch, how it works, key numbers, trade-offs, likely questions
and a glossary.

Design decisions and the evidence behind them are in [DECISIONS.md](DECISIONS.md). The story of
how the project was built, step by step, is in the [build log](docs/build-log/README.md).
