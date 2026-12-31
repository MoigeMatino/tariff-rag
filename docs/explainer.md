# tariff-rag, explained

A guide to explaining this project: to a stakeholder in a few minutes, or to an interviewer in
depth. Every number here comes from a run recorded in the [build log](build-log/README.md); where
something has not been measured yet, this guide says so.

Contents:

1. [The pitch](#1-the-pitch)
2. [How it works, in plain words](#2-how-it-works-in-plain-words)
3. [Key numbers](#3-key-numbers)
4. [The decisions that matter, and their trade-offs](#4-the-decisions-that-matter-and-their-trade-offs)
5. [What is not proven yet](#5-what-is-not-proven-yet)
6. [What I would do differently or next](#6-what-i-would-do-differently-or-next)
7. [Questions you could be asked](#7-questions-you-could-be-asked)
8. [Glossary](#8-glossary)
9. [Where to find things](#9-where-to-find-things)

## 1. The pitch

### In 30 seconds

> Bank fee guides are dense posters full of tables, and people misread them or ask a chatbot
> that answers confidently with no source. I built an assistant over NCBA Bank Kenya's published
> tariff guide that answers fee questions with the exact figure and a citation to the part of the
> guide it came from, and says "the guide does not cover this" instead of guessing. Every amount
> in an answer is checked in code against the cited source before it is shown, and the whole thing
> is measured by an automated evaluation, served through an API and a web page.

### In 2 minutes

> The source is one A3 poster PDF. I pin its exact edition with a SHA-256 hash so results always
> refer to the same document. I extract its tables by the position of each line of text on the
> page, correct the draft by eye against the rendered poster, and store it as a structured
> transcript: 49 sections, 267 rows.
>
> I split the transcript into 55 chunks, one table (or part of a table) each, with every value
> written next to its column name so it never loses its meaning. When a question comes in, a small
> embedding model finds the 8 most similar chunks, and Claude answers from only those, in a fixed
> JSON shape: whether the excerpts cover the question, the answer, and the chunk ids it relied on.
>
> Then plain code checks the reply: every cited chunk must be one we sent, an answer must cite
> something, and every amount in the answer must appear in a cited chunk. If any check fails, the
> user gets the fallback, never an unchecked figure.
>
> It is measured with two question sets, one in the poster's wording and one in a customer's, and
> scored by code, not by another model. Retrieval finds the right section in the top 3 for 9 of 10
> poster-worded questions but only 2 of 3 customer-worded ones, which is the known weak spot.
>
> It runs as a FastAPI service with a rate limit, a daily spending cap and logs that mask account
> numbers, plus a plain web page where each citation opens the exact source text. It ships as one
> Docker image to Render. To fit Render's 512 MB servers I moved the chunk embedding from startup
> to image build time, which halved memory from about 740 MB to about 345 MB.

### For a non-technical stakeholder

> You ask a question about a bank charge in your own words. The assistant looks up the relevant
> part of the bank's official fee guide, answers with the exact charge, and shows you the line of
> the guide it used so you can check it. If the guide does not say, it tells you so rather than
> guessing. It never shows a figure it could not find in the guide.

## 2. How it works, in plain words

The full diagram is in the README, "From the guide to an answer". Three stages run at three
different times.

**Stage 1: once per edition of the guide (a reviewed build step).**

1. Download the PDF and check its fingerprint (SHA-256) against the pinned edition. A different
   file is refused.
2. Read the text with its position on the page. On this poster, reading top to bottom gives all
   of a table's labels first and its values after, so plain text cannot rebuild the rows; pairing
   them by position can.
3. A person compares the draft with the rendered poster and corrects it. Three wide comparison
   grids are typed by hand. The result is the transcript, a JSON file that is the single source of
   truth.

**Stage 2: when the Docker image is built, and when the app starts.**

4. Split the transcript into 55 chunks. A chunk never mixes two tables, and each row is written
   as `column: value` pairs, for example
   `Service: Annual rental - Large locker | Charge: KES. 5,500`.
5. Turn each chunk into a vector (a list of 384 numbers that captures its meaning) with a small
   local model, bge-small. This happens once, when the Docker image is built; the vectors are
   saved with a stamp, and at startup the app loads them, refusing to start if the stamp says
   they were made from different chunks or another model.

**Stage 3: for every question.**

6. Turn the question into a vector the same way and take the 8 closest chunks.
7. Send Claude the rules, the 8 chunks (each tagged with its id) and the question. Claude must
   reply in a fixed JSON shape: `covered`, `answer`, `citations`.
8. Check the reply in code: finished normally, right shape, covered, cited ids were sent, at least
   one citation, every amount present in a cited chunk.
9. Return the answer with citations, or the fallback with its kind (not covered, declined,
   unverified). The web page shows each citation as a button that opens the source text.

**Around it:** an API (`POST /ask`, `GET /chunks/{id}`, `GET /health`), a per-client rate limit, a
daily spending cap, one JSON log line per request with long numbers masked, and a web page served
by the same app. It all ships as one Docker image, deployed to Render whenever a change merged
into `main` passes CI.

## 3. Key numbers

| What | Number | Source |
|---|---|---|
| Source | 1 page A3 poster, edition NCBA TARIFF/05/26 | `data/source.json` |
| Transcript | 49 sections, 267 rows, about 6,600 model tokens | build log 00 |
| Extraction | 245 rows drafted automatically, 242 kept unchanged (99%), 3 corrected, 23 typed by hand | build log 00 |
| Cross-check | 202 of 202 transcribed amounts found in the PDF's text layer | build log 00 |
| Chunks | 55, largest 277 tokens (the embedding model reads at most 512) | README, Extraction |
| Retrieval, poster wording (10 questions) | vector: hit@1 0.90, hit@3 0.90; BM25: 0.90, 1.00 | build log 00 |
| Retrieval, customer wording (15 questions) | vector: hit@1 0.47, hit@3 0.67; BM25: 0.33, 0.40 | build log 00 |
| Input per question | vector top 8: about 1,600 tokens (about $0.006); whole guide: about 7,600 (about $0.03) | `make eval-answers ARGS=--dry-run` |
| Full answer eval | 60 calls, about $1.10 of input plus output | dry run, build log 02 |
| Tests | 133, none of which call Claude | `make check` |
| Guards | 500 characters per question, 10 questions a minute per client, $2 a day | `api.py` |
| Memory | about 740 MB when every chunk was embedded at startup; about 345 MB with the vectors precomputed (Render's small servers have 512 MB) | build log 05 |
| Startup in the container | about 3 min 15 s at 0.1 CPU (Render free), about 30 s at 0.5 CPU (Starter); the Anthropic SDK import is the biggest part | build log 05 |
| Docker image | 934 MB, including the embedding model | build log 05 |

**Answer accuracy is not in this table because it has not been measured yet.** The eval is
built and tested, but the live run needs API credentials.

## 4. The decisions that matter, and their trade-offs

Each links to its record in [DECISIONS.md](../DECISIONS.md).

| Decision | Why | What it costs |
|---|---|---|
| **Pin the source by hash** (002) | Results always refer to one exact document; the answer key is only true for one edition | A new edition is deliberate work: new hash, transcript and eval sets |
| **Extract by position, then correct by hand** (004, 007) | The text layer is accurate but out of order; a person is the check an extractor cannot give itself | Manual review per edition; the 99% figure is for this poster, after tuning on it |
| **Chunk by table, values next to column names** (005) | A fee without its column header is meaningless; one table answers most questions | Some long tables are split into parts |
| **Vector retrieval with a small local model, no score threshold** (006) | Handles paraphrase better than keyword search; runs on CPU with no API key | Customer wording is still weak; similarity cannot tell "on topic" from "answered" |
| **Claude in a fixed JSON shape, checks in code** (008) | The fallback is a field, not a phrase; a wrong fee with a citation is worse than no answer | A correct answer can be rejected if it states an amount not in its cited chunk |
| **Score with code, compare with the whole guide** (009) | Fees either match or they don't; a judge model would need its own evaluation | Strict matching can mark a correct but differently worded answer wrong (3 keys are flagged) |
| **One branch and pull request per milestone** (010) | CI and review happen before a change lands | Slower than pushing straight to `main` |
| **Plain errors, in-memory limits, masked logs** (011) | Callers can't fix server errors and shouldn't see internals; one instance needs no shared store | Limits reset on restart and don't work across several instances |
| **Plain-file front end on the same server** (012) | No build step, no CORS, one deploy | No component framework if the page grows a lot |
| **NCBA's colours, independence stated up front** (014) | A polished page that feels connected to the guide it answers from | Risk of looking official, handled with no logo, a notice at the top and a test that keeps it there |
| **Bring your own key locally; owner's key for the hosted demo** (015) | Anyone can run it with their own key in one step; demo visitors need nothing | The hosted demo's cost is the owner's, bounded by the rate limit and daily cap |
| **One container on Render, index precomputed** (013) | Fits 512 MB; nothing downloads at startup; deploys only after CI passes | Free plan sleeps and starts slowly (minutes at 0.1 CPU); the image is large |

## 5. What is not proven yet

Say these plainly; they make the rest more credible.

- **Answer quality.** No live answer has been scored. The checker passes every correct answer in
  the key (an offline test), but how often Claude answers correctly is unknown until
  `make eval-answers` runs.
- **Whether retrieval beats sending the whole guide.** The guide is small (about 7,600 tokens per
  request with instructions). The eval compares the two; until then, retrieval's value is
  unproven.
- **The answer key.** The transcript and the expected answers are drafts until the owner checks
  them against the poster.
- **Customer wording.** Retrieval finds the right section in the top 3 for only 10 of 15
  customer-worded questions. Sending 8 chunks instead of 3 is the current mitigation.
- **The live service.** The image, blueprint and runbook are built and tested in a container with
  Render's limits, but it is not deployed until there is a Render account and an API key. How
  Render's proxy fills `X-Forwarded-For` is reasoned, not yet checked (the runbook has a one-call
  check).

## 6. What I would do differently or next

- **Run the answer eval before building more on top of it.** The API and page were built while
  waiting for credentials; ideally the eval decides the configuration first.
- **A larger eval with a held-out split.** 30 questions is enough to find bugs, not to tune
  against: one question moves hit@1 by 0.07.
- **Hybrid retrieval** (keyword plus vector), since BM25 wins on exact terms like "RTGS" and
  vectors on paraphrase.
- **Prompt caching if the whole guide wins.** The guide would be a fixed prefix, so repeated
  requests would read it from cache at a fraction of the price.
- **A lighter image and faster start.** The PDF libraries are only needed to build the
  transcript and could leave the image; if the whole-guide configuration wins the eval, the
  embedding model could go too.
- **Let a bank upload its own guide.** The extractor reads its layout settings from
  `data/source.json`, which is a start, but a new poster still needs review by a person.

## 7. Questions you could be asked

### About the problem and approach

**Why build this at all? Why not just read the PDF?**
The poster has 267 rows in 49 sections; finding one fee and the right conditions is slow and
error-prone. The point is not to replace the guide but to find the right line fast and show it,
so the reader can still check it.

**Why retrieval-augmented generation (RAG) instead of fine-tuning a model?**
Fees change with every edition. With RAG, a new edition means a new transcript; with fine-tuning
it would mean retraining, and the model could still blend old and new figures from memory. RAG
also gives citations for free: the answer can point at the chunk it came from.

**The guide is small. Why retrieve at all instead of sending all of it?**
A fair challenge, and the project treats it as one. The whole guide is about 7,600 tokens per
request, which a current model handles easily. Retrieval sends about 1,600, about a fifth of the
input cost, and gives the model less to get confused by. But that is a hypothesis: the answer
eval runs both side by side, and if the whole guide is as accurate, it wins on simplicity.

**Why Claude, and why that model?**
Claude Opus 5.5 supports structured output (a guaranteed JSON shape) and a server-side refusal
fallback on the same request. Effort is set to low because this is a short lookup, not long
reasoning. The model name is one setting, so a cheaper model can be compared in the eval.

### About accuracy and hallucination

**How do you stop it inventing fees?**
Three layers. The prompt tells Claude to answer only from the excerpts and quote fees exactly.
The reply must cite chunk ids. Then code checks that every amount in the answer appears in a
cited chunk; if not, the user gets the fallback. The model's word is never the last check.

**What if the model cites the right section but gets the fee wrong?**
The amount check catches it: the wrong figure is not in the cited chunk. It checks against cited
chunks only, not all retrieved ones, so a fee copied from a chunk that was not cited also fails,
since the citation would point the reader at the wrong place.

**What can the checks not catch?**
An amount that is in the cited chunk but attached to the wrong service (the large-locker fee
given for a small locker). Small bare numbers like "10 transactions" are not checked. And
"covered" is the model's judgement. The eval measures how often these happen.

**Why not use a similarity score threshold to detect unanswerable questions?**
I tested it, and it fails: some questions the guide does not answer score higher than real ones
("What interest rate does NCBA pay on a fixed deposit?" scored 0.731, above a real question at
0.720). Similarity measures topic, not whether the answer is there. So that decision is made after
retrieval, by the model and the checks.

### About evaluation

**How do you know it works?**
Two question sets with expected answers: 15 in the poster's wording (10 answerable, 5 it should
decline) and 15 in a customer's wording. Code scores answer accuracy, citation accuracy, fallback
precision and recall, cost and latency. Retrieval is scored separately against a random baseline.

**Why not use a model as a judge?**
Fees match or they don't, so string matching after normalising ("KES." vs "Kshs", "1,750" vs
"1750") is exact and free. A judge model would itself need evaluating.

**What bugs did testing find?**
The first matcher found "KES 5,500" inside "KES 55,000"; fixed by not matching inside longer
numbers. "5,500.00" did not match "5,500"; fixed by normalising decimals. Three answer keys fail
their own check because their values use the poster's shorthand. I reported those instead of
editing the key, because changing the key to make a run pass invalidates the evaluation.

**How would you improve retrieval on customer wording?**
Hybrid search, more customer-worded questions to measure it properly, and possibly rewriting the
question into the poster's vocabulary before searching. Each would be measured on a held-out set.

### About engineering

**Why pin the PDF by hash?**
Banks republish guides under similar names. The hash guarantees every run, mine and CI's, uses
byte-for-byte the same document, so a score means "correct against this exact edition".

**Why extract by position?**
This poster's text layer is accurate but comes out of order: a block's labels first, then its
values. Pairing them by their position on the page rebuilds the rows; 242 of 245 drafted rows
survived review unchanged.

**How do you stay within budget? What stops people asking too much?**
Five layers, from cheapest to strongest:
1. *Each question is cheap.* About 1,600 input tokens and a short reply, so roughly a cent. Only
   the 8 closest chunks go to Claude, at low effort. The output cap (16,000 tokens, thinking
   included) bounds the worst single question at about $0.33.
2. *Nothing is spent on bad input.* Blank questions and questions over 500 characters are rejected
   before Claude is called. The example questions fill the box rather than asking.
3. *A per-person rate limit.* 10 questions a minute for each client, counted by the address
   Render's proxy records, which a client cannot fake.
4. *A daily cap in the app.* Each call's cost is estimated from its token counts. At $2.00 for the
   day (UTC, about 200 questions) the service stops calling Claude and says it is unavailable
   until the next day.
5. *A hard ceiling at Anthropic.* The deployment has its own API key with a monthly spend limit
   set in the Anthropic Console. Anthropic enforces it whatever the app does.
The honest weak spot is layer 4: its counter lives in memory, and the free plan restarts the
service after 15 idle minutes, which resets it. That is why layer 5 exists. Next steps if
traffic grew: keep the counter in a small shared store, cache answers to repeated questions, and
add a bot check such as Cloudflare Turnstile.

**How is the API protected from abuse and runaway costs?**
Questions are capped at 500 characters; each client gets 10 questions a minute (429 with
`Retry-After` after that); and the API stops calling Claude once the day's estimated spend reaches
a cap (503). In production a spend limit in the Anthropic Console is the hard ceiling, because the
in-app cap lives in memory and resets on restart.

**What happens when Claude is down or the key is wrong?**
The API returns a 503 with a fixed message; the cause goes to the log, never to the caller. A test
covers each error type. Running the real server without a key found one the tests had missed (the
SDK raises a `TypeError`, not an API error), which is now handled.

**What do you log, and what about privacy?**
One JSON line per request: request id, latency, tokens, cost, fallback kind and reason. Questions
are logged because real questions are how the eval grows, but any run of six or more digits
(account, card, phone numbers) is replaced with `[number]`. Client IPs are not logged.

**The page uses the bank's colours. Isn't that a problem?**
It could be mistaken for an official NCBA tool, so it uses the colours of the bank's published
guide but no logo, says "Independent project · not affiliated with NCBA" at the top, and a test
fails if that notice is moved down or the page title names NCBA.

**Why that font?**
The bank's guide uses Averta, a paid typeface. Figtree is an open-licence font with a similar
geometric look, served by the site as one 20 KB file, so every device shows the same font and the
page loads nothing from another website (which also keeps the security policy strict).

**How do people run it with their own key?**
`make setup` asks for the key with hidden input, checks it with a free call, and saves it in
`.env`, readable only by them. The key stays on their computer and goes only to Anthropic. Until a
key is set, the page shows a "Bring your own key" panel with the steps instead of an error. The
hosted demo uses the owner's key behind a rate limit and a daily budget, because most visitors
don't have a key.

**How is the front end secured?**
Text from the server is inserted as text, never as HTML, so a reply cannot inject a script; a test
fails if the code ever uses `innerHTML`. A Content-Security-Policy header allows only the page's own
script and styles.

**How do you test without spending money?**
A fake Claude client returns canned replies, so all 175 tests run offline in about two seconds.
Paid runs (`make ask`, `make eval-answers`) are separate commands with a dry run that prints the
cost first.

**How would you scale it?**
For more traffic: several instances need the rate limit and spending cap in a shared store such as
Redis. For more banks: one transcript and one eval set per guide, chosen per request, with an
upload flow that drafts the transcript and a person to review it.

### About deployment

**The live site can't answer yet. How do people see it work?**
`/?demo` replays four answers recorded through the real `/ask` route: the real search chose the
excerpts and the real checks read each reply. Only Claude's reply was scripted, from the guide's
text, and the page says so. A test fails if the guide changes under the recording (build log 09,
DECISIONS 016).

**How is it deployed?**
One Docker image with the API, the web page, the embedding model and the precomputed chunk
vectors, run by Render as a web service described in `render.yaml`. Merging into `main` deploys
it, but only after CI passes; CI builds the same image, runs it with 512 MB of memory and
smoke-tests it.

**What was the hardest deployment problem?**
Memory. The app needed about 740 MB and Render's small servers have 512 MB. Measuring each step
showed that embedding all 55 chunks at startup cost about 380 MB and 17 seconds, for the same
result every time. Moving it to image build time brought the app down to about 345 MB.

**How do you know the deployed index matches the data?**
The saved vectors carry a stamp: the model's name and a hash of every chunk's id and text. At
startup the app compares it with the chunks it is about to serve and refuses to start on a
mismatch. A stale index would not crash anything; it would quietly send Claude the wrong chunks,
which is worse.

**Why is the free plan slow to start?**
It has a tenth of a CPU. Measured in a container with the same limits, startup takes about three
minutes, and importing the Anthropic SDK alone takes about 97 seconds of that. At half a CPU
(the $7 plan) it is about 30 seconds. The free plan also sleeps after 15 idle minutes, so a
visitor can hit the slow start. It is a cost-versus-experience choice, one line in `render.yaml`.

**How does the rate limit work behind a proxy?**
Behind Render's proxy every request comes from the proxy, so the client's address comes from the
`X-Forwarded-For` header. The obvious setting (uvicorn's `--proxy-headers`) takes the first entry,
and testing showed a client can write that one itself and get a fresh allowance per request. The
app takes the last entry instead, the one the proxy adds. A test checks that a forged entry is
ignored.

**How do you keep secrets out?**
The API key is entered in Render's dashboard and never in git. `.dockerignore` keeps `.env` and
the bank's PDF out of the image, and the image runs as a non-root user. The deployment has its own
key with a spend limit, so it can be revoked or capped without touching anything else.

**What happens during a bad deploy?**
Render sends traffic to a new version only after its health check passes; a version that never
becomes healthy is cancelled and the old one keeps serving. For a bad version that is healthy,
the runbook covers rolling back to the previous deploy and reverting the commit.

### About process

**How did you work?**
A plan before each milestone, written into a build log, then small commits on a branch, a pull
request with CI, and a written record of what was done, why and what was learned.

**What was the hardest part?**
Getting the data right. The extraction, the hand checks and the answer key took more care than
the model call, and they decide whether any score means anything.

**What surprised you?**
Similarity scores cannot detect unanswerable questions; more chunks made retrieval much harder
(top-3 accuracy on customer wording fell from 0.93 to 0.67 going from 11 to 55 chunks); and a
browser check found layout bugs that every test passed.

## 8. Glossary

| Term | Meaning here |
|---|---|
| **RAG** (retrieval-augmented generation) | Find the relevant source text first, then have the model answer from it |
| **Transcript** | The checked, structured copy of the poster (JSON) everything else is built from |
| **Chunk** | One table or part of a table from the transcript, the unit that is searched and cited |
| **Embedding / vector** | A list of numbers representing a text's meaning; similar texts get similar vectors |
| **bge-small** | The small open embedding model used here (384 numbers per text), run locally on CPU |
| **BM25** | Classic keyword search: ranks by shared words, weighted by how rare they are |
| **Cosine similarity** | How closely two vectors point the same way; the retrieval score |
| **Top-k** | How many best-matching chunks are sent to the model (8 here) |
| **hit@k** | Share of questions whose right section is among the top k results |
| **MRR** | Mean reciprocal rank: 1 if the right section is first, 0.5 if second, and so on, averaged |
| **Structured output** | The API guarantees the reply matches a given JSON shape |
| **Fallback** | "The tariff guide does not cover this.", shown instead of an answer that is not covered or fails a check |
| **Fallback kinds** | `not_covered` (the guide lacks it), `declined` (the model refused), `unverified` (an answer failed a check) |
| **Refusal fallback** | An API option that retries on another model if the first declines on safety grounds |
| **Effort** | A setting for how much the model reasons before answering; low here |
| **Tokens** | The units models read and bill by; roughly three quarters of a word |
| **SHA-256** | A fingerprint of a file's exact bytes; any change gives a different value |
| **Rate limit** | A cap on requests per client per minute (429 when passed) |
| **CSP** (Content-Security-Policy) | A response header telling the browser which scripts and connections the page may use |
| **CI** | Continuous integration: GitHub runs lint and tests on every pull request |
| **Docker image / container** | A packaged copy of the program and everything it needs; a container is a running image |
| **Render** | The hosting service that runs the container at a public address |
| **Blueprint** (`render.yaml`) | A file in the repository that describes the Render service, so its setup is versioned |
| **Health check** | A cheap request (`/health`) the host uses to decide whether a new version is ready for traffic |
| **Cold start** | The wait when a sleeping service is woken and has to start up again |
| **X-Forwarded-For** | A header in which proxies record the addresses a request passed through |
| **Smoke test** | A quick check that a running service answers its basic requests (`make smoke`) |
| **Runbook** | The operating manual for the live service (`docs/runbook.md`) |

## 9. Where to find things

| To see | Look at |
|---|---|
| The story, step by step | [build log](build-log/README.md), one entry per milestone |
| Each decision and its evidence | [DECISIONS.md](../DECISIONS.md) |
| Diagrams, endpoints, how to run it | [README](../README.md) |
| Answering and the checks | `src/tariff_rag/answering.py` |
| Scoring | `src/tariff_rag/answer_eval.py` |
| The API and its guards | `src/tariff_rag/api.py` |
| The web page | `web/` |
| The container and deployment | `Dockerfile`, `render.yaml`, [runbook](runbook.md) |
| The question sets | `eval/` |
