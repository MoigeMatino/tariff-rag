"""Tests for answer generation with a fake Claude client, so they never call the API.

The fake returns a canned reply and records the request, so the tests check both what is sent and
how each kind of reply is handled. Chunks come from the real NCBA transcript.
"""

import json
from types import SimpleNamespace

import pytest

from tariff_rag.answering import (
    FALLBACK_TEXT,
    REFUSAL_FALLBACK_BETA,
    Answerer,
    amounts_in,
)
from tariff_rag.chunking import chunk_transcript
from tariff_rag.retrieval import Hit
from tariff_rag.transcript import load_transcript

CHUNKS = {c.id: c for c in chunk_transcript(load_transcript())}
LOCKER = "safe-deposit-locker-01"
CHEQUE = "cheque-book-01"
OTC = "cash-withdrawal-otc-consumer-banking-01"


class StubRetriever:
    def __init__(self, ids):
        self.ids = ids

    def search(self, query, k=3):
        return [Hit(CHUNKS[i], 1.0) for i in self.ids][:k]


class FakeClient:
    """Mimics client.beta.messages.create and remembers the last request."""

    def __init__(self, reply=None, stop_reason="end_turn", text=None):
        body = text if text is not None else json.dumps(reply)
        self.response = SimpleNamespace(
            model="claude-opus-5-5",
            stop_reason=stop_reason,
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text=body),
            ],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=80),
        )
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        return self.response


def ask(question, reply=None, ids=(LOCKER, CHEQUE), **client_kwargs):
    client = FakeClient(reply, **client_kwargs)
    answerer = Answerer(StubRetriever(list(ids)), client, edition="NCBA TARIFF/05/26")
    return answerer.answer(question), client


def reply(answer, citations, covered=True):
    return {"covered": covered, "answer": answer, "citations": citations}


def test_a_checked_answer_comes_back_with_readable_citations():
    result, _ = ask(
        "What is the annual rental for a large locker?",
        reply("The annual rental for a large locker is KES. 5,500.", [LOCKER]),
    )
    assert not result.fallback and result.reason is None
    assert result.text == "The annual rental for a large locker is KES. 5,500."
    assert [(c.chunk_id, c.section_id, c.label) for c in result.citations] == [
        (LOCKER, "safe-deposit-locker", "Page 1, Safe Deposit Locker")
    ]
    assert result.retrieved == [LOCKER, CHEQUE]
    assert (result.input_tokens, result.output_tokens) == (1200, 80)


def test_the_request_carries_chunks_rules_schema_and_refusal_fallback():
    _, client = ask("Locker rental?", reply("KES. 5,500.", [LOCKER]))
    (request,) = client.requests
    user_text = request["messages"][0]["content"]
    assert f'<chunk id="{LOCKER}">' in user_text and f'<chunk id="{CHEQUE}">' in user_text
    assert user_text.endswith("Question: Locker rental?")
    assert "NCBA TARIFF/05/26" in request["system"]
    assert request["model"] == "claude-opus-5-5"
    assert request["output_config"]["effort"] == "low"
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["betas"] == [REFUSAL_FALLBACK_BETA]
    assert request["fallbacks"] == "default"


def test_a_citation_to_a_chunk_that_was_not_sent_forces_a_fallback():
    result, _ = ask("Locker?", reply("KES. 5,500.", [LOCKER, "made-up-chunk-01"]))
    assert result.fallback and result.text == FALLBACK_TEXT
    assert "made-up-chunk-01" in result.reason
    assert result.model_text == "KES. 5,500."  # kept for review, not shown as the answer


def test_an_amount_missing_from_the_cited_chunks_forces_a_fallback():
    result, _ = ask("Locker?", reply("The annual rental is KES. 9,999.", [LOCKER]))
    assert result.fallback
    assert result.reason == "amounts not found in the cited chunks: 9999"
    assert result.fallback_kind == "unverified"


def test_an_amount_from_a_chunk_that_was_sent_but_not_cited_still_fails():
    # KES. 1,350 is in the cheque book chunk, which was retrieved but not cited.
    result, _ = ask("Cheque book?", reply("A large cheque book costs KES. 1,350.", [LOCKER]))
    assert result.fallback and "1350" in result.reason


def test_amounts_restated_from_the_question_are_allowed():
    result, _ = ask(
        "What does a consumer banking customer pay to withdraw Kshs 100,000 over the counter?",
        reply("Withdrawing Kshs 100,000 over the counter costs KES. 100.", [OTC]),
        ids=(OTC,),
    )
    assert not result.fallback, result.reason


def test_an_answer_without_citations_forces_a_fallback():
    result, _ = ask("Locker?", reply("KES. 5,500.", []))
    assert result.fallback and result.reason == "the answer cites no chunk"


def test_the_model_saying_not_covered_gives_the_fallback_text():
    result, _ = ask(
        "What is the arrangement fee for a personal loan?",
        reply("The excerpts do not list personal loan fees.", [], covered=False),
    )
    assert result.fallback and result.text == FALLBACK_TEXT
    assert result.reason == "the model said the excerpts do not cover the question"
    assert result.fallback_kind == "not_covered"
    assert result.model_text == "The excerpts do not list personal loan fees."


def test_a_refusal_gives_the_fallback_text():
    result, _ = ask("Locker?", stop_reason="refusal", text="")
    assert result.fallback and result.reason == "the model declined to answer"
    assert result.fallback_kind == "declined"


def test_a_reply_cut_off_at_the_token_limit_gives_the_fallback_text():
    result, _ = ask("Locker?", stop_reason="max_tokens", text='{"covered": true, "ans')
    assert result.fallback and "token limit" in result.reason


def test_a_reply_in_the_wrong_shape_gives_the_fallback_text():
    result, _ = ask("Locker?", text='{"answer": "KES. 5,500"}')
    assert result.fallback and result.reason == "the reply was not in the expected format"


def test_nothing_retrieved_means_no_model_call():
    result, client = ask("Anything?", reply("x", []), ids=())
    assert result.fallback and result.reason == "nothing retrieved"
    assert client.requests == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("KES. 1 ,750 or USD 25", {1750.0, 25.0}),
        ("0.5% p.q min KES 2,500", {0.5, 2500.0}),
        ("KES. 30 at NCBA ATMs", {30.0}),
        ("First 10 transactions, then 30 each", set()),  # small bare numbers are not checked
        ("KES 5,000.00 flat fee", {5000.0}),
        ("an amount of 3,000 costs up to 35", {3000.0}),
    ],
)
def test_amounts_in_finds_fees_percentages_and_large_numbers(text, expected):
    assert amounts_in(text) == expected
