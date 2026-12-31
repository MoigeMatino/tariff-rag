# 09: A demo with scripted answers, and a video

Date: 2026-12-31. Branch: `m9-demo`.

## In plain words

The live site can't answer yet: answers come from Claude, and the API key isn't added. So the page
now has a demo, at `/?demo`, that shows four questions answered. Everything except the final
answer-writing step is the real system: it finds the right part of NCBA's guide and checks every
figure against it. The answers themselves were written by hand from the guide's text, and the page
says so. There's also a 40-second video of it for the README and the portfolio site.

## Plan

1. Record four answers through the real search and checks, with only Claude scripted.
2. A `/?demo` mode on the page that replays them and says they're scripted.
3. A video, recorded the same way as PulseCheck's and Second look's.
4. Docs, and the video on the portfolio site (its own pull request there).

## What was done, why and how

- **`scripts/record_demo.py`** builds the app as `serve` does (real vector index, real `Answerer`)
  but passes a `ScriptedClaude` instead of the Anthropic client: the same `beta.messages.create`
  call, returning a scripted reply for each question. It then calls `/health`, `/ask` and
  `/chunks/{id}` through FastAPI's test client and saves the responses to `web/demo/`. It stops
  if any answer's fallback isn't the one expected, so a scripted reply that fails the checks can't
  be recorded.
- **The questions:** a large locker (one source, two figures), a cheque book (three sizes), RTGS
  (two sources: outgoing and incoming) and a car loan's interest rate, which the guide doesn't
  cover, so it shows the fallback.
- **`web/app.js`:** with `?demo`, the three API calls go to the recorded files through one
  `call()` function; everything after them (rendering, source tables, highlighted figures) is the
  live code. The recorded questions replace the popular questions, and any other question gets
  "the demo has four answers".
- **`tests/test_demo.py`:** each recorded excerpt must still match the guide's chunk word for word,
  and each amount in an answer must be in what it cites. If the transcript changes, these fail
  first: run the recorder again.
- **`make video`** (`scripts/record-video.mjs`): headless Chrome walks through the demo, with a
  pointer so a viewer can follow, while its frames are saved; ffmpeg makes a 40-second MP4
  (1.5 MB), a GIF for the README (2.7 MB) and a poster (the answer with its source table open).
  No packages from npm.
- Decision [016](../../DECISIONS.md). No eval sets, source hashes or live `/ask` code changed.

## What was learned

- Because the Claude client is passed in rather than created inside `Answerer`, the demo needed no
  change to the answering code at all: the seam built for tests served the demo too.
- The checks only prove each figure appears in a cited excerpt, not that the sentence reads it
  correctly. A human still has to read the scripted answers, as with Claude's.

## Questions you could be asked

**Isn't a scripted demo faking it?**
It would be if it pretended otherwise. The page says the answers are scripted, and only that step
is: the search, the excerpts and the checks shown are the real ones, recorded through the real
route.

**Why not wait for the API key?**
The key waits on billing. Until then the link on the portfolio showed an error; now it shows the
parts that are built, honestly labelled.

**How do you stop the demo going stale?**
A test compares every recorded excerpt with the current guide and checks every amount. A change to
the transcript fails it, and `uv run python scripts/record_demo.py` records again.

**Why a GIF and an MP4?**
GitHub plays a GIF inline in a README but not an MP4 from the repository; the site plays the MP4,
which is smaller and sharper.
