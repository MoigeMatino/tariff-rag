"""A precomputed vector index: chunk embeddings computed once and saved, then loaded at startup.

Embedding all 55 chunks at startup took about 17 seconds and 380 MB more memory than embedding
only questions (build log 05), and gives the same vectors every time. `make index` (and the Docker
build) writes them here; the app loads them instead.

The saved index carries a stamp: the embedding model's name and a hash of every chunk's id and
text. Loading refuses an index whose stamp does not match the chunks the app is about to serve, so
a changed transcript or model can never be served with old vectors.
"""

import hashlib
import json
import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from tariff_rag.chunking import Chunk
from tariff_rag.embeddings import Embedder

ROOT = Path(__file__).resolve().parents[2]
INDEX_DIR = Path(os.environ.get("TARIFF_INDEX_DIR", ROOT / "data" / "index"))
VECTORS = "vectors.npy"
STAMP = "index.json"


class StaleIndexError(RuntimeError):
    """The saved index was built from other chunks or another model."""


def fingerprint(chunks: Sequence[Chunk]) -> str:
    """A hash of every chunk's id and text, in order."""
    payload = json.dumps([[c.id, c.text] for c in chunks], ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def build_index(chunks: Sequence[Chunk], embedder: Embedder, directory: Path = INDEX_DIR) -> Path:
    """Embed every chunk and save the vectors with their stamp. Returns the directory."""
    vectors = embedder.embed_documents([c.text for c in chunks]).astype(np.float32)
    directory.mkdir(parents=True, exist_ok=True)
    np.save(directory / VECTORS, vectors)
    stamp = {
        "model": embedder.name,
        "fingerprint": fingerprint(chunks),
        "chunks": len(chunks),
        "dimensions": int(vectors.shape[1]),
    }
    (directory / STAMP).write_text(json.dumps(stamp, indent=2) + "\n")
    return directory


def load_index(chunks: Sequence[Chunk], model: str, directory: Path = INDEX_DIR) -> np.ndarray:
    """The saved vectors for these chunks and this model; StaleIndexError if they don't match."""
    stamp = json.loads((directory / STAMP).read_text())
    if stamp["model"] != model:
        raise StaleIndexError(f"index built with {stamp['model']!r}, app uses {model!r}")
    if stamp["fingerprint"] != fingerprint(chunks):
        raise StaleIndexError("index built from different chunks; run `make index` again")
    vectors = np.load(directory / VECTORS)
    if vectors.shape[0] != len(chunks):
        raise StaleIndexError(f"index has {vectors.shape[0]} vectors for {len(chunks)} chunks")
    return vectors


def index_exists(directory: Path = INDEX_DIR) -> bool:
    return (directory / STAMP).exists() and (directory / VECTORS).exists()
