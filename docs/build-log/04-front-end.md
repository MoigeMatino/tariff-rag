# 04. Front end

Started and built 2026-12-19. Status: done, merged in pull request #2; the check with a real
Claude answer waits on credentials. Branch `m4-web`.

## In plain words

This step adds the page people actually use. You type a question (or pick an example), and the
answer appears with its sources as buttons; selecting a source shows the exact lines of the guide
the answer was checked against. When the guide does not cover a question, or the service is busy or
down, the page says so in plain words. It is plain HTML, CSS and JavaScript served by the same
program as the API, with protections that stop anything in an answer from running as code on the
page. It was checked in a real browser at desktop and phone sizes, which found two problems the
tests had missed.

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

## What we did

1. Wrote this plan (`008db21`) and marked milestone 3 as merged in the index.
2. Built the page and wired it into the API (`2b82cc3`):
   - `web/index.html`, `web/app.js`, `web/style.css` and a small `web/favicon.svg`.
   - `api.py`: `create_app` takes a `web_dir` (default `web/`) and mounts it at `/` after the API
     routes; a middleware adds the security headers to every response except `/docs` and
     `/redoc`. If the folder is missing the API still runs, without the page.
   - 8 new tests in `tests/test_api.py`.
3. Checked the page in a real browser (below), fixed the two problems it found, and checked again.
4. Documented it: README (Web page section, diagrams, Status, Run it), DECISIONS 012, this entry.

## Why

The reasons for the main choices (plain files, same origin, text-only rendering, the page
policy, examples that do not ask, the neutral look) are in DECISIONS 012. Two smaller ones:

- **Enter asks, Shift+Enter adds a line.** Questions are one line almost always; a textarea is
  still used so a long question wraps and stays readable.
- **Sources are collapsed until selected.** The answer stays the first thing a reader sees; the
  source text is one click away, and fetched only when wanted (and then cached).

## How

```bash
make serve            # then open http://localhost:8000/
make check            # includes the page tests
```

The page needs no build. To change it, edit the files in `web/` and reload.

## Results

`make check`: 124 passed (116 before), lint clean. The new tests cover: `/` serves the page with
the security headers and calls no model; `app.js` and `style.css` are served with the right
types; `/ask`, `/chunks` and `/health` still work with the page mounted; unknown paths are 404;
`/docs` works and has no page policy; the app runs without a `web/` folder; and `app.js` never
writes server text as HTML.

**Browser check.** No test sees the page as a reader does, so I drove headless Chrome over its
DevTools protocol against two servers: `make serve` (real retrieval, no API credentials) and a
scratch copy of the app using the tests' fake Claude client with a rate limit of 4 a minute.
Neither script is committed. What happened:

| State | Result |
|---|---|
| Page load | edition "NCBA TARIFF/05/26" shown from `/health` |
| Example question | fills the box (62 / 500); nothing is asked |
| Answer | answer text and a "Page 1, Safe Deposit Locker" source; selecting it shows the chunk text with "Safe Deposit Locker, page 1 of the guide" |
| Phone width (390 px) | single column, full-width Ask button, source text wraps |
| `not_covered` | "The guide doesn't cover this" in the amber fallback style |
| `unverified` (answer with an amount not in its source) | "No answer we could check" |
| 5th question in a minute | "Please wait and try again in 54 seconds." from `Retry-After` |
| Blank question | "Type a question first"; no request sent |
| Real server, no credentials | "Service unavailable"; the button returns to "Ask" |
| Console | no script errors, no policy violations |

Two problems found and fixed:

- The question box touched the header: the `.wrap` class reset `main`'s top and bottom padding.
  Fixed with a more specific selector.
- Two 404s in the console: the browser asks for a favicon. Added `favicon.svg`.

Not checked: a real Claude answer in the page (no credentials here), and screen readers in
practice. The page has a labelled input, `aria-live` on the result, `aria-expanded` on sources
and visible focus rings, but it has not been tried with a screen reader.

## Learnings

- A browser check earned its place: tests passed throughout, and still missed a layout bug and
  the favicon 404s. Headless Chrome plus a fake Claude client checks every state, error states
  included, for free.
- A Content-Security-Policy and FastAPI's `/docs` conflict, because Swagger UI loads from a CDN.
  Exempting the docs paths was simpler than serving Swagger locally.
- My first "no innerHTML" test failed on the code comment that explains the rule. Testing for
  the property access (`.innerHTML`) rather than the word fixed it.

