# Retrieval eval

Answer key status: **draft**. Scores are provisional until the owner has checked the expected answers.
Source: NCBA Tariff Guide (A3 poster), edition NCBA TARIFF/05/26.
Corpus: 55 chunks from 49 sections. A hit is any chunk from the question's expected section.

## Poster-worded questions, eval/questions.json (10 questions)

| Retriever | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.90 | 1.00 | 0.95 |
| vector: BAAI/bge-small-en-v1.5 | 0.90 | 0.90 | 0.92 |
| vector: BAAI/bge-small-en-v1.5 (no query prefix) | 0.90 | 0.90 | 0.92 |
| random ranking (expected) | 0.03 | 0.08 | n/a |

Rank of the first chunk from the expected section (1 is best):

| Question | Expected section | bm25 | vector: BAAI/bge-small-en-v1.5 | vector: BAAI/bge-small-en-v1.5 (no query prefix) |
|---|---|---|---|---|
| q01 What is the annual fee for an unsecured Platinum credit card? | platinum-credit-cards | 1 | 1 | 1 |
| q02 What does a consumer banking customer pay for an over-the-counter cash withdrawal of Kshs 100,000? | cash-withdrawal-otc-consumer-banking | 1 | 1 | 1 |
| q03 What is the charge for an Online/Mobile RTGS transfer? | fund-transfers-outgoing | 1 | 1 | 1 |
| q04 How much does a Pesalink transfer of KES 5,000 cost on online or mobile banking? | pesalink-online-mobile | 2 | 5 | 5 |
| q05 What is the MPESA / Airtel charge for an amount of 3,000? | mobile-money-charges | 1 | 1 | 1 |
| q06 What is the annual rental for a large safe deposit locker? | safe-deposit-locker | 1 | 1 | 1 |
| q07 What is the per transaction fee on a Platinum Pay As You Go account, and how many transactions are free? | personal-current-accounts | 1 | 1 | 1 |
| q08 What is the minimum opening balance for a Premier Savings account? | personal-savings-account | 1 | 1 | 1 |
| q09 What is the opening commission on an import LC for a corporate customer? | import-lcs | 1 | 1 | 1 |
| q10 What does NCBA charge to stop payment on a single cheque? | cheque-book | 1 | 1 | 1 |

## Customer-worded questions, eval/customer_questions.json (15 questions)

| Retriever | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| bm25 | 0.33 | 0.40 | 0.42 |
| vector: BAAI/bge-small-en-v1.5 | 0.47 | 0.67 | 0.62 |
| vector: BAAI/bge-small-en-v1.5 (no query prefix) | 0.47 | 0.73 | 0.63 |
| random ranking (expected) | 0.02 | 0.07 | n/a |

Rank of the first chunk from the expected section (1 is best):

| Question | Expected section | bm25 | vector: BAAI/bge-small-en-v1.5 | vector: BAAI/bge-small-en-v1.5 (no query prefix) |
|---|---|---|---|---|
| c01 How much do I pay to take cash out of an NCBA cash machine with my bank card? | debit-cards | 19 | 12 | 13 |
| c02 How much does it cost per year to keep my valuables in the bank's biggest box? | safe-deposit-locker | 37 | 2 | 2 |
| c03 If I ask for a new cheque book with 100 pages, what do I pay? | cheque-book | 2 | 1 | 1 |
| c04 Is there a fee to check how much is left on my prepaid travel card while I'm abroad? | pre-paid-cards | 16 | 1 | 1 |
| c05 I'm 60 years old. Which current account is meant for people my age? | personal-current-accounts | 1 | 1 | 1 |
| c06 I'm Kenyan but I live in the UK. Is there a current account for people like me? | personal-current-accounts | 4 | 2 | 2 |
| c07 What's the penalty if I pay my credit card bill after the due date? | all-credit-cards | 13 | 1 | 1 |
| c08 How much does it cost to get money out of my credit card as cash? | all-credit-cards | 9 | 4 | 4 |
| c09 What happens if I break my fixed deposit before it matures? | deposits-treasury-services | 6 | 6 | 3 |
| c10 How much does the bank charge me to receive money sent from another country? | funds-transfer-incoming | 37 | 5 | 4 |
| c11 I forgot my mobile banking PIN. Is there a fee to get a new one? | mobile-banking-services | 1 | 1 | 1 |
| c12 What's the yearly cost of holding the top-tier Infinite credit card? | infinite-credit-cards | 1 | 1 | 1 |
| c13 Does it cost anything to have the bank pay someone from my account automatically every month? | standing-instructions | 49 | 23 | 24 |
| c14 My international transfer hasn't arrived. How much does it cost to have the bank trace it? | fund-transfers-outgoing | 1 | 2 | 2 |
| c15 Who supervises NCBA as a bank? | general-notes | 1 | 1 | 1 |

## Can a score threshold detect fallback questions? (5 questions)

Top-1 score per question. A threshold can only separate the two groups if every fallback question scores below every answerable one.

| Retriever | Answerable: lowest top score | Fallback: highest top score | Separable |
|---|---|---|---|
| bm25 | 8.510 | 15.894 | no |
| vector: BAAI/bge-small-en-v1.5 | 0.720 | 0.731 | no |
| vector: BAAI/bge-small-en-v1.5 (no query prefix) | 0.748 | 0.767 | no |

| Question | bm25 | vector: BAAI/bge-small-en-v1.5 | vector: BAAI/bge-small-en-v1.5 (no query prefix) |
|---|---|---|---|
| q11 What is the arrangement fee for a personal loan? | 2.556 | 0.681 | 0.692 |
| q12 What interest rate does NCBA pay on a fixed deposit? | 10.996 | 0.731 | 0.767 |
| q13 What is NCBA's USD to KES exchange rate today? | 9.472 | 0.687 | 0.707 |
| q14 How much does an M-Shwari loan cost? | 4.677 | 0.623 | 0.662 |
| q15 Should I open a Gold All In One or a Platinum All In One account? | 15.894 | 0.662 | 0.698 |
