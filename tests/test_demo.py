"""The recorded demo (web/demo/, from scripts/record_demo.py) still matches the guide.

If the transcript or chunking changes, the demo would show excerpts that no longer exist or
read differently. These tests fail first; the fix is to run the recorder again.
"""

import json
from pathlib import Path

import pytest

from tariff_rag.answering import FALLBACK_TEXT, amounts_in
from tariff_rag.chunking import chunk_transcript
from tariff_rag.transcript import load_transcript

DEMO = Path(__file__).resolve().parent.parent / "web" / "demo"
CHUNKS = {c.id: c for c in chunk_transcript(load_transcript())}
ANSWERS = json.loads((DEMO / "answers.json").read_text())
EXCERPTS = json.loads((DEMO / "chunks.json").read_text())


def test_every_recorded_excerpt_is_still_in_the_guide_word_for_word():
    for chunk_id, excerpt in EXCERPTS.items():
        assert chunk_id in CHUNKS, chunk_id
        assert excerpt["text"] == CHUNKS[chunk_id].text, chunk_id


@pytest.mark.parametrize("question", list(ANSWERS))
def test_each_answer_cites_recorded_excerpts_and_every_amount_is_in_them(question):
    reply = ANSWERS[question]
    cited = [c["chunk_id"] for c in reply["citations"]]
    assert all(c in EXCERPTS for c in cited)
    if reply["fallback"]:
        assert reply["answer"] == FALLBACK_TEXT and not cited
    else:
        source = " ".join(EXCERPTS[c]["text"] for c in cited)
        assert amounts_in(reply["answer"]) <= amounts_in(source)


def test_the_demo_shows_a_fallback_too():
    assert any(r["fallback"] for r in ANSWERS.values())
    assert any(not r["fallback"] for r in ANSWERS.values())