## Open items

- **Owner:** once credentials are set up, run `make serve`, open `http://localhost:8000/` and ask
  a few real questions, including one the guide does not cover.
- **Owner:** review and merge the pull request.
- **Later:** highlight the cited region on an image of the poster.
- **Milestone 5:** the page is served by the same container as the API, so deploying the API
  deploys the page. `WEB_DIR` is found relative to the source tree; the Docker image must keep
  `web/` beside `src/`.

## Revision: a modern look in NCBA's colours

2026-12-20, branch `ui-ncba-refresh`, after the owner asked for a polished, modern page in NCBA's
branding colours.

**In plain words.** The page was redesigned to look like a finished product: a dark header in the
bank's colours with a clear headline, a large question box, and answers in cards. Amounts in an
answer are highlighted, and opening a source now shows the guide's lines as a table with the rows
that hold the answer's figures marked, so a reader can see the check at a glance. While a question
is being answered the page shows a loading card, and if it takes long it explains that the free
server may be waking up. The page still says at the top that it is an independent project.

**What changed:**

- **Palette from the guide itself.** Measured from the PDF: sky blue `#39b3e2`, charcoal
  `#382f2d`, warm grey `#625856`, plus a deeper blue `#0b6f99` for links. Contrast measured for every
  text pairing; all pass WCAG AA (white on the brand blue fails at 2.4:1, so buttons use charcoal
  text, 5.4:1).
- **Layout:** a charcoal hero with the headline and edition; the question card overlapping it,
  with a search-style field that grows as you type; popular questions as chips; a "How it works"
  row; a two-column footer. Inline SVG icons, no icon font, no web font (the page policy allows
  only the site's own files).
- **Answers:** amounts bold and underlined in the brand blue; a "Checked against the guide" badge
  (true for every answer the API returns, since unchecked answers become fallbacks).
- **Sources as tables:** chunk text (`column: value` rows) is parsed into a table; rows whose cells
  hold a figure from the answer are tinted with a blue bar and the figure is bold. Wide account
  grids scroll sideways with a hint. Text that doesn't parse falls back to the raw lines.
- **Waiting:** a skeleton card; after 8 seconds "Still checking the guide…", after 20 seconds a note
  that an idle free service takes a few minutes to wake (build log 05).
- **Fallbacks and errors** as cards with an icon: amber for "not covered", red for errors.
- **Independence:** "Independent project · not affiliated with NCBA" in the header and the
  footer; no NCBA logo; a new test checks the notice sits above the main content and that the
  page title does not name NCBA (DECISIONS 014).

**How it was checked.** Headless Chrome against the app with a fake Claude client, at 1280 px and
390 px: home, answer with source table, wide account grid, phone, not covered, slow answer (the
waking-up note), blank question. No console errors or policy violations. The screenshots found
four things, all fixed: a headline that left one word on its own line, a legend swatch that read as
a bracket, the textarea's resize handle looking out of place, and amounts wrapping on phones. A
fifth finding was in the scratch fake, not the page: it chose its canned reply by searching the
whole prompt, including retrieved chunks, so a "personal loan" question got an account answer.

`make check`: 139 passed (133 before, plus the independence test, three caching tests, the font
file and the card links).

![The redesigned page with an answer and its source table](../images/web-answer.png)

The screenshot comes from the scratch app with a fake Claude client; the answer's figures and the
table are the guide's.

**Typography, second pass** (the owner asked whether the typography was the best it could be).
It wasn't: the stylesheet named Inter first, but Inter was neither loaded nor installed, so each
device used its own default (Noto Sans on the owner's Linux machine, Segoe UI on Windows, San
Francisco on a Mac). The PDF's fonts, listed with PyMuPDF, are Averta (regular, bold, semibold
italic, black), a paid typeface. Changes:

