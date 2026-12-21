# Article 03: posts and publishing notes

Article: [03-every-fee-one-question-away.md](03-every-fee-one-question-away.md). Publish it the same
way as article 02: dev.to first as the canonical copy, then Hashnode and Medium with canonical
links. Replace `<link>` with the dev.to URL, and the article 2 link inside the article with its
dev.to URL.

Image for the posts: `docs/articles/images/fee-pairs.png` (1200x675 at 2x, the size LinkedIn
and X show in full). It's drawn by `uv run python scripts/article_fee_pairs_chart.py`, which looks
up every fee in the guide's transcript, so no figure in it is typed by hand.

## LinkedIn post

> At one Kenyan bank, sending KES 50,000 to another bank costs KES 100 in the app and KES 500 at
> the branch. Same money, same destination, five times the fee.
>
> It's all in the bank's published fee guide. I know, because I've spent the last few weeks
> building an assistant that answers questions about that guide, with the source line for every
> figure.
>
> Most of us never compare, because each bank's fees live in a different poster, in different
> words, and they change without announcement.
>
> So I've been thinking about two things to build next:
> 1. Ask "What's the cheapest way to send KES 50,000 to someone at Equity?" and get every option,
>    cheapest first, each with its source.
> 2. Fee Watch: spot when a bank publishes a new fee guide and show exactly which fees changed.
>
> I wrote up the idea, what already works, and the hard parts (permission, being wrong, keeping
> up): <link>
>
> If you work at a fintech, a bank or a consumer organisation, I'd love to hear what you think.
>
> #Fintech #Kenya #AI

## X thread

1. At one Kenyan bank, sending KES 50,000 to another bank costs KES 100 in the app and KES 500 at
   the branch. Same transfer, 5× the fee. It's in the bank's published guide. Almost nobody reads
   it closely enough to notice.
2. Same guide: own-bank ATM KES 30, another bank's Visa ATM KES 150. International transfer online
   KES 1,950, at the branch KES 2,400.
3. Two things I want to build: "What's the cheapest way to…?" across banks, every figure with its
   source, and Fee Watch, which flags when a bank changes its fees and shows what changed.
4. The foundation exists: an assistant over one bank's guide that checks every amount against its
   source and refuses to guess. Write-up, including the hard parts: <link>
