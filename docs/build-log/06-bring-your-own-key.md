# 06. Bring your own key: setup for people running it locally

## In plain words

Anyone who downloads this project and runs it on their own computer needs their own Claude API
key, because answering a question is a paid call to Claude. Until now they had to know to copy a
file and paste a key into it, and if they didn't, the page just said "service unavailable". Now a
single command, `make setup`, asks for the key without showing it on screen, checks that it
works, and saves it on their computer only. And if someone opens the page before doing that, the
page tells them, in plain words, how to bring their own key, instead of failing with an error.

## Plan

Written before starting, 2026-12-20, branch `byok-setup`.

**Why now.** The owner is setting up a personal Anthropic account to run the live checks, and
pointed out that anyone else running the project locally hits the same wall with no guidance.
The owner chose the name "bring your own key" (BYOK) for the message.

**Scope: local runs only.** The hosted demo keeps using the owner's key, protected by the rate limit
and daily budget: readers of a post or a CV link won't have API keys, and asking for one ends the
demo for most of them. A hosted "bring your own key" mode, where the key goes from the visitor's
browser straight to Anthropic and never touches the server, is recorded as a later option
(DECISIONS 015), not built here.

1. **`make setup`** (`scripts/setup.py`, standard library plus the Anthropic SDK already in use):
   - asks for the key with hidden input (`getpass`), so it never appears on screen or in shell
     history;
   - rejects text that is not shaped like an Anthropic key before calling anything;
   - checks the key by listing models, which costs nothing, and reports "rejected", "works" or
     "could not check (network)";
   - writes `ANTHROPIC_API_KEY` into `.env`, keeping any other lines, with permissions 600 (only
     the user can read it); asks before replacing a key that is already there;
   - `make setup ARGS=--check` checks the saved key without changing anything;
   - never prints the key, not even part of it.
2. **The app knows whether it has a key.** At startup it asks the Anthropic client whether any
   credential was found (an API key, a token, or an `ant auth login` profile), without reading
   it. `/health` reports `claude_key: true/false`; the key itself is never in any response.
3. **No key, no confusing error.** `/ask` without a key returns 503 with `code: "no_api_key"`
   before anything is spent, and the log says why.
4. **The page says "bring your own key".** When `/health` says there is no key, a panel above the
   question box explains the three steps (get a key from the Claude Console, run `make setup`,
   restart `make serve`), and that the key stays in `.env` on their computer and goes only to
   Anthropic. Asking anyway shows the same guidance in the result area. On the hosted service the
   key is always set, so the panel never shows.
5. **Tests** for the `.env` editing, file permissions, key-shape check, the key check's three
   outcomes (with a fake client, no network), `/health`'s new field, the `no_api_key` response,
   and the panel being present but hidden by default.
6. **Docs**: this entry, DECISIONS 015, README quick start, the explainer.

## What we did

On branch `byok-setup`:

1. Wrote this plan.
2. `scripts/setup.py` and `make setup` (with `ARGS=--check`), as planned.
3. `api.py`: `has_claude_credentials(client)` checks whether the SDK found an API key, a token or a
   profile, by presence only; `make_claude_client()` wraps the client's creation; `/health` gains
   `claude_key`; `/ask` returns 503 `{"code": "no_api_key"}` before the budget check, and the
   startup log warns once.
4. The page: a "Bring your own key" panel at the top of the question card, hidden unless `/health`
   says `claude_key: false`; asking anyway reveals it and shows "Bring your own key first" in the
   result area. The steps link to the Claude Console's key page. On phones the panel drops its icon
   to give the text the width.
5. 28 new tests (167 in all).

## Why

- **Hidden input and a file only the user can read.** A key typed in plain sight ends up in
  screenshots, screen shares and terminal scroll-back; a file other users on the machine can read
  is a leak waiting to happen. `getpass` and mode 600 cost nothing.