- **Figtree**, an open geometric sans close to Averta, self-hosted: `web/fonts/figtree-latin-wght.woff2`
  (20 KB, variable weights 300–900, Latin subset, from Fontsource's packaging of Google Fonts) and
  its licence, `web/fonts/Figtree-OFL.txt`. Preloaded in the page head; `font-display: swap` so
  text shows at once in a fallback font. Confirmed in the browser with `document.fonts`: Figtree
  300–900 loaded, and the body's computed font is Figtree.
- **Base size 17px**: Figtree's lowercase is smaller than Noto Sans's at the same size, so 16px
  looked small in the help text and tables.
- **Fewer small-capital labels.** "Answer", "Popular questions" and "How it works" are now
  normal-case headings ("How it works" a real section heading); small capitals stay for the
  eyebrow, the brand and table headers, so they no longer compete.

**"How it works" cards, third pass** (the owner shared a screenshot of product cards on NCBA's
website and asked for cards like them). The pattern was reused, not the content: NCBA's icons and
wording stay theirs. Each card now has a centred line icon (drawn for this page) in the brand
blue, a large title, centred body text, a link with a chevron, a very light blue background, a soft
shadow and a light blue bar along the bottom edge; the section has a large centred heading. Every
link goes somewhere real: "Ask a question" scrolls to the question box and puts the cursor in it;
"Open the guide" opens NCBA's official PDF (the address pinned in `data/source.json`); "How it is
checked" opens the explainer on GitHub. External links open in a new tab with `noopener
noreferrer`, and screen readers hear "(opens in a new tab)". The link blue is `#0b7aa9`, the
brightest blue that passes contrast on the card background (4.6:1); NCBA's own sky blue would be
2.3:1. A test checks the three link targets. Checked in the browser at both widths: the "Ask a
question" link focuses the box, and two long link labels that wrapped (leaving their chevrons on a
line of their own) were shortened.

**Found after the owner's first look.** The owner reported the page looked "very weird" on
localhost. The server was serving the new files correctly (checked in a fresh browser), so the
browser was mixing them with cached old ones: the server sent no `Cache-Control`, so the browser
guessed a lifetime from `Last-Modified` and kept yesterday's `style.css` and `app.js` beside the new
`index.html`. New markup with old styles matches no class names. Fixed by sending
`Cache-Control: no-cache` on every response, so the browser rechecks each file on every load; an
unchanged file is a 304 with no body. Three tests cover it. After a deploy, every visitor gets the
new files together. (Immediate fix for an open tab: a hard refresh, Ctrl+Shift+R.)

**Learnings.**

1. **Test in a browser that has seen the old version.** Every headless check started with an
   empty cache, which is exactly the case where caching bugs can't show.
2. **Take brand colours from the source, then measure contrast.** The brand blue is a fill colour;
   as text on white it fails accessibility. One script settled which pairings are usable.
3. **Show the evidence, don't just claim it.** Highlighting the matching rows turns "checked
   against the guide" from a badge into something a reader can see.
4. **A font stack can lie.** The first name in `font-family` means nothing unless the font is
   installed or loaded; check what the browser actually renders (`document.fonts`, or the
   computed style), not what the stylesheet asks for.
5. **A fake's shortcuts can look like a page bug.** Keying canned replies on the whole prompt gave
   the wrong answer for one question; key fakes on exactly what the real system keys on.

## Questions you could be asked

Short answers; the [explainer](../explainer.md) has more.

**Why no React or other framework?**

The page is one form, one answer area and a list of sources. A framework would add a Node toolchain, a build step before every deploy and dependencies to patch, with no visible gain at this size.

**How do you stop an answer injecting code into the page?**

Everything from the server is inserted as text (textContent), never as HTML, and a test fails if the script ever uses innerHTML. A Content-Security-Policy header also lets the page run only its own script.

**How does a user check an answer?**

Each citation is a button. Selecting it fetches that chunk from the API and shows the exact lines of the guide the answer was checked against, with the section and page.

**Why don't example questions ask straight away?**

Each question is a paid Claude call. An example fills the box, so nothing is spent until the user presses Ask.

**How did you test the page without JavaScript tests?**

By driving headless Chrome through every state (answer, source, not covered, unverified, rate limit, blank question, service down, phone width) against the real server and a copy using the fake Claude client. It found a spacing bug and a missing favicon that every test had passed.

**Why use the bank's colours on an independent project?**

The owner wanted the page to feel like part of the bank's world, since it answers questions about
the bank's guide. The risk is people mistaking it for an official NCBA service, so the page uses no
logo, says it is independent at the top, and a test keeps that notice in place.

**How does a reader see that an answer was checked?**

The answer's amounts are highlighted, and opening a source shows the guide's lines as a table with
the rows holding those amounts marked. The badge says "checked"; the table shows it.

**Why that font?**

NCBA's guide is set in Averta, which is a paid font, and using the bank's exact typeface would make
the page look even more official. Figtree is a free, open-licence font with a similar geometric,
friendly shape. It is served by the site itself, so every device shows the same font and nothing
loads from another website.
