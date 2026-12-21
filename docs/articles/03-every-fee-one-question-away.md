---
title: "What if every bank fee in Kenya were one question away?"
subtitle: "At one bank, sending the same KES 50,000 costs KES 100 or KES 500 depending on how you do it. Here's what I'd build so nobody pays the extra KES 400 by accident."
tags: [fintech, ai, kenya, opendata]
status: draft
---

# What if every bank fee in Kenya were one question away?

Say you need to send KES 50,000 from your NCBA account to someone at another bank. Do it with
Pesalink in the app and it costs KES 100. Walk into a branch and ask for the same Pesalink
transfer, or an RTGS, and it costs KES 500. Same money, same destination, five times the fee.

None of this is hidden. It's all in NCBA's published tariff guide, which I know well by now,
because I spent the last few weeks building an assistant that answers questions about it. The guide
is a single large poster of tables, and the fees are all there. But reading it closely enough to
notice that gap takes a while, and comparing it with other banks means doing the same with a
different poster, in different words, for every bank you'd consider.

I don't think most people do that. I didn't, before this project.

## The same job, different prices

The transfer isn't the only example. From the same guide:

| The same job | One way | Another way |
|---|---|---|
| Send KES 50,000 to another bank | Pesalink in the app: KES 100 | At the branch: KES 500 |
| Take cash out with your debit card | NCBA's own ATM: KES 30 | Another bank's Visa ATM: KES 150 |
| Send money abroad | Online or in the app: KES 1,950 | At the branch: KES 2,400 |

![The same job, different prices: KES 100 vs 500 to send money to another bank, KES 30 vs 150 at the ATM, KES 1,950 vs 2,400 to send money abroad.](images/fee-pairs.png)

That's one bank. Mobile money has its own fee tables, and so does every other bank. I'd expect the
differences across all of them to be bigger still, but I haven't measured that yet, so I won't
claim it.

The people who feel these gaps most are the ones who can least afford them: a small business
paying suppliers every week, a family sending money home every month, someone who uses whichever
ATM is closest.

## Idea one: "What's the cheapest way to…?"

The first thing I'd build is an assistant that answers the question people actually have. Not "what
does this bank charge for RTGS?", but:

> "What's the cheapest way to send KES 50,000 to someone at Equity?"

And it would answer with the options, cheapest first, each with its fee and the exact line of the
bank's guide it came from. If a fee isn't in any guide, it says so instead of guessing.

That last part isn't a nice extra. In my current project, every amount in an answer is checked
against the text it cites before anyone sees it, and the assistant refuses rather than invent a
number. When you're telling someone what something costs, that check is the difference between a
useful tool and a liability. (I wrote about [why getting an AI to say "I don't know" was harder
than I expected](<link to article 2>).)

## Idea two: Fee Watch

Banks update their guides. When they do, there's usually no announcement that the cash withdrawal
fee went from one amount to another. A new poster simply replaces the old one.

Fee Watch would check each bank's published guide regularly, notice when it changes, and show
exactly what changed: which fee, from what, to what, and when. Over time, that becomes a public
record of how fees move.

I think this one could matter beyond individual customers. Journalists could report on fee changes
as they happen. Consumer groups could spot patterns. Researchers could study fees over years
instead of in snapshots.

Part of this already exists in my project, almost by accident. The assistant records a digital
fingerprint of the exact guide it was built from (a SHA-256 hash, if you're curious), and refuses
to run on a different edition without a person reviewing it first. Turn that check around, and
instead of "stop, this isn't the guide I know", it says "this bank just published something new,
here's what changed".

## What already works

This isn't starting from zero. The NCBA assistant already:

- turns a poster of fees into clean rows (service, charge, conditions), checked by a person against
  the original;
- answers in plain language, with the source line for every figure;
- refuses when the guide doesn't cover a question;
- is measured by an automated test set, so accuracy is something I can show rather than claim;
- runs as a small public website and an API.

What it doesn't do yet is the hard part of the bigger idea: more than one bank, and comparing them.

## The hard parts

I'd rather list these now than discover them later.

- **Permission.** Banks publish their fee guides for the public, but each one has its own terms of
  use, and I'd check them before reusing anything.
- **Being wrong costs people money.** Every answer would show which edition of which guide it came
  from, and the date, and say "confirm with your bank before you act on it".
- **Keeping up.** Fee Watch can spot a new guide automatically, but a person still has to check the
  new figures before the assistant uses them. That review step is slow, and it's the step I'd most
  like to make faster without making it careless.
- **Information versus advice.** Showing that one channel costs less than another is information.
  Telling someone which bank to choose starts to look like financial advice, which is regulated.
  The assistant would compare fees and leave the decision with the person.
- **Who pays for it.** Probably not the people asking. More likely fintech apps that want reliable
  fee data through an API, or banks that want an assistant for their own staff. A public Fee Watch
  might suit a grant or a partner more than a price tag.

## A first version I could actually ship

Five banks and one mobile money provider, covering transfers and cash withdrawals, since that's
where the gaps above show up. A "cheapest way" question that works across all six. Fee Watch
watching those six guides. A test set for each source, so adding a bank can't quietly make the
others worse.

Small enough to finish, and big enough to show whether people find it useful.

## If this interests you

I'm going to keep building in public, and I'll share what I learn as I go. If you work at a
fintech, a bank or a consumer organisation and any of this is useful to you, or you think I've got
something wrong, I'd love to hear from you. And if you've ever paid the branch price for something
the app does cheaper, you're exactly who this is for.

The current project is open source: [github.com/MoigeMatino/tariff-rag](https://github.com/MoigeMatino/tariff-rag).

## For the builders

A sketch of how the current code would grow:

- **A source registry.** Each guide gets an entry: institution, URL, layout settings, and the
  pinned edition's SHA-256. The NCBA project already keeps exactly this in one file.
- **The watcher.** A scheduled job fetches each URL, hashes it, and opens a review task when the
  hash changes, with a row-by-row diff once the new edition is extracted.
- **A fee schema** shared across institutions: institution, product, service, channel (app, branch,
  ATM, agent), amount band, charge, conditions, and the source line and edition. Comparison is a
  query over these rows, not a model call.
- **Question answering on top.** Retrieval narrows the rows, Claude phrases the answer, and the
  existing checks still require every amount to appear in a cited source.
- **An eval per source**, run on every change, so one bank's new edition can't lower accuracy for
  another.

The model writes the sentence. The numbers come from rows a person has checked.
