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
