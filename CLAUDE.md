# CLAUDE.md

Project rules for Claude Code. Read this before doing anything in this repo.

## What this is

A question-answering assistant over NCBA Bank Kenya's published tariff guide (it started on
Co-op Bank's guide; see `docs/build-log/00-switch-to-ncba.md`). It answers with
citations to the source, falls back when the answer is not in the guide, and is measured by an
automated evaluation. It is a portfolio project, so clarity of code and honesty of results matter
more than cleverness.

## Commands

- `make install` sets up the environment with uv.
- `make check` runs lint and tests. Run it before saying any task is done.
- `make verify-source` confirms the PDF in `data/raw/` matches the pinned edition.
- `make inspect` writes `reports/inspection.md` and page tiles for visual review.

## Hard rules

- Never read, print, or log the contents of `.env` or any API key.
- Never edit files under `eval/` that hold questions or expected answers, and never change the
  `sha256` in `data/source.json`, to make a test or eval pass. If a test or eval fails, fix the
  code or report the failure. Changing the answer key to make a run pass invalidates the whole
  evaluation.
- The pinned source changes only when the owner asks for a new source or edition. Do it in its own
  commit, and replace the eval sets with new drafts written for that source in the same piece of
  work. Record the change in `docs/build-log/` and `DECISIONS.md`.
- Document every milestone in `docs/build-log/`: the plan before starting, then what was done,
  why, how, and what was learned. Each entry also opens with "In plain words" (one paragraph for a
  non-technical reader) and ends with "Questions you could be asked" (likely interview or
  stakeholder questions, with short answers). Keep `docs/explainer.md` current: the owner studies
  from it.
- Do not add dependencies without asking first.
- Work on one branch per milestone (for example `m3-api`), commit in small logical steps with
  clear messages, push the branch, and open a pull request into `main` on GitHub. CI must pass.
  The owner reviews and merges; do not merge pull requests or push to `main` directly. Do not add
  Claude attribution to commits or pull requests (no Co-Authored-By or "Generated with" lines).
  Never commit `.env` or the source PDF.

## Reporting results

When asked to run tests or the eval, reply in this format so it can be pasted into a review:

1. The exact command you ran.
2. Passed, failed and skipped counts.
3. For each failure: test name and the first assertion line, nothing more.
4. Any metrics table printed by the run, copied verbatim.
5. One line on what you think is wrong, marked as your opinion.