- **Check the key before saving it.** A mistyped key would otherwise show up later as a vague
  failure on the page. Listing models is free, so the check costs nothing, and its three outcomes
  (works, rejected, could not check) each get their own message.
- **Check the shape first.** Pasting the wrong thing (a command, another provider's key) is the
  commonest mistake; a pattern check catches it without a network call.
- **Presence, not value.** The app needs to know *whether* it can call Claude, never *what* the
  credential is, so `/health` and the logs carry a boolean.
- **Refuse before the budget check.** Without a key nothing can be spent, and the message should be
  about the key, not about the budget.

## How

```bash
make setup                 # bring your own key: hidden input, checked, saved in .env (mode 600)
make setup ARGS=--check    # check the saved key, change nothing
make serve                 # without a key, the page shows the "Bring your own key" panel
make check
```

## Results

- `make check`: 167 passed (139 before, plus 28), lint clean.
- Browser check (headless Chrome, a stand-in for Claude, the app started with no key) at 1280 px
  and 390 px: `/health` reports `"claude_key": false`; the panel shows above the question box;
  asking shows "Bring your own key first"; no other console messages than the expected 503.
- **The tests found a startup crash.** When the Anthropic SDK is pointed at an `ant` profile it
  cannot load (here, `ANTHROPIC_CONFIG_DIR` set to a folder with no profile), creating the client
  raises `CredentialsError`, so the app would not start at all. For a user that is the same as
  having no key, so `make_claude_client()` catches it and the page shows the bring-your-own-key
  steps instead. A test covers it.

**Found on the first deploy.** The Render service went live without its `ANTHROPIC_API_KEY`
secret, and the live page showed the "Bring your own key" panel, telling visitors to run
`make setup`, which only the owner can act on. `/health` now also reports `hosted` (the app runs
behind Render's proxy, `TARIFF_BEHIND_PROXY=1`). When hosted, the panel never shows, and `/ask`
without a key gives visitors a plain "isn't set up yet, please try again later". The fix stays
where only the owner sees it: the startup log names the missing secret, and `make smoke` reports
"Claude key: not set". A test covers the hosted case, and a browser check confirmed it (no panel;
"Service unavailable" when asking). 168 tests.

## Learnings

1. **A missing setup step should be a message, not an error.** "Service unavailable" was true but
   useless to the one person who could fix it; the page now says exactly what to do.
2. **Credentials can fail before the first call.** The SDK resolves profiles when the client is
   created, not when it is used, so "no key" has two shapes: a client with no credential, and a
   client that cannot be created.
3. **Write the message for the person who can act on it.** "Run `make setup`" helps someone with the
   code on their machine and confuses a visitor to the hosted site; the same missing key needs two
   messages.
4. **Separate the demo from the developer.** Visitors to the hosted demo and people running the code
   need different things; one mode for each keeps both simple.

## Open items

- The owner's personal Anthropic account and key, then the live checks: `make ask`, `make smoke
  ARGS=--ask`, and the answer eval.
- Optional later milestone: the hosted, browser-direct "bring your own key" mode (DECISIONS 015).

## Questions you could be asked

**Why not let visitors paste their key into the hosted site?**

Most people trying a demo don't have an API key, so asking for one ends the demo for them. The
hosted site uses the owner's key behind a rate limit and a daily budget. If it were offered, the
key should go from the visitor's browser straight to Anthropic and never reach the server.

**Isn't keeping the key in a `.env` file insecure?**

On someone's own computer it is the standard approach: the file is theirs, ignored by git, and
readable only by their user (permissions 600). The key goes only to Anthropic. The risks are
committing it, sharing it on screen, or other users reading it, and each is handled.

**How does the app know there's no key without reading it?**

It asks the Anthropic client whether any credential was found (an API key, a token or a sign-in
profile) and records only true or false. The value is never logged or returned.

**What does `make setup` check?**

That the text looks like an Anthropic key, then that Anthropic accepts it, using a call that lists
models and costs nothing. A rejected key is not saved; if the network is down it asks before saving.
