# 00. Switch the source to NCBA Bank Kenya

Started 2026-12-08. Status: in progress.

## Plan

Written before starting and agreed with the owner.

**Goal:** replace Co-op Bank's tariff guide with NCBA Bank Kenya's, so every later milestone
(answers, API, front end, deployment) is built on NCBA.

**Source:** "Final Tariff-Guide-A3 Original 05.26", an A3 poster made in Adobe Illustrator on
2026-05-08, from
<https://ncbagroup.com/wp-content/uploads/sites/2/2026/05/Final-Tariff-Guide-A3-Original-05.26.pdf>.
A search also turned up `NCBA-TARIFF-GUIDE-A4-POSTER-ENG.pdf`; that one is NCBA **Tanzania** and
is not used.

**First look at the PDF**, before any code:

| | Co-op poster | NCBA poster |
|---|---|---|
| Size | 3 columns; column 1 transcribed (62 rows) | 3 columns plus 4 account comparison tables, roughly 300–400 fee rows |
| Glyphs drawn twice | 17% | 0% |
| Unreadable regions | Treasury section extracts as punctuation | none found |
| Section headings | not detectable | set in bold, so detectable |
| Catch | | the text layer lists a block's labels first, then its values, so rows must be paired by position on the page |

**Steps, one commit each:**

1. Build-log scaffolding and a reworded rule in `CLAUDE.md`: the pinned source changes only when
   the owner asks, in its own commit, with new eval sets.
2. Pin the NCBA edition in `data/source.json`; make scripts and tests source-neutral.
3. Run `make inspect` on NCBA and keep the report and tiles.
4. Write a position-based extractor: bold headings start sections, words on the same line within a
   column form a row. Output uses the existing transcript format, so chunking and retrieval do not
   change.
5. Generate the NCBA transcript, all sections `draft`; remove the Co-op transcript.
6. Draft new eval sets: ~15 poster-worded questions (some the guide does not cover) and ~15
   customer-worded. All `draft` until the owner checks them.
7. Re-run chunking and the retrieval eval; update README and `DECISIONS.md` (002–006 marked as
   applying to the Co-op edition, 007 for NCBA extraction).
8. Finish this entry.

**Stop point:** after step 7 the owner checks the transcript and eval answers against the poster.
Scores stay provisional until then.

## Why the source is pinned by hash

A SHA-256 hash is a fingerprint of a file's exact bytes: change one character and it changes
completely. `data/source.json` stores the hash of the edition we use, and `make verify-source`
refuses any other file. Three reasons:

1. Banks republish their guides under similar names and old editions stay online. Without a pin,
   a newer download could silently change the scores.
2. Expected answers in the eval are only true for one edition. The hash ties the answer key to
   it, so a score means "correct against this exact document".
3. The PDF is not committed (it is the bank's content), so everyone downloads their own copy. The
   hash proves every copy, including CI's, is byte-for-byte the same.

Changing the hash is therefore a deliberate act, done only for a new source, never to make a run
pass.

## What we did

_To be filled in as steps land._
