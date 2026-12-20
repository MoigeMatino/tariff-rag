# 00. Switch the source to NCBA Bank Kenya

2026-12-08. Status: done, waiting for the owner's review of the transcript and eval answers.

## In plain words

We changed the document the assistant answers from: Co-op Bank's fee guide was replaced by NCBA
Bank Kenya's. The guide is a single poster PDF. We fingerprinted the exact file so every result
refers to the same edition, read its tables by where each piece of text sits on the page, had a
person check the draft against the printed poster, and wrote new test questions for it. The result
is a checked transcript of the whole poster (49 sections, 267 rows) that everything else is built
on. Searching it turned out harder than Co-op's guide: with five times as many sections sharing
similar words, finding the right one from a customer's wording got less reliable.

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

| Commit | What |
|---|---|
| `4652e03` | Build log started; `CLAUDE.md` rule reworded so the source changes only at the owner's request, in its own commit, with new eval sets. |
| `97f5d2b` | Position-based extractor (`src/tariff_rag/extraction.py`) with 12 unit tests, `make extract` and `make extraction-report`. |
| `65424bd` | The switch: NCBA pinned in `data/source.json`, inspection report, draft and corrected transcripts, new draft eval sets, tests pointed at NCBA sections. |
| `65096f3` | Retrieval eval re-run on NCBA; README and `DECISIONS.md` (new entry 007) updated. |

### Deviations from the plan

- **Fewer, larger commits than planned.** The plan had separate commits for the source pin, the
  inspection, the transcript and the eval sets. Each of those alone would have left the repo
  failing its tests: the transcript and eval sets record the hash of the edition they belong to,
  and tests check that they match `data/source.json`. So they landed together in `65424bd`. This
  fits the reworded rule: a source change comes with its eval sets in one piece of work.
- **The extractor was committed before the switch**, on its own and tested on made-up layouts,
  so the switch commit holds only data and the changes that follow from it.
- **Grids and the footer were transcribed by hand from the start**, not after trying the
  extractor on them. Looking at the layout first showed they are multi-column tables (up to 11
  accounts side by side) that a label/value extractor cannot read.

## How

```bash
# 1. Get the PDF into an isolated folder and fingerprint it
curl -sSL -o ncba.pdf "<download_url from data/source.json>"
sha256sum ncba.pdf                      # -> 3f1aae8f...2aff2, pinned in data/source.json
cp ncba.pdf data/raw/Final-Tariff-Guide-A3-Original-05.26.pdf
make verify-source

# 2. Inspect the text layer and render tiles for review
make inspect                            # reports/inspection.md, reports/tiles/

# 3. Draft the transcript from line positions, then correct it
make extract                            # data/transcript/extracted.json
#    ...compare with the rendered poster, write data/transcript/tariff_guide.json...
make extraction-report                  # reports/extraction.md
make crosscheck                         # every amount found in its region of the text layer?

# 4. Re-run retrieval and the checks
make eval-retrieval                     # reports/retrieval_eval.md
make check
```

Studying the layout before writing the extractor was a step of its own: dumping every text line
with its position, boldness, size and colour showed that headings are bold and blue (or dark and
larger), that values start at a fixed edge in each column, and where the exceptions were. The
rendered crops used for the visual check were made at 150–220 dpi, one column at a time.

## Why

- **Why switch at all:** the owner's choice of bank. Nothing in the Co-op work was wrong; it is
  kept in git history.
