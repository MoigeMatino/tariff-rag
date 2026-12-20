"""Tests for the precomputed vector index, with the fake embedder: no model download."""

import dataclasses
import json

import numpy as np
import pytest
from test_retrieval_vector import FakeEmbedder

from tariff_rag.chunking import chunk_transcript
from tariff_rag.index import (
    StaleIndexError,
    build_index,
    fingerprint,
    index_exists,
    load_index,
)
from tariff_rag.retrieval import VectorRetriever
from tariff_rag.transcript import load_transcript

CHUNKS = chunk_transcript(load_transcript())


def test_saved_index_round_trips_and_searches_like_a_fresh_one(tmp_path):
    embedder = FakeEmbedder()
    build_index(CHUNKS, embedder, tmp_path)
    assert index_exists(tmp_path)
    stamp = json.loads((tmp_path / "index.json").read_text())
    assert stamp["model"] == "fake" and stamp["chunks"] == len(CHUNKS)

    vectors = load_index(CHUNKS, embedder.name, tmp_path)
    loaded = VectorRetriever(CHUNKS, embedder, vectors)
    fresh = VectorRetriever(CHUNKS, embedder)
    query = "annual rental for a large locker"
    assert [h.chunk.id for h in loaded.search(query, 5)] == [
        h.chunk.id for h in fresh.search(query, 5)
    ]


def test_index_from_another_model_is_refused(tmp_path):
    build_index(CHUNKS, FakeEmbedder(), tmp_path)
    with pytest.raises(StaleIndexError, match="app uses"):
        load_index(CHUNKS, "BAAI/bge-small-en-v1.5", tmp_path)


def test_index_from_changed_chunks_is_refused(tmp_path):
    build_index(CHUNKS, FakeEmbedder(), tmp_path)
    edited = list(CHUNKS)
    edited[3] = dataclasses.replace(edited[3], text=edited[3].text.replace("KES", "USD", 1))
    with pytest.raises(StaleIndexError, match="different chunks"):
        load_index(edited, "fake", tmp_path)


def test_fingerprint_depends_on_ids_text_and_order():
    assert fingerprint(CHUNKS) == fingerprint(list(CHUNKS))
    assert fingerprint(CHUNKS) != fingerprint(list(reversed(CHUNKS)))
    assert fingerprint(CHUNKS) != fingerprint(CHUNKS[:-1])


def test_missing_index_is_reported_not_loaded(tmp_path):
    assert not index_exists(tmp_path)


def test_retriever_refuses_vectors_that_do_not_fit_the_chunks():
    with pytest.raises(ValueError, match="vectors for"):
        VectorRetriever(CHUNKS, FakeEmbedder(), np.zeros((3, 256)))
