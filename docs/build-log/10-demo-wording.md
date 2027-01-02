# 10: The demo stops mentioning the API key

## In plain words

The demo page said its answers were scripted "because live answers from Claude wait on an API
key". That is setup detail for the owner, not something a visitor needs, and the portfolio site
shows a recording of this page. The note now says only what a visitor needs: the search and
checks are real, the answers are scripted, pick a question. The video was recorded again.

## Plan

Change the demo note and the demo's "four answers only" message, re-record `make video`, and put
the new video on the portfolio site (its issue #88, a review of how the site positions the
owner).

## What was done, why and how

- `web/index.html`: the demo note ends after "scripted from the guide's own text".
- `web/app.js`: asking the demo something it has no answer for says "This demo replays recorded
  answers, so pick one of the questions below the box", without the sentence about the key.
- `make video`: the recording is otherwise the same walk-through.
- Nothing else changed. The local "Bring your own key" panel stays: it is shown only to someone
  running the project on their own computer without a key, where the instructions are the point.
  The hosted service's message when it can't answer already says only that the service isn't set
  up yet.

## What was learned

Write for the reader in front of the page. Why the answers are scripted matters to the owner
and belongs in the README and build log; the visitor only needs to know that they are.

## Questions you could be asked

**Isn't leaving out the reason less transparent?**
The note still says plainly that the answers are scripted. The reason is in the README and here,
for anyone who wants it.

**Why not switch live answers on instead?**
That waits on the production API key; until then the demo is honest about what it is.
