"""Answers one question end to end: vector retrieval, Claude, citation checks.

Usage: make ask Q="How much is the annual rental for a large locker?"

Credentials: an `ant auth login` profile, or ANTHROPIC_API_KEY in the environment or in .env.
"""

import json
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from tariff_rag.answering import Answerer
from tariff_rag.chunking import chunk_transcript
from tariff_rag.embeddings import FastEmbedder
from tariff_rag.retrieval import VectorRetriever
from tariff_rag.transcript import load_transcript

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: make ask Q="your question"')
        return 2
    load_dotenv(ROOT / ".env")  # sets ANTHROPIC_API_KEY if .env has it; never printed
    source = json.loads((ROOT / "data" / "source.json").read_text())
    retriever = VectorRetriever(chunk_transcript(load_transcript()), FastEmbedder())
    answerer = Answerer(retriever, anthropic.Anthropic(), edition=source["edition"])

    try:
        result = answerer.answer(question)
    except anthropic.AuthenticationError:
        print("No valid credentials. Run `ant auth login`, or set ANTHROPIC_API_KEY in .env.")
        return 1
    except anthropic.RateLimitError:
        print("Rate limited even after retries. Try again shortly.")
        return 1
    except anthropic.APIStatusError as e:
        print(f"API error {e.status_code}: {e.message}")
        return 1
    except anthropic.APIConnectionError:
        print("Could not reach the API. Check the network connection.")
        return 1

    print(f"Q: {result.question}\n")
    print(f"A: {result.text}\n")
    for c in result.citations:
        print(f"   [{c.chunk_id}] {c.label}")
    if result.fallback:
        print(f"Fallback because: {result.reason}")
        if result.model_text:
            print(f"Model wrote: {result.model_text}")
    print(f"\nRetrieved: {', '.join(result.retrieved)}")
    print(f"Model: {result.model}, tokens in/out: {result.input_tokens}/{result.output_tokens}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
