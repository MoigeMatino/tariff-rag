"""Record the public demo: real search, real checks, scripted answers instead of Claude.

Live answers need a Claude API key, which the hosted app doesn't have yet. The demo shows
everything else working for real. Each question goes through the app's own /ask route: the
vector search picks the guide's excerpts, and the checks in answering.py read the reply exactly
as they would read Claude's. Only the reply itself is written here, by hand, from the guide's
text. A scripted reply that cited an excerpt the search didn't send, or quoted a figure that
isn't in what it cites, would be turned into the fallback, and this script stops if that
happens.

The page reads the results with /?demo and says the answers are scripted.

    uv run python scripts/record_demo.py
"""

import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from tariff_rag.answering import Answerer
from tariff_rag.api import Settings, create_app
from tariff_rag.chunking import chunk_transcript
from tariff_rag.embeddings import FastEmbedder
from tariff_rag.index import load_index
from tariff_rag.retrieval import VectorRetriever
from tariff_rag.transcript import load_transcript

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "demo"

# Question -> the reply Claude is asked to give: covered, answer, the chunk ids it relies on.
# Written from the guide's text; the checks below hold them to the same rules as Claude.
SCRIPT = {
    "How much is a large safe deposit locker per year?": {
        "covered": True,
        "answer": "A large locker is KES. 5,500 a year. Each visit to the locker is KES. 200.",
        "citations": ["safe-deposit-locker-01"],
    },
    "What does a cheque book cost?": {
        "covered": True,
        "answer": "It depends on the size: KES. 600 for 30 leaves, KES. 675 for 50 leaves and "
        "KES. 1,350 for 100 leaves.",
        "citations": ["cheque-book-01"],
    },
    "What does an RTGS transfer cost?": {
        "covered": True,
        "answer": "Sending one manually costs KES. 500. Receiving an RTGS transfer is free.",
        "citations": ["fund-transfers-outgoing-01", "funds-transfer-incoming-01"],
    },
    "What is the interest rate on a car loan?": {
        "covered": False,
        "answer": "",
        "citations": [],
    },
}
NOT_COVERED = {"What is the interest rate on a car loan?"}


class ScriptedClaude:
    """Stands in for the Anthropic client: same call, a scripted reply, no network."""

    def __init__(self, script: dict[str, dict]):
        self.script = script
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        prompt = json.dumps(kwargs["messages"])
        question = next(q for q in self.script if json.dumps(q)[1:-1] in prompt)
        return SimpleNamespace(
            model="scripted",
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=json.dumps(self.script[question]))],
            usage=SimpleNamespace(input_tokens=0, output_tokens=0),
        )


def main() -> None:
    source = json.loads((ROOT / "data" / "source.json").read_text())
    chunks = chunk_transcript(load_transcript())
    embedder = FastEmbedder()
    retriever = VectorRetriever(chunks, embedder, load_index(chunks, embedder.name))
    answerer = Answerer(retriever, ScriptedClaude(SCRIPT), edition=source["edition"])
    client = TestClient(create_app(answerer, chunks, source["edition"], Settings()))

    health = client.get("/health").json()
    answers, cited = {}, set()
    for question in SCRIPT:
        reply = client.post("/ask", json={"question": question}).json()
        expected_fallback = question in NOT_COVERED
        if reply["fallback"] != expected_fallback:
            raise SystemExit(f"Unexpected result for {question!r}: {reply}")
        reply["request_id"] = "demo"
        answers[question] = reply
        cited |= {c["chunk_id"] for c in reply["citations"]}
    excerpts = {i: client.get(f"/chunks/{i}").json() for i in sorted(cited)}

    OUT.mkdir(exist_ok=True)
    for name, data in [("health", health), ("answers", answers), ("chunks", excerpts)]:
        (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(answers)} answers, {len(excerpts)} excerpts -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