- **Why extract by position instead of typing everything in again:** the NCBA text layer is
  correct in content (0% doubled glyphs against Co-op's 17%, no garbled lines), so typing it in
  would copy text the PDF already holds, at about 270 rows, with typing errors. Position-based
  extraction also moves toward the future feature of letting a bank upload its own guide.
- **Why still correct by hand:** an extractor tuned on one poster can be confidently wrong. A
  person comparing against the rendered page is the check, and committing both the draft and the
  corrected file makes every correction visible.
- **Why the layout lives in `data/source.json`:** columns, heading colours and hand-transcribed
  regions belong to one edition of one poster, like the hash. The code stays generic.
- **Why grids are stored one row per account:** a row like `Account: WISER A/C | Minimum operating
  balance: Nil | ... | Special Criteria: Persons Above 55 years` answers "which account suits me?"
  on its own and keeps an account's features in one chunk.

## Results

**Inspection:** 1 page, A3 (1191 x 1684 pt), 0% doubled glyphs, 0 garbled lines, all 5 probe
phrases found by all 4 extractors. PyMuPDF and pdftotext show 16% "repeated lines", but these are
real repeats: values like "Nil" and "KES. 2,000" appear many times on the poster.

**Extraction** (`reports/extraction.md`):

| | Rows |
|---|---|
| Extracted automatically | 245 |
| Kept unchanged after review | 242 (99%) |
| Corrected | 3 rows in 2 sections, plus 1 table header |
| Transcribed by hand | 23 (3 grids, footer) |
| Final transcript | 267 rows in 49 sections, 55 chunks |

The three corrections: "Primary market bid using NCBA Client Account T-bills and Bonds" is one row
with two charges, printed so each line of the label sits beside one line of the value; and the
Mobile Money table's own header ("Amount", "MPESA / Airtel Charge (Up to)") was read into its
first row.

**Cross-check:** 202 of 202 transcribed amounts found in their section's region of the text layer.

**Retrieval** (draft keys), hit@1 / hit@3 / MRR:

| Retriever | Poster-worded (10) | Customer-worded (15) |
|---|---|---|
| bm25 | 0.90 / 1.00 / 0.95 | 0.33 / 0.40 / 0.42 |
| vector (bge-small) | 0.90 / 0.90 / 0.92 | 0.47 / 0.67 / 0.62 |

On Co-op's 11 chunks the same vector model reached 0.80 / 0.93 on customer wording. NCBA has 55
chunks and many sections that share words, so customer-worded retrieval is now the weak point to
work on. A score threshold still cannot separate fallback questions from answerable ones.

## Learnings

1. **Inspect before choosing an approach, again.** The same rule that ruled out the Co-op text
   layer ruled in the NCBA one. Neither decision could have been made without measuring.
2. **Check what a search result really is.** The first NCBA poster found was NCBA *Tanzania*'s.
   The owner caught it. File names and titles are not enough; read the document's own country,
   edition code and regulator line.
3. **Layout heuristics need both directions of evidence.** On this one poster, some rows put the
   value beside the first line of a wrapped label and others beside the last. The rule that worked: look at how the
   line *ends* ("negotiated and", "Discounting/" continue; "Fees" does not).
4. **Measure the tool honestly.** The first extraction report counted 12 corrections, because a
   renamed column header made 10 unchanged rows look corrected. Separating "header fixed" from
   "row corrected" gave the true number, 3. The 99% is also stated with its catch: the rules were
   tuned on this poster.
5. **Validation catches small mistakes early.** The schema rejected two hand-written regions that
   ran less than half a point past the page edge (1191 vs 1190.55 wide; 1684 vs 1683.78 tall).
6. **Hard-coded assumptions hide in reports.** The retrieval report still said "poster column 1
   only" from the Co-op days; it now reads the source's title and edition from `data/source.json`.
7. **Do not write numbers from memory.** A README draft said the transcript was "about 15,000
   words"; measured, it is about 4,200 words (6,600 model tokens). Every number in these docs now
   comes from a run.
8. **More content makes retrieval harder.** Five times as many chunks, many sharing words, cut
   customer-worded hit@3 from 0.93 to 0.67. Small evals on small corpora flatter retrievers.

## Open items for the owner

1. **Check the transcript against the poster** (`reports/tiles/` after `make inspect`), most of all
   the three hand-transcribed grids and the Mobile Money bands. Flip each section's `status` to
   `verified` once checked.
2. **Check the draft eval sets** in `eval/`: are the expected answers right, and are the fallback
   questions really not covered? Scores stay provisional until then.
3. **Confirm text kept exactly as printed**, even where it looks wrong, so answers quote the
   poster: "Boarderless Banking", "KES. 2,500 0r USD 30", "Free for first card; the KES. 2,000",
   "0.5% min 1,250 max" (no maximum given), "KES. 1 ,750", "Min interesting earning balance",
   "No of free transactions per mont".
4. **Go Banking Account:** the poster prints its five values slightly out of line with the labels.
   The transcript reads "Per Transaction Fee: Nil" and "Cash Withdrawal (OTC) per transaction:
   KES 325". Worth a second look on the printed poster.

Next: milestone 1, answer generation with citation checks. The plan will be agreed before work
starts.

## Questions you could be asked

Short answers; the [explainer](../explainer.md) has more.

**Why fingerprint the PDF with a hash?**

Banks republish guides under similar names and old editions stay online. The hash makes every run, including CI's, use byte-for-byte the same file, so a score means "correct against this edition", and the answer key stays tied to the edition it was written for.

**Why not just copy the text out of the PDF?**

The text is accurate, but out of order: a table's labels come out first and its values after. Plain text cannot rebuild which value belongs to which label; the position of each line on the page can.

**If the extractor kept 99% of rows, why check by hand?**

Because the 99% is measured on the same poster the rules were tuned on, and an extractor can be confidently wrong. A person comparing against the rendered poster is the independent check; both the draft and the corrected file are committed, so every correction is visible.

**What did switching banks teach you about retrieval?**

That small test sets on small documents flatter retrievers. Going from 11 to 55 chunks cut top-3 accuracy on customer wording from 0.93 to 0.67, because many sections share words like "card" and "Online/Mobile".

**What mistake was caught by a person rather than a test?**

The first NCBA poster found was NCBA Tanzania's. The owner caught it. Now the document's own country, edition code and regulator line are checked, not its file name.
