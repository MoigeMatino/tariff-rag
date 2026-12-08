# tariff-rag

Status: in progress. Source pinning, extraction, table-aware chunking, BM25 and vector retrieval
and a retrieval eval are built; answer generation, citations, fallback, the API and the front end
are not. See [Status](#status) and the [build log](docs/build-log/README.md).

A question-answering assistant over NCBA Bank Kenya's published tariff guide. The goal: answer
questions like "how much is an over-the-counter withdrawal of Kshs 50,000?" with the fee, a
citation to the part of the guide it came from, and a clear "the guide does not cover this" when it
does not. The end state is a deployed service: an API with a small web front end.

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

The project started on Co-op Bank Kenya's guide and switched to NCBA on 2026-12-08 at the owner's
request. The Co-op work is in git history and in `DECISIONS.md` 003–006; the switch is described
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
    retriever -.-> llm["Claude with cited context (planned)"]
    llm -.-> checks["Citation and fallback checks (planned)"]
    checks -.-> api["API and web front end (planned)"]
```

Solid lines are built. Dotted lines are planned.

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

## Citations and fallback (planned)

**Citations.** The guide has one page, so "page 1" alone tells a reader little. Each chunk
carries its page, section title and region on the poster. The model will be asked to cite chunk
ids such as `[safe-deposit-locker-01]`; a check will drop any id that was not in the retrieved
context and render the rest as "Page 1, Safe Deposit Locker".

**Fallback.** The answer is replaced with "The tariff guide does not cover this." when any of
these hold:

1. the model returns the fallback sentinel it is instructed to use when the context lacks the
   answer;
2. the answer has no valid citation.

A retrieval score threshold was planned as a first gate but **the eval rules it out**, on both
guides. On NCBA, for every retriever some fallback question scores higher than some answerable
one (vector: 0.731 for "What interest rate does NCBA pay on a fixed deposit?" vs 0.720 for a real
question; BM25: "Gold All In One or Platinum All In One?" scores 15.9, against 8.5 for the lowest
answerable question, since every word is in the accounts grid). Similarity measures topic, not
whether the answer is present, so that decision has to be made after retrieval.

## Guardrails (planned)

- Every amount in an answer must appear in one of the chunks it cites; otherwise fall back.
- Questions about other banks, exchange rates or financial advice get the fallback, not a guess.
- Inputs are length-limited, and text in a question that tries to override the instructions is
  treated as part of the question, not as instructions.
- Each query logs latency, token usage and cost. Questions are not logged with account numbers or
  other personal details.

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

Scoring, all deterministic. Retrieval metrics are built; the rest are planned:

| Metric | Measures |
|---|---|
| Retrieval hit@k and MRR (built) | a chunk from the expected section is in the top k; how high |
| Answer accuracy | all `expected_values` appear in the answer after normalising case and spacing |
| Citation accuracy | the cited section is the expected section |
| Fallback precision and recall | fallback fires on the 5 fallback questions and only on them |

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
- 62 tests and CI running lint and tests.

**Not built yet** (milestones in the [build log](docs/build-log/README.md))

- Answer generation, citation checks, fallback and guardrails.
- Answer-level eval. Only retrieval is measured so far.
- Hybrid retrieval and the full-context baseline.
- FastAPI endpoints, a web front end, and deployment.

## Run it

```bash
make install
cp .env.example .env   # add your Anthropic API key (not needed yet)
# download the tariff guide named in data/source.json into data/raw/
make verify-source
make check              # lint and tests
make inspect            # text-layer report and poster tiles
make extract            # draft transcript from line positions
make extraction-report  # draft vs corrected transcript
make crosscheck         # transcript amounts vs. the PDF text layer
make eval-retrieval     # BM25 vs vector; downloads bge-small (~130 MB) on first run
```

Design decisions and the evidence behind them are in [DECISIONS.md](DECISIONS.md). The story of
how the project was built, step by step, is in the [build log](docs/build-log/README.md).
