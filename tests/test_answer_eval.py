"""Tests for answer scoring and the eval report, with no API calls."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tariff_rag.answer_eval import contains_all, cost_usd, evaluate, normalise, score, summarise
from tariff_rag.answering import FALLBACK_TEXT, Answer, Answerer, Citation
from tariff_rag.chunking import chunk_transcript
from tariff_rag.retrieval import FullContextRetriever
from tariff_rag.transcript import load_transcript

ROOT = Path(__file__).resolve().parents[1]
LOCKER = Citation("safe-deposit-locker-01", "safe-deposit-locker", "Page 1, Safe Deposit Locker")
ANSWERABLE = {
    "id": "q99",
    "type": "answerable",
    "question": "Large locker rental?",
    "expected_values": ["KES. 5,500"],
    "expected_section": "safe-deposit-locker",
}
FALLBACK_Q = {"id": "q98", "type": "fallback", "question": "Personal loan fee?"}


def answered(text, citations=(LOCKER,), **kw):
    defaults = {"model": "claude-opus-5-5", "input_tokens": 1000, "output_tokens": 100}
    return Answer(
        question="x", text=text, fallback=False, citations=list(citations), **(defaults | kw)
    )


def fell_back(reason="the model said the excerpts do not cover the question"):
    return Answer(
        question="x",
        text=FALLBACK_TEXT,
        fallback=True,
        reason=reason,
        model="claude-opus-5-5",
        input_tokens=1000,
        output_tokens=50,
    )


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("The fee is KES 5,500 a year.", True),
        ("The fee is Kshs. 5500 a year.", True),
        ("The fee is KES. 5 ,500.", True),
        ("The fee is KES. 55,000.", False),
        ("The fee is KES. 5,000.", False),
        ("The fee is KES. 5,500.00.", True),
    ],
)
def test_expected_values_match_across_spellings_but_not_other_amounts(answer, expected):
    assert contains_all(answer, ["KES. 5,500"]) is expected


def test_normalise_unifies_currency_spacing_and_separators():
    assert normalise("  Ksh.1,500   per  MONTH ") == "kes 1500 per month"


def test_a_correct_answer_citing_the_right_section_scores_on_both():
    r = score(ANSWERABLE, answered("Large locker: KES. 5,500 per year."))
    assert (r.answer_correct, r.citation_correct, r.fallback_correct) == (True, True, None)


def test_a_right_amount_with_the_wrong_section_cited_fails_only_citation():
    wrong = Citation("cheque-book-01", "cheque-book", "Page 1, Cheque Book")
    r = score(ANSWERABLE, answered("KES. 5,500.", citations=[wrong]))
    assert (r.answer_correct, r.citation_correct) == (True, False)


def test_a_fallback_on_an_answerable_question_is_wrong_and_has_no_citation_score():
    r = score(ANSWERABLE, fell_back())
    assert (r.answer_correct, r.citation_correct) == (False, None)


def test_fallback_questions_score_on_whether_the_fallback_fired():
    assert score(FALLBACK_Q, fell_back()).fallback_correct is True
    assert score(FALLBACK_Q, answered("It is KES. 500.")).fallback_correct is False


def test_summary_counts_rates_reasons_and_cost():
    results = [
        score(ANSWERABLE, answered("KES. 5,500.")),
        score(ANSWERABLE, fell_back("amounts not found in the cited chunks: 9999")),
        score(FALLBACK_Q, fell_back()),
        score(FALLBACK_Q, answered("KES. 500.")),
    ]
    s = summarise(results)
    assert (s.n_answerable, s.n_fallback) == (2, 2)
    assert s.answer_accuracy == 0.5 and s.citation_accuracy == 1.0
    assert s.false_fallback_rate == 0.5
    assert s.fallback_recall == 0.5
    assert s.fallback_precision == 0.5  # two fallbacks fired, one on a fallback question
    assert s.false_fallback_reasons == {"amounts not found in the cited chunks: 9999": 1}
    assert (s.input_tokens, s.output_tokens) == (4000, 300)
    assert s.cost_usd == pytest.approx(4 * 1000 * 4e-6 + (100 + 50 + 50 + 100) * 20e-6)


def test_cost_uses_opus_prices():
    assert cost_usd(answered("x", input_tokens=1_000_000, output_tokens=0)) == pytest.approx(4.0)


def test_full_context_sends_every_chunk_and_evaluate_scores_each_question():
    chunks = chunk_transcript(load_transcript())
    reply = {"covered": True, "answer": "KES. 5,500.", "citations": ["safe-deposit-locker-01"]}
    response = SimpleNamespace(
        model="claude-opus-5-5",
        stop_reason="end_turn",
        content=[SimpleNamespace(type="text", text=json.dumps(reply))],
        usage=SimpleNamespace(input_tokens=9000, output_tokens=60),
    )
    sent = []
    client = SimpleNamespace(
        beta=SimpleNamespace(
            messages=SimpleNamespace(create=lambda **kw: sent.append(kw) or response)
        )
    )
    answerer = Answerer(FullContextRetriever(chunks), client, edition="E", top_k=len(chunks))
    (result,) = evaluate(answerer, [ANSWERABLE])
    assert result.answer_correct and result.citation_correct
    assert sent[0]["messages"][0]["content"].count("<chunk id=") == len(chunks)


def test_the_report_writer_produces_markdown_and_json(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "eval_answers", ROOT / "scripts" / "eval_answers.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "REPORT_MD", tmp_path / "r.md")
    monkeypatch.setattr(module, "REPORT_JSON", tmp_path / "r.json")
    runs = {
        ("vector", "poster"): [
            score(ANSWERABLE, answered("KES. 5,500.")),
            score(FALLBACK_Q, fell_back()),
        ]
    }
    settings = {
        "run_at": "now",
        "model": "claude-opus-5-5",
        "effort": "low",
        "top_k": 8,
        "inconsistent_keys": ["q09"],
    }
    module.write_reports(runs, settings)
    md = (tmp_path / "r.md").read_text()
    assert "Keys that fail their own check" in md and "q09" in md
    assert "DRAFT" in md and "| vector | Poster-worded | 1+1 | 1.00 |" in md
    data = json.loads((tmp_path / "r.json").read_text())
    assert (
        data["runs"][0]["results"][0]["answer"]["citations"][0]["section_id"]
        == "safe-deposit-locker"
    )


def test_every_answer_key_passes_its_own_check():
    # The owner split the shorthand values for q09, c07 and c08 (2026-12-21); a key whose own
    # expected_answer fails its expected_values would score a correct answer as wrong.
    spec = importlib.util.spec_from_file_location(
        "eval_answers", ROOT / "scripts" / "eval_answers.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.inconsistent_keys() == []
