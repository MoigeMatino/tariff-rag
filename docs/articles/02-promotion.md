# Article 02: posts and publishing notes

Article: [02-similarity-cannot-say-i-dont-know.md](02-similarity-cannot-say-i-dont-know.md).
Image for every post: `images/threshold-scores.png`.

## Publishing order

1. **dev.to first, as the canonical copy.** Paste the article (without the front matter at the
   top), upload the chart, and use tags `rag`, `llm`, `ai`, `python`. Note the URL.
2. **Hashnode**: import or paste it, and set "Originally published at" / canonical URL to the
   dev.to link.
3. **Medium**: use "Import a story" with the dev.to URL. Medium sets the canonical link itself.
   Add it to a publication if one accepts it (for example Towards AI or Level Up Coding), which
   reaches far more readers than a personal Medium page.
4. **LinkedIn and X**: the posts below, with the chart attached as an image and the link in the
   text (on X, in the last post of the thread).

Replace `<link>` with the dev.to URL.

## LinkedIn post

> I was going to make my AI assistant say "I don't know" with one line of code: if the best
> search match scores below a cutoff, refuse.
>
> I measured it first. To block the 5 test questions my documents couldn't answer, the cutoff
> would have blocked 16 of the 25 they could.
>
> The assistant answers questions about NCBA Bank Kenya's fee guide, with a citation for every
> answer. The worst case: "What interest rate does NCBA pay on a fixed deposit?" isn't in the
> guide, yet it scored higher than most real questions. "What happens if I break my fixed
> deposit?" is in the guide and scored lowest of all, because the guide says "term deposit
> liquidation".
>
> Similarity measures topic, not whether the answer is there. What worked instead: let the model
> decide coverage as a structured field, then check every amount in its answer against the cited
> text in code.
>
> The full write-up, with the chart and the code: <link>
>
> If you build RAG systems, try this on your own data. It takes an afternoon.
>
> #RAG #LLM #AIEngineering

## X thread

1. I was going to make my RAG assistant say "I don't know" with a similarity cutoff. I measured it
   first. To block 5 questions the documents couldn't answer, it would have blocked 16 of 25 they
   could. 🧵 (attach the chart)
2. The test: 30 questions about a Kenyan bank's fee guide. 25 answerable (15 in everyday customer
   wording), 5 not in the guide but close to it: loan fees, deposit rates, exchange rates.
3. All 30 scored between 0.575 and 0.829. The unanswerable ones sat inside the answerable range.
   "Fixed deposit interest rate?" (not in the guide) scored 0.731. "Break my fixed deposit early?"
   (in the guide) scored 0.575, the lowest of all.
4. Similarity measures topic, not whether the fact is present. And everyday wording drags real
   questions down: a cutoff refuses the people who don't know the jargon.
5. What works: retrieve 8 chunks, make "covered" a required field in a structured reply, and check
   in code that every amount in the answer appears in the text it cites.
6. Full write-up, chart and code: <link>

## When to post

- Weekday mornings East Africa time (about 8 to 10 a.m.) catch Kenyan readers, and Europe at the
  start of its day. Tuesday to Thursday tends to do best on LinkedIn.
- Post LinkedIn and X on the same morning as the dev.to article; cross-post to Hashnode and Medium
  a day or two later, so the canonical copy is indexed first.
- Reply to every comment in the first few hours. Early conversation is what makes LinkedIn show a
  post to more people.
