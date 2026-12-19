"""Scores answers against the eval answer key. Pure functions, no model as judge.

Per question:
- answer correct: an answerable question got a real answer containing every expected value;
- citation correct: the answer cites at least one chunk from the expected section;
- fallback correct: a fallback question got the fallback.

Comparison is on normalised text, so "KES. 6,500", "KES 6,500" and "Kshs 6500" all match.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import mean

from tariff_rag.answering import Answer, Answerer

# Prices per million tokens for Claude Opus 5.5, used only to report what a run cost.
PRICE_PER_MTOK = {"claude-opus-5-5": (4.00, 20.00)}


def normalise(text: str) -> str:
    """Lowercase; one spelling for the shilling; no thousands separators or zero decimals; single
    spaces."""
    t = text.lower()
    t = re.sub(r"\b(?:kshs?|kes)\b\.?", "kes ", t)
    t = re.sub(r"(\d)\s*,\s*(?=\d)", r"\1", t)  # "1 ,750" and "1,750" -> "1750"
    t = re.sub(r"(\d)\.0+(?!\d)", r"\1", t)  # "5500.00" -> "5500"
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def contains(text: str, value: str) -> bool:
    """Whether normalised text holds the value, not as part of a longer number.

    "kes 5500" must not match inside "kes 55000", nor "30" inside "300" or "1.30".
    """
    pattern = re.escape(normalise(value))
    return re.search(rf"(?<![\d.]){pattern}(?![\d]|\.\d)", normalise(text)) is not None


def contains_all(answer: str, expected_values: Sequence[str]) -> bool:
    return all(contains(answer, v) for v in expected_values)


@dataclass(frozen=True)
class Scored:
    id: str
    type: str  # "answerable" or "fallback"
    question: str
    answer: Answer
    answer_correct: bool | None  # None for fallback questions
    citation_correct: bool | None  # None unless an answerable question got a real answer
    fallback_correct: bool | None  # None for answerable questions


def score(question: dict, answer: Answer) -> Scored:
    if question["type"] == "fallback":
        return Scored(
            question["id"], "fallback", question["question"], answer, None, None, answer.fallback
        )
    got_answer = not answer.fallback
    correct = got_answer and contains_all(answer.text, question["expected_values"])
    cited = (
        any(c.section_id == question["expected_section"] for c in answer.citations)
        if got_answer
        else None
    )
    return Scored(question["id"], "answerable", question["question"], answer, correct, cited, None)


def cost_usd(answer: Answer) -> float:
    in_price, out_price = PRICE_PER_MTOK.get(answer.model or "", PRICE_PER_MTOK["claude-opus-5-5"])
    return (answer.input_tokens * in_price + answer.output_tokens * out_price) / 1_000_000


def share(flags: Sequence[bool]) -> float | None:
    return sum(flags) / len(flags) if flags else None


@dataclass(frozen=True)
class Summary:
    n_answerable: int
    n_fallback: int
    answer_accuracy: float | None
    citation_accuracy: float | None  # among answerable questions that got a real answer
    false_fallback_rate: float | None
    fallback_recall: float | None
    fallback_precision: float | None
    false_fallback_reasons: dict[str, int]
    input_tokens: int
    output_tokens: int
    cost_usd: float
    mean_latency_s: float | None


def summarise(results: Sequence[Scored]) -> Summary:
    answerable = [r for r in results if r.type == "answerable"]
    fallback_qs = [r for r in results if r.type == "fallback"]
    fell_back = [r for r in results if r.answer.fallback]
    answered = [r for r in answerable if not r.answer.fallback]
    false_fb = [r for r in answerable if r.answer.fallback]
    called = [r.answer for r in results if r.answer.model]  # skip questions that made no call
    return Summary(
        n_answerable=len(answerable),
        n_fallback=len(fallback_qs),
        answer_accuracy=share([bool(r.answer_correct) for r in answerable]),
        citation_accuracy=share([bool(r.citation_correct) for r in answered]),
        false_fallback_rate=share([r.answer.fallback for r in answerable]),
        fallback_recall=share([bool(r.fallback_correct) for r in fallback_qs]),
        fallback_precision=share([r.type == "fallback" for r in fell_back]),
        false_fallback_reasons=dict(Counter(r.answer.reason or "unknown" for r in false_fb)),
        input_tokens=sum(a.input_tokens for a in called),
        output_tokens=sum(a.output_tokens for a in called),
        cost_usd=sum(cost_usd(a) for a in called),
        mean_latency_s=mean(a.latency_s for a in called) if called else None,
    )


def evaluate(answerer: Answerer, questions: Sequence[dict]) -> list[Scored]:
    """Answers and scores each question in order. API errors stop the run (see the script)."""
    return [score(q, answerer.answer(q["question"])) for q in questions]
