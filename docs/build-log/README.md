# Build log

A step-by-step record of how this project is built: what we planned, what we did, why, how, and
what we learned. One entry per milestone, oldest first.

How this differs from the other docs:

- `DECISIONS.md` holds short records: "we chose X because Y". The build log tells the story
  behind them, including dead ends.
- `docs/runbook.md` (from milestone 5) will be the operating manual for the deployed service:
  how to deploy, roll back, rotate a key.

Each entry has the same parts:

1. **Plan**: what we intended to do, written before starting.
2. **What we did**: the steps, in order, with the commits.
3. **Why**: the reasoning behind each choice.
4. **How**: the commands, so the step can be repeated.
5. **Results**: numbers, with their caveats.
6. **Learnings**: what surprised us or what we would do differently.
7. **Open items**: what is left for the owner or a later milestone.

## Project goal

Deploy an AI model with API endpoints and front-end integration. Here: a question-answering
service over a bank's published tariff guide that cites its source and says so when the guide does
not cover a question, measured by an automated evaluation.

## Before the build log

The project started on 2026-11-18 over Co-op Bank Kenya's tariff guide. Work up to commit
`473f79e` (source pinning, PDF inspection, hand transcription of one poster column, table-aware
chunking, BM25 and vector retrieval, retrieval eval) is recorded in `DECISIONS.md` 001–006 and the
git history.

## Milestones

| # | Entry | Status |
|---|---|---|
| 0 | [Switch the source to NCBA Bank Kenya](00-switch-to-ncba.md) | done; owner review pending |
| 1 | [Answer generation with citation checks](01-answer-generation.md) | built; live run pending credentials |
| 2 | [Answer-level evaluation](02-answer-eval.md) | built; live run pending credentials |
| 3 | [API endpoints](03-api.md) | done; merged in pull request #1 |
| 4 | [Front end](04-front-end.md) | built; pull request open |
| 5 | Docker and deployment | planned |
| 6 | Write-up | planned |
