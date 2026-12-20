"""Embeds every chunk once and saves the vectors, so the app does not embed them at startup.

Run by `make index` and by the Docker build. Writes data/index/ (or $TARIFF_INDEX_DIR).
"""

import sys
import time

from tariff_rag.chunking import chunk_transcript
from tariff_rag.embeddings import FastEmbedder
from tariff_rag.index import INDEX_DIR, build_index, load_index
from tariff_rag.transcript import load_transcript


def main() -> int:
    started = time.perf_counter()
    chunks = chunk_transcript(load_transcript())
    embedder = FastEmbedder()
    build_index(chunks, embedder, INDEX_DIR)
    vectors = load_index(chunks, embedder.name, INDEX_DIR)  # read back: the stamp must match
    seconds = time.perf_counter() - started
    print(f"Indexed {len(chunks)} chunks ({vectors.shape[1]} dimensions) in {seconds:.1f}s")
    print(f"Wrote {INDEX_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
